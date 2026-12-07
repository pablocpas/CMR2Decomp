#!/usr/bin/env python3
"""Validate the rename evidence files written during a readability round.

    python3 scripts/check_renames.py scripts/renames/024-*.tsv
    python3 scripts/check_renames.py            # every 02x/03x-*.tsv in the round

For every applied rename the check confirms that

- the row has the eight evidence columns and a non-trivial evidence sentence;
- the new name appears in the recorded source file and the old name is gone
  (for unique names: globals and members; decompiler placeholders such as
  `param_1` legitimately repeat in other functions, so only their new name is
  required);
- no other source, test or script still uses a renamed global/member, which
  would mean an extern declaration or harness was left behind;
- the recorded address is one of the file's FUNCTION/GLOBAL annotations.

It only reads. Exit status 1 means at least one row is inconsistent.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_readability as A

ROOT = A.ROOT
SRC = ROOT / 'CMR2Decomp'
COLUMNS = ['address', 'old_name', 'new_name', 'evidence', 'file', 'line',
           'signature', 'comment']
PLACEHOLDER = re.compile(r'^(param_\d+|local_[0-9a-fA-F]+|iVar\d+|uVar\d+|'
                         r'bVar\d+|cVar\d+|sVar\d+|pVar\d+|in_stack_0x[0-9a-fA-F]+|'
                         r'extraout_\w+)$')


def is_unique_symbol(name):
    """Only compiler-visible globals/static members are unique repo-wide.

    Locals and parameters are scoped, and Type::field / field0x.. spellings are
    ambiguous between structs, so those only get the new-name presence check.
    """
    if '::' in name or name.startswith(('field', 'unknown')):
        return False
    return name.startswith(('g_', 'Unk', 'm_'))
GENERIC = re.compile(r'^(unknown|unclear|used|some|misc|guess|not known)[\s.!]*$', re.I)


def source_files():
    return [p for p in sorted(SRC.rglob('*')) if p.suffix in ('.cpp', '.h')]


def masked(path):
    text = path.read_text(encoding='latin1')
    return A.mask_noncode(text) if path.suffix in ('.cpp', '.h') else text


def has_token(text, name):
    name = name.rsplit('::', 1)[-1]
    return re.search(r'\b' + re.escape(name) + r'\b', text) is not None


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tsv', nargs='*', type=Path)
    ap.add_argument('--allow-remaining', action='store_true',
                    help='only warn when an old unique name survives in another file')
    args = ap.parse_args()
    if args.tsv:
        files = list(dict.fromkeys(args.tsv))
    else:
        files = [p for pattern in ('02[4-9]-*.tsv', '03[0-9]-*.tsv', '04[0-9]-*.tsv')
                 for p in sorted((ROOT / 'scripts/renames').glob(pattern))]
    if not files:
        ap.error('no evidence TSV files found')

    sources = {p: masked(p) for p in source_files()}
    other_text = {p: masked(p) for p in sorted(ROOT.rglob('*'))
                  if p.is_file() and p.suffix in ('.cpp', '.h', '.py', '.tsv')
                  and 'CMR2PROGRESS' not in p.parts and 'build' not in p.parts}
    failures, warnings, rows, proposals, unchanged = [], [], 0, 0, 0

    for tsv in files:
        for number, line in enumerate(tsv.read_text(encoding='latin1').splitlines(), 1):
            if not line.strip() or line.startswith('address\t'):
                continue
            parts = line.split('\t')
            where = f'{tsv.name}:{number}'
            if parts[0].strip().upper() == 'PROPOSAL':
                proposals += 1
                continue
            if len(parts) != len(COLUMNS):
                failures.append(f'{where}: {len(parts)} columns, expected 8')
                continue
            row = dict(zip(COLUMNS, parts))
            old, new = row['old_name'], row['new_name']
            if 'PROPOSAL' in row['comment'].upper() or row['evidence'].strip().upper().startswith('PROPOSAL'):
                proposals += 1
                continue
            rows += 1
            if not old or not new:
                failures.append(f'{where}: empty name ({old!r} -> {new!r})')
                continue
            if old.rsplit('::', 1)[-1] == new.rsplit('::', 1)[-1]:
                unchanged += 1
                continue
            if len(row['evidence'].strip()) < 30 or GENERIC.match(row['evidence']):
                failures.append(f'{where}: evidence too thin: {row["evidence"][:60]!r}')
            path = ROOT / row['file']
            if not path.is_file():
                failures.append(f'{where}: missing file {row["file"]}')
                continue
            code = masked(path)
            if not has_token(code, new):
                failures.append(f'{where}: new name {new} not found in {row["file"]}')
            if is_unique_symbol(old) and has_token(code, old):
                failures.append(f'{where}: old name {old} still in {row["file"]}')
            if is_unique_symbol(old):
                for other, text in other_text.items():
                    if other == path or other.suffix == '.tsv' or other == tsv:
                        continue
                    if {'third_party', 'build', 'work', '__pycache__'} & set(other.parts):
                        continue
                    if has_token(text, old):
                        message = f'{where}: {old} still used by {other.relative_to(ROOT)}'
                        (warnings if args.allow_remaining else failures).append(message)
            addresses = {m.lower() for m in re.findall(
                r'//\s*(?:FUNCTION|GLOBAL):\s*CMR2\s+(0x[0-9a-fA-F]+)', path.read_text(encoding='latin1'))}
            if row['address'].startswith('0x') and row['address'].lower() not in addresses:
                warnings.append(f'{where}: address {row["address"]} is not annotated in {row["file"]}')

    for warning in warnings:
        print('WARN ', warning)
    for failure in failures:
        print('FAIL ', failure)
    print(f'{rows} renames checked, {proposals} proposals and {unchanged} unchanged rows skipped, '
          f'{len(failures)} failures, {len(warnings)} warnings')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
