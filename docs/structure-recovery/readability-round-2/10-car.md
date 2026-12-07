# Readability round 2 — agent 10: car physics and effects

Files handled (exclusive ownership): `CMR2Decomp/Car.cpp`, `Car.h`,
`CarEffects.cpp`, `CarPhysics.cpp`, `CarPhysics.h`, `VehiclePhysics.cpp`.
Renames recorded in `scripts/renames/033-car.tsv` (65 applied rows + 23
proposal rows).

## Counts

| kind | before | renamed | after |
| --- | --- | --- | --- |
| `Car.cpp` globals (`g_unk0x0053...`) | 169 occurrences / 25 distinct names | 25 | 5 occurrences left (`g_unk0x005199c8`, `g_unk0x00519a00`, defined in `Race.cpp` → proposal) |
| `Car.cpp` parameters / locals | 108 decompiler names | 7 parameters + 4 locals (`bVar6`, `local_c`, `local_8`, `local_14`) | 51 (rest are `param_N` of functions whose body does not fix the meaning) |
| `Car.h` `Car` members | 84 `field_0x...` | 21 | 63 (all remaining are used by TUs outside this group, or unused, or in a union overlay) |
| `CarEffects.cpp` globals | 13 occurrences / 3 names | 3 | 0 unknown globals |
| `VehiclePhysics.cpp` externals | 31 occurrences / 8 names | 0 (all cross-file) | 31, with proposals in the TSV |
| `CarPhysics.cpp`, `CarPhysics.h` | 0 | 0 | 0 |

`python3 scripts/readability_worklist.py` before → after: `Car.cpp` 188 → 75
candidates, `Car.h` 84 → 63 fields, `CarEffects.cpp` 17 → 4 (only the
`*0x100` allocations), `VehiclePhysics.cpp` 31 → 31.

## What each renamed group holds

* **View cameras** (all in `Car.cpp`): `g_viewShakeState` / `g_viewShakePhase`
  / `g_viewShakeAmount` are the per-view camera-shake state machine
  (`View_SetShake`, `View_UpdateCamera`); `g_viewBlendTimer` is the switch
  transition (0xc8000 down to 0, negative = idle); `g_viewCameraSwitched` /
  `...Prev` the "camera changed this/previous step" flags;
  `g_viewCameraReferenceMatrices` the per-view matrix the chase/interior
  cameras are placed from; `g_viewCameraLookDistance` the copied
  `CameraRecord::field_0x50` (lookDistance − 1).
* **Per-frame car lists** (`Car_BuildViewOrder`, `Car_BuildRaceOrder`):
  `g_simulatedCarList`/`g_simulatedCarCount` (locally stepped cars),
  `g_renderCarList`/`g_renderCarCount` (the same cars, visual pass),
  `g_remoteCarList` (network/replay-driven cars, count in `g_carOrder[25]`),
  `g_collisionCarList` (cars with pending steps, count in `g_carOrder[44]`).
* **Car reset / overlap test**: `g_otherCarOffset`, `g_otherCarOffsetMax`,
  `g_otherCarDistance`, `g_routeNodeGroundPosition` (scratch of
  `Car_OverlapsOtherCar`).
* **Model reload** (`Car_ReloadModels`): `g_reloadCarIndices`,
  `g_savedCarTypes`, `g_savedCarLightDimmed` (`Car::field_0xb58`),
  `g_savedCarGhostFlags`.
* **Physics / playback scalars**: `g_slopeGripFactor` (0xe666 flat, down to 0
  on steep ground), `g_playbackRateHoldFrames` (6-frame slow-motion hold),
  `g_playbackCameraOverride` (never written by the exe).
* **`Car` members**: the roll-over/tumble state machine
  (`upsideDownSteps`/`verticalPitchSteps`/`onItsSideSteps` →
  `upsideDown`/`verticalPitch`/`onItsSide` → `recoveryActive` →
  `field_0xbf8`), `bodyInverted`, `freeUpperCornerTime`, the wheel ground
  offsets (`wheelGroundOffset`, `wheelGroundOffsetMin`,
  `wheelWobbleTimer`), the load-scaled grip limits (`wheelGripLimitA`,
  `wheelGripLimit2A`), `normalDragScale`, `engineReactionPhase`,
  `groundNormalAligned`, `groundedCornerCount`, `flipActive`, and the
  network height history (`heightPrev`, `heightPrev2`).

## Matching validation

    $ python3 scripts/match.py Car.cpp CarEffects.cpp CarPhysics.cpp VehiclePhysics.cpp
    Car.cpp: 110/143 exact (baseline 110)
    CarEffects.cpp: 16/28 exact (baseline 16)
    CarPhysics.cpp: 5/9 exact (baseline 5)
    VehiclePhysics.cpp: 5/8 exact (baseline 5)

No function changed state and no fuzzy score dropped at any batch boundary
(checked after the identifier batch, after the comment batch and after the
parameter batch). No rename had to be reverted; the slot ties were unchanged
because only parameter and global names changed, plus four locals (`bVar6` →
`forceEqualDriveSplit` in `Car_Spawn`, and `local_c`/`local_8`/`local_14` →
`remainingCars`/`pLastIndex`/`wheelAngleStep` in `Car_IntegrateWheelRotation`,
whose use counts are unique).

Note: the first mechanical pass matched two prototypes instead of the
definitions (`Car_UpdateSuspensionPass`, `Car_ResetToStage`, `Car_PlaceAtStart`,
`Car_OverlapsOtherCar`) and also rewrote `Car_ReloadModels`' third parameter.
Both were repaired by hand before the validation above; `Car_ReloadModels` now
uses `keep` (its value passed to `CarDamage_SetupOrderedCarParts` /
`CarTyres_CommitPlayerWear`).

## Deferred names and what is missing

`Car.h` members left alone because they are read outside this group (a rename
would need every TU edited at once). Proposals with evidence are in the TSV:

| member | users | proposed name |
| --- | --- | --- |
| `field_0x1d4` | Car, StageObjects, TrackCollision | `autoGearShiftRequest` (1 up, 0xff down) |
| `field_0x564[8]` | Car, StageObjects | `cornerAxis8` |
| `field_0x5c4` | Car, VehiclePhysics, Collision2D, FixedPoint, CarEffects, StageTiming, TrackCollision, StageObjects | `velocityDelta` |
| `field_0x5d0` | same | `torqueDelta` |
| `field_0x5dc` | VehiclePhysics, Car, Collision2D, StageObjects | `impactOffsetLocal` |
| `field_0x938` | Car, StageObjects | `wheelWobbleOffset` |
| `field_0xbf8` | Car, StageObjects, FixedPoint | `resetRequested` |
| `field_0xb60` | Car only | `standingStill` |
| `field_0xb74` | Car, CarEffects, FixedPoint, StageTiming, StageObjects | `contactUpright` |
| `field_0xb28` | Car only, but `LayoutChecks.cpp:916` has `offsetof(Car, field_0xb28)` | `wheelsOnGround` |

Members left for lack of evidence (no reader, or overlay walks):

* `field_0x1e8[4]`, `field_0xa6c[4]`, `field_0xa94[4]`, `field_0xb23`,
  `field_0xb40[2]`, `field_0xad6`, `field_0xaea`: never referenced by name
  anywhere in the decompiled sources (`field_0xa94` has the existing "purpose
  not established" comment) — the original may use them by offset only.
* `field_0x1dc`/`field_0x1e0`/`field_0x1e4`: only reset in
  `StageObjects.cpp` (`g_controlCar`) with no reader found.
* `field_0xb44`: written once (`Car_SetupBeforeStart`, 0xff) and never read.
* `field_0xb6c`: cleared by `Car_BuildViewOrder`/`Car_MarkHiddenFromCameras`,
  never read.
* `field_0xb34`'s neighbour `field_0xb35` and the `cornerOnGround` /
  `objectContactState` union: raw cursor walks (the neighbours list starts at
  `field_0xb35[1]`) and an alias with `cornerOnGround[4..7]`, so renaming the
  union members would hide the aliasing.
* `field_0x8fc` and `field_0x938` are read by `StageObjects.cpp` (corner
  height offsets and the wobble offset added to `cornerHeight`). The
  remaining `0x770`, `0x798`, `0x7ac`, `0x96c`, `0x970`, `0x978`, `0xa70`,
  `0xa7c`, `0xa80`, `0xa84`, `0xb42`, `0xb48`, `0xb50`, `0xb58`, `0xb64`,
  `0xb70`, `0xb7c`, `0xb80`, `0xc04`, `0xc14`, `0xc18`, `0xc1c`, `0xc20` are
  read by TUs outside this group and have no meaning established yet. The only
  ones I could describe now are `field_0xb7c`/`field_0xb80`
  (`CFrontend::GetArchiveSecondaryFlagEntry` / `PrimaryFlagEntry` of the car
  type, `field_0xb80` gates the drive-split from `pSetup->powerRatio`) and
  `field_0xb48` (1 manual / 2 automatic gearbox from the driver record, but
  `Car::automaticGearbox` at 0xb9c already exists, so the distinction between
  the two needs checking in `TrackCollision.cpp`/`HudDash.cpp` first).

`VehiclePhysics.cpp` has no in-file unknown globals: its eight `g_unk0x0059...`
names are defined in `StageObjects.cpp` (agent 1) and the `g_unk0x0051fb00`
table too. Proposals (in the TSV): `g_collisionTargetOffsetX/Z`,
`g_collisionTargetDistance`, `g_collisionImpactImpulse/Strength/Valid/Point/
Normal/Kind/FinRecord`, `g_surfaceImpactScale`. The physics there is
`Car.cpp`-independent, so nothing else in the file needed a name.

## Cross-file proposals for the lead

Besides the `Car.h` members and `VehiclePhysics` externals above:

* `0x005199c8` `g_unk0x005199c8[14]` → `g_carTypeRideHeight` (defined in
  `Race.cpp`, used only in `Car_StoreRenderTransforms`: the body up vector is
  scaled by `table[type]`, and by `g_unk0x00519a00[modelClass] + table[type]`
  when the model class differs).
* `0x00519a00` `g_unk0x00519a00[14]` → `g_carTypeRideHeightDelta`.

## Comment coverage

Every renamed global and member has a factual comment above its declaration
(what it holds, its range/units, who writes and who reads it). The two
function-header comments that referred to raw addresses
(`Car_OverlapsOtherCar`'s 0x53ca58/0x53ca24) now use the new names.
