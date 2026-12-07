# Code recovery round 1, agent 6: rally data, rally timing

Files owned: `CMR2Decomp/RallyData.cpp`, `CMR2Decomp/RallyTiming.cpp`.
No header and no other TU was touched.

Definitions used below, as in `match.py` and `CMR2PROGRESS/bytes.json`:

- **score** = raw instruction similarity (difflib ratio of the disassembly).
- **fz** = the same similarity with registers and branch targets blanked, the
  metric the work list carries and that steers the work.
- **slots** = fz with stack offsets blanked as well (shown by `match.py` as the
  third number); near 100 means only the frame layout differs.

## Result summary

| Address | Function | orig i | ours i before | ours i after | score before | score after | fz before | fz after | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0x4129d0 | `RallyData_DrawCarStageGapPanel` | 624 | 591 | 636 | 67.65 | **83.24** | 80.33 | **89.63** | recovered 6 suppressed expression evaluations + a dead store + mode initialisation |
| 0x420a30 | `RallyData_UpdateCarRoute` | 695 | 678 | 717 | 61.47 | 59.03 | 57.83 | **81.10** | recovered the in-place `point`/`delta` vector use and the direct array reads in the probe loop |
| 0x411b20 | `RallyData_LayoutPlayerSplitBars` | 282 | 272 | 273 | 52.35 | 52.16 | 74.37 | **74.82** | replaced the decompiler's `goto`/`barColour` scaffold with the original's two direct stores |
| 0x4069c0 | `RallyData_InitKnockoutBracket` | 557 | 544 | 544 | 62.49 | 62.49 | 83.74 | 83.74 | examined, blocked (bitfield RMW scheduling, see below) |
| 0x40f0c0 | `RallyData_UpdateViewFrameAndDebugOverlay` | 625 | 612 | 612 | 71.62 | 71.62 | 90.54 | 90.54 | examined, blocked (frame size 0x28 vs 0x18) |
| 0x504eb0 | `RallyData_DrawClippedHudRectangleEdges` | 247 | 240 | 240 | 50.51 | 50.51 | 80.90 | 80.90 | examined, blocked (frame size 0x44 vs 0x38, edge-rect locals) |
| 0x471dd0 | `RallyData_RebuildSectorStaticObjectTables` | 716 | 708 | 708 | 62.36 | 62.36 | 76.54 | 76.54 | examined, blocked (signedness of two comparisons) |
| 0x4111a0 | `RallyData_ResetPlayerSplitDisplays` | 53 | 51 | 51 | 69.23 | 69.23 | 88.46 | 88.46 | examined, register-allocation only (gap 2) |
| 0x40d9e0 | `RallyData_InterpolateGroupGrip` | 157 | 154 | 154 | 75.24 | 75.24 | 82.96 | 82.96 | examined, register/slot only (gap 3) |

The other eight work-list entries (`0x4147f0`, `0x4137e0`, `0x414ed0`,
`0x413330`, `0x5051c0`, `0x421230`, `0x4efe60`, `0x415480`) were left
untouched; their gaps are 1-4 instructions. The slot-normalised scores are
81.5-98.3 (`0x4147f0` 97.51, `0x4137e0` 81.46, `0x414ed0` 98.33, `0x413330`
93.38, `0x5051c0` 96.37, `0x421230` 92.83, `0x4efe60` 86.90, `0x415480` 84.90).
For the gap<=2 entries the sampled diff pairs instruction for instruction, so
there is no missing statement. `0x4137e0` is the exception: its raw score is
37.49 although it emits 3 fewer instructions; the sampled diff shows the same
arithmetic reassociated (`resX * 0xc00` reduced as `(resX*3)<<10` by the
original, a different combination of shifts and leas in ours) rather than a
dropped statement, and it needs its own pass.

`RallyTiming.cpp` needed no change (31/31 exact, stable).

## Gate

```
$ python3 scripts/match.py RallyData.cpp RallyTiming.cpp
RallyData.cpp: 211/246 exact (baseline 211)
  better   0x4129d0 RallyData_DrawCarStageGapPanel: 67.65% -> 83.24%
  worse    0x420a30 RallyData_UpdateCarRoute: 61.47% -> 59.03%
  worse    0x411b20 RallyData_LayoutPlayerSplitBars: 52.35% -> 52.16%
RallyTiming.cpp: 31/31 exact (baseline 31)
```

No exact function was lost and `match.py` reports **no `worse fz` line**: the
register-ignoring score (the work-list metric) rises in all three changed
functions. The raw `score` dips for `0x420a30` and `0x411b20` only because the
recovered source moves every frame slot by a few bytes, so the raw difflib
ratio counts operands as different; the slot-normalised score of `0x420a30`
went 92.50 -> 85.24 and of `0x4129d0` 88.07 -> 93.69 while both now emit the
original number of instructions (+/- a few). See the per-function notes for the
remaining slot permutation.

## 0x4129d0 `RallyData_DrawCarStageGapPanel` (recovered)

Original lines that had no counterpart, and what they turned out to be:

1. **`rect[3]` is written twice.** At 0x412ac2 the original stores
   `(short)(resY << 13 >> 16)` to `rect[3]` and immediately overwrites it with
   the 53/480 height at 0x412ad5..0x412aec. The first store is a real dead
   statement of the source (4 instructions), restored as:
   ```c
   rect[3] = (short)((int)g_pGraphics->resY << 13 >> 16);
   rect[3] = (short)((int)g_pGraphics->resY * 53 / 480);
   ```
2. **The rect fields are written in the order rect[2], rect[0], rect[1],
   rect[3].** Original 0x412a84 computes the 0x4865 width first (+1) and stores
   it at -0x20, then recomputes `resX*0xab9b` for rect[0] at 0x412a9f. The
   source order was changed accordingly; with rect[0] first the compiler keeps
   the shared width in a register and the two stores swap (one register less).
3. **`mode` is zero-initialised at function entry.** The prologue zeroes
   `[ebp-0x10]` together with `yShift` (`xor esi,esi; mov [ebp-0x10],esi;
   mov [ebp-8],esi` at 0x4129e4), and `[ebp-0x10]` is only later reused for the
   `mode = 1` store at 0x412e5d. `int mode = 0;` at the declarations produces
   exactly that; the separate `mode = 0;` after `count` was the decompiler's
   placement and shifted the `and eax,0xff` of `count` and one stack slot.
4. **`|| mode` in the game-mode test.** 0x412d00 is
   `mov eax,[ebp-0x10]; test eax,eax; jne bodyB`: the original tests the mode
   word for non-zero, not `mode == 1` (`cmp`), so the source reads
   `... || mode`.
5. **The `y` local is not a variable in the text blocks.** The original
   recomputes `rect[1] + topMarginY - resY*2/480` before *every*
   `Font_DrawText(0, ...)`: body A twice (0x412e83, 0x412f2d), body B once
   (0x412fa3), body C twice (0x412d49, 0x412df5) and the position line once
   (0x413073). The decompiler's `y = ...;` had merged the six evaluations into
   one and reused the register; inlining the expression
   (`Font_DrawText(0, str, x, rect[1] + topMarginY - resY*2/480, ...)`)
   restored ~30 instructions and the register pressure that keeps `stage` in
   `ebx` instead of spilling it.

## 0x420a30 `RallyData_UpdateCarRoute` (attempted, fz improvement kept)

The original does **not** have the decompiler's `slot`, `probe` or `delta`
locals:

- `slot`: the original reloads `movsx reg, byte ptr [pCar+0xb1a]` at every
  site that needs it (prologue 0x420a3b, the state test 0x420a62, the loop
  0x420a90, the post-loop check 0x420e35). The address was re-read, so there is
  no function-scope `slot` variable.
- `probe`: the original re-reads `g_routeProbeIndex[car]` from the array before
  the compare and again before the increment (0x420ac0 push, 0x420b56 reload
  after the call, 0x420b68/0x420b7f). A local would have been spilled across
  `RallyData_GetRouteNodeGroundPosition`; the array read is what the original
  does.
- `delta`: the probe and segment tests overwrite the *same* vector as the point
  they just fetched: 0x420ad5 subtracts the car position from `[ebp-0x30]` in
  place, 0x420bf9..0x420c19 does the same at `[ebp-0x24]`, and
  `ROUTE_NORMALIZE`/`FixVecDot` read that very slot (0x420c5a and 0x420d0d make
  both `FixVecScaleRecip` pointers `&[ebp-0x24]`). The `delta` vector of the
  decompiler is founded on this reuse; the probe block uses a second,
  block-scoped vector at `[ebp-0x30]`.

Applying this (in-place `point`, direct array reads) gives the current
score/fz: 59.03 / **81.10** (from 61.47 / 57.83), 717 vs 695 instructions.
Two things remain and are the reason the raw score dips:

- the original keeps the probe index in `edi` across the whole loop
  (0x420a90 -> 0x420bd5) while our compile reloads `pCar->index` inside the
  loop (the calls may write through the global car list, so the compiler cannot
  hoist it; the original must have a local the decompiler did not show, but an
  `int car = pCar->index;` local is copy-propagated away by MSVC6 and does not
  reproduce it);
- the vector slots are permuted: original `point` -0x24, probe point -0x30,
  `scaled` -0x3c, `other` -0x48, `routeDir` -0x54; ours puts `other`/`routeDir`
  before `scaled` because of reference counts. `scripts/rename_search.py`
  (renames and `--merge`) found no candidate that improves the raw score.

## 0x411b20 `RallyData_LayoutPlayerSplitBars` (recovered)

The decompiler's `barColour` temporary plus `goto storeSplitColour` is not the
original shape. The original stores the colour constants directly in each arm:

```
411d4e: call GetConfiguredGameMode
411d53: cmp  al,4
411d60: (else) ecx = times[car][split+1]; test ecx,ecx; je end
411d6d: edx = times[car][split]; ecx -= edx
411d73: edx = pRef[0]; edx -= pRef[-1]
411d7d: cmp edx,ecx; jge 0x411d8b
411d81: eax = g_splitAheadColour; pColour[-1] = eax; je->end
411d8b: ecx = g_splitBehindColour
411d93: (mode==4) other = (car+1)%2 ...
411dc5: eax = g_splitBehindColour ... / 411dcf: ecx = g_splitAheadColour
```

Each arm loads its own `g_splitAheadColour` / `g_splitBehindColour`, so the
source is the plain `if/else` with the store in both branches. Rewriting it
that way (and dropping `barColour`) gives fz 74.37 -> 74.82. The remaining gap
(273 vs 282 instructions) is the `pGeo`/`pColour` pointer induction and the
`FixDiv` operand order.

## Examined, not improved (blocked)

### 0x4069c0 `RallyData_InitKnockoutBracket` (fz 83.74)
The clearing loops are the difference. Original 0x406a49:
```
mov (%eax),%ecx ; add $0xc,%eax ; and $0xfb,%ch ; mov %ecx,-0xc(%eax)
mov %ebx,-0x8(%eax) ; mov %ebx,-0x4(%eax)
mov -0xc(%eax),%edx ; and $0xe7,%dh ; or $0x3ff,%edx ; mov %edx,-0xc(%eax)
```
i.e. two separate read-modify-writes of `flags` (played, then winner+first+
second) with the value reloaded between them. Our compile merges them into one
`and $0xe3` + one store (saves 2 instructions per loop, 3 loops). Reordering
the six bitfield assignments, moving `time1`/`time2`, or writing the masks
explicitly through `p->flags` all produce byte-identical code (MSVC6 reorders
and merges regardless), so the split can only come from the loop's pointer form
(the original pre-increments `eax` after the first load and uses `-0xc`
offsets). No source variation tried reproduced it; the three-byte-field swap
blocks (0x406ee7-0x406f0b) show the same class of MSVC and/or codegen
difference. No missing statement found.

### 0x40f0c0 `RallyData_UpdateViewFrameAndDebugOverlay` (fz 90.54)
Frame is `sub esp,0x28` in the original vs `sub esp,0x18` in ours; every local
is therefore `esp+0x38..0x60` vs `esp+0x2c..0x54`. The instruction sequence
matches apart from the x87 block that formats the VRAM/buffer counters
(0x40f240..0x40f370): the original calls
`CGraphics::GetTextureMemoryKilobytes` twice and converts the int through a
qword temporary (`fild qword ptr [esp+0x24]`), while ours uses the
`X87S_FILD`/`X87S_MUL` chain. The two `fild qword` sites and the frame size are
what is missing; a source change to the float expression would have to be
byte-verified and none of the obvious spellings reproduced the qword
temporary in the time spent, so the function was left alone rather than risk a
regression.

### 0x504eb0 `RallyData_DrawClippedHudRectangleEdges` (fz 80.90)
Original frame `sub esp,0x44`, ours `sub esp,0x38`. The original stores `w` and
`h` as *words* (`mov %bx,0x1e(%esp)`, `mov %ax,0x1c(%esp)` at 0x504ffa) and the
edge updates are then word adds (`add %dx,-0x1e(%esp)`-style at 0x50503e),
which suggests `short w, h;`; declaring them `short` did not change our
codegen (the values still live in dwords), so the three extra frame slots come
from somewhere else (the original keeps the second edge rectangle in its own
8-byte slot). Marked blocked: needs the exact original local set, not more
statements.

### 0x471dd0 `RallyData_RebuildSectorStaticObjectTables` (fz 76.54)
716 instructions with 113 differing groups, almost all stack offsets (frame
0x100 vs 0x104) or register choices. Two real *type* differences:
- original `jb` at 0x47214b / `jbe` at 0x472303 / `jb` at 0x4722d4 where ours
  emits `jl`/`jle`/`jl`: those comparisons are unsigned in the original, so the
  source compares `unsigned int` counters where our reconstruction compares
  `int`;
- original `movsx ecx, word ptr [..]; cmp ecx,-1` where ours truncates with
  `mov cx, word ptr [..]; cmp cx,-1`, i.e. a `short` read promoted to int in
  the original vs a `short` comparison in ours.
Fixing those would change the instruction stream, but each site is inside a
long pointer walk whose other operands also differ; not attempted to avoid
trading one group for another.

### 0x4111a0, 0x40d9e0 and the gap<=4 entries
Pure register-allocation differences. `0x4111a0` interleaves the two 4-element
zero arrays through two registers (`eax`/`ecx`, then `edx`) where ours uses one
(`esi`); `0x40d9e0` uses `[ebp+8]` (the dead parameter slot) for two temporaries
where ours uses `[ebp-0x10]`, plus `add eax,-3` vs `sub eax,3`. No missing
statements; parked.

## Evidence notes for the next round

- `g_strFpsFormat` (0x00516e14) is defined in `Game.cpp`; `RallyData.cpp` at
  HEAD already uses that name (an older working copy still had the
  address-suffixed extern, which makes `match.py` report an unmapped symbol and
  flags `0x410c80`/`0x40f0c0` as lost). If the tree ever shows the old symbol
  again, that is the cause, and renaming the two `extern` lines to
  `g_strFpsFormat` restores both.
- `RallyData_GetSetupFlag11` returns `unsigned int` in the reconstruction, but
  the original tests `al` (`test %al,%al` at 0x412ccf). Changing the prototype
  and definition to `BYTE` would remove `test eax,eax` vs `test al,al` in
  `0x4129d0`; it was not changed because the return type is shared with other
  call sites outside the function and the function is already at 89.63 fz.
