# Code recovery round 1 — `StageObjects.cpp` (agent 2)

TU: `CMR2Decomp/StageObjects.cpp` (exclusive). Work list:
`docs/structure-recovery/code-recovery-round-1/worklist.tsv`, 49 non-exact
functions with a positive `gap`, 190 instructions in that table.

## Result

    python3 scripts/match.py StageObjects.cpp
    StageObjects.cpp: 252/354 exact (baseline 251)
      EXACT    0x463070 StageLights_UpdateDirection: 71.82% -> exact
      better   0x484310 CarPart_IntegrateDetachedMotion: 85.71% -> 88.14%

| address | function | orig i | ours i before | ours i after | score before | score after | fz before | fz after | stack slots ignored |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0x463070 | StageLights_UpdateDirection | 202 | 199 | 202 | 71.82 | **exact** | 88.28 | 100.00 | 100.00 |
| 0x484310 | CarPart_IntegrateDetachedMotion | 806 (true, see below) | 814 | 814 | 85.71 | **88.14** | 93.83 | **94.31** | 94.55 → 95.04 |

No exact function was lost and no other function's score or fuzzy score changed
(`match.py` prints no other `better`/`worse` line). 0x484310 keeps the same
instruction count but removes a two-instruction store-order mismatch and a
3-instruction operand home; its byte score and fuzzy score both rise.

## Statements restored

### 0x463070 `StageLights_UpdateDirection` → byte-exact

Two source-level facts were wrong; both are visible in the original's frame.

1. The original works on a **copy** of the rotated vector with the lift applied:

```
0x463092 mov ecx, dword ptr [ebp - 0x20]   ; d.y
0x463095 mov edx, dword ptr [ebp - 0x30]   ; lift
0x463098 mov eax, dword ptr [ebp - 0x24]   ; d.x
0x46309b mov ebx, dword ptr [ebp - 0x1c]   ; d.z
0x46309e mov dword ptr [ebp - 0x14], ecx   ; s.y = d.y      (kept: struct copy)
0x4630a1 add ecx, edx                      ; d.y + lift
0x4630a5 mov dword ptr [ebp - 0x18], eax   ; s.x = d.x
0x4630a8 mov dword ptr [ebp - 0x10], ebx   ; s.z = d.z
0x4630ab mov dword ptr [ebp - 0x14], ecx   ; s.y = d.y + lift
```

`d` lives at `[ebp-0x24..-0x1c]` and a second `FixVector` at `[ebp-0x18..-0x10]`.
The first `s.y = d.y` store is dead but survives because `s` has its address
taken later, which is exactly what a `s = d;` struct copy followed by
`s.y += lift;` produces. The normaliser then works entirely on that copy:
`0x463119 lea eax,[ebp-0x18]` / `0x46311c lea ecx,[ebp-0x18]` — out and source
of `FixVecScaleRecip` are the same vector, i.e. `FixVecScaleRecip(&s, &s, m)`.
The old source had a single vector `d` with `d.y += lift` and
`FixVecScaleRecip(&s, &d, m)`.

2. The three out-parameters of `StageObject_GetStageLightValues` occupy three
**consecutive** slots in the original, `[ebp-0x30]`, `[ebp-0x2c]`, `[ebp-0x28]`,
in the call's own order:

```
0x463081 lea ecx, [ebp - 0x28]
0x463084 lea edx, [ebp - 0x2c]
0x463088 lea eax, [ebp - 0x30]
0x46308b push edx
0x46308c push eax
0x46308d call 0x4928c0
```

Three separate scalars (`int lift; int unused1; int unused2;`) do not produce
that layout; an `int heightShifts[3]` does. The getter itself fills them in the
order old shift, new shift, mode (`0x4928c0`:
`*pOut3 = g_stageHeightShiftMode; *pOut1 = g_stageHeightShiftOld;
*pOut2 = g_stageHeightShiftNew`), and only index 0 lifts the vector.

```c
    FixVector s;
    FixVector d;
    // StageObject_GetStageLightValues fills them in this order: the old height
    // shift, the new one and the shift mode; only the old one lifts the vector.
    int heightShifts[3];
    int m;

    StageObject_GetRotatedStageLightVector(&d);
    StageObject_GetStageLightValues(&heightShifts[0], &heightShifts[1], &heightShifts[2]);
    s = d;
    s.y += heightShifts[0];
    if (FIX_ABS(s.x) > FIX_ABS(s.y) && FIX_ABS(s.x) > FIX_ABS(s.z))
        m = FIX_ABS(s.x);
    else if (FIX_ABS(s.y) > FIX_ABS(s.x) && FIX_ABS(s.y) > FIX_ABS(s.z))
        m = FIX_ABS(s.y);
    else
        m = FIX_ABS(s.z);
    FixVecScaleRecip(&s, &s, m);
```

(The values are identical: `s` is `d` after the lift, and both uses of `d`
in the old body were the lifted vector.)

### 0x484310 `CarPart_IntegrateDetachedMotion` 85.71% → 88.14%

1. The first `FixMul` operand is a **variable**, not the member expression:

```
0x4845f6 mov eax, dword ptr [ebp - 0x34]   ; cross.z
0x4845fb mov dword ptr [ebp - 8], eax      ; <- homed into a temp
0x4845ff mov ecx, dword ptr [0x590c20]
0x484605 mov edx, dword ptr [ecx + 0x178]  ; stiffness.z
0x48460b mov dword ptr [ebp - 0xc], edx    ; <- homed too
0x48460f mov eax, dword ptr [ebp - 8]      ; mov eax, a
0x484612 mov edx, dword ptr [ebp - 0xc]    ; mov edx, b
0x484615 imul edx
```

Inline-asm arguments use a plain variable in place; an argument that is not one
gets a temporary home. The original homes **both** operands, so the first one
was a value in a variable of its own:

```c
            t = cross.z;
            t = -FixMul(t, g_partState->stiffness.z);
```

(`t` is reused by the next two statements, so the value is the same.)

2. In the `type == 8` branch the two stores are in the opposite order to the
`else` branch in our source; the original has the same order in both. Evidence
at the `jge` target of the negative branch:

```
0x484715 mov dword ptr [eax + 0x16c], edi     ; angularVelocity.z = 0
0x48471b mov eax, dword ptr [0x590c20]
0x484720 and byte ptr [eax + 0x150], 0xf7     ; flags &= 0xf7
```

whereas the source had `flags &= 0xf7;` first. Swapping them also lets MSVC
emit the direct `and byte ptr [global], 0xf7` form instead of
`mov cl,[..]; and cl,..; mov [..],cl`.

Residual (not code): `FIX_NORMALIZE_INTO`'s two homes of the same pointer
(`mov [ebp-8],eax / mov [ebp-4],esi / mov ecx,[ebp-4]` where we home once) and
its three `out.x/y/z = 0` stores through the saved pointer where we re-read
`g_partState` each time (macro-level, `FixedPoint.h`, shared with other TUs),
the `lea`/`mov` order of the `FixBasis_Rotate` argument, and the placement of
the `angles[] = 0` stores around the `FixMul`/`FTOI` chain in the function tail.

## Why most of the 49 "gaps" are not missing statements

### 1. The work-list gap is partly a measurement artifact

`fastcmp.compare` reads the original for `max(annotated_size, len(our_body))`
bytes. When our body is longer than the annotated function, the instruction
count of the **next** function is added to the original's total, so `gap`
reports it as missing code. The annotated sizes are in `functions.tsv`.

The clearest demonstration is 0x484310 itself: the work list says
`838 / 814` (gap 24). The function's own 2557 bytes contain **806**
instructions; the remaining 32 belong to the routine at `0x484d10`
(`mov al,[ecx+edx*8+0x590c24]; ret 8` plus 15 alignment nops). After the first
edit our body shrank by 8 bytes and `match.py` reported `834i` for the same,
unchanged original bytes.

True gaps (instructions inside the annotated size) versus the work list, all 49
targets:

| work-list gap sum | true gap sum | over-statement |
| --- | --- | --- |
| 190 | 125 | 65 |

Functions where our body is longer than the original, so the work list
overstates the gap (work-list orig i → true orig i):

| address | function | work list | true | ours |
| --- | --- | --- | --- | --- |
| 0x484310 | CarPart_IntegrateDetachedMotion | 838 | 806 | 814 |
| 0x47e4d0 | Fireworks_Init | 367 | 353 | 354 |
| 0x47f510 | Firework_InterpolateRocketColours | 209 | 190 | 200 |
| 0x48d0f0 | View_BuildTracksideCameraMatrix | 588 | 576 | 579 |
| 0x472cb0 | Knockout_ApplyCarGroundMaterials | 118 | 109 | 114 |
| 0x484e00 | CarDamage_StepClimbingCarRecords | 109 | 103 | 103 |
| 0x486500 | StageObject_InterpolateOrderedMotionRecords | 103 | 102 | 102 |
| 0x463410 | StageLights_Create | 639 | 638 | 638 |

### 2. Calls and constants are identical in every one of the 49

For every target I built the multiset of `call` targets (restricted to the
annotated size), and the multiset of every absolute/immediate operand. Only two
functions differ, and both are explained below:

* `0x472cb0 Knockout_ApplyCarGroundMaterials` — one extra `call 0x408500` in
  ours (the same call appears twice in both; the original cross-jumps the four
  `value = 1` tails into one block, ours duplicates the store in two branches).
* `0x47b970 View_UpdateDriverCameraCycle` — the original has three call sites of
  `View_FindFreeModeSlot` (`push 1`/`call`, `push 0`/`call`, `push edx`/`call`),
  ours shares one; and the original re-reads the `player` argument from
  `[esp+8]` four times instead of caching it in `edi` (`push edi` in our
  prologue is the only extra instruction group).

So no function is missing a call, a global access or a constant. The remaining
differences are instruction selection, cross-jumping and register/stack
allocation — the "shape" column of `match.py` confirms it: 32 of the 49 are
already ≥ 90% with registers and stack slots ignored (several are 98–100 % and
only differ in the frame layout, e.g. 0x4744f0 98.12, 0x460390 99.32,
0x487f60 97.18, 0x48cc30 97.83).

### 3. The 17 functions below 90 % with slots ignored

`0x488640` 51.68, `0x469100` 48.44, `0x46d2d0` 64.89, `0x47ca30` 65.35,
`0x460da0` 79.30, `0x473d60` 80.96, `0x463410` 83.48, `0x487140` 83.72,
`0x46cfa0` 83.80, `0x486500` 83.90, `0x461c30` 87.83, `0x477ce0` 87.92,
`0x46ea80` 78.96, `0x47bdd0` 89.96, `0x47e4d0` 89.60, `0x4658e0` 89.81,
`0x472cb0` 89.66. Fourteen targets were read in detail (table below); the rest
(0x488640, 0x487140, 0x46cfa0, 0x461c30, 0x477ce0, 0x46ea80, 0x4658e0,
0x47bdd0) were only screened with the call/constant audit and the opcode-class
count, with no block of missing statements found.

## Functions examined in depth and left unchanged

| address | function | what blocks it |
| --- | --- | --- |
| 0x460da0 | StageObject_SetLighting | 555 / 532. The 182 global stores have exactly the same destinations **in the same order**; the difference is MSVC6 keeping the small constants in registers across the `else` branch (`mov esi,0xbc0000` … `mov [0x547950],esi` … `mov [0x547a04],esi`, same for `0xca0000`, `0xff0000`, `0x8000`) where our compile uses immediates, plus `mov cl,[g]; and cl,..; mov [g],cl` vs `and byte ptr [g],..` after the `FixMul` blocks. No missing statement. |
| 0x4744f0 | Knockout_DrawCurrentRoundBracket | 961 / 951. The original **duplicates** the `KO_X/KO_Y` division block in each `round` case (`0x4747aa`, `0x4747e1`, `0x474812` each end with `mov eax,0x66666667 / imul edx / sar edx,8 / …`); our compiler merges the three into one shared block (13 instructions = the whole gap). Same code, better CSE. |
| 0x488de0 | Collision_FindQuadEdgeOverlap | 190 / 182. Same story for the `abs(diff) == 1 ? 0 : 2` tail: the original emits `cdq / mov ebx,eax / xor ebx,edx / sub ebx,edx / dec ebx / neg ebx / sbb bl,bl / and ebx,2` inline in case 0 (`0x488f58`) and again in case 2; our compile cross-jumps them into one block. |
| 0x469100 | CarDamage_AverageVertexDisplacement | 149 / 140, fz 42.91. The original keeps `&vertices[i][j]` in `ebx` (`mov esi,[esi-0x3a8] / add esi,edi / mov ebx,esi`) and both vertex strides in memory (`[ebp-8] += 0x20`, `[ebp-4] += 0x30`); ours keeps one stride in `ebx` and reads the fixed vertices through `edx`, so the frame is 0x24 instead of 0x2c. Recovered nothing: writing the two pointers as locals is optimised away by MSVC6. |
| 0x473d60 | StageObject_DrawInRacePauseMenu | 545 / 537, fz 78.19. Arithmetic factoring of the `resX*…/0x280`, `resY*…/0x1e0` chains (`0x88888889` divide by 40) and of `lea [esi+esi*8]`; same calls/constants. |
| 0x46d2d0 | Replay_LoadValidatedBuffer | 97 / 91. The original keeps the constants `1`/`0` in `ebx`/`ebp` (`mov ebx,1` at entry) and factors the size tests as `frames*0x114c + frames*2` (`lea edi,[ecx+ecx*4] … lea edi,[edi+ecx*2]`) where ours computes `frames*(0x114c+2)` in one induction value and folds `count*16 + 0x110` into `(count+0x11)<<4`. |
| 0x47ca30 | StageObject_ProjectRotationTableRows | 130 / 124, fz 57.48. Original strength-reduces the destination index differently (`[ebp-4]+edi` → `[ecx*4+0x58e0b8]` per store, ours walks a pointer), and hoists `-11 - pNetwork` into `[ebp-0x1c]`. Tested `int cols` instead of `unsigned int cols` (the original's guard is `test ebx,ebx / jle`, ours `inc / je`): byte score 35.43 → 33.73, reverted. |
| 0x46f550 | StageObject_LoadAndClassifyMeshes | 193 / 189. The `if (count >= 1)` in the source compiles to `cmp edi,1 / jl` while the original has `cmp edi,ebx / jle` (`count > 0`); rewriting it to `count > 0` did *not* change that comparison (MSVC normalises both forms) and cost two instructions elsewhere (53.93 → 50.53), reverted. |
| 0x463410 | StageLights_Create | 639 / 638, fz 62.18. Two real source differences remain: `g_stageLightKind = 3; if (country==3) kind = 2;` where the original is an if/else (`0x463486 mov [0x547cd8],7 / je 0x46349e / mov [0x547ad8],3 / jmp` … `0x46349e mov [0x547ad8],2`), and a hoisted `1 << stage` (`0x46346d mov esi,1 / mov ecx,eax / shl esi,cl` before the second `RallyDataStageIndex`). Tried both; the frame layout moved the other way (78.00 → 61.13), reverted. The frame is 0xc0 in both but the aggregates sit 4 bytes higher in ours, i.e. one scalar slot of the original is still missing; that has to be settled before the if/else can pay off. |
| 0x48d0f0 | View_BuildTracksideCameraMatrix | 588 / 579 (frame 0xa0 vs our 0xac: we carry three extra temporaries). Differences are `and esi,0xff` vs `xor eax,eax`, `mov cx,[ebx+2] / add cx,0x400` vs our word arithmetic, and `lea [ebp-0xa0]` vs `[ebp-0xac]`. |
| 0x46de20 | Replay_DecodeCarPoseSample | 435 / 432 (frame 0x70 vs 0x6c, one local short). Differs in the `fstp`/`fild` interleaving of the float→fixed conversions and in `and ecx,0xffff`/`and eax,0xff` masks. |
| 0x472cb0 | Knockout_ApplyCarGroundMaterials | 109 / 114, fz 89.66. Ours has the `ok:` label inside case 2 (`value = 1; break;`), the original cross-jumps all four `value = 1` tails to one `mov byte ptr [esp+4],1` at `0x472d4e`. Tried three shapes (all `if/else`, `ok:` after the switch with explicit `goto ok` in case 2, `default: goto fail`): 80.17 → 58.22, 57.26 and 61.13. The if/else form also promotes `value` from `[esp+4]` to `ebx`, which the original does not. Reverted. |
| 0x47b970 | View_UpdateDriverCameraCycle | 91 / 87, fz 92.13. Only the shared call site and the `player` cache (see above). |
| 0x488640 | Collision_TestOrientedBoxCornerOverlap | 701 / 700. The original re-loads the `char` contact counter into `al` and sign-extends it once per use (`mov al,[0x5914d4]` … `movsx ecx,al` … `mov byte [ecx+0x5914a4],0`), ours keeps the sign-extended value in `eax` and reuses it; and the loop-exit condition is evaluated as `best > maxDist` first, then the two flags (`0x488a24 cmp/jle`, then `test edx,edx/jne`, `test ebx,ebx/je`), where ours tests the flags first. Swapping the two `&&` operands of `if ((hit0 || hit1) && best > maxDist)` in the source has no effect on that order (MSVC6 reorders the side-effect-free operands itself) and costs 0.14 points, reverted. |
| 0x47e4d0, 0x47f510, 0x484e00, 0x486500 | Fireworks_Init, Firework_InterpolateRocketColours, CarDamage_StepClimbingCarRecords, StageObject_InterpolateOrderedMotionRecords | zero or negative true gap: our body is the same length or longer than the original's. |
| 0x488640, 0x4658e0, 0x492910, 0x460390, 0x47aa70, 0x463410 … | the remaining 30 targets | same calls, same constants, `fz` 75–99 % and no block of missing statements; left parked. |

## Notes

* The gate `python3 scripts/match.py StageObjects.cpp` prints no `worse` or
  `worse fz` line. `0x484310` improves both scores. `0x463070` is now exact.
* One hunk in this file is not mine: the prototypes of
  `StageTiming_SetNodeMeshAlpha` / `StageTiming_SetNodeTreeMeshAlpha` were
  aligned to `BYTE alpha` (line ~1402) together with their definition in
  `StageTiming.cpp` (another agent's TU). The two files agree, so the mangled
  names still match; I left it alone.
* Scripts used (not part of the repo): a dump of `fastcmp.compare`'s two
  instruction lists aligned by mnemonic, a call-target multiset diff, a
  "non-code constant" multiset diff, a frame-size comparison and
  `scripts/match.py`.
