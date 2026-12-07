# Readability round 2 — StageObjects.cpp (agent 1)

## Files handled

- `CMR2Decomp/StageObjects.cpp` (the only source file edited).
- `scripts/renames/024-stageobjects-globals.tsv` (90 rows: 57 globals + 33 parameters).

No other file was edited. The symbol `g_unk0x00591750` was left alone on purpose
(see "Left alone" below).

## Counts

| kind | renamed |
| --- | --- |
| globals (`g_unk0x...`) | 57 |
| parameters (incl. three re-used names in `StageObject_SetCarVisibilityBits`) | 33 |
| locals / members | 0 |

`readability_worklist.py StageObjects.cpp` before/after: 684 -> 229 global
candidates and 428 -> 304 decompiler (param_N) candidates (the counts are
per-reference).

The globals divide into these groups (all evidence in the TSV):
- **Car part view masks** — `g_carPartViewMasks` (43 uses, the largest backlog
  entry): bytes 0..7 per car, 8..14 per part group, one bit per view.
- **Fireworks / debris particles** — `g_particleSlots`, `g_particleSlotCount`,
  `g_particleTexture`, `g_pRocketBillboard`, `g_pSparkBillboard`,
  `g_pBurstDirections`, `g_particleSampleBaseId`, `g_debrisSpawnPositions`,
  `g_eventSpriteStamps16`, `g_fireworksEnabled`, `g_eventAnimationDisabled`,
  `g_carDustPuffCounters`.
- **Tyre-trail rings** — `g_trailWriteIndices`, `g_trailPointAdded`,
  `g_trailOnSoftSurface`, `g_trailWheelColours`.
- **Box/face collision response** (the `0x48c8f0`/`0x48e730` block) —
  `g_collisionImpactNormal`, `g_collisionImpulse`, `g_collisionImpulsePoint`,
  `g_collisionSeparationDelta`, `g_collisionMoveDirection`,
  `g_contactPointDeltaPrev`, `g_contactPointOffset`,
  `g_collisionCornerOrder`, and the recursive frame mover
  (`g_objectFrameDelta`, `g_moveCollisionBoxes`, `g_carMovedThisFrame`,
  `g_carContactIndices`).
- **Replay / ghost** — `g_replayDriverIndex`, `g_replayPendingSlot`,
  `g_replayFreeCallbackRegistered`, `g_ghostAlpha`.
- **Knockout bracket and driver-camera cycle** — `g_knockoutFirstDriver`,
  `g_knockoutSecondDriver`, `g_driverCycleTargetDriver`,
  `g_knockoutFirstTimeDisplay`, `g_knockoutSecondTimeDisplay`,
  `g_knockoutUndecidedMatch`, `g_knockoutHighlightColour`,
  `g_knockoutWinnerNameColour`.
- **Stage lights and view rectangles** — `g_stageLightStateIndex`,
  `g_viewScreenRects`, `g_viewScreenRectPresets`, `g_stagePanelColour`,
  `g_stageFontIndex`.
- **Stage / AI bookkeeping** — `g_aiLayerOutputs`, `g_aiCarRouteEntries`,
  `g_carWallClearance`, `g_approachingCarFlags`,
  `g_sceneNodeCountBefore/AfterModels`,
  `g_stageObjectMeshCountBefore/AfterModels`, `g_cameraSpotCount`,
  `g_stageBracketFadeTimer`, `g_deviceEffectsSupported`.

Parameters fixed (each row cites the branch or callee that fixes it):

- `Collision_ResolveSectorFaceContact` (`0x48e730`): `pContactPoint`,
  `pOtherPoint`, `surfaceSlot`, `surfaceType`.
- `StageObject_CycleDriverCameraSelection` (`0x47bad0`): `buttons`, `player`.
- `View_UpdateDriverCameraCycle` (`0x47b970`): `player`.
- `StageObject_UpdateProjectedDistanceFade` (`0x466100`): `view`.
- `StageObject_SetCarVisibilityBits` (`0x46b790`): `view`, `car`
  (`index` was the car, `car` the view bit).
- `StageObject_AverageWheelGroundLighting` (`0x462aa0`): `car`, `view`.
- `CarDamage_UpdateOrderedCarsOffRoadState` (`0x466570`): `pOrder`, `count`,
  `view`.
- `StageObject_ProjectRotationTableRows` (`0x47ca30`): `pNetwork`.
- `StageObject_ApplyRecursiveFrameDelta` (`0x48c870`): `car`, `otherCar`,
  `moveBoxes`.
- `StageObject_MoveRecursiveBoxCorners` (`0x48c900`): `car`.
- `StageObject_LookupKeyedValuePair` (`0x47cbc0`): `pVariant`, `pNetworkIndex`.
- `StageObject_BuildTypeTableRowOutput` (`0x47c9a0`): `network`, `pDriveState`.
- `StageObject_UpdateRaceSkidTrails` (`0x464cb0`): `view`.
- `CarDamage_RebuildPartBounds` (`0x46acb0`): `car`, `pNode`, `pParts`.
- `StageObject_SetModelSubmeshVisibility` (`0x4694a0`): `damageState`, `part`.
- `StageObject_UpdateEnabledCornerContactFrames` (`0x469e40`): `pCars`,
  `pIndices`, `carCount` (not `count`: the body declares a local `count`, and
  the loop initialiser had to become `count = carCount - 1`).

## Matching validation

Every batch was checked with `python3 scripts/match.py StageObjects.cpp`; the
final runs print only:

```
StageObjects.cpp: 251/354 exact (baseline 251)
  (1.6s)
```

No function became "worse" and no function that was exact stopped being exact.

One rename was rejected during the work: `g_unk0x00591990` cannot be called
`g_collisionContactNormal` because that identifier already names a different
global in `Collision2D.cpp`; re-using it merged the two symbols and cost
`Collision_ResolveSectorFaceContact` 3.3 points (87.70% -> 84.40%). The unique
name `g_collisionImpactNormal` matches cleanly. Lesson for the next round: check
that a new name is not already used anywhere in `CMR2Decomp/` before applying it
(globals have no namespace, so a clash silently redirects every reference).

## Left alone (local, evidence insufficient)

| address | name | what is known | what would settle it |
| --- | --- | --- | --- |
| `0x00591750` | `g_unk0x00591750` | The `CameraSpot` array (0x6c bytes/entry), set by `StageObject_SelectNonemptyRecordList`. | CLAUDE.md: every name except ones starting `g_unk0x00591750` loses seven exact functions of this TU, so the identifier is frozen. The struct and field comments around it already document it. |
| `0x0058e0b0` | `g_unk0x0058e0b0[8]` | `[0] = Race_GetBaseCarCount()` (loop bound over the cars in the AI route/overtake scans); `[1] = 1` (loop bound in `AI_SelectCarsWithinOvertakeWindow`), both stored by `StageObject_SetBaseCarCountAndState`. | A writer of `[1]` other than the constant 1, or a call from multiplayer, would tell whether `[1]` is a player count, a team count or a "single race" flag. |
| `0x0051c9a8` | `g_unk0x0051c9a8` | `0xacb49c`, handed as the opaque `data` argument of `NetRace_FadeOutPlayerScreen` in the knockout teardown states. | The original consumer of that argument (NetRace side) would say what it encodes. |
| `0x00588d38` | `g_unk0x00588d38` | `BYTE *` returned by `Replay_GetStreamFrameState`; never written in this TU. | Its writer (probably a replay function compiled elsewhere or an offset of `g_replayLevelState`) and the caller of the getter. |
| `0x0058ca84` | `g_unk0x0058ca84` | `= param_2 & 0xff` on entry to the knockout race state machine, never read here. | A reader in another state, or the meaning of `param_2` of that entry point (game mode?). |
| `0x00590bfc`, `0x00590bfd` | `g_unk0x00590bfc`, `g_unk0x00590bfd` | `CarPart_ResetDamageThresholds` stores 1 and 2, nothing reads them in this TU. | The reader (they look like a damage-stage range) — probably a function still to decompile. |
| `0x00590d70` | `g_unk0x00590d70` | Cleared by `StageObject_ClearPartTuningState`; no reader. | Its reader in the part-tuning code. |
| `0x00592134` | `g_unk0x00592134` | Getter/setter pair only in this TU (`StageObject_GetStageLightState` / `StageObject_SetStageLightState`, 0x4928f0/0x492900); the neighbours `0x592128/2c/30` belong to TrackCollision.cpp. | The TrackCollision writer/reader that gives the quartet their meaning (probably one of the stage-light reference values). |

## Cross-file proposals (lead applies; not renamed here)

| address | intended name | users (file: uses) | evidence |
| --- | --- | --- | --- |
| `0x0058cf64` | `g_knockoutResultsTimeSettled` | StageObjects 22, StageUI 2 | Set by `StageObject_FormatAnimatedLapTime` when both eased lap times reached their targets and by StageUI; read/cleared all over the knockout state machine to advance to the next state. 22 uses, the largest remaining shared global. |
| `0x005914d4`, `0x005915f4` | `g_contactCountB`, `g_contactCountA` | StageObjects 10/10, Collision2D 8/8 | Contact-list lengths of the A/B sides of `Collision_FindQuadEdgeOverlap`; index the edge and corner arrays below and are reset to 0 before each test. |
| `0x005914a4`, `0x005914c4` | `g_contactEdgesB`, `g_contactCornersB` | StageObjects 5/6, Collision2D 2/12 | Per contact, the edge orientation (0 horizontal / 2 vertical) and the corner index used by `Collision_FindQuadEdgeOverlap`; consumed by the deformation code as `pCar->corners[...]`. |
| `0x00590ec8`, `0x00590ecc` | `g_contactEdgesA`, `g_contactCornersA` | StageObjects 5/4, Collision2D 2/12 | The A-side counterparts. |
| `0x00591930`, `0x005919a0`, `0x005918e0`, `0x00591938`, `0x0059199c`, `0x00591ad0` | `g_impactRecorded`, `g_impactStrongestLength`, `g_impactStrongestImpulse`, `g_impactStrongestNormal`, `g_impactKind`, `g_impactStrongestPoint` | StageObjects 7/5/4/4/4/4, VehiclePhysics 3 | The "strongest impact of the frame" record: a flag, the impulse length compared with the new one, and the impulse/normal/point/kind copied when it wins; `CarDamage_ApplyCollisionDeformImpulse` consumes them. |
| `0x005918d0`, `0x005918d4`, `0x0059195c`, `0x00591960`, `0x005919b8`, `0x00591948` | `g_contactTargetOffsetX/Z`, `g_contactLineOffsetX/Z`, `g_contactRadiusTest`, `g_pPendingContact` | VehiclePhysics 3/3/3/5 | Offsets of the sector's target and line-start points from the car (x and z) and the radius test `FixMul(collisionRadius, 0x13333)`; `g_pPendingContact` is the `FinRecord *` latched for the damage code. |
| `0x0058dda8`, `0x0051f27c` | `g_effectVolumeScale`, `g_volumeUnit` | SurfaceTypes 4/5 | Used as `FixMul(g_unk0x0058dda8, FixMul(dist, g_unk0x0051f27c))` for the volume of distance-attenuated car sounds; `0x51f27c` is the constant 0x10000 (1.0). |
| `0x0051fb00` | `g_surfaceRestitutionAndFriction` | VehiclePhysics 3 | 26 restitution coefficients followed by 26 friction coefficients (its own comment already says so); indexed by the surface type in the collision impulse. |
| `0x0058ddb4`, `0x0051f2d8` | `g_carEngineSampleSlots`, `g_gearWhineLoopStarts` | SurfaceTypes 15/3 | First engine sample slot per car and gear-whine loop start per archive entry; both already carry comments here. |
| `0x0058ca8c`, `0x0058ca88`, `0x0058cf6c`, `0x0058ca6c` | `g_bracketFadeOutTimer`, `g_stageCallbackMachine`, `g_knockoutRaceStateActive`, `g_stageStateField` | StageUI 2/6/4, RallyData 12 | The fade-out timer object, the callback state machine pointer of the in-race machine, its state flag and an `unsigned int` state field. |
| `0x00588d3c` | `g_replayBufferCount` | StageTiming 2 | Incremented per allocated replay buffer, `!= 8` guard before allocating. |
| `0x0067f228` | `g_stageObjectMeshCount` | Mesh 3, Sector 5, Graphics 1 | Grown by `pHeader->objectMeshCount` in Sector.cpp and used to index `g_stageObjects`; the two `...MeshCount...` snapshots here are named after it. |
| `0x00592128`, `0x0059212c`, `0x00592130` | stage-light reference values | TrackCollision 2/3/2 | Getter/setter trio used together with `0x592134`; meaning needs the TrackCollision side. |
| `0x00543708` | `g_trailOnHardSurface` | WheelTrail 2, WheelTrail.h 1 | Set to 1/0 in the opposite branch of `g_trailOnSoftSurface` and tested with it. |

## Avoided traps

- Telescope naming is dangerous here: `g_unk0x00591990` and `g_collisionContactNormal` (Collision2D) are two different globals; a name clash is not a compile error but silently redirects every reference, so each new global name was checked against all of `CMR2Decomp/` before use.
- `StageObject_PositionRearViewLightNodes(unsigned int param_1)` was left as `param_1`: the original re-uses the parameter's stack slot as the light-level scratch value (`CarLight_GetScaledChannelLevels(car, &param_1, &param_1, 4)`), so a readable name would misdescribe half of its uses.
