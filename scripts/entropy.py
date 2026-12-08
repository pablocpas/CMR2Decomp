#!/usr/bin/env python3
"""Entropy builds, as the LEGO Island decompilation does them: find which
matches depend on the compiler's hidden state rather than on the code.

MSVC's output depends on state that has nothing to do with a function's own
code: the names and declarations the compiler has already seen (CLAUDE.md:
an unused inline function in a shared header, or the name of an unrelated
global, moved code in other TUs). isledecomp's answer (tools/entropy.py and
the build-with-entropy CI job, isle ca1c8b2) is to force-include a header of
random, unused declarations into every TU, build with many seeds, and look at
the results together. This does the same with fastcmp, so a seed takes the
time of one parallel compile of every TU:

    scripts/entropy.py header SEED            print the header for SEED
    scripts/entropy.py run --seeds 0-29       compile every TU under each seed
    scripts/entropy.py report                 summarise the seeds already run

Per function the report gives:

  fragile      exact in the normal build, not exact under some seeds: it
               matches by luck of the hidden state, and an unrelated edit
               (or rename) can lose it
  recoverable  not exact in the normal build but exact under some seed: the
               code is right, only the compiler state differs
  best         exact in the normal build or under any seed, the number
               reccmp-aggregate reports for LEGO Island (best per function)

What it does not catch: renaming a symbol the TU itself uses. Losing
OptionPreview_ApplyDecodedImpact to a new name for CGameInfo::m_unk0x005a02c0
never showed up here, not even with --scale 20 (about 2500 random names): an
unused prefix only rarely meets the names a function's code depends on.

Needs a full build + measure + prepare_fastcmp.py (like match.py). Results
go to build/entropy/seed<N>.json and build/entropy/report.txt. Byte
percentages use functions.tsv sizes, so they differ a little from measure.py.
"""
import argparse
import concurrent.futures
import json
import os
import random
import string
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastcmp as F  # noqa: E402
import match as M  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/entropy"

# Same parameters as isledecomp's tools/entropy.py.
MAX_CLASSES = 10
MAX_FUNC_PER_CLASS = 10
CLASS_NAME_LEN = 6
FUNC_NAME_LEN = 8


def camel(rng, length):
    return rng.choice(string.ascii_uppercase) + "".join(rng.choices(string.ascii_lowercase, k=length - 1))


def header(seed, scale=1):
    """Random classes of empty inline member functions; nothing is emitted.
    zlib is compiled as C, which gets as many extern declarations instead.
    scale multiplies the maximum number of classes and of functions."""
    rng = random.Random(seed)
    cpp, c = [f"// Seed: {seed}" + (f", scale {scale}" if scale != 1 else ""), "#ifdef __cplusplus"], []
    for _ in range(rng.randint(1, MAX_CLASSES * scale)):
        cls = "Class" + camel(rng, CLASS_NAME_LEN)
        cpp.append(f"class {cls} {{")
        for _ in range(rng.randint(1, MAX_FUNC_PER_CLASS * scale)):
            fn = "Function" + camel(rng, FUNC_NAME_LEN)
            cpp.append(f"\tinline void {fn}() {{}}")
            c.append(f"extern void {cls}{fn}(void);")
        cpp.append("};")
    return "\n".join(cpp + ["#else"] + c + ["#endif", ""])


def seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


def run_seed(seed, tus, base, sizes, jobs, scale=1):
    work = OUT / f"work{seed}"
    work.mkdir(parents=True, exist_ok=True)
    path = OUT / f"entropy{seed}.h"
    path.write_text(header(seed, scale))
    os.environ["FASTCMP_EXTRA"] = "/FI" + "Z:" + str(path.resolve()).replace("/", "\\")
    results, failed = {}, []
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        for src, res, error, _ in pool.map(lambda s: M.check_tu(s, base, sizes, work), tus):
            if error:
                failed.append(f"{src.name}: {error.splitlines()[0] if error else ''}")
                continue
            for addr, r in res.items():
                results[hex(addr)] = dict(x=r.get("x", False), s=round(r.get("s", 0.0), 6),
                                          fz=round(r.get("fz", 0.0), 6))
    for obj in work.iterdir():
        obj.unlink()
    work.rmdir()
    (OUT / f"seed{seed}.json").write_text(json.dumps(dict(seed=seed, scale=scale, failed=failed, functions=results)))
    return failed


def report(top):
    base = json.loads(M.BASE.read_text())
    _, sizes = F.load_meta()
    runs = [json.loads(p.read_text()) for p in sorted(OUT.glob("seed*.json"))]
    if not runs:
        sys.exit("entropy: no seeds run yet (scripts/entropy.py run)")
    n = len(runs)
    total = sum(sizes.get(int(a, 16), 0) for a in base)
    exact_bytes = best_bytes = 0
    fragile, recoverable = [], []
    for a, b in base.items():
        size = sizes.get(int(a, 16), 0)
        hits = sum(1 for r in runs if r["functions"].get(a, {}).get("x"))
        seen = sum(1 for r in runs if a in r["functions"])
        if b["x"]:
            exact_bytes += size
            best_bytes += size
            if hits < seen:
                fragile.append((seen - hits, size, a, b["n"], b["f"], seen))
        elif hits:
            best_bytes += size
            recoverable.append((hits, size, a, b["n"], b["f"], seen))
    exact_count = sum(1 for b in base.values() if b["x"])
    lines = [
        f"{n} seeds: {', '.join(str(r['seed']) for r in sorted(runs, key=lambda r: r['seed']))}",
        f"exact in the normal build: {exact_count} functions, {100 * exact_bytes / total:.2f}% of function bytes",
        f"best of normal build and seeds: {exact_count + len(recoverable)} functions, "
        f"{100 * best_bytes / total:.2f}% of function bytes",
        f"fragile (exact, lost under some seed): {len(fragile)}",
        f"recoverable (not exact, exact under some seed): {len(recoverable)}",
    ]
    failed = sorted({f for r in runs for f in r["failed"]})
    if failed:
        lines.append("compile failures: " + "; ".join(failed))
    lines.append("\n## fragile: seeds that lose it / seeds, bytes, function")
    for lost, size, a, name, f, seen in sorted(fragile, key=lambda r: (-r[0], -r[1]))[:top]:
        lines.append(f"  {lost:3}/{seen:<3} {size:6}  {a:10} {f:24} {name}")
    lines.append("\n## recoverable: seeds that make it exact / seeds, bytes, function")
    for hits, size, a, name, f, seen in sorted(recoverable, key=lambda r: (-r[1], -r[0]))[:top]:
        best = max((r for r in runs if r["functions"].get(a, {}).get("x")), key=lambda r: r["seed"])
        lines.append(f"  {hits:3}/{seen:<3} {size:6}  {a:10} {f:24} {name}  (e.g. seed {best['seed']})")
    text = "\n".join(lines) + "\n"
    (OUT / "report.txt").write_text(text)
    print(text, end="")
    (OUT / "fragile.json").write_text(json.dumps({a: lost / seen for lost, _, a, _, _, seen in fragile}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("header")
    h.add_argument("seed", type=int)
    h.add_argument("--scale", type=int, default=1)
    r = sub.add_parser("run")
    r.add_argument("--seeds", default="0-29")
    r.add_argument("--tu", action="append", help="only these TUs (default: all)")
    r.add_argument("--scale", type=int, default=1,
                   help="multiply isledecomp's header size (1: up to 10 classes of 10 functions)")
    r.add_argument("--output", type=Path, help="results directory (default build/entropy)")
    r.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 4)
    r.add_argument("--top", type=int, default=60)
    p = sub.add_parser("report")
    p.add_argument("--top", type=int, default=60)
    p.add_argument("--output", type=Path, help="results directory (default build/entropy)")
    args = ap.parse_args()
    global OUT
    if getattr(args, "output", None):
        OUT = args.output.resolve()
    if args.cmd == "header":
        print(header(args.seed, args.scale), end="")
        return 0
    if args.cmd == "report":
        return report(args.top)
    OUT.mkdir(parents=True, exist_ok=True)
    base = json.loads(M.BASE.read_text())
    _, sizes = F.load_meta()
    tus = [M.resolve_tu(t) for t in args.tu] if args.tu else sorted(M.SRC.glob("*.cpp"))
    F.symmap_for(str(tus[0]))  # populate caches before threads race on them
    for seed in seeds(args.seeds):
        t0 = time.time()
        failed = run_seed(seed, tus, base, sizes, args.jobs, args.scale)
        print(f"seed {seed}: {time.time() - t0:.0f}s" + (f", {len(failed)} TUs failed" if failed else ""), flush=True)
    return report(args.top)


if __name__ == "__main__":
    sys.exit(main())
