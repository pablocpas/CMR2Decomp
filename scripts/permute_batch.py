#!/usr/bin/env python3
"""Search equivalent source variants on an isolated snapshot of a matching build.

Uses the mutators in scripts/permute_mutators.py (or --mutator PATH),
MSVC6/Wine and the current build/CMR2PROGRESS reports. Compilers run across
several functions simultaneously. Results stay in --output; changes.patch is
for review and is never applied to the main source tree by this command.

Example:
    python3 scripts/permute_batch.py --output scripts/work/search --limit 140
"""
import argparse
import collections
import concurrent.futures
import difflib
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import time

import fastcmp as F

ROOT = pathlib.Path(__file__).resolve().parents[1]
pure = {"FixMul", "FixDiv", "FixMulShift32", "FixSqrt"}

TOKENS = re.compile(
    r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]'
)


def func_region(text, address):
    marker = next(
        (
            m
            for m in re.finditer(r"//\s*FUNCTION:\s*CMR2\s+(0x[\da-fA-F]+)", text)
            if int(m[1], 16) == address
        ),
        None,
    )
    if marker is None:
        raise ValueError(f"Missing function annotation {address:#x}")
    start = text.index("\n", marker.end()) + 1
    depth = 0
    begin = None
    for token in TOKENS.finditer(text, start):
        if token[0] == "{":
            if begin is None:
                begin = token.start()
            depth += 1
        elif token[0] == "}":
            depth -= 1
            if depth == 0 and begin is not None:
                return begin, token.end()
    raise ValueError(f"Unterminated function {address:#x}")


def parse_addresses(text):
    """Comma-separated original addresses for --addresses."""
    try:
        return {int(part, 0) for part in text.split(",") if part.strip()}
    except ValueError as error:
        raise ValueError(
            "--addresses expects comma-separated addresses like 0x46b440"
        ) from error


def reorders_floating(body, changed_lines):
    # MSVC6/x87 can keep temporaries at extended precision. Reordering a float
    # calculation can change spills even when the source expressions are unchanged.
    floating_names = set()
    for declaration in re.findall(r"\b(?:float|double)\s+([^;{}]+);", body):
        for item in declaration.split(","):
            match = re.match(r"\s*\**\s*(\w+)", item)
            if match:
                floating_names.add(match[1])
    for line in changed_lines:
        if floating_names.intersection(P._ID.findall(line)) or re.search(
            r"\b(float|double|__int64)\b|\b\d+\.\d*|g_net|g_oneOver|RAND_|TRAIL_RANDOM|m_oneOver65536|m_65536",
            line,
        ):
            return True
    return False


def mutations(body, signature=""):
    if re.search(r"\bvolatile\b|\b__asm\b", body):
        return []
    integral = set(
        re.findall(
            r"\b(?:unsigned\s+|signed\s+)?(?:int|short|long|char|BYTE|DWORD|bool)\s+(\w+)\b",
            signature + body,
        )
    )
    lines = body.split("\n")
    floating = bool(re.search(r"\b(float|double)\b|\b(g_net|g_oneOver|RAND_)", body))
    result = P.moves(lines) + P.ifswaps(lines) + getattr(P, "idioms", lambda _: [])(lines)
    if not floating:
        result += P.swaps(lines) + P.obos(lines)
    safe = []
    for kind, detail, newlines in result:
        changed = [(a, b) for a, b in zip(lines, newlines) if a != b]
        if kind == "move":
            if reorders_floating(body, [a for a, _ in changed]):
                continue
            if any(P._mem(P._lhs(a)) for a, b in changed):
                continue
            if "__asm" in body or any(P._calls(a) for a, b in changed):
                continue
            if re.search(r"\bvolatile\b", body):
                continue
            if re.search(
                r"(?<!&)\&\s*\b(?:"
                + "|".join(
                    re.escape(v)
                    for a, b in changed
                    for v in P._ID.findall(P._lhs(a) or "")
                )
                + r")\b",
                body,
            ):
                continue
        if kind in ("swap", "flip"):
            if any(re.search(r"\+\+|--", a) for a, b in changed):
                continue
            if kind == "swap" and detail.rsplit(":", 1)[-1] in ("+", "*"):
                identifiers = set(P._ID.findall("\n".join(a for a, b in changed)))
                if (
                    identifiers
                    - integral
                    - pure
                    - {
                        "return",
                        "int",
                        "short",
                        "char",
                        "BYTE",
                        "DWORD",
                        "unsigned",
                        "signed",
                        "if",
                        "else",
                    }
                ):
                    continue
            if any(
                any(c.rstrip(" (") not in pure for c in P._calls(a)) for a, b in changed
            ):
                continue
            # Reassociation of multiplication/addition involving FP is excluded above.
        if kind == "obo":
            identifiers = set(P._ID.findall("\n".join(a for a, b in changed)))
            if (
                identifiers
                - integral
                - {
                    "if",
                    "for",
                    "while",
                    "else",
                    "int",
                    "short",
                    "char",
                    "BYTE",
                    "DWORD",
                    "unsigned",
                    "signed",
                    "return",
                }
            ):
                continue
            oldtext = "\n".join(a for a, b in changed)
            # No opaque floating fields/globals, overflowing bounds or unsigned wrap endpoints.
            if any(x in oldtext for x in ("->", "[", "::", ".", "g_")):
                continue
            if any(
                abs(int(m, 0)) >= 0x7FFFFFFE
                for m in re.findall(r"\b(0x[\da-fA-F]+|\d+)\b", oldtext)
            ):
                continue
        candidate = "\n".join(newlines)
        if candidate != body:
            safe.append((kind, detail, candidate))
    # Only split nested verified integer helpers, without reordering other calls.
    for kind, detail, newlines in P.unnests(lines):
        original = next((a for a, b in zip(lines, newlines) if a != b), "")
        calls = [c.rstrip(" (") for c in P._calls(original)]
        lhs = P._lhs(original)
        wide = set(
            re.findall(
                r"\b(?:unsigned\s+|signed\s+)?(?:int|long|DWORD)\s+(\w+)\b",
                signature + body,
            )
        )
        if lhs and lhs.strip() in wide and calls and all(c in pure for c in calls):
            if P._ID.findall(original).count(lhs.strip()) != 1 or re.search(
                r"\+\+|--", original
            ):
                continue
            safe.append((kind, detail, "\n".join(newlines)))
    return list(dict(((k, t), (k, d, t)) for k, d, t in safe).values())


def multiline_ifswaps(body):
    """Reverse two unbraced expression statements, including wrapped calls."""
    lines = body.split("\n")

    def statement(start, indent):
        for end in range(start, len(lines)):
            line = lines[end]
            if not line.startswith(indent + "    "):
                return None
            if not line.rstrip().endswith(";"):
                continue
            text = "\n".join(lines[start:end + 1])
            cleaned = TOKENS.sub(
                lambda m: m[0] if m[0] in ("{", "}") else "", text
            ).strip()
            if cleaned.count(";") != 1 or any(c in cleaned for c in "{}#"):
                return None
            if re.search(r"\b(if|else|for|while|do|switch|case|default|goto)\b", cleaned):
                return None
            stack = []
            for c in cleaned:
                if c in "([":
                    stack.append(c)
                elif c in ")]":
                    if not stack or stack.pop() != {')': '(', ']': '['}[c]:
                        return None
            return None if stack else end + 1
        return None

    result = []
    for i, line in enumerate(lines):
        match = re.fullmatch(r"(\s*)if \((.*)\)", line)
        if not match:
            continue
        indent, condition = match.groups()
        middle = statement(i + 1, indent)
        if middle is None or middle >= len(lines) or lines[middle] != indent + "else":
            continue
        end = statement(middle + 1, indent)
        if end is None:
            continue
        swapped = (
            lines[:i] + [indent + "if (!(" + condition + "))"]
            + lines[middle + 1:end] + [indent + "else"]
            + lines[i + 1:middle] + lines[end:]
        )
        result.append(("ifswap-multiline", str(i), "\n".join(swapped)))
    return result


def forms(body):
    if re.search(r"\bvolatile\b|\b__asm\b", body):
        return []
    lines = body.split("\n")
    out = multiline_ifswaps(body)
    # Swap independent scalar/pointer initializers; unused plain declarations were unproductive.
    decl = re.compile(
        r"^(\s+)((?:(?:unsigned|signed|const)\s+)*(?:int|short|char|long|BYTE|DWORD|bool)|(?:\w+(?:::\w+)*)\s*\*+)\s+(\w+)\s*=\s*([^;{}]+);\s*$"
    )
    for i in range(len(lines) - 1):
        a, b = decl.fullmatch(lines[i]), decl.fullmatch(lines[i + 1])
        if not a or not b or a[1] != b[1]:
            continue
        if a[3] in P._ID.findall(b[4]) or b[3] in P._ID.findall(a[4]):
            continue
        if P._calls(a[4]) or P._calls(b[4]) or "volatile" in body:
            continue
        if re.search(r"\b(new|delete)\b|\+\+|--|=", a[4] + b[4]):
            continue
        if reorders_floating(body, [lines[i], lines[i + 1]]):
            continue
        n = lines[:]
        n[i], n[i + 1] = n[i + 1], n[i]
        out.append(("init", str(i), "\n".join(n)))
    # Keep loop initialization explicit; its placement can affect instruction scheduling.
    for i, l in enumerate(lines):
        m = re.fullmatch(r"(\s*)for \((\w+) = ([^;,]+); (.*)\) \{", l)
        if not m:
            continue
        ind, var, expr, rest = m.groups()
        if P._calls(expr) or re.search(r"\+\+|--|=", expr):
            continue
        n = (
            lines[:i]
            + [ind + var + " = " + expr + ";", ind + "for (; " + rest + ") {"]
            + lines[i + 1 :]
        )
        out.append(("loop-init", str(i), "\n".join(n)))
    # A selector at a disjoint, explicit struct offset can be read before the value store.
    pattern = re.compile(
        r"(?P<indent>^[ \t]+)(?P<target>[^;{}\n]+\.field_0x(?P<off>[\da-fA-F]+))\s*=\s*(?P<expr>[^;{}]+);\n(?P=indent)switch \((?P<selector>[^\n()]+\.field_0x(?P<soff>[\da-fA-F]+))\) \{",
        re.M,
    )
    for m in pattern.finditer(body):
        target = m["target"].strip()
        selector = m["selector"].strip()
        if re.search(r"\+\+|--|\b(new|delete)\b", target + selector + m["expr"]):
            continue
        if target.rsplit(".field_", 1)[0] != selector.rsplit(".field_", 1)[0]:
            continue
        if abs(int(m["off"], 16) - int(m["soff"], 16)) < 4:
            continue
        expr = " ".join(m["expr"].split())
        calls = [c.rstrip(" (") for c in P._calls(expr)]
        if not calls or any(c not in pure for c in calls):
            continue
        if "perm_value" in body or "perm_selector" in body:
            continue
        ind = m["indent"]
        replacement = (
            ind
            + "int perm_value = "
            + expr
            + ";\n"
            + ind
            + "int perm_selector = "
            + selector
            + ";\n"
            + ind
            + target
            + " = perm_value;\n"
            + ind
            + "switch (perm_selector) {"
        )
        out.append(
            (
                "selector",
                str(m.start()),
                body[: m.start()] + replacement + body[m.end() :],
            )
        )
    return out


def layout_forms(body):
    """Change plain local storage layout without moving initializers or calls."""
    if re.search(r"\bvolatile\b|\b__asm\b", body):
        return []
    lines = body.split("\n")
    # FixVector is a plain aggregate of three ints, without constructors.
    declaration = re.compile(
        r"^[ \t]+(?:(?:unsigned|signed|const)\s+)*"
        r"(?:(?:int|short|long|char|BYTE|DWORD|bool|FixVector)\s+\**\s*"
        r"|[A-Za-z_]\w*(?:::\w+)*\s*\*+\s*)"
        r"\w+(?:\[(?:\d+|0x[\da-fA-F]+)\])?;[ \t]*$"
    )
    # Only declarations at function entry: changing nested scope is unnecessary.
    positions = []
    for i in range(1, len(lines)):
        if not lines[i].strip():
            continue
        if declaration.fullmatch(lines[i]):
            positions.append(i)
        else:
            break
    result = []
    for a, b in zip(positions, positions[1:]):
        changed = lines[:]
        changed[a], changed[b] = changed[b], changed[a]
        result.append(("local-layout", f"{a}:{b}", "\n".join(changed)))
    if len(positions) > 2:
        changed = lines[:]
        for a, b in zip(positions, reversed(positions)):
            changed[a] = lines[b]
        result.append(("local-layout", "reverse", "\n".join(changed)))
    return result


_INLINE_DECL = re.compile(
    r"^\s*((?:(?:unsigned|signed|const)\s+)*[A-Za-z_]\w*(?:::\w+)*)(\s+\**\s*|\s*\*+\s*)(\w+)\s*(?:=\s*(.+?))?;\s*$"
)
_INLINE_NOT_TYPES = {"return", "delete", "goto", "else", "case", "new", "throw", "typedef", "using"}
_INLINE_INDEX = r"\[[\w\s+*-]+\]"
# A read with no side effects: a name, then members and simple indexes.
_INLINE_READ = re.compile(
    r"&?\s*[A-Za-z_]\w*(?:::\w+)*(?:\s*(?:->|\.)\s*[A-Za-z_]\w*|\s*" + _INLINE_INDEX + r")*"
)
_INLINE_SCALARS = {"int", "short", "char", "long", "BYTE", "WORD", "DWORD", "UINT", "bool", "BOOL",
                   "unsigned", "signed", "unsigned int", "unsigned short", "unsigned char",
                   "signed char", "unsigned long"}
_INLINE_FLOW = re.compile(r"\b(?:goto|case|default)\b|^\s*\w+:\s*$")
_INLINE_LOOP = re.compile(r"^\s*(?:\}\s*)?(?:for|while|do)\b")


def _named_root(text):
    """The variable a named access starts from (g_table in g_table[i].x),
    or None when it goes through a pointer."""
    text = text.strip()
    if text.startswith("*") or "->" in text:
        return None
    m = re.match(r"([A-Za-z_]\w*(?:::\w+)*)", text)
    return m.group(1) if m else None


def _inline_store(line, names, root=None):
    """The statement may write memory or one of names. With root (the named
    global an expression reads), a store into another named variable is
    harmless: two named objects never overlap."""
    code = re.sub(r"//.*", "", line)
    lhs = P._lhs(code)
    if lhs is not None:
        target = _named_root(lhs)
        if root and target and target != root and not set(P._ID.findall(lhs)) & names:
            pass
        elif P._mem(lhs) or re.match(r"\s*(?:g_|m_|\w+::)", lhs) or set(P._ID.findall(lhs)) & names:
            return True
    for m in re.finditer(r"(\+\+|--)\s*([\w>.\-\[\]]+)|([\w\]\)]+(?:(?:->|\.)\w+)*)\s*(\+\+|--)", code):
        target = m.group(2) or m.group(3)
        if re.search(r"->|\.|\[|\]|\bg_|\bm_", target) or set(P._ID.findall(target)) & names:
            return True
    return False


def _loop_end(lines, start):
    """Last line of the loop starting at lines[start] (its body and, for
    do/while, the closing condition); None when the shape is unclear."""
    code = re.sub(r"//.*", "", lines[start])
    if code.count("{") - code.count("}") != 1:
        return None
    end = P._block_end(lines, start) if not code.lstrip().startswith("}") else None
    if end is None:
        return None
    if re.match(r"^\s*do\b", code):
        return end if re.search(r"\bwhile\b", lines[end]) else None
    return end


def _inline_calls(text):
    return [c for c in (c.rstrip(" (") for c in P._calls(text)) if c not in pure]


def inline_forms(body, signature=""):
    """Replace a local that caches a memory read (or an address) by the read
    itself at its uses: the original often re-reads `p->field` where the
    decompiled code keeps a copy, which shows as fewer loads and register
    copies in our build. Only single-assignment locals whose value cannot
    change between the assignment and the uses: no calls, memory stores,
    loops, labels or case entries in between; the declared type is kept with
    a cast. Two variants: every use (dropping the assignment) and the first use."""
    if re.search(r"\bvolatile\b|\b__asm\b|\bgoto\b", body):
        return []
    lines = body.split("\n")
    types = {}
    for line in lines[1:]:
        m = _INLINE_DECL.match(re.sub(r"//.*", "", line))
        if m and m.group(1) not in _INLINE_NOT_TYPES:
            types[m.group(3)] = (m.group(1), m.group(2).strip())
    out = []
    for name, (base_type, stars) in types.items():
        if not stars and base_type not in _INLINE_SCALARS:
            continue
        if re.search(r"&\s*" + name + r"\b|\b" + name + r"\s*(?:\+\+|--)|(?:\+\+|--)\s*" + name + r"\b", body):
            continue
        defs = []
        for i, line in enumerate(lines):
            code = re.sub(r"//.*", "", line)
            m = _INLINE_DECL.match(code)
            if m and m.group(1) not in _INLINE_NOT_TYPES and m.group(3) == name:
                if m.group(4) is not None:
                    defs.append((i, m.group(4).strip(), True))
                continue
            if P._lhs(code) is not None and P._lhs(code).strip() == name:
                rhs = re.match(r"^\s*" + name + r"\s*(=)(?!=)\s*(.+?);\s*$", code)
                defs.append((i, rhs.group(2).strip() if rhs else None, False))
        if len(defs) != 1 or defs[0][1] is None:
            continue
        d, expr, declared = defs[0]
        if not _INLINE_READ.fullmatch(expr) or re.search(r"\b" + name + r"\b", expr):
            continue
        use_re = re.compile(r"(?<![\w.>:])" + name + r"\b")
        uses = [i for i, line in enumerate(lines) if i != d and use_re.search(re.sub(r"//.*", "", line))]
        if not uses or uses[0] < d:
            continue
        ids = set(P._ID.findall(expr))
        # A loop entered after the assignment runs its whole body again
        # before the next use: check up to the end of every such loop.
        end = uses[-1]
        i = d + 1
        while i <= end:
            if _INLINE_LOOP.match(lines[i]):
                close = _loop_end(lines, i)
                if close is None:
                    end = -1
                    break
                end = max(end, close)
            i += 1
        if end < 0:
            continue
        # An address made of locals (&g_table[i], &pRec->up) only needs
        # those locals unchanged; a memory read also needs no store or call
        # before the last use. The last use may itself store or call, after
        # its operands are read, unless a loop runs the region again.
        address_only = expr.startswith("&") and "->" not in expr.split("->", 1)[-1] \
            and not re.search(r"\[[^\]]*(?:->|\.|\bg_|\bm_)", expr)
        if address_only and any(re.search(r"&\s*" + v + r"\b", body) for v in ids):
            continue
        exempt = uses[-1] if end == uses[-1] else None
        # A named global (not a local: its stores are not tracked here) read
        # by name can stay valid across stores into other named variables.
        root = _named_root(expr)
        if not root or root in types or not re.match(r"(?:g_|m_|\w+::)", root) or "->" in expr:
            root = None
        depth, ok = 0, True
        for i in range(d, end + 1):
            code = re.sub(r"//.*", "", lines[i])
            if i > d:
                if _INLINE_FLOW.search(code):
                    ok = False
                    break
                if address_only:
                    changed = _inline_store(code, ids) and P._lhs(code) is not None and \
                        set(P._ID.findall(P._lhs(code))) & ids and not P._mem(P._lhs(code))
                    if changed or re.search(r"(?:\+\+|--)\s*(?:" + "|".join(ids) + r")\b|\b(?:"
                                            + "|".join(ids) + r")\s*(?:\+\+|--)", code):
                        ok = False
                        break
                elif i != exempt and (_inline_calls(code) or _inline_store(code, ids, root)):
                    ok = False
                    break
                elif i == exempt and len(_inline_calls(code)) > 1:
                    ok = False
                    break
            depth += code.count("{") - code.count("}")
            if depth < 0:
                ok = False
                break
        if not ok:
            continue
        scalar = not stars
        cast = f"(({base_type}){expr})" if scalar else expr

        def rewrite(line):
            if expr.startswith("&") and not scalar:
                line = re.sub(r"(?<![\w.>:])" + name + r"\s*->", expr[1:].strip() + ".", line)
                return use_re.sub(lambda _: f"({expr})", line)
            return use_re.sub(lambda _: cast, line)

        all_uses = list(lines)
        for i in uses:
            all_uses[i] = rewrite(lines[i])
        indent = re.match(r"\s*", lines[d]).group(0)
        all_uses[d] = f"{indent}{base_type} {stars}{name};" if declared else ""
        out.append(("inline", f"{name}:all", "\n".join(all_uses)))
        if len(uses) > 1:
            first = list(lines)
            first[uses[0]] = rewrite(lines[uses[0]])
            out.append(("inline", f"{name}:first", "\n".join(first)))
    return out


_CASE_LABEL = re.compile(r"^\s*(case\b[^:]*(?:::[^:]*)*|default)\s*:\s*$")
_CASE_END = re.compile(r"^\s*(return\b[^;]*|break|continue|goto\s+\w+)\s*;\s*(//.*)?$")


def _switch_blocks(lines, open_line):
    """Split the switch whose '{' ends lines[open_line] into blocks of
    (labels, code lines). Returns (blocks, close_line) or None when a label
    shares its line with code or the layout is not one label per line."""
    depth, blocks, i = 1, [], open_line + 1
    while i < len(lines):
        line = lines[i]
        bare = re.sub(r'"(?:\\.|[^"\\])*"|//.*', "", line)
        if depth == 1 and _CASE_LABEL.match(line):
            if blocks and not blocks[-1][1]:
                blocks[-1][0].append(i)
            else:
                blocks.append([[i], []])
        elif depth == 1 and re.match(r"^\s*(case\b|default\s*:)", line):
            return None
        else:
            new = depth + bare.count("{") - bare.count("}")
            if new <= 0:
                return blocks, i
            if not blocks:
                if line.strip():
                    return None
            else:
                blocks[-1][1].append(i)
            depth = new
        i += 1
    return None


def case_split_forms(body):
    """MSVC6 merges identical switch blocks only after register allocation:
    `case 1: case 10: f(); return;` and two separate `f(); return;` blocks
    compile to the same layout but with different registers (Camera_EndEnter,
    Camera_SnapTo). Split one label of a grouped case into its own copy of the
    block and try it at every position of the switch."""
    lines = body.split("\n")
    out = []
    for open_line, line in enumerate(lines):
        if not re.search(r"\bswitch\s*\(.*\)\s*\{\s*$", line):
            continue
        parsed = _switch_blocks(lines, open_line)
        if not parsed:
            continue
        blocks, close_line = parsed
        if len(blocks) < 2:
            continue
        ends = []
        for labels, code in blocks:
            last = next((lines[k] for k in reversed(code) if lines[k].strip()), "")
            ends.append(bool(_CASE_END.match(last)))
        if not all(ends[:-1]):
            continue
        indent = re.match(r"\s*", lines[blocks[-1][1][0]] if blocks[-1][1] else lines[open_line] + "    ")[0]
        def render(order):
            text = []
            for n, (labels, code, terminated) in enumerate(order):
                text += labels + code
                if n < len(order) - 1 and not terminated:
                    text.append(indent + "break;")
            return lines[:open_line + 1] + text + lines[close_line:]
        base = [([lines[k] for k in b[0]], [lines[k] for k in b[1]], ends[n]) for n, b in enumerate(blocks)]
        def split(block):
            labels, code, terminated = block
            cases = [l for l in labels if not l.strip().startswith("default")]
            if len(cases) < 2 or not code:
                return [block]
            rest = [l for l in labels if l not in cases]
            return [([l], code, terminated) for l in cases[:-1]] + [(rest + [cases[-1]], code, terminated)]
        grouped = [g for g, b in enumerate(base) if len(split(b)) > 1]
        if grouped:
            out.append(("case-split", "all", "\n".join(render([p for b in base for p in split(b)]))))
            if len(grouped) > 1:
                for g in grouped:
                    out.append(("case-split", f"group{g}", "\n".join(render([p for n, b in enumerate(base) for p in (split(b) if n == g else [b])]))))
        for g, (labels, code, terminated) in enumerate(base):
            cases = [l for l in labels if not l.strip().startswith("default")]
            if len(cases) < 2 or not code:
                continue
            for label in cases:
                rest = [l for l in labels if l is not label]
                piece = ([label], code, terminated)
                kept = base[:g] + [(rest, code, terminated)] + base[g + 1:]
                for pos in range(len(kept) + 1):
                    order = kept[:pos] + [piece] + kept[pos:]
                    name = label.strip().rstrip(":")
                    out.append(("case-split", f"{name}@{pos}", "\n".join(render(order))))
    seen, unique = {body}, []
    for item in out:
        if item[2] not in seen:
            seen.add(item[2])
            unique.append(item)
    return unique


_CALL_START = re.compile(r"(?<![\w.>])([A-Za-z_]\w*(?:::~?\w+)?)\s*\(")
_NOT_CALLS = {"if", "while", "for", "switch", "return", "sizeof", "defined"}
_PROTO = re.compile(
    r"^[ \t]*(?:static\s+|extern\s+|inline\s+|virtual\s+)*"
    r"((?:const\s+|unsigned\s+|signed\s+|struct\s+)*[A-Za-z_]\w*(?:\s*\*)*)\s*"
    r"(?:__stdcall\s+|__cdecl\s+|WINAPI\s+)?\**\s*([A-Za-z_]\w*(?:::\w+)?)\s*\([^;{)]*(?:\([^)]*\)[^;{)]*)*\)\s*(?:const\s*)?[;{]",
    re.M)
_RETURN_TYPES = None


def _return_types():
    """Declared return type per function name, from every header and TU."""
    global _RETURN_TYPES
    if _RETURN_TYPES is None:
        found = collections.defaultdict(set)
        base = pathlib.Path(__file__).resolve().parents[1] / "CMR2Decomp"
        for path in list(base.glob("*.h")) + list(base.glob("*.cpp")):
            for m in _PROTO.finditer(path.read_text(encoding="latin1")):
                rtype = re.sub(r"\bstruct\s+", "", re.sub(r"\s+", " ", m[1])).replace(" *", "*").strip()
                if rtype not in ("return", "else", "case", "goto", "new", "delete", "void"):
                    found[m[2]].add(rtype)
                    found[m[2].split("::")[-1]].add(rtype)
        _RETURN_TYPES = {k: next(iter(v)) for k, v in found.items() if len(v) == 1}
    return _RETURN_TYPES


def _calls(line):
    out = []
    for m in _CALL_START.finditer(line):
        if m[1] in _NOT_CALLS:
            continue
        depth, k = 0, m.end() - 1
        while k < len(line):
            if line[k] == "(":
                depth += 1
            elif line[k] == ")":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        if depth == 0:
            out.append((m.start(), k + 1, m[1]))
    return out


def hoist_forms(body):
    """Move a call nested in another call's arguments into a local first:
    `f(i, g(h(i)))` -> `{ T v = g(h(i)); f(i, v); }`. Same code, but the local
    changes use counts and so MSVC6's register choice
    (StageTiming_ResetOrderedCarRoadBooks). Only when every other call of the
    statement contains the hoisted one or is inside it, so the order of calls
    is kept."""
    types = _return_types()
    lines = body.split("\n")
    out = []
    taken = set(re.findall(r"\w+", body))
    name = next(n for n in ["value", "result", "hoisted"] + [f"hoisted{k}" for k in range(2, 100)] if n not in taken)
    for n, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.endswith(";") or stripped.startswith(("if", "for", "while", "return", "case", "}", "//", "else")):
            continue
        if line.count("(") != line.count(")") or '"' in line or "?" in line or "&&" in line or "||" in line:
            continue
        calls = _calls(line)
        for a, b, callee in calls:
            parents = [c for c in calls if c[0] < a and b <= c[1]]
            if not parents or callee not in types:
                continue
            if any(not (c[0] <= a and b <= c[1]) and not (a <= c[0] and c[1] <= b) for c in calls):
                continue
            indent = re.match(r"\s*", line)[0]
            expr = line[a:b]
            new = [indent + "{", f"{indent}    {types[callee]} {name} = {expr};",
                   indent + "    " + (line[:a] + name + line[b:]).strip(), indent + "}"]
            out.append(("hoist", f"{callee}@{n}", "\n".join(lines[:n] + new + lines[n + 1:])))
    return out


def _statements(lines):
    """Simple statements as (first, last) line ranges: lines at one indent
    that end a statement with ';' (continuation lines are indented deeper)."""
    out, n = [], 0
    while n < len(lines):
        stripped = lines[n].strip()
        if (not stripped or stripped.startswith(("//", "if", "else", "for", "while", "do", "switch", "case", "default",
                                                  "return", "break", "continue", "goto", "{", "}", "#"))
                or stripped.endswith(("{", ":"))):
            out.append(None)
            n += 1
            continue
        m = n
        while not lines[m].rstrip().endswith(";") and m + 1 < len(lines):
            m += 1
        if not lines[m].rstrip().endswith(";"):
            out.append(None)
            n += 1
            continue
        out.append((n, m))
        n = m + 1
    return [x for x in out]


def store_move_forms(body):
    """Move a store to memory `x[...] = constant-ish;` past up to four
    neighbouring simple statements of the same block (RallyData_SetDriverCategoryOption:
    g_saveDirty[category] = 1 last keeps category live). Only past statements
    without calls that do not mention the stored base, and only when the moved
    statement has no call and reads nothing those statements assign."""
    lines = body.split("\n")
    stmts = _statements(lines)
    out = []
    ident = re.compile(r"[A-Za-z_]\w*")
    for k, st in enumerate(stmts):
        if st is None:
            continue
        a, b = st
        text = " ".join(l.strip() for l in lines[a:b + 1])
        m = re.match(r"^(\**[A-Za-z_][\w.\->\[\]\s*()&]*?)\s*=(?!=)\s*(.+);$", text)
        if not m or not re.search(r"[\[.>*]", m[1]) or _calls(text):
            continue
        base = ident.match(m[1].lstrip("*(&"))
        if not base:
            continue
        reads = set(ident.findall(m[1] + " " + m[2]))
        indent = re.match(r"\s*", lines[a])[0]
        for direction in (1, -1):
            j = k
            for step in range(1, 5):
                j += direction
                if j < 0 or j >= len(stmts) or stmts[j] is None:
                    break
                c, d = stmts[j]
                if re.match(r"\s*", lines[c])[0] != indent:
                    break
                other = " ".join(l.strip() for l in lines[c:d + 1])
                if _calls(other) or base[0] in ident.findall(other):
                    break
                lhs = re.match(r"^(.*?)\s*(?:[-+*/%&|^]|<<|>>)?=(?!=)", other)
                if lhs and re.fullmatch(r"\w+", lhs[1].strip()) and lhs[1].strip() in reads:
                    break
                if "->" in other or re.search(r"(?<![\w)\]])\*\s*[A-Za-z_]", other):
                    break
                if re.search(r"\+\+|--", other):
                    break
                block = lines[a:b + 1]
                if direction == 1:
                    new = lines[:a] + lines[b + 1:d + 1] + block + lines[d + 1:]
                else:
                    new = lines[:c] + block + lines[c:a] + lines[b + 1:]
                out.append(("store-move", f"{a}{'+' if direction > 0 else '-'}{step}", "\n".join(new)))
    return out


_INT_TYPES = ["int", "short", "char", "unsigned int", "unsigned short", "BYTE", "long", "DWORD", "WORD", "unsigned char"]
_INT_DECL = re.compile(r"^(\s+)(" + "|".join(sorted((re.escape(t) for t in _INT_TYPES), key=len, reverse=True))
                       + r")(\s+)([A-Za-z_]\w*)\s*(=[^;]*)?;\s*$")


def local_type_forms(body):
    """Another integer type for one local (GameMenu_DrawStagePenalties: `short
    lines` and `int lines` give the same instructions but C2 orders a sum's
    terms differently). Only exact results can be trusted as the original's
    behaviour, as with every family here."""
    lines = body.split("\n")
    out = []
    for n, line in enumerate(lines):
        m = _INT_DECL.match(line)
        if not m:
            continue
        for t in _INT_TYPES:
            if t == m[2]:
                continue
            out.append(("local-type", f"{m[4]}:{t}", "\n".join(lines[:n] + [m[1] + t + " " + m[4] + (" " + m[5] if m[5] else "") + ";"] + lines[n + 1:])))
    return out


_CLAMP_IF = re.compile(r"^(\s*)if \((\w+) (>=|>|<=|<) ([\w.>-]+|-?(?:0x)?[0-9a-fA-F]+)\)\s*(\{?)\s*$")


def clamp_forms(body):
    """`x = e; if (x >= k) x = k;` written as a min()/max() of a temporary:
    `{ T t = e; x = t < k ? t : k; }`. MSVC6 then no longer keeps x in a
    register across the join and compares the stack copy directly
    (FrontendMenu_DrawRallySummary, FrontendMenu_DrawRallyReport). Also the
    form without the temporary when no assignment comes first."""
    lines = body.split("\n")
    taken = set(re.findall(r"\w+", body))
    temp = next(n for n in ["clamped", "entries", "value"] + [f"clamped{k}" for k in range(2, 100)] if n not in taken)
    out = []
    for n, line in enumerate(lines):
        m = _CLAMP_IF.match(line)
        if not m:
            continue
        indent, x, op, k, brace = m.groups()
        if "(" in k or k == x:
            continue
        end = n + 1
        if end >= len(lines) or lines[end].strip() != f"{x} = {k};":
            continue
        if brace:
            end += 1
            if end >= len(lines) or lines[end].strip() != "}":
                continue
        decl = re.search(r"^\s*((?:unsigned |signed )?\w+)\s+" + x + r"\s*;", body, re.M)
        ctype = decl.group(1) if decl else "int"
        less = "<" if op in (">=", ">") else ">"
        prev = re.match(r"^\s*" + x + r" = (.+);\s*$", lines[n - 1]) if n else None
        if prev and not re.search(r"\b" + x + r"\b", prev.group(1)):
            expr = prev.group(1)
            for form in (f"{temp} {less} {k} ? {temp} : {k}", f"{k} {'>' if less == '<' else '<'} {temp} ? {temp} : {k}"):
                new = [indent + "{", f"{indent}    {ctype} {temp} = {expr};", f"{indent}    {x} = {form};", indent + "}"]
                out.append(("clamp", f"{x}@{n}", "\n".join(lines[:n - 1] + new + lines[end + 1:])))
        out.append(("clamp", f"{x}@{n}-self", "\n".join(lines[:n] + [f"{indent}{x} = {x} {less} {k} ? {x} : {k};"] + lines[end + 1:])))
    return out


_REROLL_INDEX = re.compile(r"\[(\d+)\]")


def _reroll_key(line):
    """The line with its bracketed literals replaced by a slot, and the
    literals; None unless all of them are equal."""
    nums = _REROLL_INDEX.findall(line)
    if not nums or len(set(nums)) != 1:
        return None
    return _REROLL_INDEX.sub("[@]", line), int(nums[0])


def reroll_forms(body):
    """Consecutive statements that differ only in one array index,
    `a[0] = -1; a[1] = -1;`, as the loop MSVC6 unrolls: `for (i = 0; i < 2;
    i++) a[i] = -1;`. The unrolled loop is scheduled differently from the
    written-out statements (SurfaceSound_ResetPlayerParameters). The loop
    variable is an int local whose value is dead afterwards (next use is an
    assignment) or a new block-scoped one."""
    lines = body.split("\n")
    out = []
    ints = [m.group(1) for m in re.finditer(r"^\s*int\s+(\w+)\s*;", body, re.M)]
    taken = set(re.findall(r"\w+", body))
    fresh = next(n for n in ["k", "n", "slot", "index"] + [f"k{x}" for x in range(2, 100)] if n not in taken)
    n = 0
    while n < len(lines):
        first = lines[n]
        key = _reroll_key(first)
        code = first.strip()
        if not key or not code.endswith(";") or code.startswith(("return", "case", "if", "for", "while", "//")) or "++" in code or "--" in code:
            n += 1
            continue
        m = n + 1
        while m < len(lines):
            k2 = _reroll_key(lines[m])
            if not k2 or k2[0] != key[0] or k2[1] != key[1] + (m - n):
                break
            m += 1
        count = m - n
        if count < 2:
            n += 1
            continue
        indent = re.match(r"\s*", first)[0]
        start, end = key[1], key[1] + count
        stmt = key[0].strip()
        rest = "\n".join(lines[m:])
        for v in ints:
            if re.search(r"\b" + v + r"\b", stmt):
                continue
            nxt = re.search(r"\b" + v + r"\b.*", rest)
            if nxt and not re.match(v + r"\s*=(?!=)", nxt.group(0)) and not re.search(r"for\s*\(\s*" + v + r"\s*=", rest[max(0, nxt.start() - 6):nxt.end()]):
                continue
            loop = [f"{indent}for ({v} = {start}; {v} < {end}; {v}++)", indent + "    " + stmt.replace("[@]", f"[{v}]")]
            out.append(("reroll", f"{v}@{n}", "\n".join(lines[:n] + loop + lines[m:])))
            break
        loop = [indent + "{", f"{indent}    int {fresh};", f"{indent}    for ({fresh} = {start}; {fresh} < {end}; {fresh}++)",
                indent + "        " + stmt.replace("[@]", f"[{fresh}]"), indent + "}"]
        out.append(("reroll", f"{fresh}@{n}", "\n".join(lines[:n] + loop + lines[m:])))
        n = m
    return out


def _unwalk_rewrite(body, ptr, base, k):
    """Every use of ptr written through base[k]; None when a use does not fit."""
    word = r"(?<![\w.>])" + ptr + r"\b"
    B = base
    m = re.fullmatch(r"&\s*([\w.>\-]+(?:\[[^\]]*\])*)\[0\]", base)
    if m:
        B = m.group(1)
    elif base.startswith("&") or base.startswith("("):
        B = "(" + base + ")"
    t = body
    rb = re.escape(B.strip("()"))
    cast = r"(?:\(\s*\w+\s*\)\s*)?"
    # `&p->f < &base[N].f` (a strength-reduced index loop) and `p < base + N`
    t = re.sub(cast + r"&\s*" + ptr + r"\s*->\s*(\w+)\s*(<|!=|<=)\s*" + cast + r"&\s*" + rb + r"\[([^\]]+)\]\s*\.\s*\1\b",
               lambda m: f"{k} {m.group(2)} {m.group(3)}", t)
    t = re.sub(cast + r"(?<![\w.>])" + ptr + r"\s*(<|!=|<=)\s*" + cast + r"\(\s*" + rb + r"\s*\+\s*(\w+)\s*\)",
               lambda m: f"{k} {m.group(1)} {m.group(2)}", t)
    # end tests against the array's end
    end = r"(?:\(\s*\w+\s*\)\s*)?&\s*" + re.escape(B.strip("()")) + r"\[([^\]]+)\]"
    t = re.sub(r"(?:\(\s*\w+\s*\)\s*)?" + word + r"\s*(<|!=|<=)\s*" + end,
               lambda m: f"{k} {m.group(1)} {m.group(2)}", t)
    t = re.sub(r"\*\s*" + ptr + r"\s*\+\+", f"{B}[{k}++]", t)
    t = re.sub(r"\*\s*\+\+\s*" + ptr + r"\b", f"{B}[++{k}]", t)
    t = re.sub(word + r"\s*\+\+", f"{k}++", t)
    t = re.sub(r"\+\+\s*" + ptr + r"\b", f"++{k}", t)
    t = re.sub(word + r"\s*(\+=|-=)\s*(\w+)", lambda m: f"{k} {m.group(1)} {m.group(2)}", t)
    t = re.sub(word + r"\s*->\s*", f"{B}[{k}].", t)
    t = re.sub(word + r"\s*\[([^\[\]]+)\]", lambda m: f"{B}[{k} + {m.group(1)}]", t)

    def deref(m):
        before = t2[:m.start()].rstrip()
        if before and (before[-1].isalnum() or before[-1] in "_)]"):
            return m.group(0)
        return f"{B}[{k}]"
    t2 = t
    t = re.sub(r"\*\s*" + ptr + r"\b(?!\s*(?:\+\+|--|\[|->))", deref, t2)
    t = re.sub(word, f"&{B}[{k}]", t)
    if re.search(r"&\s*" + re.escape(f"&{B}[{k}]"), t):
        return None
    return t


_UNWALK_DECL = re.compile(r"^(\s*)(?:const\s+)?(?:struct\s+)?(\w+)\s*\*+\s*(\w+)\s*(?:=\s*([^;]+))?;\s*$", re.M)


def _unwalk_one(body, decl, k):
    """Pointer `decl` rewritten through counter k, plus the variant that reuses
    an int counter stepping with it: (new_counter_text, reused_text), each
    None when it does not apply. Every set must use the same base; each set
    becomes k = 0."""
    ptype, ptr, init = decl.group(2), decl.group(3), decl.group(4)
    if ptype in ("return", "delete", "else", "void"):
        return None, None
    word = r"(?<![\w.>])" + ptr + r"\b"
    if re.search(r"&\s*" + ptr + r"\b(?!\s*->\s*\w+\s*(?:<|!=|<=))", body):
        return None, None
    sets = [m for m in re.finditer(word + r"\s*=(?!=)\s*([^;,)]+)", body)
            if not decl.start() <= m.start() < decl.end() and not body[:m.start()].rstrip().endswith("*")]
    bases = {m.group(1).strip() for m in sets} | ({init.strip()} if init is not None else set())
    if len(bases) != 1 or (init is not None and sets):
        return None, None
    base = bases.pop()
    if re.search(r"\b\w+\s*\(|\+\+|--|=", re.sub(r"^\(\s*[\w\s]+\*\s*\)", "", base)) or re.search(word, base):
        return None, None
    if not re.search(word + r"\s*(?:\+\+|\+=|-=)|\+\+\s*" + ptr + r"\b", body):
        return None, None
    root = re.match(r"(?:\(\s*[\w\s]+\*\s*\)\s*)?&?\s*(\w+)", base)
    if root:
        rmods = list(re.finditer(r"(?<![\w.>])" + root.group(1) + r"\s*(?:=(?!=)|\+=|-=|\+\+|--)|(?:\+\+|--)\s*" + root.group(1) + r"\b", body))
        # a base local assigned once, before the pointer is first set, is fine
        if rmods and (len(rmods) > 1 or init is not None or not sets
                      or not re.match(r"(?<![\w.>])" + root.group(1) + r"\s*=(?!=)", rmods[0].group(0))
                      or rmods[0].start() > sets[0].start()):
            return None, None
    if init is not None:
        t = body[:decl.start()] + f"{decl.group(1)}int {k} = 0;" + body[decl.end():]
    else:
        t = body[:decl.start()] + f"{decl.group(1)}int {k};" + body[decl.end():]
        t = re.sub(r"(?<![\w.>*])" + ptr + r"\b\s*=(?!=)\s*" + re.escape(base), f"{k} = 0", t)
    t = _unwalk_rewrite(t, ptr, base, k)
    if t is None or re.search(word, t):
        return None, None
    if init is not None:
        return t, None
    tl = t.split("\n")
    kset = [n for n, l in enumerate(tl) if re.search(r"\b" + k + r"\s*=\s*0\b", l)]
    ksteps = [n for n, l in enumerate(tl) if re.search(r"\b" + k + r"\s*(?:\+\+|\+=)|\+\+\s*" + k + r"\b", l)]
    if not kset or not ksteps or any(not re.search(r"\b" + k + r"\s*\+\+", tl[n]) for n in ksteps):
        return t, None
    for i in re.findall(r"^\s*(?:unsigned\s+)?int\s+(\w+)\s*;", body, re.M):
        if i == k:
            continue
        # only i's changes where k is live count: from its first set to its last use
        klines = [n for n, l in enumerate(tl) if re.search(r"\b" + k + r"\b", l)]
        lo, hi = min(kset) - 2, max(klines) + 1
        mods = [(n, m.group(0)) for n, l in enumerate(tl) if lo <= n <= hi
                for m in re.finditer(r"(?<![\w.>])" + i + r"\s*(?:=(?!=)\s*\w+|\+=|-=|\+\+|--)|(?:\+\+|--)\s*" + i + r"\b", l)]
        zero = [n for n, x in mods if re.fullmatch(i + r"\s*=\s*0", x)]
        inc = [n for n, x in mods if re.fullmatch(i + r"\s*\+\+|\+\+\s*" + i, x)]
        if len(mods) != len(zero) + len(inc) or len(zero) != len(kset) or len(inc) != len(ksteps):
            continue
        if any(re.search(r"(?<![\w.>])" + i + r"\b", tl[n]) is None for n in range(min(kset), min(kset) + 1)) and \
                not any(abs(z - min(kset)) <= 2 for z in zero):
            continue
        if any(min(abs(a - b) for b in zero) > 2 for a in kset) or any(min(abs(a - b) for b in inc) > 1 for a in ksteps):
            continue
        u = t
        u = re.sub(r"^\s*int " + k + r";\n", "", u, count=1, flags=re.M)
        u = re.sub(r"^\s*" + k + r" = 0;\n", "", u, flags=re.M)
        u = re.sub(r",\s*" + k + r" = 0\b|\b" + k + r" = 0\s*,\s*", "", u)
        u = re.sub(r"^\s*" + k + r"\+\+;\n", "", u, flags=re.M)
        u = re.sub(r",\s*" + k + r"\+\+|\b" + k + r"\+\+\s*,\s*", "", u)
        u = re.sub(r"\[" + k + r"\+\+\]", f"[{i}]", u)
        u = re.sub(r"\b" + k + r"\b", i, u)
        return t, u
    return t, None


def unwalk_forms(body):
    """A pointer only ever set to one array and stepped (p++, p += c), written
    through an index instead: `p->x` as `base[k].x`, `*p++` as `base[k++]`,
    `p < &base[8]` as `k < 8`. The original often indexes, and MSVC6
    schedules indexed code differently (FrontendMenu_EnterCheats,
    StageTiming_PairPlayerOpponentSlots). Per pointer: a new int counter,
    and an existing int counter that starts and steps with it. Then every
    walking pointer at once, since pointers stepped together only match
    when all are indexed (FrontendScroller_InitRallyStageSelection)."""
    out = []
    taken = set(re.findall(r"\w+", body))
    names = [n for n in ["k", "n", "slot", "index"] + [f"k{x}" for x in range(2, 100)] if n not in taken]
    for decl in _UNWALK_DECL.finditer(body):
        t, u = _unwalk_one(body, decl, names[0])
        if t:
            out.append(("unwalk", f"{decl.group(3)}@new", t))
        if u:
            out.append(("unwalk", f"{decl.group(3)}@reuse", u))
    # all at once, preferring a reused counter
    cur, done, used = body, 0, 0
    while True:
        for decl in _UNWALK_DECL.finditer(cur):
            t, u = _unwalk_one(cur, decl, names[used])
            if t:
                if u:
                    cur = u
                else:
                    cur = t
                    used += 1
                done += 1
                break
        else:
            break
    if done > 1:
        out.append(("unwalk", f"all{done}", cur))
    return out


def downcount_forms(body):
    """`n = e; do { B } while (--n);` (also inside `if (n > 0) { ... }`),
    with n unused in B, as `for (n = 0; n < e; n++) { B }`: MSVC6 emits the
    down-counting form for a plain for loop whose index is otherwise unused
    (Race_TeardownStage). When B ends in `k++` and k is set to 0 just before,
    k becomes the loop index."""
    out = []
    lines = body.split("\n")
    for n, line in enumerate(lines):
        m = re.match(r"^(\s*)\} while \(--(\w+)(?: != 0)?\);\s*$", line)
        if not m:
            continue
        indent, var = m.groups()
        start = next((j for j in range(n - 1, -1, -1) if lines[j] == indent + "do {"), None)
        if start is None:
            continue
        inner = lines[start + 1:n]
        if any(re.search(r"(?<![\w.>])" + var + r"\b", l) for l in inner):
            continue
        guard = None
        init = None
        for j in range(start - 1, max(start - 4, -1), -1):
            mi = re.match(r"^\s*" + var + r"\s*=\s*([^;]+);\s*$", lines[j])
            if mi:
                init = (j, mi.group(1).strip())
                break
        if init is None:
            continue
        if any(re.search(r"(?<![\w.>])" + var + r"\b", lines[j]) for j in range(init[0] + 1, start)):
            continue
        # an enclosing `if (var > 0) {` or `if (e > 0) {` around init..end
        head = start if init[0] > start else init[0]
        for j in range(head - 1, max(head - 3, -1), -1):
            mg = re.match(r"^(\s*)if \((\w+) > 0\) \{\s*$", lines[j])
            if mg and len(mg.group(1)) + 4 == len(indent) and lines[n + 1:n + 2] == [mg.group(1) + "}"]:
                guard = j
                break
        count = init[1]
        if count == var:
            continue
        idx, idx_init = var, None
        if inner and re.fullmatch(r"\s*(\w+)\+\+;", inner[-1]):
            k = re.fullmatch(r"\s*(\w+)\+\+;", inner[-1]).group(1)
            for j in range(start - 1, max(start - 6, -1), -1):
                if re.fullmatch(r"\s*" + k + r"\s*=\s*0;", lines[j]):
                    idx_init = j
                    break
            if idx_init is not None:
                idx = k
        body_lines = inner[:-1] if idx != var else inner
        if guard is not None:
            ind = lines[guard][:len(lines[guard]) - len(lines[guard].lstrip())]
            new = [ind + f"for ({idx} = 0; {idx} < {count}; {idx}++) {{"] + [l[4:] if l.startswith("    ") else l for l in body_lines] + [ind + "}"]
            drop = {guard, n + 1, init[0], start, n}
            lo, hi = guard, n + 1
        else:
            new = [indent + f"for ({idx} = 0; {idx} < {count}; {idx}++) {{"] + body_lines + [indent + "}"]
            drop = {init[0], start, n}
            lo, hi = min(init[0], start), n
        if idx_init is not None:
            drop.add(idx_init)
            lo = min(lo, idx_init)
        keep = [lines[j] for j in range(lo, hi + 1) if j not in drop and not (start < j < n)]
        res = lines[:lo] + keep + new + lines[hi + 1:]
        out.append(("downcount", f"{var}@{n}", "\n".join(res)))
    return out


def _block_stacks(lines):
    """For each line, the stack of line numbers whose `{` opened the blocks
    the line starts in (outermost first)."""
    stacks, stack = [], []
    in_comment = False
    for n, line in enumerate(lines):
        stacks.append(list(stack))
        code = re.sub(r'"(?:\\.|[^"\\])*"|' + r"'(?:\\.|[^'\\])*'", '""', line)
        i = 0
        while i < len(code):
            if in_comment:
                j = code.find("*/", i)
                if j < 0:
                    break
                in_comment, i = False, j + 2
                continue
            if code.startswith("//", i):
                break
            if code.startswith("/*", i):
                in_comment, i = True, i + 2
                continue
            if code[i] == "{":
                stack.append(n)
            elif code[i] == "}" and stack:
                stack.pop()
            i += 1
    return stacks


def scope_forms(body):
    """A local declared at function entry whose uses all sit in one inner
    block, declared in that block instead; or, used in several separate
    blocks, one copy per block. MSVC6 places a block-scoped local in the
    slot of its own temporary homes, where a function-level local gets a
    slot of its own (Glow_Draw). Only when the first use in each block is
    an assignment, so no value crosses a block entry."""
    lines = body.split("\n")
    stacks = _block_stacks(lines)
    out = []
    try:
        open_line = next(n for n, l in enumerate(lines) if "{" in l)
    except StopIteration:
        return out
    decl_re = re.compile(r"^(\s+)((?:unsigned\s+|signed\s+|const\s+)*\w+(?:\s*\*+)?)\s*(\b\w+);\s*$")
    for n in range(open_line + 1, len(lines)):
        line = lines[n]
        if not line.strip():
            continue
        m = decl_re.match(line)
        if not m:
            if stacks[n] == [open_line] and not line.strip().startswith("//"):
                break
            continue
        if stacks[n] != [open_line]:
            continue
        indent, ctype, name = m.groups()
        if ctype in ("return", "goto", "delete", "else"):
            continue
        word = re.compile(r"(?<![\w.>])" + name + r"\b")
        uses = [j for j, l in enumerate(lines) if j != n and word.search(re.sub(r"//.*", "", l))]
        if not uses or any(re.search(r"&\s*" + name + r"\b|sizeof", lines[j]) and False for j in uses):
            continue
        if any(len(stacks[j]) < 2 for j in uses):
            continue

        def lca(js):
            common = stacks[js[0]]
            for j in js[1:]:
                k = 0
                while k < len(common) and k < len(stacks[j]) and common[k] == stacks[j][k]:
                    k += 1
                common = common[:k]
            return common

        def first_is_assign(js):
            first = lines[min(js)]
            return re.match(r"^\s*" + name + r"\s*=(?!=)", first) is not None

        def place(res, blk_line, decl):
            # declaration right after the line that opens the block
            ind = re.match(r"\s*", lines[blk_line + 1] if blk_line + 1 < len(lines) else "").group(0) or (indent + "    ")
            res.setdefault(blk_line, []).append(ind + decl)

        groups = {}
        for j in uses:
            groups.setdefault(stacks[j][1], []).append(j)
        variants = []
        common = lca(uses)
        if len(common) >= 2 and first_is_assign(uses):
            variants.append(("in", {common[-1]: uses}))
        if len(groups) > 1 and all(first_is_assign(js) for js in groups.values()):
            variants.append(("split", {lca(js)[-1]: js for js in groups.values()}))
        for label, where in variants:
            inserts = {}
            for blk_line in where:
                place(inserts, blk_line, f"{ctype} {name};")
            res = []
            for j, l in enumerate(lines):
                if j == n:
                    continue
                res.append(l)
                for d in inserts.get(j, []):
                    res.append(d)
            out.append(("scope", f"{name}:{label}", "\n".join(res)))
    return out


_MEMSET = re.compile(r"^(\s*)memset\((.+), (0|0x0), (.+)\);\s*$")


def memset_loop_forms(body):
    """`memset(p, 0, n)` as the zeroing loop the original wrote: MSVC6 turns
    both into rep stosd but sets up the registers in another order
    (CarDamage_SetupOrderedCarParts). A byte loop always; an int loop when n
    is a literal multiple of 4."""
    lines = body.split("\n")
    taken = set(re.findall(r"\w+", body))
    v = next(n for n in ["k", "n", "slot", "index"] + [f"k{x}" for x in range(2, 100)] if n not in taken)
    out = []
    for n, line in enumerate(lines):
        m = _MEMSET.match(line)
        if not m:
            continue
        indent, dst, _, size = m.groups()
        if dst.count("(") != dst.count(")") or size.count("(") != size.count(")"):
            continue
        loops = [("BYTE", f"({size})")]
        try:
            literal = int(size, 0)
        except ValueError:
            literal = None
        if literal is not None and literal % 4 == 0:
            loops.insert(0, ("int", str(literal // 4)))
        for ctype, count in loops:
            new = [indent + "{", f"{indent}    int {v};", f"{indent}    for ({v} = 0; {v} < {count}; {v}++)",
                   f"{indent}        (({ctype} *)({dst}))[{v}] = 0;", indent + "}"]
            out.append(("memset-loop", f"{ctype}@{n}", "\n".join(lines[:n] + new + lines[n + 1:])))
    return out


_LINE_IF = re.compile(r"^(\s*)if \((.*)\) \{\s*$")


def _joined_ifs(lines):
    """(first, last, indent, condition) of every `if (...) {`, conditions over several lines too."""
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)if \(", line)
        if not m:
            continue
        text = line
        j = i
        while text.count("(") != text.count(")") and j + 1 < len(lines) and j - i < 12:
            j += 1
            text += "\n" + lines[j]
        m = re.match(r"(?s)^(\s*)if \((.*)\) \{\s*$", text)
        if m:
            yield i, j, m.group(1), m.group(2)


def cond_flag_forms(body):
    """Compute an if's condition as a value before testing it (flag or (c) == 0).

    MSVC6 threads the jumps again but keeps the other order of the two blocks
    (CarDamage_StepClimbingCarRecords, Knockout_ApplyCarGroundMaterials).
    """
    lines = body.split("\n")
    out = []
    for i, j, indent, cond in _joined_ifs(lines):
        end = P._block_end([lines[j]] + lines[j + 1:], 0)
        if end is None:
            continue
        end += j
        then_body = lines[j + 1:end]
        heads = []
        if "&&" in cond or "||" in cond:
            heads.append(("value", [], f"({cond}) != 0", f"({cond}) == 0"))
        heads.append(("flag", [f"{indent}int condition{i} = {cond};"], f"condition{i}", f"!condition{i}"))
        for name, before, yes, no in heads:
            out.append(("cond-flag", f"{name}@{i}", "\n".join(
                lines[:i] + before + [f"{indent}if ({yes}) {{"] + lines[j + 1:])))
            if lines[end] == indent + "} else {":
                end2 = P._block_end(lines, end)
                if end2 is None or lines[end2] != indent + "}":
                    continue
                out.append(("cond-flag", f"{name}-swap@{i}", "\n".join(
                    lines[:i] + before + [f"{indent}if ({no}) {{"] + lines[end + 1:end2]
                    + [lines[end]] + then_body + lines[end2:])))
    return out


def split_assign_forms(body):
    """v = FixMul(e, k) -> v = e; v = FixMul(v, k), and v = a + b -> v = a; v += b."""
    lines = body.split("\n")
    out = []
    for n, line in enumerate(lines):
        m = re.match(r"^(\s*)(\w+) = (.+);\s*$", line)
        if not m or (n and re.match(r"^\s*(?:if|else|for|while)\b.*[^{;]$", lines[n - 1])):
            continue
        indent, v, e = m.groups()
        if not re.search(rf"\bint (?:\w+, )*{re.escape(v)}\b", body) or re.search(rf"\b{re.escape(v)}\b", e):
            continue
        spots = [(0, len(e), e)] if re.match(r"Fix(?:Mul|Div|MulShift32)\(", e) else []
        for _, _, call in spots:
            name = call[:call.index("(")]
            end, args = P._call_args(call, call.index("("))
            if end is None or len(args) != 2:
                continue
            rest = call[end:]
            for k in (0, 1):
                if re.fullmatch(r"\s*(?:\w+|-?0x\w+)\s*", args[k]):
                    continue
                new = [a.strip() for a in args]
                first, new[k] = new[k], v
                out.append(("split-assign", f"{name}{k}@{n}", "\n".join(
                    lines[:n] + [f"{indent}{v} = {first};", f"{indent}{v} = {name}({new[0]}, {new[1]}){rest};"] + lines[n + 1:])))
        depth = 0
        for pos, ch in enumerate(e):
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif depth == 0 and ch in "+-" and pos > 1 and e[pos - 1] == " " and e[pos + 1:pos + 2] == " ":
                a, b = e[:pos].strip(), e[pos + 1:].strip()
                if re.search(r"<<|>>|[&|^?]", e) or ("(" in a and "(" in b):
                    continue
                flip = {"+": "-", "-": "+"}
                tail = b if ch == "+" or not re.search(r" [+-] ", b) else None
                if tail is not None:
                    out.append(("split-assign", f"{ch}@{n}:{pos}", "\n".join(
                        lines[:n] + [f"{indent}{v} = {a};", f"{indent}{v} {ch}= {tail};"] + lines[n + 1:])))
                if ch == "+" and not re.search(r" [+-] ", e[:pos] + e[pos + 1:]):
                    out.append(("split-assign", f"+r@{n}:{pos}", "\n".join(
                        lines[:n] + [f"{indent}{v} = {b};", f"{indent}{v} += {a};"] + lines[n + 1:])))
    return out


def abs_forms(body):
    """v = e; if (v < 0) v = -v;  ->  v = FIX_ABS(e) (Car_SmoothForceFeedback)."""
    out = []
    pattern = re.compile(r"(?m)^(\s*)(\w+) = ([^;()]+);\n\s*if \(\2 < 0\)\s*\2 = -\2;")
    for m in pattern.finditer(body):
        for name in ("FIX_ABS", "abs"):
            out.append(("abs", f"{name}@{m.start()}", body[:m.start()]
                        + f"{m.group(1)}{m.group(2)} = {name}({m.group(3)});" + body[m.end():]))
    for m in re.finditer(r"(?m)^([ \t]*)if \((\w+) < 0\)\s*\2 = -\2;", body):
        out.append(("abs", f"own@{m.start()}", body[:m.start()] + f"{m.group(1)}{m.group(2)} = FIX_ABS({m.group(2)});" + body[m.end():]))
    return out


def call_branch_forms(body):
    """if (c) v = a; else v = b; f(v);  ->  if (c) f(a); else f(b); (CarInterior_AnimateWipers)."""
    out = []
    pattern = re.compile(r"(?m)^([ \t]*)if \((.+)\)\n\s*(\w+) = (.+);\n\s*else\n\s*\3 = (.+);\n([ \t]*[^;{}\n]*\([^;{}]*\);)")
    for m in pattern.finditer(body):
        indent, cond, v, a, b, call = m.groups()
        if len(re.findall(rf"\b{re.escape(v)}\b", call)) != 1:
            continue
        put = lambda e: re.sub(rf"\b{re.escape(v)}\b", lambda _: e, call.strip())
        out.append(("call-branch", f"if@{m.start()}", body[:m.start()]
                    + f"{indent}if ({cond})\n{indent}    {put(a)}\n{indent}else\n{indent}    {put(b)}" + body[m.end():]))
        out.append(("call-branch", f"ternary@{m.start()}", body[:m.start()]
                    + f"{indent}{put('(' + cond + ' ? ' + a + ' : ' + b + ')')}" + body[m.end():]))
    return out


def do_for_forms(body):
    """i = a; ... do { ...; i++; } while (i < n);  ->  for (i = a; i < n; i++) { ... }."""
    lines = body.split("\n")
    out = []
    for n, line in enumerate(lines):
        if not re.match(r"^\s*do \{\s*$", line):
            continue
        end = P._block_end(lines, n)
        if end is None:
            continue
        m = re.match(r"^\s*\} while \((\w+) (<|<=|!=|>|>=) (.+)\);\s*$", lines[end])
        if not m:
            continue
        v = re.escape(m.group(1))
        steps = [k for k in range(max(n + 1, end - 4), end) if re.match(rf"^\s*{v}(?:\+\+|--| [+-]= \w+);\s*$", lines[k])]
        inits = [k for k in range(max(0, n - 6), n) if re.match(rf"^\s*{v} = [^;]+;\s*$", lines[k])]
        if len(steps) != 1 or not inits:
            continue
        s, i = steps[0], inits[-1]
        indent = re.match(r"\s*", line).group(0)
        head = f"{indent}for ({lines[i].strip()} {m.group(1)} {m.group(2)} {m.group(3)}; {lines[s].strip()[:-1]}) {{"
        out.append(("do-for", str(n), "\n".join(
            lines[:i] + lines[i + 1:n] + [head] + lines[n + 1:s] + lines[s + 1:end] + [indent + "}"] + lines[end + 1:])))
        guard = re.match(r"^\s*if \((.+)\) \{\s*$", lines[n - 1]) if n and i < n - 1 else None
        if guard and lines[end + 1:end + 2] and lines[end + 1].strip() == "}":
            out.append(("do-for", f"guard@{n}", "\n".join(
                lines[:i] + lines[i + 1:n - 1] + [head] + lines[n + 1:s] + lines[s + 1:end] + [indent + "}"] + lines[end + 2:])))
    return out


def candidate_forms(body, signature=""):
    return (mutations(body, signature) + forms(body) + layout_forms(body) + inline_forms(body, signature)
        + case_split_forms(body) + hoist_forms(body) + store_move_forms(body)
        + local_type_forms(body) + clamp_forms(body) + reroll_forms(body) + unwalk_forms(body) + memset_loop_forms(body) + downcount_forms(body) + scope_forms(body)
        + cond_flag_forms(body) + split_assign_forms(body) + abs_forms(body) + call_branch_forms(body) + do_for_forms(body))


def packed_plan(variants):
    """Each compilation contains at most one variant of each distinct function."""
    return [
        [(address, choices[i]) for address, choices in variants.items() if i < len(choices)]
        for i in range(max(map(len, variants.values()), default=0))
    ]


def replace_bodies(text, replacements):
    edits = []
    for address, body in replacements.items():
        a, b = func_region(text, address)
        edits.append((a, b, body))
    for a, b, body in sorted(edits, reverse=True):
        text = text[:a] + body + text[b:]
    return text


def score_pack(task):
    filename, text, addresses = task
    with tempfile.TemporaryDirectory(prefix="packed-", dir=out) as directory:
        path = pathlib.Path(directory) / filename
        path.write_text(text, encoding="latin1")
        obj = str(path.with_suffix(".obj"))
        try:
            F.compile_tu(str(path), obj)
        except Exception as error:
            return {a: {"score": -1, "exact": False, "unknown": [], "error": str(error)} for a in addresses}
        result = {}
        coff = F.COFF(obj)
        for address in addresses:
            try:
                sc, ex, (_, ri, _), unknown = F.compare(
                    address, obj, str(path), names[address], sizes[address], coff=coff
                )
                result[address] = {
                    "score": sc, "exact": ex and not unknown,
                    "unknown": sorted(unknown),
                    "fingerprint": digest(str([(s, t) for _, s, t in ri])),
                }
            except Exception as error:
                result[address] = {"score": -1, "exact": False, "unknown": [], "error": str(error)}
        return result


def search_packed(targets, jobs, rounds):
    grouped = collections.defaultdict(list)
    for address, _, _, filename in targets:
        grouped[filename].append(address)
    texts = {f: (root / "CMR2Decomp" / f).read_text(encoding="latin1") for f in grouped}
    baselines = {}
    best = {}
    records = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        files = list(grouped)
        tasks = [(f, texts[f], grouped[f]) for f in files]
        for filename, measurements in zip(files, pool.map(score_pack, tasks)):
            statistics["compiled"] += 1
            for address, measurement in measurements.items():
                if measurement["score"] < 0 or measurement["unknown"]:
                    raise RuntimeError(f"{address:#x}: invalid packed baseline: {measurement}")
                baselines[address] = measurement
                best[address] = measurement
                records[address] = {
                    "address": hex(address), "file": filename, "name": names[address],
                    "before": measurement["score"], "after": measurement["score"],
                    "exact": measurement["exact"], "variants": 0, "path": [],
                }
        seen = collections.defaultdict(set)
        active = set(best)
        for round_index in range(rounds):
            plans = []
            tasks = []
            for filename, addresses in grouped.items():
                variants = {}
                for address in addresses:
                    if address not in active or best[address]["exact"]:
                        continue
                    a, b = func_region(texts[filename], address)
                    body = texts[filename][a:b]
                    seen[address].add(body)
                    choices = []
                    for kind, detail, candidate in candidate_forms(body, texts[filename][texts[filename].rfind("// FUNCTION:", 0, a):a]):
                        if enabled_kinds and kind not in enabled_kinds:
                            continue
                        if candidate == body or candidate in seen[address]:
                            continue
                        seen[address].add(candidate)
                        choices.append((kind, detail, candidate))
                    variants[address] = choices
                    records[address]["variants"] += len(choices)
                for plan in packed_plan(variants):
                    plans.append((filename, plan))
                    tasks.append((filename, replace_bodies(texts[filename], {a: c[2] for a, c in plan}), [a for a, _ in plan]))
            if not tasks:
                break
            print(f"PACK round={round_index+1} compiles={len(tasks)} variants={sum(len(p) for _, p in plans)}", flush=True)
            winners = {}
            for (filename, plan), measurements in zip(plans, pool.map(score_pack, tasks)):
                statistics["compiled"] += 1
                statistics["candidate_functions"] += len(plan)
                for address, candidate in plan:
                    measurement = measurements[address]
                    if measurement["score"] < 0:
                        statistics["errors"] += 1
                        continue
                    if not measurement["unknown"] and measurement["score"] > best[address]["score"] + 1e-9:
                        old = winners.get(address)
                        if old is None or measurement["score"] > old[1]["score"]:
                            winners[address] = candidate, measurement
            active = set(winners)
            for filename, addresses in grouped.items():
                chosen = {a: winners[a][0][2] for a in addresses if a in winners}
                if chosen:
                    texts[filename] = replace_bodies(texts[filename], chosen)
                    (root / "CMR2Decomp" / filename).write_text(texts[filename], encoding="latin1")
            for address, (candidate, measurement) in winners.items():
                best[address] = measurement
                record = records[address]
                record.update(after=measurement["score"], exact=measurement["exact"])
                record["path"].append({"round": round_index+1, "mutation": candidate[:2], "score": measurement["score"]})
                family[candidate[0]] += 1
                print(f"GAIN {address:#x} {record['before']*100:.2f} -> {record['after']*100:.2f} {candidate[0]}", flush=True)
            progress[:] = list(records.values())
            checkpoint()
            if not winners:
                break
    # Verify the combined winning source; a neighbour's inlining can affect code.
    tasks = [(f, texts[f], grouped[f]) for f in grouped]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        for filename, measurements in zip(grouped, pool.map(score_pack, tasks)):
            statistics["compiled"] += 1
            rejected = {}
            for address, measurement in measurements.items():
                record = records[address]
                if record["after"] <= record["before"]:
                    continue
                if measurement["score"] <= baselines[address]["score"] or measurement["unknown"]:
                    original = (out / "original-source" / filename).read_text(encoding="latin1")
                    a, b = func_region(original, address)
                    rejected[address] = original[a:b]
                    record.update(after=record["before"], exact=baselines[address]["exact"], rejected="combined source did not improve")
                else:
                    record.update(after=measurement["score"], exact=measurement["exact"])
            if rejected:
                texts[filename] = replace_bodies(texts[filename], rejected)
                (root / "CMR2Decomp" / filename).write_text(texts[filename], encoding="latin1")
    progress[:] = list(records.values())
    checkpoint()


def digest(text):
    return hashlib.sha256(text.encode("latin1")).hexdigest()


def score(args):
    addr, src, text, key = args
    d = tempfile.mkdtemp(prefix="candidate-", dir=out)
    try:
        p = pathlib.Path(d) / pathlib.Path(src).name
        p.write_text(text, encoding="latin1")
        obj = d + "/o.obj"
        begin = time.monotonic()
        F.compile_tu(str(p), obj)
        sc, ex, (oi, ri, sm), unknown = F.compare(
            addr, obj, src, names[addr], sizes[addr]
        )
        # Instruction/size fingerprint distinguishes generated implementations.
        fingerprint = digest(str([(size, txt) for _, size, txt in ri]))
        return key, {
            "score": sc,
            "exact": ex and not unknown,
            "unknown": sorted(unknown),
            "fingerprint": fingerprint,
            "seconds": time.monotonic() - begin,
        }
    except Exception as error:
        return key, {"score": -1, "exact": False, "unknown": [], "error": str(error)}
    finally:
        shutil.rmtree(d)


def evaluate(addr, src, texts, pool):
    keys = [digest(identity + hex(addr) + pathlib.Path(src).name + t) for t in texts]
    with cache_lock:
        todo = list(
            dict(
                (k, (addr, src, t, k))
                for k, t in zip(keys, texts)
                if k not in cache or cache[k]["score"] < 0
            ).values()
        )
        statistics["cache_hits"] += len(texts) - len(todo)
    for key, value in pool.map(score, todo):
        with cache_lock:
            cache[key] = value
            statistics["compiled"] += 1
    with cache_lock:
        return [cache[k] for k in keys]


def checkpoint():
    with cache_lock:
        cached = dict(cache)
        counts = dict(statistics)
        improvements = dict(family)
    temporary = cachepath.with_suffix(".tmp")
    temporary.write_text(json.dumps(cached))
    temporary.replace(cachepath)
    (out / "search-results.json").write_text(
        json.dumps(
            {
                "elapsed_seconds": time.monotonic() - start,
                "statistics": counts,
                "mutation_improvements": improvements,
                "mutation_kinds": sorted(enabled_kinds) if enabled_kinds else "all",
                "build_identity": identity,
                "functions": progress,
            },
            indent=2,
        )
    )


def search(addr, pool, max_rounds, max_neutral):
    src = str(root / "CMR2Decomp" / sources[addr])
    path = pathlib.Path(src)
    with source_lock:
        text = path.read_text(encoding="latin1")
    a, b = P.func_region(text, addr)
    initial = text[a:b]
    current = evaluate(addr, src, [text], pool)[0]
    base = current["score"]
    bestbody = initial
    best = current
    seen = {initial}
    frontier = [initial]
    log = []
    neutral = 0
    if base < 0:
        raise RuntimeError(
            f"{addr:#x}: baseline compilation failed: "
            + current.get("error", "unknown error")
        )
    if current["exact"]:
        return {
            "address": hex(addr),
            "before": base,
            "after": base,
            "exact": True,
            "unchanged": True,
        }
    if current["unknown"]:
        return {
            "address": hex(addr),
            "before": base,
            "after": base,
            "error": "unresolved symbols",
        }
    for rnd in range(max_rounds):
        candidates = []
        for body in frontier:
            for kind, detail, t in candidate_forms(body, text[text.rfind("// FUNCTION:", 0, a) : a]):
                if enabled_kinds and kind not in enabled_kinds:
                    continue
                if t in seen:
                    continue
                seen.add(t)
                candidates.append((kind, detail, t))
        if not candidates:
            break
        candidates.sort(
            key=lambda r: (
                {
                    "ifswap": 0,
                    "flip": 1,
                    "swap": 2,
                    "obo": 3,
                    "move": 4,
                    "unnest": 5,
                    "decl": 6,
                }.get(r[0], 9),
                r[1],
            )
        )
        results = evaluate(
            addr, src, [text[:a] + t + text[b:] for _, _, t in candidates], pool
        )
        with cache_lock:
            statistics["candidate_functions"] += len(candidates)
            statistics["distinct_code"] += len(
                {r.get("fingerprint") for r in results if r["score"] >= 0}
            )
        valid = [
            (m, r)
            for m, r in zip(candidates, results)
            if r["score"] >= best["score"] and not r["unknown"]
        ]
        if not valid:
            break
        valid.sort(key=lambda pair: (-pair[1]["score"], len(pair[0][2])))
        winner, measurement = valid[0]
        improved = measurement["score"] > best["score"] + 1e-9
        print(
            f'{addr:#x} round={rnd+1} candidates={len(candidates)} score={measurement["score"]*100:.2f} {winner[0]} {"improved" if improved else "neutral"}',
            flush=True,
        )
        if improved:
            with cache_lock:
                family[winner[0]] += 1
            bestbody = winner[2]
            best = measurement
            frontier = [bestbody]
            neutral = 0
            log.append(
                {"round": rnd + 1, "mutation": winner[:2], "score": best["score"]}
            )
            if best["exact"]:
                break
        elif neutral < max_neutral:
            neutral += 1
            frontier = []
            types = set()
            fingerprints = set()
            for mutation, measurement in valid:
                if mutation[0] in types or measurement["fingerprint"] in fingerprints:
                    continue
                types.add(mutation[0])
                fingerprints.add(measurement["fingerprint"])
                frontier.append(mutation[2])
                if len(frontier) == 3:
                    break
            # Equal code can still have a useful alternative source representation.
            if not frontier:
                frontier = [valid[0][0][2]]
        else:
            break
    if best["score"] > base + 1e-9:
        with source_lock:
            now = path.read_text(encoding="latin1")
            i, j = P.func_region(now, addr)
            if now[i:j] != initial:
                raise RuntimeError("Function changed while searching")
            path.write_text(now[:i] + bestbody + now[j:], encoding="latin1")
    return {
        "address": hex(addr),
        "file": path.name,
        "name": names[addr],
        "before": base,
        "after": best["score"],
        "exact": best["exact"],
        "variants": len(seen) - 1,
        "path": log,
    }


def main():
    global P, root, out, names, sizes, sources, identity, cache, statistics, family, progress, cachepath, source_lock, cache_lock, start, enabled_kinds
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument(
        "--mutator", type=pathlib.Path, default=ROOT / "scripts/permute_mutators.py"
    )
    parser.add_argument("--min-score", type=float, default=0.88)
    parser.add_argument(
        "--max-score",
        type=float,
        default=1.0,
        help="Exclusive upper bound; use 0.88 to search the next score band.",
    )
    parser.add_argument("--max-bytes", type=int, default=1000)
    parser.add_argument("--min-bytes", type=int, default=1)
    parser.add_argument("--limit", type=int, default=140)
    parser.add_argument(
        "--addresses",
        help="Only search these comma-separated original addresses, e.g. 0x46b440,0x48ce80.",
    )
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    parser.add_argument("--functions", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--packed", action="store_true", help="Test one variant per function together in each translation-unit compilation.")
    parser.add_argument(
        "--neutral-rounds", type=int, default=0,
        help="Explore equal-score representations for this many rounds before stopping.",
    )
    parser.add_argument(
        "--mutation-kinds",
        help="Comma-separated families to search, e.g. ifswap-multiline; default: all.",
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    enabled_kinds = set(args.mutation_kinds.split(",")) if args.mutation_kinds else set()
    known_kinds = {"idiom", "move", "swap", "flip", "ifswap", "obo", "unnest", "init", "loop-init", "selector", "ifswap-multiline", "local-layout", "inline", "case-split", "hoist", "store-move", "local-type", "clamp", "reroll", "unwalk", "memset-loop", "downcount", "scope", "cond-flag", "split-assign", "abs", "call-branch", "do-for"}
    if enabled_kinds - known_kinds:
        parser.error("Unknown mutation families: " + str(enabled_kinds - known_kinds))
    if (
        not 0 <= args.min_score < args.max_score <= 1
        or min(args.jobs, args.functions, args.rounds, args.limit, args.min_bytes, args.max_bytes) < 1
        or args.min_bytes > args.max_bytes
        or args.neutral_rounds < 0
    ):
        parser.error(
            "Scores must be in [0,1]; sizes, limits and worker counts must be positive."
        )
    if args.packed and args.neutral_rounds:
        parser.error("Packed search currently requires --neutral-rounds 0.")
    if args.packed and args.resume:
        parser.error("Packed search requires a fresh snapshot; --resume is supported by per-function search.")
    out = args.output.resolve()
    if out == ROOT or ROOT in out.parents:
        parser.error("Use an output directory outside the repository.")
    if not args.mutator.is_file():
        parser.error("Missing mutator: " + str(args.mutator))
    manifest = json.loads((ROOT / "build/manifest.json").read_text())
    if manifest.get("windowed"):
        parser.error("Use a matching build without --windowed.")
    current_sources = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((ROOT / "CMR2Decomp").rglob("*"))
        if path.suffix in (".cpp", ".h")
    }
    if current_sources != manifest["source_sha256"]:
        parser.error("Sources changed since the build; rebuild and measure before searching.")
    compiler = pathlib.Path(F.MSVC) / "Bin/CL.EXE"
    if (
        not compiler.is_file()
        or hashlib.sha256(compiler.read_bytes()).hexdigest()
        != manifest["compiler_sha256"]
    ):
        parser.error("CMR2_MSVC_ROOT must point to the compiler used for this build.")
    F.QIFIST = set(manifest["qifist_files"])
    F.CRT_O1 = set(manifest.get("o1_files", []))
    for suffix in ("exe", "pdb"):
        actual = hashlib.sha256(
            (ROOT / ("build/CMR2." + suffix)).read_bytes()
        ).hexdigest()
        if actual != manifest[suffix + "_sha256"]:
            parser.error("Build artifacts do not match the build manifest.")
    report = json.loads((ROOT / "CMR2PROGRESS/summary.json").read_text())
    entities = json.loads((ROOT / "CMR2PROGRESS/entities.json").read_text())
    audit = json.loads((ROOT / "CMR2PROGRESS/bytes.json").read_text())
    provenance = json.loads((ROOT / "CMR2PROGRESS/provenance.json").read_text())
    if provenance["build"] != manifest:
        parser.error("The reports belong to a different build; run scripts/measure.py.")
    root = out / "search-root"
    meta = out / "meta"
    context = [
        manifest,
        report,
        entities,
        hashlib.sha256(args.mutator.read_bytes()).hexdigest(),
        hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        hashlib.sha256(pathlib.Path(F.__file__).read_bytes()).hexdigest(),
        os.environ.get("FASTCMP_EXTRA", ""),
        os.environ.get("FASTCMP_SYMS", ""),
        os.environ.get("FASTCMP_QIFIST_ALL", ""),
    ]
    identity = digest(json.dumps(context, sort_keys=True))
    if args.resume:
        if (
            not (out / "identity.txt").is_file()
            or (out / "identity.txt").read_text() != identity
        ):
            parser.error(
                "Resume requires the same build, reports, compiler options and driver."
            )
    elif out.exists() and any(out.iterdir()):
        parser.error("Output directory is not empty; use --resume or a new directory.")
    else:
        out.mkdir(parents=True, exist_ok=True)
        meta.mkdir()
        shutil.copytree(ROOT / "CMR2Decomp", out / "original-source")
        shutil.copytree(ROOT / "CMR2Decomp", root / "CMR2Decomp")
        (root / "build").mkdir()
        for file in (ROOT / "build").iterdir():
            if file.suffix == ".obj" or file.name == "CMR2.exe":
                shutil.copy2(file, root / "build" / file.name)
        for directory in ("third_party", "cmr2bin"):
            (root / directory).symlink_to(ROOT / directory, target_is_directory=True)
        for entry in report["data"]:
            if entry["address"] in audit:
                entry["name"] = audit[entry["address"]]["symbol_name"]
        (meta / "cur.json").write_text(json.dumps(report))
        (meta / "ent.json").write_text(
            json.dumps(
                [{"o": int(a, 16), "r": v[0], "n": v[1]} for a, v in entities.items()]
            )
        )
        (out / "identity.txt").write_text(identity)
    F.REPO = str(root)
    F.HERE = str(meta)
    F._NM = None
    F.ORIG = None
    names, sizes = F.load_meta()
    sources = {int(a, 16): v["f"] for a, v in audit.items()}
    spec = importlib.util.spec_from_file_location("cmr2_mutators", args.mutator)
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    P.SAFE = True
    P.negate = lambda condition: "!(" + condition + ")"
    P.func_region = func_region
    only = None
    if args.addresses:
        try:
            only = parse_addresses(args.addresses)
        except ValueError as error:
            parser.error(str(error))
    targets = [
        (a, v["s"], sizes.get(a, 0), v["f"])
        for address, v in audit.items()
        if (a := int(address, 16)) in names
        and (only is None or a in only)
        and not v["x"]
        and not v.get("unknown")
        and not v.get("err")
        and args.min_score <= v["s"] < args.max_score
        and args.min_bytes <= sizes.get(a, 0) <= args.max_bytes
    ]
    targets.sort(key=lambda row: (-row[1], row[2]))
    if enabled_kinds == {"ifswap-multiline"}:
        filtered = []
        for row in targets:
            text = (root / "CMR2Decomp" / row[3]).read_text(encoding="latin1")
            try:
                a, b = func_region(text, row[0])
            except ValueError:
                continue
            if multiline_ifswaps(text[a:b]):
                filtered.append(row)
        targets = filtered
    targets = targets[: args.limit]
    cachepath = out / "candidate-cache.json"
    cache = json.loads(cachepath.read_text()) if cachepath.exists() else {}
    statistics = collections.Counter()
    family = collections.Counter()
    progress = []
    source_lock = threading.Lock()
    cache_lock = threading.Lock()
    start = time.monotonic()
    for filename in {target[3] for target in targets}:
        F.symmap_for(str(root / "CMR2Decomp" / filename))
    if args.packed:
        search_packed(targets, args.jobs, args.rounds)
    else:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=args.jobs
        ) as compilers, concurrent.futures.ThreadPoolExecutor(
            max_workers=args.functions
        ) as functions:
            pending = [
                functions.submit(search, a, compilers, args.rounds, args.neutral_rounds)
                for a, _, _, _ in targets
            ]
            for future in pending:
                result = future.result()
                progress.append(result)
                checkpoint()
                print("RESULT", json.dumps(result), flush=True)
    patch = []
    for file in sorted((root / "CMR2Decomp").glob("*.cpp")):
        old = (out / "original-source" / file.name).read_text(encoding="latin1")
        new = file.read_text(encoding="latin1")
        if old != new:
            patch.append(
                "".join(
                    difflib.unified_diff(
                        old.splitlines(True),
                        new.splitlines(True),
                        "a/CMR2Decomp/" + file.name,
                        "b/CMR2Decomp/" + file.name,
                    )
                )
            )
    (out / "changes.patch").write_text("".join(patch), encoding="latin1")
    print(
        "TOTAL",
        dict(statistics),
        "improved",
        sum(v["after"] > v["before"] for v in progress),
        "exact",
        sum(v.get("exact", False) for v in progress),
        "seconds",
        time.monotonic() - start,
        flush=True,
    )
    print("Review patch:", out / "changes.patch", flush=True)


if __name__ == "__main__":
    main()
