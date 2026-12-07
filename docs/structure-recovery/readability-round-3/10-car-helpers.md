# Readability round 3 — agent 10: car helpers, sectors, main and leaderboards

Files handled (exclusive ownership): `CMR2Decomp/Car.cpp`, `Car.h`,
`CarEffects.cpp`, `CarPhysics.cpp`, `CarPhysics.h`, `Sector.cpp`, `Sector.h`,
`AIHelper.cpp`, `AIReferenceRoute.h`, `AINetwork.h`, `main.cpp`,
`NetworkLeaderboards.cpp`. Renames recorded in
`scripts/renames/043-car-helpers.tsv` (21 applied rows + 32 proposal rows).

`CMR2Decomp/main.h` and `CMR2Decomp/LayoutChecks.cpp` were touched only where a
rename required it: `main.h` is the declaration half of `main.cpp` (the two
`CMain` statics and two parameter names) and nobody else owns it; the
`LayoutChecks.cpp` edits are the mechanical `offsetof(Car, ...)` and check-name
updates for `Car::wheelsOnGround`.

## Counts

| kind | before | renamed | left |
| --- | --- | --- | --- |
| `Car.h` `Car` fields | 55 `field_0x...` | 1 | 54 (all read outside this group → proposals) |
| `Car.h` `CarCornerGrip` fields | 4 | 3 | 1 (`field_0x14`, no reader in `Car.cpp`) |
| `Car.h` `CarNetRecord` fields | 4 | 0 | 4 (only `NetRace.cpp` reads them → proposals) |
| `Car.cpp` parameters / local type | 4 parameters + `Unk00423ee0Block` | 4 + 1 | 0 (the remaining `param_N` are prototypes of functions defined in other TUs) |
| `CarEffects.cpp` locals / parameters | 2 | 2 | 0 |
| `Sector.cpp`/`Sector.h` globals | 2 | 2 | 0 |
| `Sector.h` `Sector` members | 1 used | 1 | 3 unused (`field_0xc`) or write-only (`field_0x80`, `field_0x84`) |
| `main.cpp`/`main.h` | 2 statics + 2 parameters | 4 | 0 |
| `NetworkLeaderboards.cpp` globals | 2 | 2 | 0 |
| `AIHelper.cpp` locals | 1 | 1 | 0 |
| `VehiclePhysics`, `CarPhysics`, `CarPhysics.h`, `AIReferenceRoute.h`, `AINetwork.h` | 0 | 0 | 0 |

`python3 scripts/readability_worklist.py` before → after: `Car.cpp` 62 → 45
(the 24 remaining `param_N` are prototypes of `CarDamage_ApplyCollisionDeformImpulse`,
`ForceFeedback_UpdatePlayerSlot`, `StageTiming_PlaceCarViewNodesAndBody`,
`CarDamage_StepClimbingCarRecords`, `ChaseCamera_Start/Update`,
`StageObject_InterpolateReferenceMatrix` and `View_PlaceCarCamera`, all defined
in other TUs, so their parameters must be renamed together with those
definitions), `Car.h` 63 → 59 fields, `Sector.cpp` 35 → 31, `Sector.h` 11 → 8,
`main.cpp` 9 → 4 (the two `g_fpsWarmup` references and two DirectDraw vtable
offsets), `NetworkLeaderboards.cpp` 9 → 1 (the `0x2088` buffer-size literal),
`AIHelper.cpp` 5 → 0; `CarEffects.cpp` 4 and `CarPhysics.cpp` 1 are unchanged
(stride literals only).

## What was renamed

* **`Car.h` — `Car::wheelsOnGround`** (`field_0xb28`): `Car_ShareWeightOnWheels`
  counts the wheels within 0xcccc of their ground height and divides the mass by
  the count. Only `Car.cpp` reads it, so it could be applied; `LayoutChecks.cpp:916`
  had the `offsetof` check and was updated (`CarState_wheelsOnGround_Check`).
* **`CarCornerGrip`** (only used in `Car.cpp`; `Car_UpdateSurfaceParams` in
  SurfaceTypes.cpp fills the same records through its own `CarSurfaceGripOutput`
  overlay, unaffected by the rename):
  `field_0x18` → `spinPeakDecay` (decay of the wheel-spin peak hold in
  `Car_FilterWheelSpin`, table `g_surface0x51e2b8`),
  `field_0x1c` → `wobbleOffsetScale` (table `g_surface0x51e4f8`),
  `field_0x20` → `wobbleTimeScale` (table `g_surface0x51e5b8`).
* **`Sector.cpp`/`Sector.h`** — `g_unk0x006ed5e8` → `g_sectorGridMinX`
  (`minX - halfSize`), `g_unk0x006ed5ec` → `g_sectorGridMaxZ` (`halfSize + maxZ`),
  both written once by `Sector_RebuildStageGrid` and never read;
  `Sector::field_0x18` → `objectCount` (incremented for every `g_stageObjects[i]`
  linked into the sector).
* **`main.cpp`/`main.h`** — `m_unk0x00663dbc` → `m_inactiveStartTime`,
  `m_unk0x00663dc0` → `m_inactiveDuration`; `CMain::SetGameActiveState`'s
  `param1` → `active`, `CMain::CreateGameWindow`'s `param_4` → `wndProc`.
  Note: `CGame::m_isActive` is **1 while the game is in the background**
  (`CMain::Initialize` blocks in `GetMessage` then; WM_SIZE minimised/maxhide and
  WM_ACTIVATEAPP `wParam == 0` call `SetGameActiveState(1)`), and the function's
  own header comment already said "plus the inactive time", so the two stored
  values are the start and the length of the *inactive* period, not the active
  one.
* **`NetworkLeaderboards.cpp`** — `g_unk0x00533900` → `g_publishedLeaderboard`
  (0x104 = `sizeof(NetworkLeaderboard)`, filled by `NetworkLeaderboard_PublishBoard`),
  `g_unk0x00535b8c` → `g_publishedLeaderboardValid`.
* **`AIHelper.cpp`** — `uVar1` → `difficulty` (the two
  `GetConfiguredDifficulty()` reads).
* **`Car.cpp`** — `Car_BalanceTwoPlayerRideHeight` `param_1/2/3` →
  `pCars`/`pOrder`/`carCount`, `Car_ResetBodyBasis` `param_1` → `pCar`;
  `Unk00423ee0Block` → `MatrixWordBlock` (the 16-word matrix copy of
  `CameraState_Copy`).
* **`CarEffects.cpp`** — `Car_ShatterWindow`'s `param[2]` → `ownerData`,
  `CarEffects_InitParticleOwnerData`'s `void *param` → `pOwnerData`.

## Matching validation

    $ python3 scripts/match.py Car.cpp CarEffects.cpp CarPhysics.cpp Sector.cpp AIHelper.cpp main.cpp NetworkLeaderboards.cpp
    Car.cpp: 110/143 exact (baseline 110)
    CarEffects.cpp: 16/28 exact (baseline 16)
    CarPhysics.cpp: 5/9 exact (baseline 5)
    Sector.cpp: 12/16 exact (baseline 12)
    AIHelper.cpp: 2/2 exact (baseline 2)
    main.cpp: 13/13 exact (baseline 13)
    NetworkLeaderboards.cpp: 15/15 exact (baseline 15)

No function changed state and no fuzzy score dropped at any batch boundary. No
rename had to be reverted.

**No `FASTCMP_SYMS` bridge is needed** for the two `CMain` statics: their
`// GLOBAL: CMR2 0x00663dbc` / `0x00663dc0` markers were added above the
*definitions* in `main.cpp` as well as in `main.h`, and that is the key
`fastcmp.annotated_globals()` uses for the class-qualified symbol. (Without the
definition-side marker `main.cpp` reports `SetGameActiveState` 13/13 → 12/13
exact, 100 % → 92.31 % fuzzy; with it the baseline holds.)

`python3 scripts/check_renames.py scripts/renames/043-car-helpers.tsv` →
`21 renames checked, 32 proposals and 0 unchanged rows skipped, 0 failures,
0 warnings`.

## Proposals for the lead (all in the TSV, every user is outside my file group)

`Car.h` is included by every TU, so the remaining `Car` members and the
`CarNetRecord` fields are only proposals. New proposals this round (25 `Car`
members):
`field_0x2dc` `stepEndPosition` (NetRace), `field_0x770` `upperCornerHeight`
(StageObjects), `field_0x798` `inverseEngineSpeedLimit` (SurfaceTypes,
StageObjects), `field_0x7a8` `engineSpeedPrev` (FixedPoint), `field_0x7ac`
`engineSoundSpeed` (SurfaceTypes, StageObjects), `field_0x96c`
`upperCornerHoldTimer` (Collision2D, VehiclePhysics, FixedPoint, StageObjects),
`field_0x970` `resetGraceTimer` (Collision2D), `field_0xa70` `lightLevel`
(CarPhysics, CarEffects, StageObjects, RallyData, WheelTrail), `field_0xa7c`
`outOfBoundsResetTimer`, `field_0xa80` `noGroundTime` (both StageObjects),
`field_0xa84` `cheatHandbrakeSlide` (TrackCollision, SurfaceTypes), `field_0xb1f`
`postShiftWheelLoadTimer` (TrackCollision), `field_0xb42` `deformCooldown`
(StageObjects), `field_0xb45` `shakeTimer` (NetRace), `field_0xb48`
`driverGearboxMode` (TrackCollision, StageObjects), `field_0xb50`
`partDamageEnabled`, `field_0xb58` `lightsDimmed`, `field_0xb70`
`hiddenFromAllCameras`, `field_0xb7c` `secondaryModelFlag`, `field_0xb80`
`primaryModelFlag`, `field_0xc14` `resetEventFlag`, `field_0xc18`
`remoteControlled` (Collision2D, StageObjects), `field_0xc1c` `networkControlled`
(NetRace), `field_0xc20` `snapToGround` (FixedPoint, StageObjects),
`field_0xb64` `skipGroundContact` (many files).

`CarNetRecord`: `field_0xb4` `heightSmoothed`, `field_0xbc` `height`,
`field_0xc0` `heightDelta`, `field_0xe4` `menuOpen` (all only in `NetRace.cpp`).

Globals: `0x005210ac` `g_unk0x005210ac` → `g_fpsWarmup` (`main.cpp` defines it,
`Graphics.cpp` already aliases it with `#define g_fpsWarmup g_unk0x005210ac`; the
lead should drop that define when applying), `0x0067f228` `g_unk0x0067f228` →
`g_stageObjectMeshCount` (`Graphics.cpp` defines it; `Mesh.cpp`, `Sector.cpp`,
`StageObjects.cpp` use it), `0x0072d56c` `CGraphics::m_unk0x0072d56c` →
`m_sectorGridBuilt` (`Graphics.h/.cpp`, `Sector.cpp`, `Game.cpp`).

The ten round-2 `Car` proposals (`field_0x1d4`, `field_0x564`, `field_0x5c4`,
`field_0x5d0`, `field_0x5dc`, `field_0x8fc`, `field_0x938`, `field_0xb28`
(now applied here), `field_0xb60`, `field_0xb74`, `field_0xbf8`) still stand;
`field_0xb28`'s row in `033-car.tsv` is superseded by the applied row in
`043-car-helpers.tsv`. The two `Car.cpp` globals that were already proposals in
round 2 are unchanged and still need the lead: `0x005199c8` →
`g_carTypeRideHeight` and `0x00519a00` → `g_carTypeRideHeightDelta` (defined in
`Race.cpp`, used only in `Car_StoreRenderTransforms`).

## Deferred names and what is missing

* `Car::field_0x1e8[4]`, `field_0xa6c[4]`, `field_0xa94[4]`, `field_0xad6[0x28]`,
  `field_0xaea[0x14]`, `field_0xb23[1]`, `field_0xb40[2]`, `field_0xbac[4]`,
  `field_0xbcc[4]`: never referenced by name anywhere in the sources. The `0xad6`
  block is a union with `contactSurfaces[2][5]` and `0xbac`/`0xbcc` with
  `cornerOnGround`/`objectContactState`; naming the overlays would hide the
  aliasing the original relies on.
* `Car::field_0x1dc`, `field_0x1e0`, `field_0x1e4`: only reset by
  `StageObjects.cpp` (`g_controlCar`), no reader found.
* `Car::field_0xb44`: written once (`Car_Spawn`, 0xff) and never read.
* `Car::field_0xb45`: I proposed `shakeTimer`; kept as a proposal only because
  `NetRace.cpp` (agent 4) reads it.
* `Car::field_0xb6c`: cleared by `Car_BuildViewOrder`/`Car_MarkHiddenFromCameras`,
  never set or read in the decompiled code.
* `Car::field_0xb64`: only ever *cleared* in the decompiled code, yet it gates
  ground sampling and object collision in four other TUs; `skipGroundContact`
  describes what the readers test, but where the original sets it is unknown.
* `Car::field_0xc04[2]`: `[0]` is "the body tipped past vertical" (drives the
  on-car camera), `[1]` the post-reset collision grace. Two different meanings in
  one array, so no single name; left for a round that can split the fields.
* `Car::field_0xc14` proposed as `resetEventFlag`, but the exe only consumes it
  through the car sound sample (`flag27`), so the exact sound-side meaning is
  unconfirmed.
* `Sector::field_0x80` / `field_0x84`: written by the culling pass (0 / 1) and by
  `LayoutChecks`, but no reader in the decompiled sources; naming them would be a
  guess about the portal/visibility consumer.
* `Sector::field_0xc`, `StageObject::field_0x10/0x15/0x58`, `SectorMesh::field_0x0/0x14`,
  `MeshFileHeader::field_0x0/0x8/0x24/0x2c`, `C3DFileHeader::field_0x8`: on-disk
  padding, never referenced.
* `CarEffects.cpp` / `CarPhysics.cpp`: the only remaining worklist entries are
  fixed-point strides (`*0x100`, `*0x1680`) and the `Particle` struct's
  `field0x..` members, which live in `Particle.h` and are outside this group.

## Note on `g_unk0x0067f228`

The `// GLOBAL: CMR2 0x0066f124` line at `Sector.cpp:53` precedes (and belongs
to) `void *g_meshesBySize[8192];`; the `extern int g_unk0x0067f228;` after it has
no marker of its own. The real address of `g_unk0x0067f228` is `0x0067f228`,
taken from its definition in `Graphics.cpp`, and the proposal row uses it.
