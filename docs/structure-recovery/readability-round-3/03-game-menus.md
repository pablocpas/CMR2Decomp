# Round 3, agent 3: game loop and menus

Files handled: `Game.cpp`, `Game.h`, `GameMenus.cpp`, `Menu.cpp`, `Menu.h`.
Rows: `scripts/renames/036-game-menus.tsv` (77 applied renames + 1
cross-file proposal).

## Names fixed, by kind

| kind | count | what |
| --- | --- | --- |
| class static members (`CGame::`) | 9 | object render mode, sector draw state, game input focus state, configuration/boot state bytes, option-refresh request, secondary option state, profile selection state, local network player flag |
| struct field (`StageObjectDraw`) | 1 | `field_0x14` → `visible` (the byte `Sector.h`'s `StageObject` union names `visible`) |
| globals | 2 | `g_unk0x00541cd4`/`g_unk0x0052af54` → the restart fade colours of the results and in-race menus |
| parameters | 64 | setters, callback-machine helpers, boot callbacks, the network wrappers, `Menu_Init`, the two results-menu builders and the two `Frontend_*` declaration sites |
| locals | 1 | the dead `bVar2` of `LoadAndInitializeSplashScreens` (`unusedSplashResult`) |

The 64 parameters are one row each because they are one identifier each
(`param1`, `p1`, `p2`, `param_1`, ...): the setter parameters now say what they
store, the callback-machine helpers take `pMachine`, the six fully unused boot
render callbacks take `unused1`/`unused2`, the network wrappers take
`shortName`/`longName`/`pPlayerData`/`dataSize`, `pSenderId`/`ppMessage` and
`connectionIndex`, and `Menu_Init` takes `titleTextId`/`unused`.

### The game-loop members

- `m_objectRenderMode` (0x0059ce14): `Set/GetObjectRenderMode`; the
  `Game_DrawSceneViewport` branch that adds the static/deferred-object pass,
  the extra 2D layers and the sorted transparent nodes. The interior camera
  enter/leave set it to 1/0.
- `m_sectorDrawState` (0x005207f8): default 3; `Game_DrawSceneViewport`
  restores `CGraphics::SetCullMode(GetSectorDrawState())` after the sector
  pass, and `CFrontend::LoadSplashScreens` (Frontend.cpp 0x4d08d0) sets it
  to 3 while it initialises the renderer.
- `m_gameInputFocusState` (0x00663dc4): cleared by
  `FrontendMenu_EnterDisplayMode`, tested by `FrontendMenu_UpdateDisplayMode`
  to re-enter the display-mode screen, and tested by the race view to reset
  its damage/texture caches. The writer of 1 is not decompiled.
- `m_configurationStateByte` (0x00516120) / `m_bootConfigurationStateByte`
  (0x008180fc): the first is the state byte `InitializeGame` branches on
  (1 = first boot, 0 = back from a race); the second is the copy it takes of
  it at entry (no reader).
- `m_optionRefreshRequested` (0x0052ea58) / `m_secondaryOptionStateByte`
  (0x0052ea59): the request flag of `Game_RequestOptionRefresh` /
  `ConsumeOptionRefreshRequest`, and the secondary-machine state byte of
  `Set/Game_GetSecondaryOptionStateByte`.
- `m_profileSelectionState` (0x00531768): written by
  `SetProfileSelectionState` only.
- `m_localNetworkPlayerCreated` (0x005a1fc0): set after
  `IDirectPlay4A::CreatePlayer` succeeds, cleared by
  `ResetSessionPlayerTable(true)`, and the guard of `DestroyLocalNetworkPlayer`.

### The menu globals

`g_stageResultsRestartFadeColour` and `g_inRaceRestartFadeColour` are the two
zero-initialised colours that the results-menu and in-race restart actions pass
as parameter 5 of `NetRace_FadeOutPlayerScreen` for the non-rally modes, where
the rally modes pass `g_stageEndMenuFade` / `g_netMenuFadeColour`. That
parameter reaches `NetRace_StartPlayerFade`'s `param7`, stored in
`g_playerFlashColour` and used as the RGB of `Sprite_FillRect` — so they are
fade colours, not fade values, which is why round 2 left them unresolved.

## Names left alone (and what is still missing)

| name | what is known | what is missing |
| --- | --- | --- |
| `CGame::m_unk0x0059ce1c` | zeroed with `m_unk0x0059ce18`/`m_unk0x0059ce20` at the top of `Game_DrawSceneViewport` | no reader and no increment anywhere in the decompiled code; it is the third per-view statistic, not enough to name |
| `CGame::m_unk0x005a1819` | sits between `m_sessionPlayerCount` and `m_sessionPlayers` in `.data` | never referenced by name |
| `CGame::m_unk0x005a1e34` | exactly `m_sessionPlayers[7].longName`, the address `ResetSessionPlayerTable` compares against to stop after seven records | the code compares against that address through the array, never through this int; the original may reserve an eighth record here, but nothing proves it |
| `g_unk0x005418d4` | only written (= 0) by `GameMenu_ClearPauseOverlayLatch` | no reader and no writer of a non-zero value |
| `g_unk0x0052af58` | two bytes defined in `Menu.cpp` apart from its users: `[0]` is the device slot `InRaceMenu_Open` stores and `CInput::GetAvailableDeviceRecord` reads, `[1]` is the pause-menu cursor that `Dash_Update`, the camera options and the chase camera take as the player slot | cross-file (GameInfo.cpp); the two bytes are two unrelated values joined by a layout accident, so one name would be wrong |
| `g_unk0x00537f0c` | `ptrdiff_t[6]` defined in `Race.cpp`, but its indices hold different things: index 4 is a simulation-step counter, index 5 a `CallbackStateMachine *`, indices 0..3 stage-race state values written by `StageUI_RecordRaceEndEvent` (1/3/5/7) | the original probably had separate globals that the linker placed adjacently and the decompiler merged; the writers disagree, so no single name fits |
| `CGame::m_unk0x00523d68`, `CGame::m_unk0x008180f9`, `g_unk0x008180fa` | the three bytes written by `Frontend_SetDebugOverlayChannels` (Frontend.cpp 0x4d2070) from the three transitions that call it: rally start without a game in progress (1,0,0), fresh race with a game in progress (0,0,1), profile applied on the car preview (0,1,0); the first is also set by `InitializeGame`. At the end of the grouped game state `Game_FinishRaceAndAdvanceBootState` uses them to pick the next frontend resource mode: `m_unk0x00523d68` runs the full back-from-a-race save path and then mode 2 (game modes 0/1) or 3, `m_unk0x008180f9` selects mode 2 and `g_unk0x008180fa` mode 3; all zero = `SetShouldExit` | the callers call the setter "debug overlay channels" (round-2/agent-6 naming) but nothing in the rally-start, quit and car-preview call sites is debug related; a role name (`m_endGameToSecondaryMode`, `m_endGameToInRaceMode`, `m_endGameThroughRaceSave`) would be checkable but belongs with the Frontend.cpp names, so it is left to the lead together with `039-frontend.tsv` |
| `g_unk0x00818ce4` | network session flag: 1 when hosting (`FrontendNetwork_CreateSelectedSession`), 0 when joining/leaving, sent as `NetPlayerInfo::bits.bit6` and used to disable the session-type item | proposal `g_localPlayerIsHost` already in `039-frontend.tsv:50`; not repeated here |
| `CFrontend::m_unk0x00817fd0`, `m_unk0x00817fd4`, `m_unk0x00817ebc` | the CMR2 logo, copyright pages and bink.tga textures of `LoadSplashScreens`, drawn by the boot renders of Game.cpp | proposals already in `039-frontend.tsv:45-47`; not repeated |
| `g_unk0x0059be74`, `g_unk0x00597cc0`, `CGame::m_unk0x0059ce18`, `CGame::m_unk0x0059ce20` | index staging buffer, camera-aligned float world matrix, mesh and overlay triangle counters | proposals already in `028-graphics.tsv:101-107`; not repeated |
| `g_unk0x00537f5c`, `g_unk0x00537ef5`, `g_unk0x00537df0`, `g_unk0x00511cd8`, `g_unk0x00538130`, `g_unk0x0052af58` | race callback depth, race-end event flag, race result value, session GUID, championship transition path, pause-menu bytes | proposals already in the round-2 report (table "Cross-file proposals") |
| `CGameInfo::m_unk0x005a00b8/0x005a02c0/0x005a0060/0x005a01bc/0x005a1814` (Game.cpp uses) | session name, password, session-state flag, session count, frontend-session flag | owned by agent 2 (GameInfo.h/GameInfo.cpp) this round |
| `CGraphics::m_unk0x0072d56c` (Game.cpp use) | non-zero while a stage's sector grid is loaded | proposal `m_stageSectorsBuilt` already in `028-graphics.tsv:105` |

## Cross-file proposal (not applied)

| address | current | proposed | users | evidence |
| --- | --- | --- | --- | --- |
| `Menu+0x4` | `Menu::field_0x4` | `Menu::titleTextId` | Menu.cpp (Menu_Init stores the `Menu_Init` text id), FrontendDraw.cpp:99/132/192, FrontendMenus.cpp:1030/1112/1242/1365/1453, FrontendScreens.cpp:277/1145/6562/9598/10283 (all read `CFrontend::GetTextString(pMenu->field_0x4)`) | every caller of `Menu_Init` passes a localized text id (0x1c, 0xda, 0x1a7, -1) and every drawer resolves it through `GetTextString`; the three user files are outside this agent's group, so the field is unchanged. Row in `036-game-menus.tsv`. |

`Menu::field_0x11[3]` stays unnamed: nothing reads the three padding bytes
between `value` and `items`.

## Matching validation

`match.py` resolves renamed `g_*` globals through their `// GLOBAL:`
annotations; the nine renamed **class static members** are data symbols keyed
as `CGame::m_x`, so they need the same `FASTCMP_SYMS` bridge as round 2
(`fastcmp.plain()` turns `?m_x@CGame@@…` into `CGame::m_x`). With the bridge:

```
$ FASTCMP_SYMS="CGame::m_objectRenderMode=0x0059ce14,CGame::m_sectorDrawState=0x005207f8,\
CGame::m_gameInputFocusState=0x00663dc4,CGame::m_bootConfigurationStateByte=0x008180fc,\
CGame::m_configurationStateByte=0x00516120,CGame::m_profileSelectionState=0x00531768,\
CGame::m_optionRefreshRequested=0x0052ea58,CGame::m_secondaryOptionStateByte=0x0052ea59,\
CGame::m_localNetworkPlayerCreated=0x005a1fc0" \
  python3 scripts/match.py CMR2Decomp/Game.cpp CMR2Decomp/GameMenus.cpp CMR2Decomp/Menu.cpp

Game.cpp: 146/150 exact (baseline 146)
GameMenus.cpp: 66/73 exact (baseline 66)
Menu.cpp: 26/27 exact (baseline 26)
3 TUs in 1.2s
```

Without the bridge the same sources report 17 functions lost in Game.cpp
(e.g. `Set/GetObjectRenderMode`, `Set/GetSectorDrawState`,
`Game_DrawSceneViewport`, `Set/GetGameInputFocusState`,
`Set/GetConfigurationStateByte`, `Game_RequestOptionRefresh`,
`ConsumeOptionRefreshRequest`, `Set/GetSecondaryOptionStateByte`,
`SetProfileSelectionState`, `ResetSessionPlayerTable`,
`DestroyLocalNetworkPlayer`, `Network_CreateLocalPlayer`), all of them exact
again with the bridge: the loss is the unmapped data reference, not a code
change. The complete bridge for the lead's next `build.py` is the nine pairs
above.

`check_dupes.py` stays clean: `limpio (3364 funciones, 0 stubs, 3186 globales
anotados)`. Every new comment sits above its `// GLOBAL:` marker; the
annotations of the renamed members stay adjacent to their declarations in
Game.h and Game.cpp.
