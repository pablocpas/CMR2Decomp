# Code recovery round 1, agent 7: StageTiming, StageUI and HUD

Files owned: `CMR2Decomp/StageTiming.cpp`, `CMR2Decomp/StageUI.cpp`,
`CMR2Decomp/HudDash.cpp`. One cross-TU mechanical change was required in
`CMR2Decomp/StageObjects.cpp` (two forward declarations, see below).

Gate after every edit:

    python3 scripts/match.py StageTiming.cpp StageUI.cpp HudDash.cpp
    StageTiming.cpp: 208/253 exact (baseline 208)
    StageUI.cpp:     26/31  exact (baseline 26)
    HudDash.cpp:     18/22  exact (baseline 18)
    exit 0, no function lost

## 1. The work-list gaps of this TU are inflated

`fastcmp.compare` reads the original for `max(meta_size, len(our_rebuilt))`
bytes. When our rebuilt function is longer than the original's inventory size,
the comparison pulls in the trailing alignment NOPs, the next function's
prologue, or a switch jump table, and counts those instructions as part of the
original. The work-list gap is therefore not "original instructions with no
ours": for several of my targets our code is *longer* than the original and the
"gap" is an artefact.

I recomputed the original extent by disassembling exactly the inventory bytes
and cutting at the function's last `ret` (and, for the jump-table function, at
the table at 0x4589c4). True instruction counts:

| address | function | inventory bytes | true orig | ours | true gap | work-list gap |
| --- | --- | --- | --- | --- | --- | --- |
| 0x4816f0 | CarPart_IntegrateSwingAndDrag | 5064 | 1547 | 1542 | 5 | 20 |
| 0x45b580 | StageTiming_SpawnWheelParticles | 4195 | 1198 | 1185 | 13 | 13 |
| 0x468520 | CarDamage_AllocateImpactDeformRecord | 908 | 290 | 295 | **-5** (ours longer) | 7 |
| 0x459790 | StageTiming_DrawProjectedCarMarker | 1256 | 363 | 353 | 10 (was 6) | 6 |
| 0x4584d0 | StageTiming_PlaceEventStartingGrid | 1284 (incl. 4-entry table) | 411 | 413 | **-2** (ours longer) | 5 |
| 0x459630 | StageTiming_ProjectPointToTenUnitRadius | 346 | 130 | 125 | 5 | 5 |

The same inflation, recomputed for every work-list row of the three TUs, is in
the table at the end of this report. Two of the six targets (`0x468520`,
`0x4584d0`) have **no missing code at all**, and `0x4816f0`'s gap is 5, not 20.
The reported `fz` is affected too when the extra bytes are counted, so a
"fuzzy score dropped" result on a function that grows past its inventory size
must be read with care (I checked the affected runs with a fair scorer that
cuts the original at its true extent).

## 2. Before / after

| address | function | orig/ours before | orig/ours after | score before -> after | fz before -> after | result |
| --- | --- | --- | --- | --- | --- | --- |
| 0x459790 | StageTiming_DrawProjectedCarMarker | 363/357 | 363/353 | 70.28 -> **71.79** | 77.22 -> **78.77** | improved |
| 0x4816f0 | CarPart_IntegrateSwingAndDrag | 1547/1542 | same | 74.48 | 79.38 | blocked |
| 0x45b580 | StageTiming_SpawnWheelParticles | 1198/1185 | same | 42.89 | 75.28 | blocked |
| 0x468520 | CarDamage_AllocateImpactDeformRecord | 290/295 | same | 72.70 | 91.46 | nothing missing |
| 0x4584d0 | StageTiming_PlaceEventStartingGrid | 411/413 | same | 75.57 | 96.51 | nothing missing |
| 0x459630 | StageTiming_ProjectPointToTenUnitRadius | 130/125 | same | 60.39 | 72.94 | blocked (data symbol) |

## 3. Restored: 0x459790, the alpha argument is a byte

The only change that improved matching. The two mesh-alpha helpers take an
`alpha` byte, not an `int`:

    void StageTiming_SetNodeMeshAlpha(SceneNode *pNode, BYTE alpha, BYTE checkFlag)
    void StageTiming_SetNodeTreeMeshAlpha(SceneNode *pNode, BYTE alpha, BYTE checkFlag)

Evidence, original `StageTiming_DrawProjectedCarMarker` alpha-application block
(0x459b3c):

    00459b3c mov ecx, dword ptr [edi + 0x542f78]   ; alpha (dword for the compare)
    00459b42 mov eax, dword ptr [edi + 0x542f58]   ; applied
    00459b48 cmp ecx, eax
    00459b4a je 0x459c6e
    00459b50 mov dl, cl                            ; argument is the raw low byte
    00459b52 push 0
    00459b54 push edx
    00459b55 push esi
    00459b56 call 0x42b5f0                         ; Car_Get
    00459b5b mov eax, dword ptr [eax + 0x71c]
    00459b61 push eax
    00459b62 call 0x465ec0                         ; StageTiming_SetNodeMeshAlpha

`mov dl, cl` followed by `push edx` passes a dword whose upper 24 bits are
undefined: only a byte parameter makes that well-formed. With `int alpha` the
caller has to zero-extend every `(BYTE)g_carMeshAlpha[car]` argument
(`xor eax, eax; mov al, [mem]`, two instructions each); with `BYTE alpha` MSVC
emits the single `mov dl, cl` the original has. Four call sites in the drawing
block, four instructions recovered, fz +1.55.

The callees stay byte-exact (0x465ec0 31/31, 0x465f20 26/26): their bodies
read the stack dword and pass it on, which is what a byte parameter compiles to.

Cross-TU consequence: `StageObjects.cpp` also forward-declares both functions.
The two declarations at lines 1402-1403 were changed from `int alpha` to
`BYTE alpha` so the mangled names agree with the definition (the definitions
are in StageTiming.cpp). That is the only edit outside my files; it is a
signature alignment, not a decompilation change. `StageObjects.cpp` calls both
with an `int` local, so its own code now narrows at those call sites; the
StageObjects.cpp owner/lead must run that TU's gate (during this round another
agent was editing StageObjects.cpp concurrently, and its score there moved
between runs independently of this change).

## 4. Examined, no change: what was found

### 0x4816f0 CarPart_IntegrateSwingAndDrag (1547 vs 1542)

- The stack map (`scripts/slots.py`) shows the original's hottest slot `-4` is
  shared by `idx`, the `FixMul` temporary and `t`; ours split them over
  `-0xc`, `-0x88` and `-0x30`.
- `idx` is stored as a byte in the original:

      0048198e mov byte ptr [ebp - 4], 1        ; idx = 1
      004819a6 add byte ptr [ebp - 4], 2        ; idx += 2
      004819ad and ebx, 0xff                    ; cornerOnGround[idx]

  Changing `int idx` to `BYTE idx` makes those three match, recovers 8
  instructions (1542 -> 1550) and raises the stack-slot-ignoring score from
  95.49 to 97.10, but it moves the rest of the function's register allocation
  and the fair score drops 74.85 -> 65.74, so `int idx` stays. This is the
  clearest remaining lead for a later round: the byte type is right, the
  surrounding allocation is not.
- Other differences (e.g. 0x482458: the original keeps a six-instruction
  `if (basis.forward.x > 0) { forward.x = 0; angularVelocity.x = 0; }` inline,
  ours holds the same block out of line at 0x4823c9 behind an inverted branch)
  are block layout, not missing statements.
- Adding a `BYTE flags` local for the early `(g_partState->flags & 6) == 0`
  test (which explains the original's `mov cl, [eax+0x150]; test cl, 6`) makes
  the 0x4816f0 code unchanged but **loses** exact function 0x459250
  (`StageTiming_SetViewRouteDistanceLimit`) through the TU-wide allocation, so
  it was reverted.

### 0x45b580 StageTiming_SpawnWheelParticles (1198 vs 1185)

The 13-instruction gap is one large block-ordering difference, not a dozen
missing statements. The original keeps one shared `Particle_Spawn` argument
tail at 0x45c5be reached by tail jumps:

    0045c2f4 lea ecx, [ebp - 0xe0]
    0045c2fa push esi
    0045c2fb push ecx
    0045c2fc jmp 0x45c5be

and orders the `if (type != 6 && type != 10 && type != 4 && type != 8)`
`if/else` (the free-source vs corner-source spawn) and the `leading`/`uniform`
position-blend blocks differently from our source. The diff has an 81-vs-1
region at 0x45bfe4, a 53-vs-3 region at 0x45c0fb, a 204-vs-0 region at
0x45c2fb and a 61-vs-0 region at 0x45c1bf, which is the same code emitted in a
different order (ours emits the call inline twice, the original once). This
needs a CFG rewrite of the tail, not a recovered line; it is the largest
remaining job of this TU.

The flag locals are `int` in the original (`mov dword ptr [ebp-0x90], edx`,
`mov [ebp-0xb8], eax`, and a `xor eax, eax` before `sete al`), so a
`bool`/`BYTE` conversion is not the fix here.

### 0x468520 CarDamage_AllocateImpactDeformRecord (290 vs 295)

Our code is five instructions longer; nothing is missing.

- The original keeps `esi = index * sizeof(CarDamageRecord)` from the `pBase`
  computation alive across the strength `FixMul` and re-reads the global base
  for the snapshot test:

      00468542 lea esi, [eax + ecx*8]
      00468545 shl esi, 4                    ; index * 656
      00468548 lea ecx, [esi + edx + 0x106]  ; &record->stageImpacts
      ...
      00468573 mov eax, dword ptr [0x588b98] ; g_carDamageRecords
      00468578 cmp dword ptr [esi + eax + 0x28c], ebx  ; stageSnapshotCaptured

  Our source re-derives `g_stageDeformCar->index` (movsx + the multiply),
  which is the extra five instructions. Trying a `CarDamageRecord *pRecord`
  local removes them (ours 289) but changes the addressing to
  `[ecx+0x28c]` (pointer kept in a register) instead of `[esi+eax+0x28c]`, so
  the fair score falls 74.19 -> 71.50. Reverted; the difference is MSVC6
  keeping the scaled index in `esi` across the `FixMul`, not a source
  statement.
- The post-loop `pRec != NULL && minv < (limit & 0xff)` test is emitted once in
  both; ours places it at the `pWalk == NULL` edge, the original at 0x468615
  reached by both exits. The original's `mov eax, [ebp-0xc]` at 0x468612
  restores `pFound = NULL` on that edge, so `pRec != pFound` is true there
  (dead path: `&pBase->links[i]` is never NULL).

### 0x4584d0 StageTiming_PlaceEventStartingGrid (411 vs 413)

No missing code: our code is two instructions longer. The inventory size 1284
includes a four-entry jump table at 0x4589c4 (`jmp dword ptr [eax*4 +
0x4589c4]`), whose seven disassembled "instructions" are not code. Remaining
differences are register allocation (`ebx` vs `edi` throughout) and one
scheduling swap around the `x % 2` sign fixup (0x4586c3:
`and esi, 0x80000001; dec; or -2; inc` vs our `and edi, ...; dec; or; inc`).

### 0x459630 StageTiming_ProjectPointToTenUnitRadius (130 vs 125)

**The identity is not the problem.** The source symbol resolves to the right
address; `provenance.json` flags it because of an unmapped data symbol,
`__real@8@4002a000000000000000` - the literal `10.0`. The original's compiler
shared that literal with `Sound.cpp`'s `g_double10` at 0x5113c0; our build
gives the literal its own address, so the relocation has no original address.

- Using the named constant (`extern const double g_double10;` with the
  `// GLOBAL: CMR2 0x005113c0` annotation) removes the unknown symbol but
  changes the x87 operand order: MSVC emits `fld [0x5113c0]; fmul v0` for a
  named variable, while a literal is folded into the multiplier
  (`fld v0; fmul [10]`) as in the original. Score 60.39 -> 58.14, so the
  literal stays and the literal-pool address remains unmapped.
- The other five instructions are `push edi`/`pop edi` plus the three
  `FloatToFix` results. The original keeps `x, y, z` in `edx/esi/eax` and homes
  every helper conversion in the dead parameter slots

      00459735 fistp dword ptr [ebp + 0xc]   ; x
      00459738 mov eax, dword ptr [ebp + 0xc]
      0045973e mov edx, eax
      0045974c fistp dword ptr [ebp + 0xc]   ; y
      0045974f mov eax, dword ptr [ebp + 0xc]
      00459755 mov esi, eax
      00459763 fistp dword ptr [ebp + 0xc]   ; z
      00459766 mov eax, dword ptr [ebp + 0xc]

  With our inlined `FloatToFix` MSVC coalesces each helper temporary with its
  stack-allocated target (`x` at `[ebp+0xc]`, `y` at `-4`, `z` at `-8`), so
  `y`/`z` get their own slots and no `mov edx,eax`/`mov esi,eax` appears.
  `rename_search.py` finds no rename that helps; writing `FTOI(int,
  X87S_MUL((float)v[i], g_65536f))` instead of the asm helper is much worse
  (42.7%). Blocked on MSVC's register allocation of the inline helper.
- To make this function measurable, the literal `10.0` needs a data-symbol
  entry (`__real@8@4002a000000000000000` -> 0x005113c0) in the build's data
  map; the observation also applies to the other `__real@...` unknowns in
  `bytes.json` (e.g. 0x0045a170's constants). That is a lead-side/build-side
  change, not a source change.

## 5. Tried and reverted (evidence for the next round)

| function | change | effect |
| --- | --- | --- |
| 0x459790 | cleanup block through `int *pAlpha = &g_carMeshAlpha[car]`, `int *pApplied = &g_carMeshAlphaApplied[car]` and `(BYTE)*pAlpha` arguments (the original's alias idiom: `lea ebp, [esi*4+0x542f58]`, `lea edi, [esi*4+0x542f78]`, `mov cl, [edi]` four times) | adds the four reloads, but the cleanup block still does not land at the original's address (0x459bd4, after the draw path's own `ret 8` at 0x459bd1) and the fuzzy score drops 78.77 -> 77.15; reverted |
| 0x459790 | `goto cleanup;` on both projection failures (the original's CFG: `je 0x459bd4` at 0x459857 and 0x4598e1, cleanup after the drawing path's return) | identical code (MSVC reorders the blocks anyway); reverted to keep the diff empty |
| 0x468520 | `CarDamageRecord *pRecord` for the record/`stageSnapshotCaptured` test | fair score 74.19 -> 71.50; reverted |
| 0x4816f0 | `BYTE idx` | fair score 74.85 -> 65.74; reverted (kept as a lead) |
| 0x4816f0 | `BYTE flags` for the early flags test | loses exact 0x459250; reverted |
| 0x459630 | `g_double10` for the literal 10.0 | 60.39 -> 58.14; reverted |

## 6. Remaining true gaps for the three TUs

`orig` is the true instruction count (last `ret`, switch tables excluded),
`ours` is the current build, `wl` is the work-list gap. Negative means our code
is longer.

| address | function | orig | ours | true gap | wl |
| --- | --- | --- | --- | --- | --- |
| 0x004816f0 | CarPart_IntegrateSwingAndDrag | 1547 | 1542 | 5 | 20 |
| 0x0045b580 | StageTiming_SpawnWheelParticles | 1198 | 1185 | 13 | 13 |
| 0x00468520 | CarDamage_AllocateImpactDeformRecord | 290 | 295 | -5 | 7 |
| 0x00459790 | StageTiming_DrawProjectedCarMarker | 363 | 353 | 10 | 6 |
| 0x004584d0 | StageTiming_PlaceEventStartingGrid | 411 | 413 | -2 | 5 |
| 0x00459630 | StageTiming_ProjectPointToTenUnitRadius | 130 | 125 | 5 | 5 |
| 0x00498620 | StageTiming_RecomputeCarSplitBarSamples | 474 | 471 | 3 | 5 |
| 0x004483e0 | StageTiming_EstimateRemainingDriverTimes | 109 | 104 | 5 | 5 |
| 0x00480e50 | CarPart_InitMovingSlot | 331 | 327 | 4 | 4 |
| 0x00447f70 | StageTiming_ResetRaceDriverTimes | 123 | 119 | 4 | 4 |
| 0x0045eca0 | StageWeather_InitParticleAndLightState | 102 | 99 | 3 | 3 |
| 0x004475f0 | ChaseCamera_Update | 331 | 328 | 3 | 3 |
| 0x00477f70 | StageUI_DrawStageGrid | 144 | 141 | 3 | 3 |
| 0x00467700 | StageDeform_ApplyRadialDent | 630 | 631 | -1 | 3 |
| 0x0045af90 | CarEffect_UpdateExhaustSmokeAndBackfire | 430 | 435 | -5 | 3 |
| 0x00475f80 | StageObject_InitCarSceneTables | 76 | 73 | 3 | 3 |
| 0x00446270 | Dash_DrawBar | 765 | 763 | 2 | 2 |
| 0x00455f00 | StageTiming_BlendDriverTimeTuning | 173 | 171 | 2 | 2 |
| 0x00484f40 | CarPart_ResolveLocalPointGroundContact | 401 | 400 | 1 | 1 |
| 0x00475a50 | StageUI_DrawChampionshipBar | 378 | 377 | 1 | 1 |
| 0x0045f260 | StageObject_SetupWeatherRamps | 53 | 55 | -2 | 1 |
| 0x00456110 | StageTiming_RandomizeAndSortDriverTimeTuning | 70 | 71 | -1 | -1 |
| 0x004247a0 | ForceFeedback_ComputeAxleRumble | 70 | 71 | -1 | -1 |
| 0x00456250 | StageTiming_RebuildSplitPositions | 78 | 79 | -1 | -1 |
| 0x00467e90 | StageDeform_ApplyPlanarDent | 538 | 540 | -2 | -2 |
| 0x0045c610 | CarTyres_CommitPlayerWear | 60 | 62 | -2 | -2 |
| 0x00456710 | StageTiming_PerturbComputerSplitDeltas | 200 | 206 | -6 | -3 |
| 0x00457000 | StageTiming_LoadSelectedCarModel | 945 | 956 | -11 | -11 |
| 0x0041b460 | StageUI_UpdateDriverEventAwards | 750 | 762 | -12 | -12 |

Every negative row is a structural difference (extra code), not missing
statements, and should be deprioritised by the gap column. The row set includes
functions the work list omits because it sorts by the inflated gap.

## 7. Blocked summary

- **0x45b580**: 13 instructions, one block-ordering difference in the
  `Particle_Spawn` tail (shared tail at 0x45c5be vs duplicated call) and the
  `type != 6/10/4/8` if/else. Needs a CFG rewrite, no statement is missing.
- **0x459630**: identity resolves; blocked by the unmapped shared literal
  `10.0` (`__real@8@4002a000000000000000` -> 0x5113c0) plus MSVC's register
  allocation of the inlined `FloatToFix` temporaries.
- **0x4816f0**: 5 instructions; the byte `idx` is right but the TU-wide
  allocation change it triggers costs more than it gains; the rest is
  register/branch layout.
- **0x468520**, **0x4584d0**: no missing code (our code is longer than the
  original).
- **0x459790**: improved; the remaining 10 instructions are the cleanup
  block's pointer-reload idiom (needs the block at the end of the function,
  which our compiler does not reproduce) and register allocation.
