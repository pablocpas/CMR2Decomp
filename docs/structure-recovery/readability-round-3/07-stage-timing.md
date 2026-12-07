# Readability round 3, agent 7: stage timing and HUD

Files handled (exclusive ownership): `CMR2Decomp/StageTiming.cpp`,
`CMR2Decomp/StageUI.cpp`, `CMR2Decomp/StageUI.h`, `CMR2Decomp/HudDash.cpp`.
No other source file was edited. Every applied rename is in
`scripts/renames/040-stage-timing.tsv` (53 rows, 8 columns).

## What was named, by kind

| Kind | Rows | Names |
| --- | --- | --- |
| locals | 14 | the whole decompiler frame of `StageTiming_BuildSplitInterpolationFactors` (0x00456330) |
| parameters of definitions | 15 | `suppressEffects`, `view`, `fromRecord`, `keepGridSide`, `type`, `bindModel`, `lineIndex`, `pImpactPoint`, `pImpactNormal`, `radius`, `deformMode`, `rebuildOnly`, `advanceParticleCount`, `view`, `particleCapacity` |
| globals (file-local) | 2 | `g_dashRefreshPending` (0x53cdbc), `g_carModelIndex[9]` (0x54260c) |
| forward-declaration parameters aligned with their definition/callee | 22 rows (11 new names) | `damageState`, `part`, `car`, `pNode`, `pParts`, `pCar`, `pPosition`, `index`, `slot`, `pSpread`, `rec` |

42 distinct identifiers were replaced. `readability_worklist.py` before -> after:

    StageTiming.cpp  250 -> 72 candidates  (global use-sites 35 -> 29, decompiler 184 -> 12)
    StageUI.cpp       70 -> 68 candidates  (global 44 unchanged              , decompiler   7 -> 5)
    StageUI.h          8 ->  8 candidates  (param_N in two prototypes, 3 padding fields, 2 globals)
    HudDash.cpp       19 -> 18 candidates  (decompiler 1 -> 0; the 18 left are stride/raw only)

Also three stale comments that still quoted decompiler parameter names were
fixed (`StageUI.cpp` FormatGapToLeader "param_9" -> `drawBox`, `HudDash.cpp`
ChaseCamera_Start "param_1" -> `index`, `StageTiming.cpp`
`StageTiming_RecomputeCarSplitBarSamples` "param_2" -> `mask`).

## Naming clusters and the evidence used

Split interpolation (`StageTiming_BuildSplitInterpolationFactors`, 0x00456330,
exact before and after):

- The first loop stores the split whose interval
  `[Stage_GetSplitPositionFixed(i-1), Stage_GetSplitPositionFixed(i))` contains
  `startPositionFixed` (`startSplit`) or `endPositionFixed` (`endSplit`);
  `splitCount` is `GetStageSplitCount()`.
- The main loop computes, per split, `segmentLength` (`endValue - splitStart`),
  the part of the split before the start (`startShare`) and after the end
  (`endShare`), writes `FixDiv(startShare, segmentLength)` to `startWeight`,
  the end fraction through the volatile store to `endWeight`, their complement
  to `middleWeight`, and `FixDiv(coveredLength, spreadLength)` to `progress`.
  `pWeights` walks `pSpread->sampleWords + 0xb` (= `startWeight[1]`), one int
  per split. The two stack slots reused for a second value (`endValue`,
  `splitIndex`) carry a comment saying so.

Checkpoint / start grid:

- `StageTiming_ResetParticipatingDriverRecords(fromRecord)` forwards the flag
  to every `StageTiming_ResetPlayerLapRecord` call; `StageTiming_PlaceEventStartingGrid(keepGridSide)`
  reuses `g_startGridSide` when set and redraws the two-car start side with
  `rand()` otherwise.
- `g_carModelIndex[9]` (0x54260c): written by `StageTiming_LoadSelectedCarModel`
  as `model`, the value `Car_GetDirectoryPath` turns into the `.c3d` name, and
  returned by `StageTiming_GetStartSlotIndex`, whose only caller
  (`RallyData_GetDriverSelectGridSlot`) uses it as the driver-select row in
  rally modes 5..7. Both uses agree on a per-car model index, unlike the
  round-2 reading that treated them as contradictory.
- `StageTiming_FlagCarPartBreaks`'s second parameter is `suppressEffects`: both
  `if (param_2 == 0)` blocks wrap `Car_QueueWindowBreak` and the
  `Race_PlayBreakingGlassSound` switch, and StageObjects.cpp passes 1 only
  from the damage-record restore path.

HUD / precipitation / deformation parameters (all pinned by the callee's own
names or the only caller):

- `StageTiming_IntegrateTerrainBodyPitch(pData, view)` -> `View_GetHeading(..., view)`.
- `StageTiming_PlaceCarViewNodesAndBody(..., type, ..., bindModel)` forwards
  both to `Car_Spawn`, whose definition already names them `type` and
  `bindModel`; Car.cpp passes `g_savedCarTypes[i]`/1 when restoring and the
  team byte/0 when loading.
- `CarPart_ResolveLocalPointGroundContact(lineIndex)` masks its argument with
  0xff and indexes `g_carLineStates`/`g_carLineDescriptors` of `g_partCar`.
- `CarDamage_ApplyCollisionDeformImpulse`: `pImpactPoint`, `pImpactNormal`,
  `radius` (= `g_collisionSphereRadius` from Collision2D, clamped to 0x4000 in
  dent mode 1), `deformMode` (indexes the per-mode threshold/scale tables and
  is stored in `g_stageDeformMode`), `rebuildOnly` (all 5 work blocks are
  `== 0`; the restore path passes 1 with a zero point/normal).
- `StageObject_IntegrateViewDeformationGrid(advanceParticleCount, rec, view)`:
  the flag guards only the final particle-count drift; the per-frame caller
  passes 1 and `StageObject_AdvanceAnimatedRecordState` passes 0.
- `StageTiming_InitEffectParticleTypes`: `particleCapacity` is the only
  argument of `Particle_SetPoolCapacity` (400/100/0 by graphics option, the
  uninitialised `unset` otherwise). `iVar1` was left alone: it is the option
  value in its first half and `WheelSpray_Init`'s result later, and a comment
  on the declaration records the reuse.
- `g_dashRefreshPending` (0x53cdbc): the only code that touches it is
  `StageTiming_ConsumeDashRefreshLatch`, which clears it and returns 1 once, so
  it is a latch the dash writer (not recovered) sets.

## Left alone, and what is still missing

- `StageTiming_ResetPlayerLapRecord(car, param_2, param_3, fromRecord)`
  (0x00458bd0) is byte-exact with `param_2`/`param_3` unused in the body;
  callers pass (0,-1), (2,0) and (0,0). The original really ignores them, so
  there is no evidence for a name.
- `StageTiming_InitEffectParticleTypes` `iVar1`: one slot with two meanings
  (see above), so no single name fits.
- `StageUI.cpp` `FormatGapToLeader` `param_3` and `PrepareFormatGapToLeader`
  `param_2`/`param_4`: unused in both bodies; every call site passes
  `param_3`/`param_4` equal to `fontIndex` and `param_2` = 0. Not enough to
  name them; recorded here for the next round.
- `g_unk0x0059273c` / `g_unk0x00592740` (0x59273c/40): only zeroed by
  `StageTiming_FreeMotionRecordTable` next to `g_carContactCount`; no reader in
  the tree, so what they count is unknown.
- `g_unk0x005429c6[2]` / `g_unk0x005429e8[0xc8]`: never referenced; they only
  reserve layout bytes (declared in `CarResources.h`).
- `g_unk0x00547fb4`: `Texture *` used only as the texture of particle type
  0x1f (a copy of the spark template with the callbacks cleared); the loader
  and the effect name are outside the recovered code.
- `g_unk0x00588d3c`: shared with StageObjects.cpp (another agent's file).
- `StageUI.h` padding (`CarSoundSet::field_0x82`, `RaceCarSoundState::field_0x9e`/`0xb1`)
  has no access; `Car_ResetBodyBasis(Car *param_1)` and
  `CarDamage_StepClimbingCarRecords(short *param_1, ...)` declarations were
  left as `param_1` because their definitions in Car.cpp / StageObjects.cpp
  still use `param_1`.
- HudDash.cpp's remaining 18 stride candidates are raw `*(T *)(p + n)` accesses
  inside the dash drawing code, deliberately kept (see the round-2 report).

## Cross-file proposals (not applied; deferred by the round-3 brief)

These are unchanged from round 2 and still the owning agents' decision; the
round-2 evidence in `readability-round-2/07-stage-timing-hud.md` stands:

| Address | Current | Proposed | Users |
| --- | --- | --- | --- |
| 0x00537f78 | `g_unk0x00537f78[7]` | `g_playerEventAwardCode` (StageUI slots only; slots 4..6 are Race state) | StageUI.cpp, Race.cpp |
| 0x00542cad | `g_unk0x00542cad` | `g_loopedCheckpointMode` | StageTiming.cpp, Stage.cpp |
| 0x00542d38 | `g_unk0x00542d38[8]` | `g_carStartRoutePosition[8]` | StageTiming.cpp, Stage.cpp |
| 0x00537f0c | `g_unk0x00537f0c[6]` | (Race.cpp agent owns the heterogeneous array) | StageUI.cpp, Race.cpp, GameMenus.cpp, test |
| 0x0058ca88 / 0x0058ca8c / 0x0058cf64 / 0x0058cf6c | pause/race callback machine state | `g_raceCallbackMachine`, `g_pauseBracketTimer`, `g_pauseMenuActionRequested`, `g_pauseMenusBuilt` | StageUI.cpp, StageObjects.cpp |
| 0x00536fe0 | `g_unk0x00536fe0` | `g_stageMapSplitRows` | StageUI.cpp, RallyData.cpp |
| 0x00537df0 / 0x00537ef5 | `g_unk0x00537df0`, `g_unk0x00537ef5` | `g_raceResultLevel`, `g_raceEndEventFlagged` | StageUI.cpp, Game.cpp |
| 0x00537564 / 0x00537dc8 | `g_unk0x00537564`, `g_unk0x00537dc8` | `g_surfSndInSample`, `g_surfSndOutSample` | StageUI.cpp, StageUI.h, Race.cpp |
| 0x00538120 / 0x00537f30 | `g_unk0x00538120`, `g_unk0x00537f30` | `g_countdownStarted`, `g_countdownStartFrameDelta` | StageTiming.cpp, GameInfo.cpp, Race.cpp |

## Note on a concurrent header rename

Mid-round, another agent renamed `CarCornerGrip::field_0x1c` to
`wobbleOffsetScale` in `Car.h`/Car.cpp, which broke this TU's compile at
old line 5051 (`ForceFeedback_*`). The single reference in
`StageTiming.cpp` was updated mechanically to the new member name; matching is
unchanged (208/253 before and after).

## Matching validation

`python3 scripts/match.py StageTiming.cpp StageUI.cpp HudDash.cpp` after the
last edit:

    StageTiming.cpp: 208/253 exact (baseline 208)
    StageUI.cpp: 26/31 exact (baseline 26)
    HudDash.cpp: 18/22 exact (baseline 18)
    3 TUs in 0.8s

Exit status 0. No function of the three TUs changed score, exact or fuzzy; the
gate was re-run after each batch (split-interpolation locals, definition
parameters, globals, declaration alignment) and no rename had to be reverted.
