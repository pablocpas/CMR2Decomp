#!/usr/bin/env python3
"""Apply the cross-file renames of an evidence TSV to every source/test use.

    python3 scripts/apply_rename_tsv.py scripts/renames/024-stageobjects-globals.tsv
    python3 scripts/apply_rename_tsv.py --dry-run scripts/renames/029-surface-collision.tsv

Only rows whose old name is a unique compiler-visible symbol (`g_*`, `m_*`,
`Unk*`, i.e. address-derived names) are propagated. Scoped locals/parameters
and `Type::field` rows are left to their owning file. PROPOSAL rows and rows
that only document an unchanged name are skipped. The evidence TSVs, generated
workspace, build output and progress reports are never rewritten.

The tool is deliberately mechanical: run `check_renames.py` and `match.py`
afterwards, and review `git diff` before committing.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'.git', 'build', 'work', '__pycache__', 'CMR2PROGRESS', 'third_party',
             'msvc600', 'docs', 'cmr2bin'}
TEXT_SUFFIXES = {'.cpp', '.h', '.py', '.tsv', '.md', '.inc', '.c'}
UNIQUE = re.compile(r'^(g_|m_|Unk)')


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tsv', nargs='+', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    renames = {}
    for tsv in args.tsv:
        for number, line in enumerate(tsv.read_text(encoding='latin1').splitlines(), 1):
            if not line.strip() or line.startswith('address\t'):
                continue
            fields = line.split('\t')
            if fields[0].strip().upper() == 'PROPOSAL' or len(fields) != 8:
                continue
            old, new = fields[1], fields[2]
            if old == new or not UNIQUE.match(old) or '::' in old:
                continue
            renames[old] = new

    if not renames:
        print('no unique-symbol renames to apply')
        return 0

    targets = [p for p in sorted(ROOT.rglob('*'))
               if p.is_file() and p.suffix in TEXT_SUFFIXES
               and not (SKIP_DIRS & set(p.relative_to(ROOT).parts))
               and not (p.parent == ROOT / 'scripts/renames'
                        and re.fullmatch(r'0[0-9]{2}-.*\.tsv', p.name))]
    total = 0
    for path in targets:
        text = path.read_text(encoding='latin1')
        updated = text
        for old, new in renames.items():
            updated, count = re.subn(r'\b' + re.escape(old) + r'\b', new, updated)
            total += count
        if updated != text and not args.dry_run:
            path.write_text(updated, encoding='latin1')
        if updated != text:
            print(f'{path.relative_to(ROOT)}: updated')
    print(f'{len(renames)} symbols, {total} occurrences'
          + (' (dry run)' if args.dry_run else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
