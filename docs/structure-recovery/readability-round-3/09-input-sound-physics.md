# Round 3, agent 9: input, sound, file buffers, vehicle physics

Files handled: `Input.h`, `Input.cpp`, `FileBuffer.h`, `FileBuffer.cpp`,
`VehiclePhysics.cpp`. `Sound.h`/`Sound.cpp` were checked with
`readability_worklist.py` and have no candidates left (round 2 finished them:
the only remaining item, `SoundSlot::field_0x2[2]`, is alignment padding).

All rows are in `scripts/renames/042-input-sound-physics.tsv` (56 rows: 43
applied renames and 13 `PROPOSAL` rows).

## Names fixed, by kind

| kind | count |
| --- | --- |
| parameters (16 `Input.h` declarations / 21 names, 5 `SetMenuSounds`, 1 `FreeGenericFileBuffer`, 1 `GetGenericFileBuffer`) | 28 |
| struct fields (`KeyboardInfo::menuF1Key`/`menuF2Key`, `ControllerDataUnk0x210::axisCalibration`) | 3 |
| locals (`deviceIndex`, `rawDeviceIndex`, `createResult`, `queryResult`, `dataFormatResult`, `coopLevelResult`, two `effectIndex`, two `effectSlot`, `pButtonMask`) | 11 |
| comment leftover (`param_2` → `fileSlot`) | 1 |
| **applied total** | **43** |
| cross-file proposals (1 struct field, 12 globals) | 13 |

By file: `Input.h` 24, `Input.cpp` 16, `FileBuffer.cpp` 2, `FileBuffer.h` 1.
`VehiclePhysics.cpp` holds only proposals: its three unnamed definitions are
also used by `StageObjects.cpp`, and the eight externs are defined there.

## Input.h

- `KeyboardInfo::field_0x474`/`0x475` → `menuF1Key`/`menuF2Key`. They are the
  keyboard bindings of held bits 0x1000/0x2000 (`ReadKeyboardDevice`), their
  defaults are DIK_F1/DIK_F2 (0x3b/0x3c in `SetupKeyboard`) and the
  fixed-menu-key path ORs the *same* bits from DIK_F1/DIK_F2 while
  `CGameInfo::m_fixedMenuKeys` is set (`SetInputAndGamePaused` sets it with the
  input-paused flag), so the fixed layout uses them as menu keys.
- `ControllerDataUnk0x210::field_0x4` → `axisCalibration`: the 16 bytes after
  `present` are the tail of the 20-byte `JoystickBinding` (range, deadzone,
  saturation, position); `InitDetectedControllerSlot` copies the whole binding
  over the struct and FrontendMenus copies it back. No file names the member, so
  the rename is local to `Input.h`.
- The 16 declarations still carrying `param1..3` now use the names their
  definitions and call sites already used (`guid`, `bExclusive`, `deviceID`,
  `axisID`, `autocenter`, `controllerSlot`, `deviceIndex`, `actionMask`, `key`,
  `usedMasks`, `character`, `scanCode`, `quickUpdate`, `volume`, `axisIndex`).
  Their TSV rows point at the `Input.cpp` definition (the annotated address),
  because `check_renames.py` looks the address up in the row's file; the
  identifier that changed is the `Input.h` declaration.
- Comments added for the fields that stay unnamed (`field_0x473`,
  `field_0x476`/`0x477`, `field_0x13c`, `field_0x1fb`, `field_0x2ed`, the
  `ControllerInfo` overlay and `ForceFeedbackDevice::field_0x8`).

### Structural findings (for the next round)

- `DeviceInfo::buttonMasks` + `pad2[92]` are exactly 24 ints (0x1c..0x7c), the
  same 24 masks as `CInput::m_buttonMasks[24]`; `ReadJoystick`/`ReadMouse` cap
  the button index at 24 and `SetupJoystick` writes 1 << n per button.
- `field_0x284[8][20]` + `pad4[240]` are exactly 20 x 20 bytes: one 20-entry
  button-name table. `SetupJoystick` fills `dwButtons` names without an 8-entry
  bound, so buttons 8..19 already land in `pad4` today. Merging both into
  `CHAR buttonNames[20][20]` needs the FrontendMenus rename (proposal below);
  it cannot change layout, but it is a declaration change, so it was left out.
- The `DeviceInfo` union starts at 0x468: `KeyboardInfo::escapeKey` is at
  0x472 and the `field_0x47x` offsets are absolute `DeviceInfo` offsets;
  `JoystickInfo::bindings` is at 0x46c, which is the `+0x46c` raw pointer of
  `FrontendControls_EnterCalibration`.
- `ControllerInfo` is 0x11a0 bytes, exactly the six 0x2f0-byte `ControllerData`
  records: it overlays the whole `m_controllerInfo` table (0x532250).
  `field_0x0`/`field_0x4` land on record 0's `textureForce`/`effectsForce` and
  `field_0x13e..0x146` on its `keys[0..8]`. Nothing in the sources references
  the struct, so its members keep their offset names.
- `ControllerData::field_0x13c` sits immediately after `actionMasks[10]` and
  before `keys[9]`, so positionally it could be an 11th (escape, 0x400) mask,
  but `AssignUnmappedControllerActions` composes 0x400 as a literal and no
  source reads the word; it stays unnamed.

## Input.cpp

- `DInputCreateDevice`'s `h1..h4` → `createResult`, `queryResult`,
  `dataFormatResult`, `coopLevelResult` (CreateDevice, QueryInterface,
  SetDataFormat, SetCooperativeLevel).
- `CreateForceFeedbackEffect`/`CreateConstantForceEffect`: `i` →
  `effectIndex` (first free slot of the per-device `effects[10]`, fails at 10)
  and `slot` → `effectSlot` (`deviceIndex * 10 + effectIndex`, the shared
  `m_forceFeedbackEffects`/`m_forceFeedbackConditions` block);
  `SetConditionCoefficient`'s `slot` likewise.
- `ApplyControllerButtonBindings`: `uVar2` → `deviceIndex` (the 16-bit copy of
  `controllerSlot` used by the nine `SetDeviceKeyBinding` calls), `raw` →
  `rawDeviceIndex` (the 32-bit copy handed to `AssignUnmappedControllerActions`,
  which masks it with 0xffff).
- `SetupJoystick`: `pUnk0x1c` → `pButtonMask` (fills `DeviceInfo::buttonMasks`
  with 1 << n).
- `SetMenuSounds(p1..p5)` → `moveSound`, `selectSound`, `backSound`,
  `errorSound`, `changeSound`, matching the five `m_menu*Sound` members they
  store; `Menu_PlaySoundId` maps ids 0..4 to them, the move sound plays on a
  wrapped cursor move, the change sound on both directions of a type 3/6 value
  item, and every `Menu_PlaySoundId(3)` caller is a validation/entry failure.
- `CInput::m_deviceCounts`' "device count or something" comment replaced by the
  cursors it actually holds (`nextDevice`, `joystickCount`, `keyboardCount`).

## FileBuffer

`FreeGenericFileBuffer(void *param1)` → `buffer`, `GetGenericFileBuffer`'s
header parameter `param2` → `isLocalFile` (0 asks for the CD, profile loads
pass 1), and the `Profile_LoadAndLinkSavedRecord` comment no longer says
`param_2`.

## Deferred names (evidence insufficient, left as they were)

| name | what is known | what is missing |
| --- | --- | --- |
| `DeviceInfo::field_0x284` (Input.h) | the eight 20-char button names of `GetObjectInfo(DIJOFS_BUTTON(n))`; `pad4` continues the table to 20 entries | used by `FrontendMenus.cpp:960-979`, so `buttonNames` is a cross-file proposal (below) |
| `ControllerData::field_0x13c` | 2 bytes between `actionMasks[10]` and `keys[9]` of the 0x2f0 saved record | no reader; the escape action is the literal 0x400, so an `escapeMask` name would be a guess |
| `ControllerData::field_0x1fb[0x15]` | the 0x15 bytes between `keyNames[9][20]` and `axisBindings` | no reference; could be a tenth 20-char text plus one byte, nothing names it |
| `ControllerData::field_0x2ed[3]` | tail of the record (0x2ed..0x2ef) | padding before the 0x2f0 stride |
| `ControllerInfo::field_0x*` (12) | size 0x11a0 = six controller records; `0x0/0x4` = record 0 `textureForce`/`effectsForce`, `0x13e..0x146` = record 0 `keys` | the struct is unreferenced in every source, so even the field meanings are an overlay hypothesis |
| `ForceFeedbackDevice::field_0x8` | cleared to 0 by `ResetForceFeedbackEffects` and its Alt twin after releasing the ten effect interfaces | never set or read elsewhere; "effects released" would describe only the writer |
| `KeyboardInfo::field_0x473`, `field_0x476`, `field_0x477` | action bits 0x800, 0x4000, 0x8000; defaults 0, DIK_F4 (0x3e), 0 | no consumer of those bits in the decompiled sources, so the action each key triggers is unknown (0x4000 only "defaults to F4") |
| `SoundSlot::field_0x2[2]` (Sound.h) | aligns `handle` to 0x4 | pure padding |
| `SetupJoystick`'s `uVar2`, `iVar6[4]`, `iVar11` | `uVar2` is a copy of `m_deviceCounts.nextDevice`; the other two are never used | dead decompiler artifacts of the 86%-match axis/POV loops; naming them would invent a use, and removing them risks the frame that keeps the function at 86% |
| `SetJoystickAxisRange/Deadzone/Saturation`'s `USHORT *unk0x00511400` | unused local that shadows the named `m_axisOffsets` | same: dead artifact, no evidence for a name |
| Sound's `0xfe80` block size | documented in the ring-buffer comments (8 x 0xfe80 = 0x7f400) | a named constant is not worth it: `Sound_UpdateMusicRingBufferCursor` divides by `0xfe80u`, and a signed constant there would change the generated divide |

## Cross-file proposals (not applied; the lead must decide)

| address | current | proposed | users | evidence |
| --- | --- | --- | --- | --- |
| `DeviceInfo+0x284` | `field_0x284` | `buttonNames` | Input.cpp (`SetupJoystick`), FrontendMenus.cpp (`FrontendControls_*`: 960, 965-979) | eight 20-char names from `GetObjectInfo(DIJOFS_BUTTON(i))`; `pad4` is twelve more slots |
| 0x005918d0 | `g_unk0x005918d0` | `g_collisionTargetDeltaX` | VehiclePhysics.cpp (define), StageObjects.cpp (0x48e0a0) | `g_collisionTarget.x - car->position.x`; dotted with `g_collisionDirection.x` by the two contact selectors |
| 0x0059195c | `g_unk0x0059195c` | `g_collisionTargetDeltaZ` | same | `g_collisionTarget.z - car->position.z`; the Z component of the same dot product |
| 0x005919b8 | `g_unk0x005919b8` | `g_collisionContactTolerance` | same | `FixMul(collisionRadius, 0x13333)`; contact selectors and the sector-edge near test compare against it |
| 0x00591948 | `g_unk0x00591948` | `g_pCollisionContactFinRecord` | StageObjects.cpp (define, 0x48e0a0), VehiclePhysics.cpp (0x48fb80) | cleared per car, set to `g_pCollisionFinRecord` when a contact vertex is chosen; no reader decompiled yet |
| 0x005918e0 | `g_unk0x005918e0` | `g_collisionBestImpulse` | StageObjects.cpp (define, 0x48fb80 caller), VehiclePhysics.cpp | the strongest contact impulse of the frame; copied into car field 0x5c4 before the damage impulse |
| 0x00591930 | `g_unk0x00591930` | `g_collisionBestImpulseValid` | StageObjects.cpp, VehiclePhysics.cpp | reset before each edge, set when an impulse beats the recorded length, gates the impulse/damage application |
| 0x005919a0 | `g_unk0x005919a0` | `g_collisionBestImpulseLength` | StageObjects.cpp, VehiclePhysics.cpp | `FixVecLength` of the strongest recorded impulse |
| 0x00591ad0 | `g_unk0x00591ad0` | `g_collisionBestImpulsePoint` | StageObjects.cpp, VehiclePhysics.cpp | `g_collisionImpulsePoint`/`g_collisionTarget` of the strongest impulse; the damage `pOffset` |
| 0x0059199c | `g_unk0x0059199c` | `g_collisionBestImpulseMode` | StageObjects.cpp, VehiclePhysics.cpp | 2 for the restitution impulse, 0 for the slide path; the 5th argument of `CarDamage_ApplyCollisionDeformImpulse` |
| 0x00591938 | `g_unk0x00591938` | `g_collisionBestImpulseNormal` | StageObjects.cpp, VehiclePhysics.cpp | the strongest impact's normal, the `pDirection` of `CarDamage_ApplyCollisionDeformImpulse` |
| 0x0051fb00 | `g_unk0x0051fb00` | `g_surfaceRestitutionFriction` | StageObjects.cpp (define), VehiclePhysics.cpp | 26 restitution + 26 friction coefficients indexed by fin record type (existing definition comment) |
| 0x00531654 | `g_unk0x00531654` | `g_profileLastUsedFrame` | FileBuffer.cpp (define), RallyData.cpp:1406 | `CMain::GetFrameDelta()` of the last assignment of each of the four profile categories (round-2 proposal, still open) |

The three definitions in `VehiclePhysics.cpp`
(0x005918d0/0x0059195c/0x005919b8) cannot be renamed here because
`StageObjects.cpp` uses them too; the rename has to land in both files at once.

## Matching validation

```
Input.cpp: 78/82 exact (baseline 78)
Sound.cpp: 74/76 exact (baseline 74)
FileBuffer.cpp: 17/19 exact (baseline 17)
VehiclePhysics.cpp: 5/8 exact (baseline 5)
4 TUs in 1.0s
```

No function was lost and no fuzzy score changed, so nothing was reverted. No
**class static member** was renamed, so no `FASTCMP_SYMS` bridge is needed for
this batch. Because `Input.h` is shared, the two TUs that use its members were
also compiled and compared, with unchanged baselines:

```
GameInfo.cpp: 386/424 exact (baseline 386)
FrontendMenus.cpp: 194/201 exact (baseline 194)
```

`python3 scripts/check_renames.py scripts/renames/042-input-sound-physics.tsv`
reports "43 renames checked, 13 proposals and 0 unchanged rows skipped, 0
failures, 0 warnings".
