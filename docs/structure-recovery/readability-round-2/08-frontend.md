# Readability round 2 — frontend screens (agent 8)

Files owned and handled: `CMR2Decomp/FrontendScreens.cpp`, `Frontend.cpp`,
`Frontend.h`, `FrontendMenus.cpp`, `OptionMenuRows.cpp`.
Rename ledger: `scripts/renames/031-frontend.tsv` (70 rows).

## Counts by kind (work list before -> after)

| file | total | globals | decompiler (param_N/iVarN) |
| --- | --- | --- | --- |
| FrontendScreens.cpp | 1077 -> 743 | 281 -> 42 | 176 -> 81 |
| Frontend.cpp | 165 -> 113 | 68 -> 38 | 28 -> 11 |
| FrontendMenus.cpp | 13 -> 4 | 9 -> 0 | 0 -> 0 |
| OptionMenuRows.cpp | 37 -> 37 | 15 -> 15 (all defined in GameInfo.cpp) | 0 |
| Frontend.h | 10 -> 8 | 0 | 2 -> 2 |

The remaining `global` counts are the names listed under *Deferred* and
*Cross-file proposals* below plus the address-suffixed string literals
(`g_str0x00524...`, sample texts of the network waiting room), which are not
`unk` names and belong to the next round. The `stride`/`size`/`raw` kinds are
the `/ 0x280` screen-scaling constants and `*(T *)(p + n)` casts, not
identifiers.

Renamed: 43 globals (41 file-scope variables plus the two menu pointers), 1 struct
type (`Unk0x00516b40` -> `CarModelTable`, recorded in the `g_carModelTable` row),
3 struct members of the file-local `InputKeyState`, 3 locals and 21 parameters
(`FrontendCar_GetClassPerformance`,
`FrontendDraw_ModeProgressBar`, `FrontendDraw_MatrixMedalRect`,
`FrontendMap_DrawStageCellGrid`, `Frontend_AccumulateMinimumRallyStageTime`,
`Frontend_CopyImprovedStageRecordAndSplits`, `CFrontend::IsTextureWidthSupported`
/ `IsTextureHeightSupported`). Every global/member got a factual comment above its declaration; the
`// GLOBAL:` annotations, the types and the declaration order are unchanged.

The menu state the task pointed at turned out to be three separate things, all
named now:

- the network session browser (address 0x818cf0-0x819024, FrontendScreens.cpp):
  `g_networkSelectedSessionGuid`, `g_networkSelectionGuidValid`,
  `g_networkEnumeratedSessionCount`, `g_networkBrowserLastSessionCount`,
  `g_networkBrowserTopRow`, `g_networkBrowserVisibleRows`,
  `g_networkSessionListReady`, `g_networkBrowserListActive`,
  `g_networkWindowRestored`;
- the rally-info panel text buffers (0x818368-0x8185b8):
  `g_rallyInfoStatusText`, `g_rallyInfoLabelsText`, `g_rallyInfoValuesText`,
  plus `g_setupRouteTextIds` for the route item (the stage-number buffer
  0x818d84 is proposed as `g_stageNumberTexts`, see the cross-file table);
- the name entry / profile carousel intermediate state (0x819038-0x81988c):
  `g_profileRenameEditing`, `g_nameEntryTyping`, `g_nameEntryLastInputTime`,
  `g_profileCarouselLastIndex`, `g_profileCarouselSlideOffset`,
  `g_profileCarouselSlideStart`, `g_profileCarouselSlideStartTime`, and the
  active/next menu pointers `g_pActiveMenu` / `g_pNextMenu`.

## Deferred names (evidence still missing, left untouched)

| address | name | what is known |
| --- | --- | --- |
| 0x00819864 | `g_unk0x00819864` | only written (set to 1 by `FrontendMenu_EnterCredits`); nothing in the decompiled tree reads it, so "credits screen entered" is a guess. |
| 0x0081988c | `g_unk0x0081988c` | only written (-1 by `FrontendAudio_ConfigureMenuSounds`, right before the menu sounds are bound and `Menu_SetInputStateFlag(1)`); no reader. |
| 0x00817410-0x00817418 | `g_unk0x00817410` .. `g_unk0x00817418` | certain layout, uncertain per-field meaning. The ten bytes are a fifth `InputKeyState` record (the player records start at 0x817420): `ResetFrontendPlayerInputState` clears exactly these fields plus the 4 player records, `Frontend_MergeMenuKeysIntoPlayerState` applies the same `<< RallyDataStageIndex()` to bytes +0/+1 as it does to `field_0x0[0..1]` of each player record, and `Frontend_AccumulateDeviceKeyCounters` counts them like the per-player masks. What the bytes mean (record flags? stage bits?) is not clear: the four per-player bytes are set to 1 by the "new best record" writers, not by input code, so both `g_playerKeyStates` and the `InputKeyState` field names may be misleading. |
| 0x00818540 / 0x00818544 (+ `CFrontend::m_unk0x0081853c`) | `g_unk0x00818540`, `g_unk0x00818544` | `CFrontend::CacheCarClassTextLabels` stores `GetTextString(0xd0)`, `(0xd1)`, `(0xd2)` in them after a language change, and nothing reads the three pointers; the individual class of each is unknown without the text table. |
| `Unk0x4e2b40` (FrontendScreens.cpp) | fields `field_0x0`..`field_0xc` | decompiler scaffolding of one local: only `count`, `selected` (+0xc, +0xd) and `strings` (+0x14) are real, the rest pads the layout. Renaming the padding fields would add no information. |
| `NetSetupPacket::field_0x1/0x14/0x1a8/0x1bc/0x1c0` | FrontendScreens.cpp | the comment already gives the source of each (`GameInfo_GetSessionField397C`, `RallyDriverGroupTable::field_0x6d4`), but those source names are themselves unknown and owned by RallyData/GameInfo. |

### The 0x817410 block is blocked by a compiler artefact

Renaming any one of `g_unk0x00817414/16/18` (the three `short` masks) makes
`Frontend_SelectTextLanguage` (0x4a3c30) non-exact, even though that function
does not reference them: MSVC6 then compiles `m_textLanguageCount` as
`mov ecx, [0x65aa71]; and ecx, 0xff` instead of `xor ecx, ecx; mov cl, ...`
(verified on the objects with `objdump`: the source is byte-identical except for
the identifier). `g_unk0x00817415` keeps it exact, `g_unk0x00817414A`,
`g_menuKeyMask`, `g_menuKeyStateMask`, `g_keyMask`, `g_menuKeys`,
`g_menuKeyBits`, `g_pressedKeyMask`, `g_keyStateMask` and the four
`g_menuKeyState*` spellings all flip it; six different name sets were tried. This
is the same class of effect as the 0x591750 warning in CLAUDE.md. The block is
left unnamed; whoever takes it next should expect to fix 0x4a3c30 too (the
flip is orthogonal to the renamed symbol, so it is presumably an optimizer
ordering artefact of the whole TU).

## Cross-file proposals (lead applies; all users listed)

| address | current | proposed | users | evidence |
| --- | --- | --- | --- | --- |
| 0x00818ce4 | `g_unk0x00818ce4` | `g_localPlayerIsHost` | Game.cpp (definition + reset in the boot path), FrontendScreens.cpp (13 uses) | set to 1 by `FrontendNetwork_CreateSelectedSession`, to 0 by the join/lobby paths; sent as `NetPlayerInfo::bits.bit6` inside `FrontendNetwork_SendPlayerDescription`; `FrontendMenu_EnterNetworkSessionSetup` disables the session-type item when it is 1. |
| 0x00819744 | `g_unk0x00819744` | `g_assignedProfileCount` | Game.cpp (definition + reset), FrontendScreens.cpp (6 uses) | incremented by `FrontendProfile_SetupNextPlayer`, decremented by the name-entry OK action and by `FrontendMenu_EnterMultiplayerProfile` when it drops a profile, reset to 0 by the return-to-frontend path of `CGame::InitializeGame`. |
| 0x008180fa | `g_unk0x008180fa` | `g_debugOverlayChannel2` | Game.cpp (definition, boot path test), Frontend.cpp (1 use) | third of the three overlay-channel flags written by `Frontend_SetDebugOverlayChannels` with `CGame::m_unk0x00523d68` and `m_unk0x008180f9`. Weak semantics; rename only together with those two. |
| 0x00527378 | `g_unk0x00527378` | `g_optionPulseColour` | GameInfo.cpp (definition + draws), OptionMenuRows.cpp (extern, 12 uses) | value 0xff5454c6, the colour of the option row, its box/tick/cross symbols and its text while `CGameInfo::IsOptionMenuTimeoutPulseOn()` is set. |
| 0x0052737c | `g_unk0x0052737c` | `g_optionDefaultTextColour` | GameInfo.cpp (definition + draws), OptionMenuRows.cpp (extern) | 0xffffffff; the "pulse off" colour of the same rows and the default `param6` of `OptionMenu_DrawAnimatedScreenRows`. |
| 0x0082aa40 | `g_unk0x0082aa40` | `g_savedGameListCount` | FrontendScreens.cpp (definition, 7 uses), GameInfo.cpp (`extern`, the two saved-game list callbacks are duplicated there) | set from `SavedGames_GetCount()` by the enter/update callbacks, clamps the selection and gates `FrontendCar_ApplyPreviewSelection`. Renamed and reverted: GameInfo.cpp still declares the old symbol. |
| 0x0082ac48 | `g_unk0x0082ac48` | `g_savedGameListVisibleRows` | FrontendScreens.cpp (definition, 5 uses), GameInfo.cpp (`extern`, 4 uses) | 13, or the save count when smaller; the draw loops over it. Renamed and reverted for the same reason. |
| 0x00818d84 | `g_unk0x00818d84` | `g_stageNumberTexts` | FrontendScreens.cpp (definition), FrontendNetworkRally.cpp (`extern char g_unk0x00818d84[0x24]`, 2 uses) | 3-byte stage-number strings ("1".."10", "SS") built by `FrontendMenu_UpdateNetworkStageSetup`, drawn as the stage label. Renamed and reverted: FrontendNetworkRally.cpp is outside this agent's file group. |

### Static members of `CFrontend` (Frontend.h) — needs a rebuild, not a match.py rename

`m_unk0x00818260`, `m_unk0x008182cc[22]`, `m_unk0x0081884c[22]`,
`m_unk0x00818530[3]` have clear meanings
(country frontend archive loaded in `LoadFrontendResourceArchives` / the 22 car
preview back (B01) and front (F01) textures / the three livery textures), and
`m_unk0x0081853c`, `m_unk0x00817ebc`, `m_unk0x00817fd0`, `m_unk0x00817fd4[4]`
are the cached class label and the splash textures. They were applied and then
reverted: `scripts/fastcmp.py` (`annotated_globals`) maps a bare identifier,
while the COFF symbol of a static member resolves to `CFrontend::<name>`, so a
renamed member is reported as `unmapped symbols: ?m_...@CFrontend@@...` and every
function that touches it drops out of the exact set (`LoadFrontendResourceArchives`,
`LoadFrontendCarPreviewTextures`, `GetCopyrightFrontendArchive`,
`ReleaseLanguageFiles`, `FrontendMenu_DrawPaletteSelection`, ...). After the
lead's full `build.py` the symbols are learned from the new build and the rename
is safe; it should be done in one batch followed by a full measure, not through
`match.py`. Intended names: `m_countryFrontendArchive`,
`m_pCarPreviewBackTextures`, `m_pCarPreviewFrontTextures`, `m_pCarLiveryTextures`.

## Editing follow-ups outside the rename set

- `CMR2Decomp/Frontend.cpp`: `GetDeviceCapabilityFieldA8` now reads
  `CGraphics::m_d3dDeviceDesc7.capUnconditional` — agent 5 renamed
  `D3DDeviceCapsCache::field0xa8` in `Graphics.h` and this file (the only other
  user) no longer compiled; mechanical follow, no behaviour change.
- `tests/check_64bit_best_time_records.py`: the tuple that extracts the two
  scramble pads by name now uses `g_profileScrambleKey0` / `g_profileScrambleKey1`
  (the regex still matches the declarations). The test itself cannot run here:
  `differential_best_time_codes.py` needs the `unicorn` module, which is not
  installed in this environment.
- `tests/check_64bit_option_records.py`: the harness that extracts
  `struct Unk0x00516b40` and declares its instance now uses `CarModelTable` /
  `g_carModelTable` (five lines). This test does **not** pass at HEAD either: it
  greps GameInfo.cpp for `^Texture *g_unk0x00831...` (line 100) while those
  textures are now `g_carPartTextures[12]` (agent 2's rename; the same file's
  PRELUDE already uses the new name), so it stops at
  `assert len(definitions) == len(strings) + 11` before compiling anything. Not
  touched beyond the table rename, since the offending identifiers are not mine.
- `CMR2Decomp/GameInfo.cpp` (agent 2's file) has a comment referring to
  `g_unk0x00516b40.ids` at line 2045; the table is now `g_carModelTable`, so the
  comment is stale but the symbol is not referenced from that file.
- The three cross-file renames in the table above were applied, then reverted in
  `FrontendScreens.cpp` after grepping every source file for the old names; the
  comments above those declarations now carry the proposed name instead. A full
  `build.py` would have failed to link them against GameInfo.cpp /
  FrontendNetworkRally.cpp.

## Matching validation

```
$ python3 scripts/match.py FrontendScreens.cpp Frontend.cpp FrontendMenus.cpp OptionMenuRows.cpp
FrontendScreens.cpp: 280/312 exact (baseline 280)
Frontend.cpp: 68/74 exact (baseline 68)
FrontendMenus.cpp: 194/201 exact (baseline 194)
OptionMenuRows.cpp: 1/1 exact (baseline 1)
4 TUs in 1.5s        (exit 0)
```

No function lost an exact match and no fuzzy score dropped in the four TUs. Note
that other agents were editing shared headers while this batch ran
(`GameInfo.h`, `Game.h`, `Input.h`, `Graphics.h` changed under the tree, and the
compile of `Frontend.cpp` broke once on the in-flight
`D3DDeviceCapsCache::field0xa8` rename); the numbers above are from the last run,
after that breakage was fixed.
