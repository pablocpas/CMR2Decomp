# Readability round 2, agent 7: stage timing and HUD

Files handled (exclusive ownership): `CMR2Decomp/StageTiming.cpp`,
`CMR2Decomp/StageUI.cpp`, `CMR2Decomp/StageUI.h`, `CMR2Decomp/HudDash.cpp`.
No other source file was edited. Every applied rename is in
`scripts/renames/030-stage-timing-hud.tsv` (83 rows, 8 columns).

## What was named, by kind

| Kind | Count | Notes |
| --- | --- | --- |
| globals (`g_unk0x...`) | 41 | 38 in `StageTiming.cpp`, 3 in `StageUI.cpp` |
| struct type | 1 | `Unk0x00542e78` -> `CarCheckpointRecord` |
| struct members | 23 | `CarCheckpointRecord` 16, `CarStageTiming` 6 (defined in both `StageTiming.cpp` and the `HudDash.cpp` mirror), `DashRevTables::sentinel` 1 |
| parameters | 18 rows | 15 individual parameters of 6 functions — `StageTiming_DrawProjectedCarMarker` (car, view), `StageTiming_GetObjectRampParameters` (pBlendFrom/To, pPositionFrom/To), `StageTiming_InitRaceDriverRecords` (reseedRandom), `StageTiming_ResetPlayerLapRecord` (car, fromRecord), `ChaseCamera_Start` (pCamera, pMatrix, mode), `ChaseCamera_Update` (pCamera, pViewMatrix, rebuildBasis) — plus 3 rows for the grouped renames of `PrepareFormatGapToLeader` (fontIndex, x, y, pColour, flags, drawBox) and of both `StageUI.h` prototypes, which now use the names of their definitions |
| locals | 0 | no `unk*` local is left in the four files (`readability_worklist --kind locals` is empty) |

Inventory before -> after (`readability_worklist.py <file>`):

    StageTiming.cpp  281 -> 250 candidates   (global 226 -> 35, decompiler 273 -> 184)
    StageUI.cpp       98 ->  70 candidates   (global  54 -> 44, decompiler  25 ->   7)
    HudDash.cpp       73 ->  19 candidates   (global  21 ->  0, field 7 -> 0, decompiler 27 -> 1)

The remaining globals/decompiler rows are either cross-file (below), fields of
types owned by other agents, or parameters whose meaning is not established.

## Naming clusters and the evidence used

Timing records (`StageTiming.cpp`):

- `g_stageClockAccumulator` (0x53d1b4), `g_stageClockStopped` (0x53d1d8),
  `g_stageClockRunsPastHour` (0x53d1d9): `StageTiming_AdvanceJitteredClock`
  adds 4 per frame and caps at 0x57e3c = one hour in centiseconds; `g_stageClock`
  (already named) is that value plus a -1..2 jitter. The stop is skipped when the
  reset finds `RallyData_GetFlag24` and selection flag 28 both set.
- `g_driverSlotQueued[8]` (0x53d1da): set by `StageTiming_QueueDriverSlot` and
  `StageTiming_RecordDriverTimeoutFinish`, and the guard of both
  `StageTiming_UpdateAllCarLineCrossings` loops.
- `g_carRunningOrder[8]` (0x53dda8): `StageTiming_ResetRaceDriverTimes` writes it
  from `car->position`, `StageTiming_BubbleRunningOrder` swaps adjacent entries by
  `StageTiming_CompareCheckpointAndStartOrder`, and the finish order is taken from
  it in `StageTiming_EstimateRemainingDriverTimes`.
- `CarStageTiming` members: `splitClocks[9]`, `position`, `splitPosition`,
  `overtakenBy`, `overtaken`, `newStageRecord`. `RallyData.cpp` independently
  confirms `position` (`g_stageSplitData[car].position = GetCarTimingByte81(car)`,
  printed as the car number) and `splitPosition` (source of the nearby rank rows),
  and `RallyData_UpdatePlayerSplitTimerAndSound` reads `overtakenBy`/`overtaken`
  as the overtaking gap pair.
- `CarCheckpointRecord` (`Unk0x00542e78`, stride 0x1c, 16 members): the record is
  advanced by `StageTiming_AdvanceCrossedCheckpoints`; `lap` is wrapped at 1000 by
  `StageTiming_CountLapCrossings`, `nextSplitIndex` indexes `g_splitPositions` in
  both advance functions, `maxProgress`/`progress` are the route-progress pair
  `StageTiming_EstimateRemainingDriverTimes` divides by the route length, and the
  five trailing bytes are the per-frame crossing flags the getters expose.
- Split display: `g_splitDisplayTable[0xd8]` (0x542528: sixteen `SplitRate`
  records, then the per-group driver count and slots), `g_splitSectionTargetTime[2]`
  (0x542420, from `g_stageTimeProfile->blend1Times[..][0]`),
  `g_playerSplitSlot[8]` (0x541f90), `g_splitDisplayFlags` (0x542418),
  `g_splitLeaderCount` (0x53ddb0, index into `g_splitLeaders`),
  `g_playerStageRecordFlags[2]` / `g_stageRecordFlag` (0x53e18d/e18f, OR of
  `Frontend_MergeBestArcadeStageTime` and bit 0 of
  `FrontendRecords_CopyArcadeSplitMirror`, shifted into the player's key-state
  record by `Frontend.cpp`).
- Split-screen race: `g_splitRaceGapClock`, `g_splitRaceWaiting`,
  `g_splitRaceGapExceeded`, `g_splitRaceLeaderCar` (0x53d1a0/a6/a7/a8); the gap
  clock is only advanced under `RallyData_GetSetupFlag11` and compared against
  `RallyData_GetSetupLowNibble()*100` centiseconds, and
  `RallyData_UpdateCountdownAndFinishSounds` plays the finish beep on
  `g_splitRaceGapExceeded` (`StageTiming_GetPendingDriverByteA7`).
- Countdown overlay: `g_countdownOverlayState` (0x543098) 0/1/2 from the two
  session fields, `StageTiming_IsClockOverlayActive` tests it.
- Weather/lightning: `g_weatherPrimary{BlendFrom,BlendTo,Kind}`,
  `g_weatherSecondary{BlendFrom,BlendTo}`, `g_weatherRampRoute{From,To}`
  (0x543d54..0x543fa8, written by `StageWeather_SetupSettingTransition` and passed
  to the three `StageTiming_Set*ObjectRamp` functions), `g_lightningFlashTime`,
  `g_lightningNextFlashTime`, `g_lightningFlashSector`.
- Car marker fade: `g_carMeshAlpha` / `g_carMeshAlphaApplied` (0x542f78/58).
- Damage: `g_deformStrengthThreshold[3]`, `g_deformStrengthScale[3]` (per
  deformation mode) and `g_timingPartDamageThresholds[8]` (second-hit threshold,
  parallel to `g_timingPartHitThresholds`).
- Stage sound bookkeeping (`StageUI.cpp`): `g_stageSoundCleanupRegistered`
  (0x537dcc), and the stage-map values `g_stageMapSegmentCount` (0x536c24),
  `g_categoryAwardBitIndex[12]` (0x519198, award bit per difficulty/country pair).

## Left alone, and what is still missing

In `StageTiming.cpp`:

- `g_unk0x0054260c[9]` (0x54260c): written as `g_unk0x0054260c[car] = model` by
  the car model loader (`0x48262` region) but returned by
  `StageTiming_GetStartSlotIndex`, which `RallyData_GetDriverSelectGridSlot`
  uses as the driver-select row of rally modes 5..7. The two uses disagree, so
  the meaning is not established.
- `g_unk0x0053cdbc` (0x53cdbc): only consumed by
  `StageTiming_ConsumeDashRefreshLatch`; nothing in the tree sets it, so the
  writer (in the original, out of our decompiled set) is unknown.
- `g_unk0x0059273c`, `g_unk0x00592740` (0x59273c/40): only zeroed by
  `StageTiming_FreeMotionRecordTable`, next to `g_carContactCount`; no reader.
- `g_unk0x00547fb4` (0x547fb4): a `Texture *` passed to
  `ParticleEdit_SetTextureParams` for particle type 0x1f, never assigned in the
  tree (loaded elsewhere), so its content is unknown.
- `g_unk0x005429c6[2]`, `g_unk0x005429e8[0xc8]` (declared in `CarResources.h`,
  owned by no one this round): never referenced; they only reserve the bytes
  between `g_knockoutOpponentCarDetail`, `g_carInfoBuffers` and the next table.
- `g_stageSplitUnk0x00541f78[10][2]` (0x541f78): indexed by driver slot in
  `StageTiming_PairPlayerOpponentSlots` (0..15) but by checkpoint group in
  `StageTiming_RecordSplitGroupTimes`; the two index spaces are not reconciled,
  so it is not renamed (and it is not in the flagged inventory).
- `Unk0x00542e78::pad_0x1b`, `CarStageTiming::pad_0x85`,
  `CarSoundSet::field_0x82`, `RaceCarSoundState::field_0x9e/0xb1`: padding with
  no read or write, except `pad_0x85[0]` (written by
  `Frontend_AccumulateMinimumArcadeStageTime`); not enough to name them.
- 184 remaining `param_N` uses in `StageTiming.cpp`: mostly long
  drawing/deformation helpers (`0x00456330`, `0x00465f20`, `0x0045a170`,
  `0x00466ef0`, `0x004815e0`) whose parameters are not pinned down by the body.
  `StageTiming_ResetPlayerLapRecord` still has `param_2`/`param_3`, unused in the
  body.

In `StageUI.cpp` / `StageUI.h`:

- `g_unk0x00536fe0` (0x536fe0) is written by `StageUI_FitMapToRoute` but belongs
  to `RallyData.cpp` (see proposals).
- `g_unk0x00537660` (0x537660, declared in `StageUI.h`): only set to 0 by
  `StageSound_ResetRecordsAndRegisterCleanup`; Race.cpp declares it but never
  reads it, so what it holds is unknown.
- The stage-sound struct members above, plus the `param_3`/`param_2`/`param_4`
  arguments of the two gap formatters, which are unused in both bodies.

## Cross-file proposals (do not apply without the owning agent)

| Address | Current | Proposed | Users | Evidence |
| --- | --- | --- | --- | --- |
| 0x00542cad | `g_unk0x00542cad` | `g_loopedCheckpointMode` | StageTiming.cpp, Stage.cpp | `StageTiming_RebuildSplitsAndCheckpoints` sets it to 1 only for game modes 7 and 12 and 0 otherwise; when set, `StageTiming_AdvanceCrossedCheckpoints` calls `StageTiming_AdvanceLoopedCarCheckpoint` instead of `...TimedLapCheckpoint`, the lap counter wraps at 1000, and `StageTiming_ResetPlayerLapRecord` starts the record at checkpoint 1. |
| 0x00542d38 | `g_unk0x00542d38[8]` | `g_carStartRoutePosition[8]` | StageTiming.cpp, Stage.cpp | Set to `RallyData_GetRouteAvailabilityState() - 1` (or `g_splitPositions[1]` for the second lane) per start slot in `StageTiming_SetCarStartPositions`; Stage.cpp does `RallyData_SetCarRaceRecordPosition(pCar, g_unk0x00542d38[i] >> 16)`, i.e. a 16.16 route position per car. |
| 0x00538120 | `g_unk0x00538120` | `g_countdownStarted` | StageTiming.cpp, GameInfo.cpp, Race.cpp | GameInfo.cpp / Race.cpp set it to 1 together with `g_unk0x00537f30 = CMain::GetFrameDelta()` when a countdown starts, clear it in the race reset, and `StageTiming_DrawClockAndCountdown` subtracts `g_unk0x00537f30` from the frame delta only while it is set. |
| 0x00537f30 | `g_unk0x00537f30` | `g_countdownStartFrameDelta` | same | The `CMain::GetFrameDelta()` snapshot stored when `g_unk0x00538120` is set, subtracted from the current delta to give the countdown's elapsed time. |
| 0x00537f78 | `g_unk0x00537f78[7]` | `g_playerEventAwardCode` | StageUI.cpp, Race.cpp | StageUI writes the per-player award code (1, 2, 3, 5, 6, 0xd, 0xe, 0x15 from `RallyData_SetCategoryAwardBit` / `g_categoryAwardBitIndex`) and clears it per player in `StageUI_UpdateDriverEventAwards`. Caution: Race.cpp uses slots 4..6 for unrelated race state (a sound re-trigger flag and the primary start driver), so the name covers only the StageUI use; coordinate with the Race.cpp agent. |
| 0x00537f0c | `g_unk0x00537f0c[6]` | - | StageUI.cpp, Race.cpp, GameMenus.cpp, `tests/check_64bit_race_state_pointers.py` | Not proposed: Race.cpp already documents it as a heterogeneous array (slots 0..4 numeric states/cursors, slot 5 the callback machine) and StageUI writes slots 0..players with unlocked-event indices. The Race.cpp agent owns the decision. |
| 0x0058ca88 | `g_unk0x0058ca88` | `g_raceCallbackMachine` | StageUI.cpp, StageObjects.cpp | `CallbackStateMachine *` whose `count` entries `StageUI_RetireFromRace` and `StageUI_ReleaseSceneAndFadeStage` promote with `CGame::PromoteCallbackEntryByRule`; StageObjects.cpp builds it. |
| 0x0058ca8c | `g_unk0x0058ca8c[4]` | `g_pauseBracketTimer` | StageUI.cpp, StageObjects.cpp | A timer record: `Graphics_StartShapedInterpolationTimer(g_unk0x0058ca8c, 2, 0xd, ...)` in StageObjects.cpp, read back with `Timer_GetValue(g_unk0x0058ca8c[0])` into `g_pauseMenus.bracketFade`, and tested next to `g_pauseMenus.bracketTimer` in `StageUI_UpdatePauseMenu` (input is ignored while either runs). |
| 0x0058cf64 | `g_unk0x0058cf64` | `g_pauseMenuActionRequested` | StageUI.cpp, StageObjects.cpp | Set to 1 by the pause menu item callback `StageUI_NoOpPauseItemEvent`; the race state machine in StageObjects.cpp tests it (`StageTiming_InitRaceDriverRecords(1)`, `Knockout_ApplyCarGroundMaterials`, ...) and clears it after acting. |
| 0x0058cf6c | `g_unk0x0058cf6c` | `g_pauseMenusBuilt` | StageUI.cpp, StageObjects.cpp | Set to 1 at the end of `StageUI_BuildPauseMenus`, to 0 by `StageUI_RetireFromRace`, and StageObjects.cpp calls `StageUI_UpdatePauseMenu` only while it is set. |
| 0x00537df0 | `g_unk0x00537df0` | `g_raceResultLevel` | StageUI.cpp, Game.cpp | Game.cpp stores a `level` in it when a race ends; `StageUI_GetRaceResultValue` returns it, and `StageTiming_RebuildSplitDisplaySlots` branches on 0/1/4 to pick the split layout. |
| 0x00537ef5 | `g_unk0x00537ef5` | `g_raceEndEventFlagged` | StageUI.cpp, Game.cpp | `StageUI_RecordRaceEndEvent(flag)` sets it when its argument is non-zero; Game.cpp's race-end handler only runs the normal end path while it is 0 and clears it with `g_raceEndLatch`. |
| 0x00537564 | `g_unk0x00537564` | `g_surfSndInSample` | StageUI.cpp, Race.cpp | `StageSound_LoadSurfaceVariations` records `Sound_GetSampleCount()` just before loading `30_i00.wav` (`g_strSurfSndIn`), i.e. that sample's index; `Race_UpdateIndependentEngineSound` plays it in sound slot 8, the tarmac sample. |
| 0x00537dc8 | `g_unk0x00537dc8` | `g_surfSndOutSample` | StageUI.cpp, StageUI.h, Race.cpp | Same function records `Sound_GetSampleCount()` just before loading `30_o00.wav` (`g_strSurfSndOut`); `Race_UpdateIndependentEngineSound` plays it in sound slot 9, the "other surfaces" sample. |
| 0x00536fe0 | `g_unk0x00536fe0` | `g_stageMapSplitRows` | StageUI.cpp, RallyData.cpp | Zeroed by `StageUI_FitMapToRoute`; RallyData.cpp tests it to choose between the nearby rank rows and the plain split rows. |
| 0x00588d3c | `g_unk0x00588d3c` | - | StageTiming.cpp, StageObjects.cpp | Only zeroed and compared with 8 / incremented in StageObjects.cpp; StageObjects.cpp is another agent's file, no proposal. |
| 0x00519198 | already renamed | `g_categoryAwardBitIndex` | StageUI.cpp only | `scripts/migrations/race-state-pointers.json` still quotes the old name inside a historical find/replace record; deliberately not edited (it records a past migration, not a live reference). |

## Matching validation

`python3 scripts/match.py StageTiming.cpp StageUI.cpp HudDash.cpp` after the
last edit:

    StageTiming.cpp: 208/253 exact (baseline 208)
    StageUI.cpp: 26/31 exact (baseline 26)
    HudDash.cpp: 18/22 exact (baseline 18)
    3 TUs in 1.3s

Exit status 0, no function lost, no score change on any function of the three
TUs: the renames are byte-neutral. The gate was re-run after each batch (globals,
`CarStageTiming` members, `CarCheckpointRecord` members and type, parameters);
no rename had to be reverted.
