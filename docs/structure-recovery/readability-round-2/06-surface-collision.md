# 06 - surface and collision names

Files handled: `CMR2Decomp/SurfaceTypes.cpp`, `CMR2Decomp/Collision2D.cpp`,
`CMR2Decomp/Collision2D.h`, `CMR2Decomp/TrackCollision.cpp`,
`CMR2Decomp/TrackCollisionData.h`.

The headers needed no rename: everything still unnamed in `Collision2D.h` is a
`CollisionBox` member that is already meaningful (`built`,
`hasSecondaryVertices`) and `TrackCollisionData.h`'s `field_0x2`/`field_0x12`
are read from `StageTiming.cpp` and `LayoutChecks.cpp` (not my files) and have
no evidence yet beyond their offsets. No layout, type or declaration-order
change; `// GLOBAL:` annotations untouched.

All rows are in `scripts/renames/029-surface-collision.tsv` (53 applied rows,
17 cross-file proposals marked `PROPOSAL (cross-file, NOT applied)`).

## Counts

| file | globals renamed | parameters renamed | comments added |
| --- | --- | --- | --- |
| SurfaceTypes.cpp | 43 | 0 | 43 declaration comments + 3 function doc fixes |
| Collision2D.cpp | 3 | 4 (2 functions x 2) | 3 + 2 extern-block comments |
| TrackCollision.cpp | 3 | 0 | 3 |
| **total** | **49** | **4** | |

Worklist candidates before -> after (`readability_worklist.py`):
SurfaceTypes.cpp 345 -> 58, Collision2D.cpp 52 -> 57 (the two `param_1/param_2`
pairs became `pCarA/pCarB`; the remaining 57 rows are 8 cross-file globals),
TrackCollision.cpp 54 -> 23.

## What the SurfaceTypes globals are

The cluster 0x58dd60-0x58df90 is the per-player (two entries) sound state of
`SurfaceSound_UpdatePlayerLoops` / `Surface_UpdatePlayerEngineSounds` /
`Surface_UpdatePlayerSkidSound`. The per-player sample ids are
`g_unk0x0058ddb4[i] + N`, where `Surface_LoadCarEngineSounds` loads the car
archive in a fixed order; that order is what the new names follow:

    +0 fs-<car>.wav   +1 rs-   +2 fm-   +3 rm-   +4 whine.wav
    +5 ft-            +6 rt-   +7 chatter.wav
    +8..+11 det1..det4   +12 detidle.wav   +13 radio_inside.wav
    +14 radio_outside.wav

so the handles are `g_frontSlowSoundHandle`, `g_rearSlowSoundHandle`,
`g_frontMidSoundHandle`, `g_rearMidSoundHandle`, `g_skidSoundHandle`,
`g_frontTurboSoundHandle`, `g_rearTurboSoundHandle`,
`g_detonationSoundHandle`, `g_radioInsideSoundHandle`,
`g_radioOutsideSoundHandle`, each with the sample and curve in its comment.
The pair of timestamps (`g_skidDipStartTime`, `g_gearRiseTime`) and the
per-camera volume scales (`g_*VolumeScale`, with the outside/in-car values in
the comments) are the other half of that state.

While reading it, one earlier comment was corrected: the "skid level" of
`Surface_UpdatePlayerSkidSound` is `pState[3]`, which
`SurfaceSound_UpdatePlayerLoops` fills from `Car::gear`; the volume dip is
therefore a gear-change dip (gears 1..3), and `g_currentGear`/`g_previousGear`
are the same values the engine-sound function uses for the backfire switch.

## Collision2D / TrackCollision

`g_pContacts0x005915e0` / `g_pContacts0x00591394` became `g_pContactBoxA` /
`g_pContactBoxB` (42 + 39 uses): `Collision_TestOrderedCarPairs` points them at
`g_carCollisionBoxes[pOrder[i]]` / `[pOrder[j]]` before building both boxes, and
the stage-object code points B at the object's box. `g_unk0x005913f4` holds the
last pair's sector-overlap result (only store). In `TrackCollision.cpp` the
three auto-gearbox steering globals are the maximum wheel angle
(`maxSteeringAngleDegrees * 0x1680`), the signed steering torque and the return
torque of `AutoGear_IntegrateDigitalSteering`.

## Cross-file proposals (not applied)

All of these are used outside my files, so only the TSV row exists; each is
recorded with its users and evidence.

| address | proposed name | users |
| --- | --- | --- |
| 0x0058ddb4 | `g_carSoundFirstSampleId` | SurfaceTypes.cpp, StageObjects.cpp |
| 0x0058ddc8 | `g_nearestEngineSoundHandles` | SurfaceTypes.cpp, StageObjects.cpp |
| 0x0058dda8 | `g_soundVolumeScale` | StageObjects.cpp (def), SurfaceTypes.cpp |
| 0x0058dc58 | `g_stageMenuSoundBase` | SurfaceTypes.cpp (def), StageObjects.cpp |
| 0x0051f27c | `g_rearTurboVolumeScale` | StageObjects.cpp (def), SurfaceTypes.cpp |
| 0x0051f2d8 | `g_rearWhineLoopStart` | StageObjects.cpp (def), SurfaceTypes.cpp |
| 0x00591390 | `g_carContactResolved` | StageObjects.cpp (def), Collision2D.cpp |
| 0x005913f8 | `g_carContactList` | StageObjects.cpp (def), Collision2D.cpp |
| 0x005915f4 | `g_boxAContactCornerCount` | StageObjects.cpp (def), Collision2D.cpp |
| 0x005914c4 | `g_boxAContactCornerIndices` | StageObjects.cpp (def), Collision2D.cpp |
| 0x00590ec8 | `g_boxAContactFaces` | StageObjects.cpp (def), Collision2D.cpp |
| 0x005914d4 | `g_boxBContactCornerCount` | StageObjects.cpp (def), Collision2D.cpp |
| 0x00590ecc | `g_boxBContactCornerIndices` | StageObjects.cpp (def), Collision2D.cpp |
| 0x005914a4 | `g_boxBContactFaces` | StageObjects.cpp (def), Collision2D.cpp |
| 0x00592128 | `g_stageHeightShiftMode` | StageObjects.cpp (def), TrackCollision.cpp |
| 0x0059212c | `g_stageHeightShiftOld` | StageObjects.cpp (def), TrackCollision.cpp |
| 0x00592130 | `g_stageHeightShiftNew` | StageObjects.cpp (def), TrackCollision.cpp |

The six contact arrays are one scratch set written by
`Collision_TestOrientedBoxCornerOverlap` (StageObjects.cpp): for box A its
corner count, corner indices and the face of box B each leaves through (0 =
`axisA`/halfWidth, 2 = `axisB`/halfLength), and the mirrored set for box B.
`g_boxAContactFaces` / `g_boxBContactFaces` were verified against both writers
(0x488640 in StageObjects and the car/object response 0x487f60) and against
`Collision_SeparateCarBoxes`, which pushes box A's corners along box B's axes.

## Left alone, with what is missing

- `g_unk0x0058dd98` (SurfaceTypes.cpp) - a one-shot scheduling flag: set when
  the next random-pop interval is derived from a low (idle) pitch, cleared by
  the timer branch and by the high-revs/pop branch; when set, the pop branch
  only fades the playing detonation instead of starting another. The
  interaction is clear enough to describe but not enough to name it without
  guessing; needs the original source or a behavioural test.
- `g_unk0x0058dda0` - single store (`= now`) next to `g_oneShotSoundLastTime`
  in the high-revs-pop activation; no reader in the sources. A name
  (`g_highSpeedPopLastTime`) would be a guess.
- `g_unk0x0058de18` - only written (`= -1`) in
  `SurfaceSound_ResetPlayerParameters`; no reader.
- `g_unk0x0058dc5c` - only written (`= -1`) in `Surface_ConfigureMenuInput`;
  neighbours `g_unk0x0058dc58` (menu sound ids) and `0x58dc60` give no reader.
- `g_unk0x005918d8` (TrackCollision.cpp) - the only use in our sources is
  `g_unk0x005918d8 = 0` at the start of `TrackCollision_LoadFinishRecords`; it
  is a byte in the collision block with no reader, so a name ("finish table
  reloaded"?) would be unsupported. Original code at 0x490c30 writes it but our
  sources never read it.
- `g_surface0x51e2b8`, `g_surface0x51e4f8`, `g_surface0x51e5b8`,
  `g_surface0x51e678`, `g_surface0x51e738` (SurfaceTypes.cpp) still carry their
  data addresses: each is copied into a `CarCornerGrip` field that is still
  `field_0x14`/`0x18`/`0x1c`/`0x20`, so a name would state nothing more than
  the field does. They need the CarCornerGrip member meanings (Car.h, agent
  10).
- `Collision_SphereVsBox(CollisionBox *param_1, ...)`: `param_1` is the box
  under test and the body already keeps a `pBox` alias for it (matching
  sensitive), so a second name would hurt more than help. Deferred.
- `NetRace_ScaleViewAngleByDistance(int param_1, int param_2, ...)`,
  `RallyData_GetDriverSelectGridSlot(int param1)` and
  `CarDamage_ApplyCollisionDeformImpulse(..., int *param_2, ...)` are
  declarations of other TUs' functions; renaming only the declaration would
  desynchronise the names, so they wait for the owning files.

## Matching validation

    python3 scripts/match.py SurfaceTypes.cpp Collision2D.cpp TrackCollision.cpp

    SurfaceTypes.cpp: 14/19 exact (baseline 14)
    Collision2D.cpp: 6/10 exact (baseline 6)
    TrackCollision.cpp: 24/27 exact (baseline 24)

`--all` after the renames shows every function `same`, with the fuzzy scores
identical to the pre-edit run: SurfaceTypes 60.03 / 98.68 / 74.61 / 84.03 /
86.62 %, Collision2D 74.94 / 73.46 / 91.04 / 91.99 %, TrackCollision 48.76 /
50.68 / 98.64 %. No rename had to be reverted; no fuzzy score moved.
