#!/usr/bin/env python3
"""List the unreadable names of one source file, grouped by function.

    python3 scripts/readability_worklist.py StageObjects.cpp
    python3 scripts/readability_worklist.py StageObjects.cpp --kind globals
    python3 scripts/readability_worklist.py Graphics.h --kind fields --limit 80
    python3 scripts/readability_worklist.py StageTiming.cpp --json

The work list is the same inventory audit_readability.py builds: identifiers
matching the unknown-name patterns (g_unk*, unk*, m_unk*, Unk*, field0x*),
raw pointer casts, fixed allocation sizes and hex multipliers.  Each row keeps
its line, nearest function address and a declaration excerpt so a rename can
stay traceable to the original address.  This script only reads; it never
rewrites source.
"""
import argparse
import bisect
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_readability as A


DECOMPILER = re.compile(r'\b(param_\d+|local_[0-9a-fA-F]+|iVar\d+|uVar\d+|bVar\d+|'
                        r'cVar\d+|sVar\d+|pVar\d+|in_stack_0x[0-9a-fA-F]+|extraout_\w+)\b')


def decompiler_names(code):
    """Decompiler placeholders (param_N, local_XX, iVarN, ...) with positions."""
    line_starts = [0] + [m.end() for m in re.finditer('\n', code)]
    return [dict(line=bisect.bisect_right(line_starts, m.start()), pos=m.start(),
                 name=m[0])
            for m in DECOMPILER.finditer(code)]


def declaration(source, name, kind):
    """Best-effort declaration line (and GLOBAL annotation) for a name."""
    lines = source.splitlines()
    pattern = re.compile(r'\b' + re.escape(name) + r'\b')
    fallback = None
    for index, line in enumerate(lines):
        if not pattern.search(line) or not line.rstrip().endswith((';', '}')):
            continue
        annotation = ''
        for back in range(index - 1, max(-1, index - 3), -1):
            if '// GLOBAL: CMR2' in lines[back]:
                annotation = lines[back].strip() + '  '
                break
        text = annotation + line.strip()
        if kind == 'global' and not re.search(r'\bextern\b', line):
            if annotation:
                return text
            if fallback is None:
                fallback = text
        elif fallback is None:
            fallback = text
    return fallback


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file', type=Path, help='source file (name or path)')
    ap.add_argument('--kind', choices=['all', 'unknown', 'globals', 'locals', 'decompiler',
                                       'fields', 'raw', 'sizes', 'strides'], default='all')
    ap.add_argument('--limit', type=int, default=0, help='per-group row limit')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()

    root = A.ROOT / 'CMR2Decomp'
    path = args.file if args.file.is_file() else root / args.file.name
    if not path.is_file():
        ap.error(f'no such source file: {args.file}')
    record = A.scan_file(path, path.name)
    source = path.read_text(encoding='latin1')

    rows = []
    if args.kind in ('all', 'unknown', 'globals', 'locals'):
        for row in record['unknown_identifiers']:
            name = row['name']
            is_global = name.startswith(('g_unk', 'g_Unk'))
            is_member = name.startswith('m_unk')
            kind = 'global' if is_global else 'member' if is_member else 'local'
            if args.kind == 'globals' and kind != 'global':
                continue
            if args.kind == 'locals' and kind != 'local':
                continue
            row = dict(row)
            row['kind'] = kind
            row['declaration'] = declaration(source, name, kind)
            rows.append(row)
    if args.kind in ('all', 'decompiler'):
        functions = [(m.start(), m[1].lower()) for m in A.FUNCTION.finditer(source)]
        starts = [pos for pos, _ in functions]
        for row in decompiler_names(source):
            index = bisect.bisect_right(starts, row['pos']) - 1
            del row['pos']
            row['nearest_function'] = functions[index][1] if index >= 0 else None
            row['kind'] = 'decompiler'
            rows.append(row)
    if args.kind in ('all', 'fields'):
        fields = [(t['name'], f) for t in record['types'] for f in t['unnamed_fields']]
        for type_name, field in fields:
            row = dict(field)
            row['kind'] = 'field'
            row['type'] = type_name
            rows.append(row)
    if args.kind in ('all', 'raw'):
        for row in record['raw_accesses']:
            row = dict(row)
            row['kind'] = 'raw'
            rows.append(row)
    if args.kind in ('all', 'sizes'):
        for row in record['fixed_sizes']:
            row = dict(row)
            row['kind'] = 'size'
            rows.append(row)
    if args.kind in ('all', 'strides'):
        for row in record['hex_multipliers']:
            row = dict(row)
            row['kind'] = 'stride'
            rows.append(row)

    if args.json:
        print(json.dumps({'file': path.name, 'rows': rows}, indent=2))
        return

    groups = collections.OrderedDict()
    for row in rows:
        key = (row.get('nearest_function') or '-', row['kind'])
        groups.setdefault(key, []).append(row)

    print(f'{path.name}: {len(rows)} candidates')
    counts = collections.Counter(row['kind'] for row in rows)
    print('  ' + ', '.join(f'{k} {v}' for k, v in counts.most_common()))
    shown = 0
    for (address, kind), items in groups.items():
        print(f'\n{address}  {kind}  {len(items)}')
        for row in items[:args.limit or None]:
            if kind in ('global', 'member', 'local'):
                text = row['declaration'] or ''
                print(f"  {row['line']:6}  {row['name']:24}  {text}")
            elif kind == 'decompiler':
                print(f"  {row['line']:6}  {row['name']}")
            elif kind == 'field':
                print(f"  {row['line']:6}  {row['type']}::{row['name']}  {row.get('declaration', '')}")
            elif kind == 'raw':
                print(f"  {row['line']:6}  {row['access_type']}  {row['expression']}")
            elif kind == 'size':
                print(f"  {row['line']:6}  {row['call']}({', '.join(row['size_expressions'])})")
            elif kind == 'stride':
                print(f"  {row['line']:6}  *{row['value']}")
        if args.limit and len(items) > args.limit:
            print(f"  ... {len(items) - args.limit} more")
        shown += len(items)


if __name__ == '__main__':
    main()
