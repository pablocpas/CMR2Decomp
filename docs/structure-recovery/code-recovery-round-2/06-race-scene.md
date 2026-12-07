# Round 2, agent 6: `Race.cpp`, `NetRace.cpp`, `RallyData.cpp`, `SceneNode.cpp`

Files owned: `CMR2Decomp/Race.cpp`, `RallyData.cpp` (edited). `NetRace.cpp` and
`SceneNode.cpp` are byte-identical to HEAD: every variant tried there was
measured and reverted (recorded below). No header change and no other TU was
touched.

Gate (end of round):

```
$ python3 scripts/match.py Race.cpp NetRace.cpp RallyData.cpp SceneNode.cpp
Race.cpp: 95/108 exact (baseline 95)
  better   0x417090 Race_UpdateCarRouteAndWrongWayState: 77.64% -> 79.88%
NetRace.cpp: 40/42 exact (baseline 40)
RallyData.cpp: 211/246 exact (baseline 211)
  better   0x4069c0 RallyData_InitKnockoutBracket: 62.49% -> 64.50%
  better   0x40f0c0 RallyData_UpdateViewFrameAndDebugOverlay: 71.62% -> 71.68%
SceneNode.cpp: 52/62 exact (baseline 52)
```

No exact function was lost and `match.py` reports no `worse`/`worse fz` line.

## Result table

| addr | function | orig/ours i before | orig/ours i after | score before -> after | fz before -> after | outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 0x4177d0 | `Race_DrawPlayerCallSlots` | 557 / 530 | 557 / 530 | 66.42 | 89.79 | examined, blocked (register knot, see below) |
| 0x417090 | `Race_UpdateCarRouteAndWrongWayState` | 337 / 325 | 337 / **324** | 77.64 -> **79.88** | 90.63 -> **91.98** (slots 94.26 -> 95.61) | **recovered**: tail compaction is indexed, not through `pRec` |
| 0x4069c0 | `RallyData_InitKnockoutBracket` | 557 / 544 | 557 / **553** | 62.49 -> **64.50** | 83.74 -> **87.39** | **recovered**: the three bracket clears are indexed `for` loops |
| 0x40f0c0 | `RallyData_UpdateViewFrameAndDebugOverlay` | 625 / 612 | 625 / **611** | 71.62 -> **71.68** | 90.54 -> **90.61** | small win: the masked view is computed after the first `if`, not at entry |
| 0x4b5770 | `Scene_ProjectCasterIntoLightZone` | 470 / 456 | 470 / 456 | 44.71 | 61.99 (slots 89.42) | examined, blocked (one 12-byte local group missing) |

## 0x417090 `Race_UpdateCarRouteAndWrongWayState` — recovered (+2.24 score, +1.35 fz)

Round 1 had already restored the two in-source `Race_QueuePlayerCallout` calls
and the redundant secondary-call-id test. The remaining +12 instructions were
the **tail compaction**:

```c
-    if ((BYTE)g_raceCallRecords[player * 5].flags == 0) {
-        pRec = &g_raceCallRecords[player * 5];
-        for (i = 0; i < 4; i++)
-            pRec[i] = pRec[i + 1];
-        pRec[4].flags &= 0xfffffc00;
-        pRec[4].primaryCallId = 0;
-        pRec[4].secondaryCallId = 0;
-    }
+    if ((BYTE)g_raceCallRecords[player * 5].flags == 0) {
+        for (i = 0; i < 4; i++)
+            g_raceCallRecords[player * 5 + i] = g_raceCallRecords[player * 5 + i + 1];
+        g_raceCallRecords[player * 5 + 4].flags &= 0xfffffc00;
+        g_raceCallRecords[player * 5 + 4].primaryCallId = 0;
+        g_raceCallRecords[player * 5 + 4].secondaryCallId = 0;
+    }
```

Evidence — the original never materialises the record address; it keeps the
`player * 5` record offset in `esi` and adds the array base to every memory
operand:

```
0041747c  lea eax, [esi + 0x5371d0]   ; &g_raceCallRecords[player*5]
00417482  mov edx, 4                  ; countdown 4
00417487  lea ecx, [eax + 0xc]        ; &record[1]
0041748a  dec edx
0041748b  mov edi, ecx
0041748d  mov ebx, [edi]              ; 3-dword struct copy
0041748f  mov [eax], ebx
00417491  mov ebx, [edi + 4]
00417494  mov [eax + 4], ebx
00417497  mov edi, [edi + 8]
0041749a  mov [eax + 8], edi
0041749d  mov eax, ecx                ; source walks forward
0041749f  jne 0x417487
004174a1  mov eax, [esi + 0x537208]   ; record[4].flags, still via esi
004174a7  and eax, 0xfffffc00
004174ac  mov [esi + 0x537208], eax
004174b2  xor eax, eax
004174b4  mov [esi + 0x537200], eax   ; record[4].primaryCallId
004174ba  mov [esi + 0x537204], eax   ; record[4].secondaryCallId
```

With `pRec` the compiler materialises the base pointer once (`lea edx,[esi+0x5371d0]`
then `mov esi,4`, copies through `edx`/`eax`) and addresses the trailer as
`[edx+0x38]` / `[edx+0x30]` / `[edx+0x34]`. Indexing the array at every use
reproduces the original's `[esi+0x5371d0]`/`[esi+0x537208]` block byte for byte
(the loop head, the `mov edx,4` / `dec edx`, the 3-dword copy and the
`and 0xfffffc00` trailer all match now).

What is left (fz 91.98, slots 95.61) is allocation only:

* `[ebp-4]` / `[ebp+8]` are swapped: the original keeps the CSE'd
  `&g_playerCalloutNode[player]` in the dead **parameter** slot (`[ebp+8]`, 7
  references) and `best` in `[ebp-4]` (4 references); we get the opposite even
  though the reference counts are the same (round 1 saw the same, and an
  explicit `int *pNode` does not change it).
* `prev` is a register in our build and a memory variable in the original
  (`mov edx,[ebp-8]` / `inc ecx` / `mov [ebp-8],ecx` at 0x4173db-0x4173e2),
  which is the reason `best` is spilled in ours.
* The four `(flags - 1 ^ flags) & 0xff ^ flags` updates are cross-jumped into
  **one** copy by our build; the original has two copies (0x417430 with `ecx`,
  0x41745f with `edx`) and a `jmp` into the second. Round 1 could not produce
  the split either; the copies are register-identical, so it is MSVC's
  block layout, not a missing statement.

## 0x4069c0 `RallyData_InitKnockoutBracket` — recovered (+2.01 score, +3.65 fz)

The three bracket clears were written as pointer walks (`p = g_knockout.round1;
do { p->... ; p++; } while (p < &g_knockout.round1[8])`). The original uses
**indexed `for` loops on the global**, which is what makes the two separate
flag read-modify-writes appear:

```c
-    p = g_knockout.round1;
-    do {
-        p->bits.played = 0;
-        p->time1 = 0;
-        p->time2 = 0;
-        p->bits.winner = 0;
-        p->bits.first = 31;
-        p->bits.second = 31;
-        p++;
-    } while ((INT_PTR)p < (INT_PTR)&g_knockout.round1[8]);
+    for (i = 0; i < 8; i++) {
+        g_knockout.round1[i].bits.played = 0;
+        g_knockout.round1[i].time1 = 0;
+        g_knockout.round1[i].time2 = 0;
+        g_knockout.round1[i].bits.winner = 0;
+        g_knockout.round1[i].bits.first = 31;
+        g_knockout.round1[i].bits.second = 31;
+    }
```
(same for `quarters`/4 and `semis`/2).

Evidence — the original loop body (0x406a49-0x406a6e), now reproduced exactly
(register choice aside):

```
00406a70  mov eax, 0x52f2dc        ; base as an immediate, then biased by +0xc
00406a75  mov ecx, [eax]           ; flags
00406a77  add eax, 0xc             ; increment hoisted to the top of the body
00406a7a  and ch, 0xfb             ; played = 0
00406a7d  mov [eax - 0xc], ecx
00406a80  mov [eax - 8], ebx       ; time1 = 0
00406a83  mov [eax - 4], ebx       ; time2 = 0
00406a86  mov ecx, [eax - 0xc]     ; ** reload: the pointer stores may alias **
00406a89  and ch, 0xe7             ; winner = 0
00406a8c  or ecx, 0x3ff            ; first = second = 31
00406a92  cmp eax, 0x52f30c
00406a97  mov [eax - 0xc], ecx
00406a9a  jl 0x406a75
```

The reload (`and ch,0xfb` … reload … `and dh,0xe7`) is the round-1 blocker: with
a pointer variable our compiler proved the `+4`/`+8` stores cannot alias the
`+0` word and merged both masks into one `and dh,0xe3`. With the *indexed* form
(the biased `[eax-0xc]`/`[eax-8]`/`[eax-4]` addressing the original uses) the
compiler stops proving it and emits the two read-modify-writes and the reload,
which is exactly the +3/+9 instructions of the true gap. The three loops now
differ from the original only in `esi` vs `ebx` for the zero constant.

The single-record clear (0x406ac8) stays merged in the original too
(`mov eax,[0x52f2b8]` … `and ah,0xfb` … `and ah,0xe7` … one store), and our
build matches it.

What is left (fz 87.39): the original keeps `aiIndex` in a **byte slot**
(`mov byte [esp+0xf],bl`, `mov cl,[esp+0xf]`, `mov [esp+0x17],cl` around the
`RallyData_ResetDriverRecordCategory` call) because `ebx` is the constant-zero
register (`xor ebx,ebx`, reused for the `time1`/`time2` stores). Our build uses
`esi` for the constant zero and keeps `aiIndex` in `bl`, so the two swap
everywhere in the four `rand()` blocks. `matches` and the loop index are also
memory variables in the original and `ebp`/`[esp+0x18]` here.

## 0x40f0c0 `RallyData_UpdateViewFrameAndDebugOverlay` — small win

The decompiler had hoisted the masked view into the declaration
(`int maskedView = param2 & 0xff;`). The original computes it **after** the
first `if` block, and keeps the raw view (`ebx`) alive for the second
`(BYTE)view == 0` test at 0x40f162 (`test bl,bl`):

```
0040f0c4  mov ebx, [esp + 0x34]    ; view = param2
0040f0ca  test bl, bl              ; if ((BYTE)view == 0)
0040f0fa  push ebp
0040f0fb  mov ebp, ebx             ; masked = view
0040f0fd  and ebp, 0xff
...
0040f162  test bl, bl              ; view still raw in ebx
```

Moving the assignment after the block (`int maskedView;` + `maskedView = param2 &
0xff;` before `pOrder = Car_GetOrder();`) reproduces `test bl,bl` at the top and
the late `and`. Score 71.62 -> 71.68, fz 90.54 -> 90.61, 612 -> 611
instructions.

What is left (fz 90.61, slots 94.34, frame 0x18 vs 0x28): the original masks
into `ebp` (a second callee-saved register) while our build masks `ebx` in
place, because MSVC coalesces `(BYTE)view` with `maskedView` across the ~10
calls and therefore does not need the second register. The 0x10-byte frame
difference is the VRAM/buffer block: the original spills the two computed
floats (`fstp dword [esp+0x30]`, `fstp dword [esp+0x2c]`) and reloads them for
the `(double)` `sprintf` arguments, while our build keeps both x87 values on
the FPU stack until the two `fstp qword [esp]` argument pushes. The `fild qword`
unsigned-to-double conversion round 1 asked about is already correct in both
(`fild qword` + `fmul dword [0x5112f8]` + `fstp dword`).

## 0x4177d0 `Race_DrawPlayerCallSlots` — blocked (fz 89.79 unchanged)

The true gap (+27) is one knot: our build keeps `player` in `edi` (reloaded at
the top of every loop iteration) and spills `extra` to `[ebp-0x30]`, while the
original keeps `extra` in `edi`, `player` in `ebx`, and — because `player` is
live in `ebx` at the first `StageUI_GetRaceEndEventCount() + player` — produces
`mov ebx,[ebp+8]; add al,bl` there and `push ebx` for the loop's
`g_raceWrongWayFlags[player]` / `InRaceMenu_IsPlayerEditingCarSetup(player)`.
Our build folds `add al, byte ptr [ebp+8]` and reloads `player` into `edi`.

That is a consequence of the one folding difference round 1 reported and I could
not break: the original stores `iVar = 0` on the H2H == 0 path
(0x41796f `mov [ebp-0x30],edi`) and then tests it (0x417972 `cmp [ebp-0x30],edi`),
while our compiler proves the value and jump-threads the `je` straight into the
`if (iVar == 0)` body (0x417963). Because `iVar` then has no live value on that
path, `[ebp-0x30]` is free for `extra` and `edi` for `player`.

Experiments (all reverted, numbers are `score`/`fz` on the whole function):

| experiment | before | after |
| --- | --- | --- |
| two `Race_DecodeCallSlotIcon` calls in `if/else` instead of the ternary (the original duplicates the whole 5-push argument setup) | 66.42 / 89.79 | 51.18 / 74.68 — MSVC cross-jumps the two calls back into one setup *and* hoists `player` into `ebx`, which rewrites `StageUI_DrawStageGrid(1, …)` as `push ebx` and shrinks the frame to 0x78 |
| rect writes in the original's emitted order (w(M), w(S), h(M), y(M), y(S), h(S)) and drop the dead `rectMain.x = rectIcon.x` | 66.42 / 89.79 | 64.27 / 89.20 |
| `(rectSecond.w + rectMain.w) / 2` (or `((short)r + …)`) for `rectMain.x`: this *does* produce the original's `movsx eax,cx / movsx edx,si` pair (0x417ce4) and nothing else changes except the register picks | 66.42 / 89.79 | 65.99 / **89.89** |

The last variant is the only one that raises fz (+0.10) but it costs 0.43 raw
score and needs `r` in `cx`/`rectMain.w` in `si`; per the gate it was reverted.
If the lead wants the `movsx` pair at the cost of the raw score, the one-line
change is
`rectMain.x = (short)((((int)g_pGraphics->resX << 15) >> 16) - (rectSecond.w + (int)rectMain.w) / 2 + xOff);`
in the `hasSecondaryIcon` arm.

## 0x4b5770 `Scene_ProjectCasterIntoLightZone` — blocked (fz 61.99 unchanged)

Round 1 recovered the statement order of the projected/axis floats. The true
gap (+14) is the frame: **0xac vs 0x90**, i.e. exactly one 12-byte float[3]
group plus four bytes. Mapping the original's frame gives

```
0x10,0x14,0x18,0x1c  minW=10, maxW=-10, minZ=10, maxZ=-10
0x20 spanZ   0x24 projScaleX   0x28 projScaleY   0x2c maxX
0x30 minX    0x34 spanW        0x38 maxY         0x3c minY
0x48 pos[3]      0x54 delta[3]     0x60 axis[3]     0x6c plane[3]
0x78 projY[3]    0x84 projX[3]     0x90 origin[3]   0x9c dx/dy/dz group
0xa8 ray[3]      0xb4 depth
```

so the original has **nine** contiguous 0xc-aligned float groups; our source has
eight (`origin, pos, delta, axis, plane, projX, projY, ray`) plus the scalars
`dx, dy, dz`, and our compiler packs `dx`/`dy`/`dz`/`depth` into the scalar
slots that are dead by then (frame = 12 scalars + 8 groups = 0x90 exactly). The
original's `t`/`qx`/`qy`/`qz` never get slots (they stay on the x87 stack:
0x4b5c3d-0x4b5c94), so the 0x9c group is genuinely `dx/dy/dz`.

Experiments (all reverted):

| experiment | before | after |
| --- | --- | --- |
| extra `float scaled[3]` for the `t * axis` values (9 groups, delta left alone) | 44.71 / 61.99 | 37.58 / 53.56 |
| `float d[3]` for `dx/dy/dz` | 44.71 / 61.99 | 38.44 / 56.37 |
| `dx`…`depth` declared inside the vertex-loop block | 44.71 / 61.99 | byte-identical |

The slot-normalised score is already 89.42, so the layout is right and the raw
score is dominated by x87 operand order (`fsub st(2)`, `fld st(1)` chains) that
follows the expression groupings; a source change that moves a float off the
FPU stack changes the whole block, as the two experiments show.

## Notes for the lead

* `Race_UpdateCarRouteAndWrongWayState`'s `RaceCallRecord *pRec` local was
  removed (unused after the rewrite); no codegen change.
* `RallyData_InitKnockoutBracket`: the original's `int matches` is **not**
  initialised to 0 (the prologue stores only `aiIndex`, and each switch case
  stores its own immediate; modes 0 and 5-7 would read an uninitialised slot).
  Removing `= 0` from our declaration raises the raw score 64.50 -> 66.78 but
  drops fz 87.39 -> 86.47 (it also makes MSVC keep `ebp` live across the whole
  function), so it was reverted per the fuzzy gate; it is worth revisiting only
  together with the `aiIndex`-in-a-slot / `ebx`-is-zero reconstruction.
* `SceneNode.cpp` and `NetRace.cpp` are untouched, so the SceneNode report from
  round 1 (agent 10) still applies to the other entries of those TUs.
