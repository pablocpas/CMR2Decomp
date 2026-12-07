# Readability round 3 — agent 1: `StageObjects.cpp`

File handled: `CMR2Decomp/StageObjects.cpp` only. Rows are in
`scripts/renames/034-stageobjects.tsv` (62 rows: 43 applied renames and 19
cross-file `PROPOSAL` rows).

## Counts

`readability_worklist.py StageObjects.cpp` before/after:

| kind | before | after |
| --- | --- | --- |
| `globals` (references) | 159 | 144 |
| `decompiler` (`param_N`/`uVarN`/`local_c`, references) | 304 | 48 |
| `fields` | 7 | 6 |

| kind | renamed |
| --- | --- |
| globals (file-local) | 4 |
| parameters (14 functions, plus their prototypes in this file) | 31 |
| locals (`uVarN`, `local_c`, `bVarN`) | 7 |
| struct field (`EventRec::drawnFrames`) | 1 |
| **applied total** | **43** |
| cross-file proposals | 19 |

### Globals (all four were the only file-local `g_unk*` with a readable owner)

| address | name | evidence |
| --- | --- | --- |
| `0x00588d38` | `g_stageDataWriteCursor` | `Replay_GetStreamFrameState` returns it, nothing here writes it; StageTiming copies the .tm? profile at that address and advances it. |
| `0x005918d4` | `g_contactLineOffsetX` | edge line-start x offset from the car (`g_collisionLineStart.x - position.x`), sign-tested into `nearX`. |
| `0x00591960` | `g_contactLineOffsetZ` | the z companion of the above. |
| `0x00592134` | `g_stageSkyUpY` | set to 0x10000 by `StageObject_SetLighting`, read as `offset.y` of the sky node's up vector. |

### Parameters

`StageObject_DrawProjectedViewIcon` (`viewIndex`), `CarDamage_BuildPartVertexBuffer`
(`car`, `pNode`), `StageObject_QueueOrEvictMovingObject` (`pEntry`, `sector`,
`car`), `StageObject_SpawnCarWheelSkidEffects` (`car`), `CarSkid_EmitSlippingWheelEffects`
(`wheel`, `slip`), `CarSkid_SpawnWheelDustPuff` (all eight: `eventIndex`, `baseX`,
`baseY`, `offsetX`, `offsetY`, `dirX`, `dirY`, `randomRange`),
`Knockout_UpdateRaceStateAndFades` (`pMachine`, `stateIndex` —
`CGame::RunStateUpdateCallbacks` calls `func(pMachine, stateIndex)`),
`CarPhysics_UpdateWheelSlipAndVelocityDamping` (`pCar`),
`CarInterior_IntegrateDriverPose` (`pRecord`, `pRef`),
`AI_FindClosestCarInAngleWindow` (`car`, `pMode`, `routeNode`, `pDriveState`),
`CarDamage_StepClimbingCarRecords` (`pOrder`, `count`),
`Replay_InitObjectListCarState` / `Replay_InitMeshListCarState` (`car`),
`StageObject_ApplyInterpolatedNodeMatrices` (`view`, unused by the body; the
caller passes `maskedView`).

Seven `extern` declarations in this file were also aligned with the parameter
names of their definitions elsewhere (no rename in the owning TU, so not in the
TSV): `Scene_ApplyGroundLightToMeshTree(..., nodeLightLevel)` (SceneNode.cpp),
`StageTiming_FlagCarPartBreaks(..., suppressEffects)`,
`StageTiming_PlaceEventStartingGrid(keepGridSide)`,
`StageTiming_ResetParticipatingDriverRecords(fromRecord)`,
`StageObject_IntegrateViewDeformationGrid(advanceParticleCount, rec, view)` and
`CarPart_ResolveLocalPointGroundContact(lineIndex)` (all StageTiming.cpp), and
`NetRace_ScaleViewAngleByDistance(view, car, angle)` (NetRace.cpp).

### Locals

`group2C`/`group30` (`StageObject_SetModelSubmeshVisibility`: the `value`
arguments of `Game_SetTriangleField2CByGroup`/`Field30ByGroup`), `modeSlot`/
`resultValue` (`View_UpdateDriverCameraCycle`), `framesFixed` (both scopes of
`CarInterior_UpdateSteeringBlendFraction`), `allAxlesCompressed` and
`impactCandidate` (`CarDamage_UpdateSuspensionImpactContacts`).

## Matching validation

Every batch was gated with `python3 scripts/match.py StageObjects.cpp`; the final
runs print only:

```
StageObjects.cpp: 251/354 exact (baseline 251)
  (1.6s)
```

and no `worse` / `worse fz` line. No rename was rejected.

### Header adaptation (not a rename)

Agent 8 split `BillboardDef::field_0x20` into `short rotation; BYTE shade; BYTE
flags;` in `Graphics.h`, which broke this TU at `Fireworks_Init`
(`->field_0x20 = 0`). The original instruction there is
`mov word ptr [ecx + 0x20], bx`, i.e. only the rotation is cleared, so the call
site now reads `((BillboardDef *)g_pRocketBillboard)->rotation = 0;`. A dword
store through the new field (the old semantics) dropped `Fireworks_Init` to
81.67% (86.39% fuzzy, 89.44% stack-blind); the word store keeps it at its
baseline 81.83% (86.55% fuzzy, 89.60% stack-blind).

## Left alone

File-local globals without a reader (a name would be a guess):

| address | name | what is known | what would settle it |
| --- | --- | --- | --- |
| `0x00591750` | `g_unk0x00591750` | the `CameraSpot` array | CLAUDE.md: every other name loses seven exact functions of this TU. |
| `0x0058e0b0` | `g_unk0x0058e0b0[8]` | `[0] = Race_GetBaseCarCount()` (bound of the whole-car scan in `AI_FindClosestCarInAngleWindow`), `[1] = 1` (bound of the per-car scans in `AI_SelectCarsWithinOvertakeWindow` and of the car draw helpers), both stored by `StageObject_SetBaseCarCountAndState`. A comment now records this. | another writer of `[1]`, or a caller from multiplayer, to decide player count vs single-race flag. |
| `0x0051c9a8` | `g_unk0x0051c9a8` | `0xacb49c`, passed as the opaque `data` argument of `NetRace_FadeOutPlayerScreen`. Already carries a comment. | the NetRace consumer of that argument. |
| `0x0058ca84` | `g_unk0x0058ca84` | low byte of the `stateIndex` argument of the in-race callback, never read here. Comment added. | a reader in another state (none in the project). |
| `0x00590bfc`, `0x00590bfd` | `g_unk0x00590bfc`, `g_unk0x00590bfd` | `CarPart_ResetDamageThresholds` stores 1 and 2 next to the part damage thresholds/indices; no reader in the project. Comment added. | the code that consumes the pair (damage stage?). |
| `0x00590d70` | `g_unk0x00590d70` | cleared by `StageObject_ClearPartTuningState`; no reader. Comment added. | its reader in the part-tuning code. |
| `0x0058e088` | `g_unk0x0058e088[6]` | the original addresses the AI projection rows as `0x58e088 + layer * 0x30` (the row before `g_aiLayerOutputs`); the 24 bytes themselves are never touched here because the code addresses `g_aiLayerOutputs` directly. Comment added. | whether the original really declared a separate row buffer or a 0x30-byte header of the projection storage. |

Parameters left with the decompiler name because the *same slot* is overwritten
with a different meaning (round 2's rule):

- `StageObject_PositionRearViewLightNodes(unsigned int param_1)` — the slot is
  the light-level scratch of `CarLight_GetScaledChannelLevels`.
- `StageObject_PositionSplitViewNodes(int param_1)` — `StageObject_GetStageLightState(&param_1)`
  reuses it after `car = param_1`.
- `uVar15`/`uVar16` in `CarDamage_UpdateSuspensionImpactContacts` — used first
  as `RallyDataState()`/`CMain::GetFrameDelta()` and then as volume/tick.

Struct fields without evidence: `EventRec::field_0x8[8]`,
`DebrisSlot::field_0xc/0x588/0x698`, `CameraSpot::field_0x0` (ON-DISK struct,
only returned as an AI state byte), `AIRouteNodeInfo::field_0x0` (ON-DISK).

## Cross-file proposals (lead applies; not renamed here)

All 19 are `PROPOSAL` rows in the TSV. Users counted with grep over
`CMR2Decomp/`:

| address | proposed name | users (file: references) |
| --- | --- | --- |
| `0x0058cf64` | `g_raceStateAdvanceRequest` | StageObjects 22, StageUI 1 |
| `0x0058ca8c` | `g_bracketFadeOutTimer` | StageObjects 8, StageUI 2 |
| `0x0058ca88` | `g_stageCallbackMachine` | StageObjects 5, StageUI 6 |
| `0x0058cf6c` | `g_inRacePauseMenuActive` | StageObjects 2, StageUI 4 |
| `0x0058ca6c` | `g_movingSectorEntryCount` | StageObjects 2, RallyData 12 |
| `0x00588d3c` | `g_replayBufferCount` | StageObjects 5, StageTiming 2 |
| `0x0067f228` | `g_stageObjectMeshCount` | StageObjects 5, Mesh 3, Sector 5, Graphics 1 |
| `0x00543708` | `g_trailOnHardSurface` | StageObjects 5, WheelTrail 2 + header 1 |
| `0x0051fb00` | `g_surfaceRestitutionAndFriction` | StageObjects 5, VehiclePhysics 3 |
| `0x00591930` | `g_impactRecorded` | StageObjects 7, VehiclePhysics 3 |
| `0x005919a0` | `g_impactStrongestLength` | StageObjects 5, VehiclePhysics 3 |
| `0x005918e0` | `g_impactStrongestImpulse` | StageObjects 4, VehiclePhysics 2 |
| `0x00591938` | `g_impactStrongestNormal` | StageObjects 4, VehiclePhysics 2 |
| `0x0059199c` | `g_impactKind` | StageObjects 4, VehiclePhysics 2 |
| `0x00591ad0` | `g_impactStrongestPoint` | StageObjects 4, VehiclePhysics 2 |
| `0x00591948` | `g_pPendingContact` | StageObjects 2, VehiclePhysics 5 |
| `0x005918d0` | `g_contactTargetOffsetX` | StageObjects 4, VehiclePhysics 3 |
| `0x0059195c` | `g_contactTargetOffsetZ` | StageObjects 4, VehiclePhysics 3 |
| `0x005919b8` | `g_contactRadiusTest` | StageObjects 4, VehiclePhysics 3 |

Two of these refine names round 2 wrote:

- `0x0058cf64`: round 2 said `g_knockoutResultsTimeSettled`. StageUI's
  `StageUI_NoOpPauseItemEvent` also sets it (pause menu item), so the flag is a
  general "advance the in-race state" trigger, not only the animated-time
  settle.
- `0x0058cf6c`: round 2 said `g_knockoutRaceStateActive`; the only two writers
  are `StageUI_BuildPauseMenus` (=1) and `StageUI_RetireFromRace` (=0), and the
  reader is `if (flag) StageUI_UpdatePauseMenu()`, so it is the pause-menu flag.

Naming conflict to settle before applying: agent 9 proposed
`g_collisionTargetDeltaX/Z` for `0x005918d0` / `0x0059195c` (round 3 TSV
`042-input-sound-physics.tsv`), while round 2 proposed `g_contactTargetOffsetX/Z`.
This file now contains the matching line-side names `g_contactLineOffsetX` /
`g_contactLineOffsetZ` (round 2's plan), so applying round 2's
`g_contactTargetOffsetX/Z` keeps the four consistent; agent 9's names would
leave a `g_contactLine*` / `g_collisionTargetDelta*` mix.
