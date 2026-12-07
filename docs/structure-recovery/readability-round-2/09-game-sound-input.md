# Round 2, agent 9: game loop, menus, sound, input

Files handled: `Game.cpp`, `Game.h`, `GameMenus.cpp`, `Menu.cpp`, `Sound.cpp`,
`Input.cpp`, `Input.h`, `FileBuffer.cpp` (plus the declarations of the renamed
members in `Sound.h` and `FileBuffer.h`, and `Menu.h` parameter names).

All rows are in `scripts/renames/032-game-sound-input.tsv` (105 rows, one per
identifier renamed).

## Names fixed, by kind

| kind | count |
| --- | --- |
| parameters | 32 |
| globals (`g_unk0x...`) | 26 |
| class static members (`m_unk0x...`) | 21 |
| struct fields (`field_0x...`) | 14 |
| locals (`uVarN`, `iVarN`, `bVarN`, `unk0x...`) | 12 |
| **total** | **105** |

By file: Input.cpp 26, Sound.h 18, Sound.cpp 13, GameMenus.cpp 9, Game.cpp 9,
Input.h 7, Menu.cpp 7, Game.h 7, FileBuffer.cpp 6, FileBuffer.h 3.

The leftovers of the assignment's priority list that were renamed here:
`g_unk0x005a2844` (15 uses) → `g_pDirectSound`; `m_unk0x005a2730` (13) →
`CSound::m_musicStreamReady`; `m_unk0x005a1fb8` (12) → `CGame::m_networkReceiveBuffer`;
`g_unk0x00540898` (12) → `g_stageResultsComplete`; `m_unk0x00593ba0` (11) →
`CGame::m_callbackCount`; `g_unk0x0059fa14` (10) → `g_menuSoundEnabled`;
`g_unk0x005413f8` (17) → `g_standingsScrollUpRow`; `g_unk0x00541cf0` (9) →
`g_stageEndBannerFadeValue`.

### Sound (`Sound.cpp`, `Sound.h`)

The music stream has eight state flags around `m_pMMIO`/`m_pDirectSoundBuffer`;
each one now says which stage of the open it records (`m_musicFileOpen`,
`m_musicBufferCreated`, `m_musicStreamReady`, `m_musicCloseCallbackRegistered`,
`m_musicPaused`, `m_musicRestartPending`, `m_musicPath`) and the ACM stream is
`m_adpcmStream`. The ring-buffer state is `g_musicPlaybackBlock`,
`g_musicDecodeBlock`, `g_musicRefillBlockCount`, `g_musicStreamBufferBytes`
(0x7f400 = 8 × 0xfe80), and the device side is `g_pDirectSound`,
`g_pPrimary3DListener`, `g_sound3DListenerReady`, `g_soundUseHardwareBuffers`,
`g_adpcmDriverId`, `m_soundSystemReady`. `SoundSlot`'s nine `field_0x..` are now
`frequency`, `volume`, `loopCount`, `is3D`, `loopStart`, `p3DBuffer`,
`pLoop3DBuffer`, `ownsBuffer`, `looping` (the struct was only used inside
Sound.cpp).

### Input (`Input.cpp`, `Input.h`)

`m_forceFeedbackResetCallback` (the once-only RegisterCallback of
ResetForceFeedbackEffectsAlt) and `m_mergeRepeatedIntoPressed` were the last two
`m_unk` members; `DeviceInfo` now has `buttonMasks` (the 1 << n array behind
`buttonCount`) and `povLeftName`/`povRightName`/`povUpName`/`povDownName` (the
first POV hat's name plus `m_strL/R/U/D`). 18 parameters/locals in the small
wrappers were named: `controllerSlot` everywhere a slot indexes
`m_playerControllers`, `controllerIndex`/`profileIndex` for the resulting
`m_controllerInfo` index, `deviceIndex` for `m_availableDevices`, plus
`SetDeviceKeyBinding(deviceIndex, actionMask, key)`,
`FindFirstClearBindingBit(usedMasks)`, `SetMouseCoopLevel(bExclusive)`,
`SetForceFeedbackAutocenter(autocenter)`,
`SetControllerQuickForceUpdate(controllerSlot, quickUpdate)` and the
`SetupKeyboard` locals (`deviceIndex`, `keyboardSlot`, `ok`).

### Menu (`Menu.cpp`)

`g_menuSoundEnabled` (guards every Menu_PlaySound), `g_menuBackActionPending`
(suppresses the select sound after a back action), `g_menuAllowDiagonalInput`
(the profile name-entry screens allow both direction pairs),
`g_menuSelectedBackItem` and `g_menuGoBackCalled` (the two flags that make
Menu_CallCallback0 pass 1). `Menu_SetInputStateFlag(enabled)` and
`Menu_SetActionLatch(allowDiagonal)`.

### GameMenus (`GameMenus.cpp`)

`g_stageResultsComplete`, `g_isEventFinalStage`, `g_standingsScrollUpRow`,
`g_stageEndBannerFadeValue`, `g_resultsHeaderFadeValue`,
`g_pPreviousHeaderMenu`, `g_headerCallbackDelay`; `GameMenu_SetupStageResults`
now takes `fromNetworkResults` (1 from NetRace.cpp, 0 from Race.cpp) and its
`insertStandingsMenu` flag says why the standings submenu is spliced in.

### Game (`Game.cpp`, `Game.h`)

`CGame::m_callbackCount`, `m_networkReceiveBuffer`, `m_networkReceiveBufferSize`,
`m_frontendResourceMode`, `m_startupFlag`, `m_dispatchedResourceMode`,
`m_lastDispatchedResourceMode`; `g_bootInputDelayStep`/`g_bootInputDelayStamp`
(the three 500 ms boot waits), `g_optionStateByte`, `g_pViewportCamera`;
`RegisterCallback(callback, unused, index, ppCallback)` and
`DestroyLocalNetworkPlayer`'s `pDP`.

### FileBuffer (`FileBuffer.cpp`, `FileBuffer.h`)

`CFileBuffer::m_gzOpenMode` ("rb"), `m_gzOpenRetries`, `m_fileReadRetries`, the
gz handle local `pGzFile`, and the profile-loader parameters
(`recordIndex`/`fileSlot` in Profile_LoadAndLinkSavedRecord,
`fileName`/`unused` elsewhere).

## Deferred names (evidence insufficient, left as they were)

| name | what is known | what is missing |
| --- | --- | --- |
| `g_unk0x005418d4` (GameMenus) | only written in `GameMenu_ClearPauseOverlayLatch` (= 0); zero-initialised in the original image | nothing in the decompiled code reads it or sets it non-zero, so the "pause overlay latch" of the function name is the only hint |
| `g_unk0x00541cd4`, `g_unk0x0052af54` (GameMenus) | passed as the fade-value argument of `NetRace_FadeOutPlayerScreen` for the non-championship modes, where the championship path uses `g_stageEndMenuFade`/`g_netMenuFadeColour`; both are 0 in the original image and never written | the writer (probably data read from a config) is not decompiled; a name would only restate "the other fade value" |
| `g_unk0x0059fa15`-style menu flags | renamed, see above | — |
| `DeviceInfo::field_0x284` (Input.h) | `SetupJoystick` fills eight 20-char button names from `GetObjectInfo(DIJOFS_BUTTON(i))`; `FrontendMenus.cpp:954-973` reads them for the controller setup screen | cross-file: proposed `buttonNames` (see below), not applied |
| `SoundSlot::field_0x2[2]` (Sound.h) | padding that aligns `handle` to 0x4 | pure padding, no value |
| `CSound::m_unk0x005a2720`→renamed | — | — |
| `ControllerData::field_0x13c`, `field_0x1fb[0x15]`, `field_0x2ed[3]` (Input.h) | no reference in Input.cpp; 0x1fb..0x20f sits between `keyNames` and `axisBindings` and 0x2ed.. after `index` | unreferenced / padding; naming would be a guess |
| `ControllerInfo::field_0x*` (Input.h) | 0x13e..0x146 are set from the eight joystick bindings' `present` in not-yet-decompiled code? | no function in this group writes or reads them; deferred |
| `JoystickBinding`/`KeyboardInfo` `field_0x473..0x477` (Input.h) | `SetDeviceKeyBinding` cases 0x800..0x8000 write them and `ReadKeyboardDevice` reads them as action bits 0xB..0xF; the defaults set 0x474..0x476 to DIK_F1/F2/F4 (0x3b/0x3c/0x3e) | the action behind bits 0x800..0x8000 is not named anywhere (the menu text ids of those actions are unresolved), so `menuF1Key`-style names would be misleading |

## Cross-file proposals (not applied; the lead must decide)

| address | current | proposed | users | evidence |
| --- | --- | --- | --- | --- |
| 0x00537f5c | `g_unk0x00537f5c` | `g_raceCallbackDepth` | Game.cpp (`CGame::SaveRaceCallbackDepth`), Race.cpp (`Race_ReleaseFrameResources` → `CGame::UnwindCallbacks`) | set to `GetCallbackCount()` when the race starts, unwound when the race resources are released |
| 0x00537ef5 | `g_unk0x00537ef5` | `g_raceEndEventRecorded` | Game.cpp (gates the race-end path together with `g_raceEndLatch`/`g_raceEndPending`), StageUI.cpp (`StageUI_RecordRaceEndEvent` sets 1) | a race-end event with a non-zero flag was recorded |
| 0x00537df0 | `g_unk0x00537df0` | `g_raceResultValue` | Game.cpp (stores the `level` argument), StageUI.cpp (`StageUI_GetRaceResultValue`) | the value returned by the race-result accessor |
| 0x0059be74 | `g_unk0x0059be74` | `g_meshDrawIndices` | Game.cpp (`Game_DrawMeshTextureRuns`), Graphics.cpp (same function, two copies) | `unsigned short[2000]`: the vertex indices of one texture run, filled three per triangle and passed to `DrawIndexedPrimitiveVB` |
| 0x00597cc0 | `g_unk0x00597cc0` | `g_floatWorldMatrix` | Game.cpp (copied into deferred `pObject->matrix`), Graphics.cpp (`FixMatrix_ToFloat` output, cube-face view) | `D3DMATRIX` scratch that receives the fixed-point world/view matrix converted to float |
| 0x00538130 | `g_unk0x00538130` | `g_championshipTransitionPath` | GameMenus.cpp (`GameMenu_GetChampionshipTransitionState`), Race.cpp (sprintf of the stage path) | `BYTE[0x40]` holding the formatted stage-name path of the championship transition |
| 0x00537f0c | `g_unk0x00537f0c` | unresolved | GameMenus.cpp (index 5 read as a `CallbackStateMachine*`), StageUI.cpp (indices written 1/3/5/7 = country + 1) | the two uses do not agree on what the array holds; needs the writer of index 5 |
| 0x00531654 | `g_unk0x00531654` | `g_profileLastUsedFrame` | FileBuffer.cpp (`Profile_AssignAvailableCategory` LRU choice), RallyData.cpp (reset to 0) | `CMain::GetFrameDelta()` of the last time each of the four profiles was assigned |
| 0x0052af58 | `g_unk0x0052af58` | unresolved | Menu.cpp (definition), GameInfo.cpp (cursor of the pause menu stored at [1], used as a HUD slot offset) | two bytes, one of them the pause-menu cursor; the other has no reader |
| 0x00511cd8 | `g_unk0x00511cd8` | `g_networkApplicationGuid` | Game.cpp (`SESSION.guidApplication = *(GUID *)g_unk0x00511cd8`), GameInfo.cpp (fills the session guid) | `int[4]` copied into `DPSESSIONDESC2::guidApplication` |
| 0x008180fa | `g_unk0x008180fa` | unresolved | Game.cpp (boot exit path: promotes the state and selects frontend resource mode 3), Frontend.cpp:1823 (writer, parameter 3 of its function) | the exit branch: `m_unk0x00523d68` → mode 2/3, `m_unk0x008180f9` → mode 2, `g_unk0x008180fa` → mode 3, else `SetShouldExit()`; the semantics of the modes are not established |
| 0x00819744 | `g_unk0x00819744` | unresolved | Game.cpp (`InitializeGame` clears it when game mode 4 returns from a race), FrontendScreens.cpp (incremented/decremented around overlays) | a nesting counter of frontend overlays opened from game mode 4; the increments are spread over several screens |
| 0x00818ce4 | `g_unk0x00818ce4` | unresolved | Game.cpp (`InitializeGame` clears it), FrontendScreens.cpp (written 1/0 and copied into `info.bits.bit6`) | a frontend option bit; its meaning depends on the writer's screen |
| CGame::m_unk0x00523d68, CGame::m_unk0x008180f9 (Game.h) | — | unresolved | Game.cpp (read by `Game_FinishRaceAndAdvanceBootState`), Frontend.cpp:1821-1822 (set from two parameters of one function) | both select the frontend resource mode after a race; without the caller's parameter meaning the names would be guesses |
| DeviceInfo::field_0x284 (Input.h) | — | `buttonNames` | Input.cpp (SetupJoystick), FrontendMenus.cpp (frontend controller setup) | eight 20-char names from `GetObjectInfo(DIJOFS_BUTTON(i))` |

## Validation

`scripts/match.py` for the six translation units, with the renamed class statics
pinned through `FASTCMP_SYMS` (they are data symbols: the fastcmp symbol map is
learned from the last full build's `.obj`, so a renamed static only resolves
after the next `build.py`; the annotation-based resolution used for `g_*`
globals cannot produce the `Class::member` key):

```
Game.cpp: 146/150 exact (baseline 146)
GameMenus.cpp: 66/73 exact (baseline 66)
Menu.cpp: 26/27 exact (baseline 26)
Sound.cpp: 74/76 exact (baseline 74)
Input.cpp: 78/82 exact (baseline 78)
FileBuffer.cpp: 17/19 exact (baseline 17)
6 TUs in 0.8s
```

No function was lost and no fuzzy score dropped; `check_dupes.py` reports
"limpio (3364 funciones, 0 stubs, 3186 globales anotados)".

Two renames changed a fuzzy score in the wrong direction during the work and
were kept only after a second look: none (no revert was needed). The only
matching hazard met was mechanical: a comment line inserted between a
`// GLOBAL: CMR2 0x...` marker and its declaration hides the variable from
reccmp's parser (`parser/parser.py` takes the first non-marker line as the
variable name). Every comment added by this round sits above the marker, and
`check_dupes.py` stays clean.

Reminder for the lead: the next `build.py` + `measure.py` must keep
"Variables: 3189. Issues: 0" — the 21 renamed class statics are the first
renamed data *symbols* of this round, and their `// GLOBAL:` annotations stay
adjacent to their declarations so reccmp can pair them.
