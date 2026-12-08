#!/usr/bin/env python3
"""Say where and why a non-exact function differs from the original.

For each difference between the original and the rebuilt instructions (one
hunk of the alignment match.py shows) this names its kind and the source
line of ours it falls on, from the compiler's own listing (/FAsc):

  registers      same instructions once registers are renamed (allocation)
  reload         the original reads memory again where we reuse a register:
                 the source re-reads it (a store or call in between, a
                 pointer that may alias, a second expression)
  extra-reload   the reverse: we read again, the original reused the value
  missing-store  the original writes memory we do not (an assignment we
                 lack, or a local kept in memory)
  extra-store    we write memory the original does not
  constant-reg   one side keeps a constant (often 0) in a register and
                 stores or compares the register, the other uses the
                 immediate: decided by how many uses the constant has
  call           different call targets (another function, an inline one)
  args           pushes differ (arguments, or saved registers)
  branch         compares and jumps differ (condition shape, if/else order)
  constant       only immediates differ
  stack-slot     only esp/ebp displacements differ (locals laid out in
                 another order or size, or a different push depth)
  offset         only memory displacements differ (field offset, wrong
                 global, array element size)
  frame          stack frame size differs (locals: count, size, order)
  x87            floating point instructions differ
  copy           register-to-register moves differ
  order          the same instructions in another order (scheduling, or
                 statements in another order)
  mixed          none of the above alone

Per function it also checks the original's bytes for things that are not
code of this function:

  unreachable    original instructions after a ret/jmp that no jump of
                 the function reaches: padding, data or another function
                 inside our size (inventory error)

and `--gaps` lists the bytes of .text between known functions that are not
padding (a function nobody has, or data).

    scripts/diagnose.py 0x452be0                one function, every hunk
    scripts/diagnose.py --tu GameMenus.cpp      every non-exact one in a TU
    scripts/diagnose.py --all [--summary]       every non-exact function
    scripts/diagnose.py --gaps                  .text not covered by functions

Needs a full build + measure + prepare_fastcmp.py (like match.py).
"""
import argparse
import collections
import concurrent.futures
import difflib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fastcmp as F  # noqa: E402
import match as M  # noqa: E402

REG = re.compile(r"\b(?:e?[abcd]x|[abcd][lh]|e?[sd]i|e?bp|e?sp)\b")
IMM = re.compile(r"(?<![\w\[+-] )(?<=[ ,])(?:-?0x[0-9a-f]+|-?\d+)\b(?![^\[]*\])")
DISP = re.compile(r"([+-] )(0x[0-9a-f]+|\d+)(?=\])")


def jumpless(t):
    """Jump targets move with every size change: compare jumps by kind only."""
    t = re.sub(r"^(j\w*) 0x[0-9a-f]+$", r"\1 L", t)
    return re.sub(r"(jmp dword ptr \[\w+\*4 \+ )0x[0-9a-f]+\]", r"\1TABLE]", t)


def norm_regs(t):
    return REG.sub("R", t)


def kind(t):
    m = t.split(" ", 1)[0]
    ops = t[len(m):].strip()
    if m.startswith("f"):
        return "fpu"
    if m in ("mov", "movsx", "movzx"):
        dst, _, src = ops.partition(", ")
        if "[" in dst:
            return "store"
        if "[" in src:
            return "load"
        return "copy" if REG.fullmatch(src.strip()) else "movimm"
    if m in ("push", "pop"):
        return m
    if m == "call":
        return "call"
    if m.startswith("j") or m in ("cmp", "test") or m.startswith("set"):
        return "branch"
    if m in ("ret", "leave", "nop", "int3"):
        return m
    if m in ("sub", "add") and ops.startswith("esp,"):
        return "frame"
    if m in ("inc", "dec", "add", "sub", "or", "and", "xor", "adc", "sbb", "neg", "not") and ops.startswith(("byte ptr [", "word ptr [", "dword ptr [")):
        return "store"
    return "arith"


def mem_operand(t):
    m = re.search(r"\[[^\]]*\]", t)
    return m[0] if m else None


def zero_regs(texts):
    """Registers a function sets with xor r, r and otherwise never writes,
    then uses as the constant 0 (stores, compares, pushes): MSVC6 does this
    for a constant with enough uses."""
    out = set()
    for r in ("ebx", "esi", "edi", "ebp"):
        if f"xor {r}, {r}" not in texts:
            continue
        written = [t for t in texts if re.match(r"(?!push|pop|cmp|test|xor)\w+ " + r + r"\b", t)]
        if not written:
            out.add(r)
    return out


def uses_zero(texts, regs):
    for t in texts:
        for r in regs:
            if re.search(r"(, |push )" + r + r"$", t) or re.match(r"cmp \w+, " + r + r"$", t):
                return True
    return False


_DWORD_LOAD = re.compile(r"mov (e\w\w), dword ptr \[(0x[0-9a-f]+)\]$")
_NARROW_LOAD = re.compile(r"(?:byte|word) ptr \[(0x[0-9a-f]+)\]")


def narrow_loads(texts):
    """(globals read as a dword then masked, globals read as a byte or word).
    MSVC6 reads a BYTE or short global defined in the same TU as
    `mov r, dword ptr [g]; and r, 0xff` when its own address is 4-aligned in
    the TU's data; an extern one, or one at an unaligned offset, as
    `xor r, r; mov rl, byte ptr [g]`."""
    wide, narrow = set(), set()
    for a, b in zip(texts, texts[1:]):
        m = _DWORD_LOAD.match(a)
        if m and re.fullmatch(r"and " + m[1] + r", 0xff(?:ff)?", b):
            wide.add(m[2])
    for t in texts:
        m = _NARROW_LOAD.search(t)
        if m and not t.startswith("mov byte ptr") and not t.startswith("mov word ptr"):
            narrow.add(m[1])
    return wide, narrow


def classify(o, q, before, zo=frozenset(), zq=frozenset()):
    """o, q: instruction texts of the original and of ours in one hunk;
    before: the original's instructions before the hunk."""
    if o and q and [norm_regs(x) for x in o] == [norm_regs(x) for x in q]:
        return "registers"
    if o and q and sorted(map(norm_regs, o)) == sorted(map(norm_regs, q)):
        return "order"
    if (uses_zero(q, zq) and not uses_zero(o, zo)) or (uses_zero(o, zo) and not uses_zero(q, zq)):
        return "constant-reg"
    zero = [x for x in o + q if re.fullmatch(r"xor (\w+), \1", x)]
    if zero and any(re.search(r", (0|0x[0-9a-f]+)$", x) for x in o + q if kind(x) in ("store", "push", "branch", "movimm")):
        return "constant-reg"
    ko = collections.Counter(map(kind, o))
    kq = collections.Counter(map(kind, q))
    miss, extra = ko - kq, kq - ko
    if ko["fpu"] or kq["fpu"]:
        return "x87"
    if miss["frame"] or extra["frame"] or any(kind(x) == "frame" for x in o + q) and len(o) == len(q) and o != q:
        if any(kind(x) == "frame" and x not in q for x in o) or any(kind(x) == "frame" and x not in o for x in q):
            return "frame"
    if len(o) == len(q) and o and all(kind(a) == kind(b) for a, b in zip(o, q)):
        if [IMM.sub("K", norm_regs(x)) for x in o] == [IMM.sub("K", norm_regs(x)) for x in q]:
            return "constant"
        if [DISP.sub(r"\1D", norm_regs(x)) for x in o] == [DISP.sub(r"\1D", norm_regs(x)) for x in q]:
            differing = [(a, b) for a, b in zip(o, q) if a != b]
            if all(re.search(r"\[e[sb]p [+-]", a) and re.search(r"\[e[sb]p [+-]", b) for a, b in differing):
                return "stack-slot"
            return "offset"
    ocalls = [x for x in o if kind(x) == "call"]
    qcalls = [x for x in q if kind(x) == "call"]
    if sorted(ocalls) != sorted(qcalls):
        return "call"
    seen = {norm_regs(mem_operand(x) or "") for x in before if kind(x) == "load"}
    if miss["load"] and not extra["load"]:
        if any(kind(x) == "load" and norm_regs(mem_operand(x)) in seen for x in o):
            return "reload"
    if extra["load"] and not miss["load"]:
        return "extra-reload"
    if miss["store"] and not extra["store"]:
        return "missing-store"
    if extra["store"] and not miss["store"]:
        return "extra-store"
    if (miss["push"] or extra["push"] or miss["pop"] or extra["pop"]) and not (miss - collections.Counter(push=99, pop=99)) and not (extra - collections.Counter(push=99, pop=99)):
        return "args"
    if (miss | extra) and set(miss) | set(extra) <= {"branch"}:
        return "branch"
    if (miss | extra) and set(miss) | set(extra) <= {"copy"}:
        return "copy"
    if miss["load"] and extra["load"]:
        return "reload" if len(o) > len(q) else "extra-reload" if len(q) > len(o) else "mixed"
    if not (miss | extra):
        return "mixed"
    return "mixed"


# ------------------------------------------------------------ listing (.cod)
LINE = re.compile(r"^; (\d+)\s*:\s?(.*)$")
CODE = re.compile(r"^  ([0-9a-f]{5})\t")


def parse_cod(path, default):
    """{decorated name: [(offset, file, line)]} from a /FAsc listing. The
    listing's own copy of each source line can be from the wrong place; only
    its line numbers and '; File' markers are used."""
    out, cur, line, file = {}, None, None, default
    for raw in open(path, encoding="latin1"):
        raw = raw.rstrip("\n")
        if raw.startswith("; File "):
            file = raw[7:].strip()
            continue
        if raw.endswith(" ENDP") or "\tENDP" in raw:
            cur = None
            continue
        m = re.match(r"^(\S+)\s+PROC NEAR", raw)
        if m:
            cur = out.setdefault(m[1], [])
            line = None
            continue
        if cur is None:
            continue
        m = LINE.match(raw)
        if m:
            line = int(m[1])
            continue
        m = CODE.match(raw)
        if m and line is not None:
            cur.append((int(m[1], 16), file, line))
    return out


_TEXT = {}


def source_line(file, line):
    path = file
    if path.startswith("Z:"):
        path = path[2:].replace("\\", "/")
    if path not in _TEXT:
        try:
            _TEXT[path] = open(path, encoding="latin1").read().split("\n")
        except OSError:
            _TEXT[path] = []
    lines = _TEXT[path]
    text = lines[line - 1] if 0 < line <= len(lines) else ""
    return os.path.basename(path), text


def compile_listing(tu, work):
    """Compile TU with a listing; return (obj path, {name: lines})."""
    W = lambda p: "Z:" + os.path.abspath(p).replace("/", "\\")
    old = os.environ.get("FASTCMP_EXTRA", "")
    os.environ["FASTCMP_EXTRA"] = (old + " /FAsc /Fa" + W(work) + "\\").strip()
    try:
        obj = os.path.join(work, tu.stem + ".obj")
        F.compile_tu(str(tu), obj)
    finally:
        os.environ["FASTCMP_EXTRA"] = old
    return obj, parse_cod(os.path.join(work, tu.stem + ".cod"), str(tu))


def line_at(listing, offset):
    best = None
    for off, file, line in listing:
        if off <= offset:
            best = (file, line)
        else:
            break
    if best is None:
        return None
    name, text = source_line(*best)
    return (best[1], text, name)


# ------------------------------------------------------------- unreachable
FILLER = re.compile(r"^(nop|int3|mov edi, edi|lea ecx, \[ecx\]|lea esp, \[esp\]|lea esp, \[esp \+ 0\]|lea \w+, \[\w+ \+ 0\])$")


def unreachable(oi, addr, size=None):
    """Original instructions after an unconditional end that no jump reaches."""
    targets = set()
    tables = set()
    for a, size, t in oi:
        m = re.match(r"j\w* (0x[0-9a-f]+)$", t)
        if m:
            targets.add(int(m[1], 16))
        m = re.search(r"jmp dword ptr \[\w+\*4 \+ (0x[0-9a-f]+)\]", t)
        if m:
            tables.add(int(m[1], 16))
    from_table = set()
    if tables:
        for tb in tables:
            k = tb
            while True:
                try:
                    v = int.from_bytes(F.ORIG.read(k, 4), "little")
                except Exception:
                    break
                if not (addr <= v < addr + 0x10000):
                    break
                from_table.add(v)
                k += 4
    targets |= from_table
    out, dead = [], False
    end = min(tables) if tables else None
    for a, size, t in oi:
        if end is not None and a >= end:
            break
        if size and a >= addr + size:
            break
        if dead and a not in targets:
            if not FILLER.match(t):
                out.append((a, t))
            continue
        dead = False
        if t.startswith(("ret", "jmp ")):
            dead = True
    return out


# ------------------------------------------------------------------- report
def diagnose_tu(tu, addrs, base, sizes):
    work = tempfile.mkdtemp(prefix="diag-", dir=str(ROOT / "build"))
    try:
        obj, cod = compile_listing(tu, work)
        coff = F.COFF(obj)
        results = []
        for a in addrs:
            r = base[hex(a)]
            try:
                sc, ex, (oi, ri, sm), unknown = F.compare(a, obj, str(tu), r["symbol_name"], sizes.get(a), coff=coff)
            except Exception as e:
                results.append(dict(addr=a, name=r["n"], error=str(e)))
                continue
            listing = []
            pre = F.mangled_candidates(r["symbol_name"])[0]
            for name, rows in cod.items():
                if name.startswith(pre) or name.startswith("_" + r["symbol_name"].split("::")[-1] + "@"):
                    listing = rows
                    break
            ot = [jumpless(t) for _, _, t in oi]
            rt = [jumpless(t) for _, _, t in ri]
            sm = difflib.SequenceMatcher(None, ot, rt, autojunk=False)
            hunks = []
            zo, zq = zero_regs(ot), zero_regs(rt)
            zo_used = {r for r in zo if uses_zero(ot, {r})}
            zq_used = {r for r in zq if uses_zero(rt, {r})}
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == "equal":
                    continue
                cat = classify(ot[i1:i2], rt[j1:j2], ot[:i1], zo_used, zq_used)
                j = j1 if j1 < len(ri) else len(ri) - 1
                where = line_at(listing, ri[j][0] - a) if ri and listing else None
                hunks.append(dict(cat=cat, o=ot[i1:i2], q=rt[j1:j2], line=where, at=oi[i1][0] if i1 < len(oi) else None))
            (ow, on), (qw, qn) = narrow_loads(ot), narrow_loads(rt)
            width = dict(aligned_here=sorted((qw - ow) & on), aligned_there=sorted((ow - qw) & qn))
            results.append(dict(addr=a, name=r["n"], file=r["f"], score=sc, exact=ex, oi=len(oi), ri=len(ri), width=width,
                                hunks=hunks, unreachable=unreachable(oi, a, sizes.get(a)), unknown=sorted(unknown),
                                zero=(sorted(zo_used), sorted(zq_used))))
        return results
    finally:
        shutil.rmtree(work, ignore_errors=True)


def show(res, brief=False):
    if "error" in res:
        print(f"{res['addr']:#x} {res['name']}: {res['error']}")
        return
    cats = collections.Counter(h["cat"] for h in res["hunks"])
    print(f"\n{res['addr']:#x} {res['name']}  ({res['file']})  {100 * res['score']:.2f}%  "
          f"orig {res['oi']}i / ours {res['ri']}i  " + ", ".join(f"{k} {v}" for k, v in cats.most_common()))
    if res["unknown"]:
        print("  unmapped symbols: " + ", ".join(res["unknown"])[:200])
    if res["width"]["aligned_here"]:
        print(f"  ours reads {', '.join(res['width']['aligned_here'])} as a masked dword, the original as a byte/word: "
              "in our TU the global sits 4-aligned (or is defined here); in the original it was not (or was extern)")
    if res["width"]["aligned_there"]:
        print(f"  the original reads {', '.join(res['width']['aligned_there'])} as a masked dword, ours as a byte/word: "
              "the original defined it 4-aligned in this TU")
    if bool(res["zero"][0]) != bool(res["zero"][1]):
        side = "ours" if res["zero"][1] else "the original"
        print(f"  only {side} keeps 0 in a register ({', '.join(res['zero'][1] or res['zero'][0])}): "
              "the number of uses of the constant 0 differs")
    if res["unreachable"]:
        a, t = res["unreachable"][0]
        print(f"  unreachable original code from {a:#x} ({len(res['unreachable'])} instructions, first: {t})")
    if brief:
        return
    for h in res["hunks"]:
        where = (f"{'' if h['line'][2] == res['file'] else h['line'][2] + ' '}line {h['line'][0]}: {h['line'][1].strip()[:70]}"
                 if h["line"] else "line ?")
        print(f"  [{h['cat']}] {where}")
        for k in range(max(len(h["o"]), len(h["q"]))):
            a = h["o"][k] if k < len(h["o"]) else ""
            b = h["q"][k] if k < len(h["q"]) else ""
            print(f"      {a:44.44} | {b}")


FILLER_BYTES = (bytes.fromhex("8da42400000000"), bytes.fromhex("8d642400"), bytes.fromhex("8d4900"),
                bytes.fromhex("8bff"), b"\x90", b"\xcc")


def strip_front(blob):
    while True:
        for f in FILLER_BYTES:
            if blob.startswith(f):
                blob = blob[len(f):]
                break
        else:
            return blob


def gaps(verbose=True):
    """Bytes of .text between functions that are not padding, by kind:
    table (switch jump/index tables), called (code that a call or jump
    elsewhere reaches: a function we lack), unknown."""
    rows = [l.rstrip("\n").split("\t") for l in open(ROOT / "scripts/functions.tsv")][1:]
    funcs = sorted((int(r[0], 16), int(r[1]), r[2]) for r in rows)
    pe = F.PE(str(ROOT / "cmr2bin/CMR2.exe"))
    lo, hi = funcs[0][0], funcs[-1][0] + funcs[-1][1]
    text = pe.read(lo, hi - lo)
    refs = collections.defaultdict(list)
    for k in range(len(text) - 5):
        if text[k] in (0xE8, 0xE9):
            t = lo + k + 5 + int.from_bytes(text[k + 1:k + 5], "little", signed=True)
            if lo <= t < hi:
                refs[t].append(lo + k)
    kinds = collections.Counter()
    for (a, s, name), (b, _, nxt) in zip(funcs, funcs[1:]):
        end = a + s
        if b <= end:
            continue
        blob = pe.read(end, b - end)
        body = strip_front(blob)
        start = end + len(blob) - len(body)
        body = F.strip_pad(body)
        if not body:
            continue
        words = [int.from_bytes(body[k:k + 4], "little") for k in range(0, len(body) - 3, 4)]
        ntext = 0
        for w in words:
            if lo <= w < hi:
                ntext += 1
            else:
                break
        if ntext and (ntext * 4 == len(body) or all(x < 64 for x in body[ntext * 4:])):
            kind = "table"
        elif refs.get(start):
            kind = "called"
        else:
            kind = "unknown"
        kinds[kind] += 1
        if verbose and kind != "table":
            ins = F.dis(body, start)
            first = "; ".join(t for _, _, t in ins[:3])
            who = f" from {', '.join(hex(r) for r in refs[start][:3])}" if kind == "called" else ""
            print(f"{kind:8} {start:#x} {len(body):5} bytes after {name} (before {nxt}){who}: {first}")
    print("gaps by kind: " + ", ".join(f"{k} {v}" for k, v in kinds.most_common()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("address", nargs="?")
    ap.add_argument("--tu")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--summary", action="store_true", help="one line per function and totals")
    ap.add_argument("--gaps", action="store_true")
    ap.add_argument("--json", type=Path, help="also write the results here")
    ap.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 4)
    args = ap.parse_args()
    if args.gaps:
        return gaps()
    base = json.loads(M.BASE.read_text())
    _, sizes = F.load_meta()
    if F.ORIG is None:
        F.ORIG = F.PE(str(ROOT / "cmr2bin/CMR2.exe"))
    pending = {int(a, 16): r for a, r in base.items() if not r.get("x")}
    if args.address:
        a = int(args.address, 16)
        todo = {base[hex(a)]["f"]: [a]}
    else:
        todo = collections.defaultdict(list)
        for a, r in sorted(pending.items()):
            if args.all or (args.tu and r["f"] == Path(args.tu).name):
                todo[r["f"]].append(a)
    if not todo:
        sys.exit("diagnose: nothing to do (give an address, --tu or --all)")
    F.symmap_for(str(M.SRC / next(iter(todo))))
    results = []
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for res in pool.map(lambda kv: diagnose_tu(M.SRC / kv[0], kv[1], base, sizes), todo.items()):
            results += res
    results.sort(key=lambda r: -r.get("score", 0))
    for r in results:
        show(r, brief=args.summary)
    if len(results) > 1:
        total = collections.Counter(h["cat"] for r in results for h in r.get("hunks", []))
        lone = collections.Counter()
        for r in results:
            cats = {h["cat"] for h in r.get("hunks", [])}
            if len(cats) == 1:
                lone[next(iter(cats))] += 1
        print(f"\n{len(results)} functions; hunks by kind: " + ", ".join(f"{k} {v}" for k, v in total.most_common()))
        print("functions whose every hunk is one kind: " + ", ".join(f"{k} {v}" for k, v in lone.most_common()))
        print(f"functions with unreachable original code: {sum(1 for r in results if r.get('unreachable'))}")
        print(f"functions with a byte/word global read at another width: "
              f"{sum(1 for r in results if r.get('width') and (r['width']['aligned_here'] or r['width']['aligned_there']))}")
        print(f"functions where only ours keeps 0 in a register: {sum(1 for r in results if r.get('zero') and r['zero'][1] and not r['zero'][0])}, "
              f"only the original: {sum(1 for r in results if r.get('zero') and r['zero'][0] and not r['zero'][1])}")
    if args.json:
        args.json.write_text(json.dumps(results, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
