# Readability round 3 — frontend screens (agent 6)

Files: `CMR2Decomp/Frontend.cpp`, `Frontend.h`, `FrontendScreens.cpp`,
`FrontendMenus.cpp`, `OptionMenuRows.cpp`. No other source file was edited.

Round 3 pick-up point: `docs/structure-recovery/readability-round-2/08-frontend.md`
and `scripts/renames/031-frontend.tsv`. Every rename of this round is in
`scripts/renames/039-frontend.tsv` (43 applied rows plus 11 `PROPOSAL` rows,
8 columns).

    python3 scripts/check_renames.py --allow-remaining scripts/renames/039-frontend.tsv
    # 43 renames checked, 11 proposals and 0 unchanged rows skipped, 0 failures, 0 warnings

## Names fixed, by kind

| Kind | Count | Names |
| --- | --- | --- |
| `CFrontend` static members | 5 | `m_countryFrontendArchive` (0x00818260), `m_pCarLiveryTextures` (0x00818530), `m_carClassLabelText` (0x0081853c), `m_pCarPreviewBackTextures` (0x008182cc), `m_pCarPreviewFrontTextures` (0x0081884c) |
| File globals | 2 | `g_carClassLabelText2` (0x00818540), `g_carClassLabelText3` (0x00818544) |
| Struct type | 1 | `Unk0x4e2b40` → `RallyEntryList` |
| Struct members | 4 | `InputKeyState::rallyStageRecordFlag`, `rallyResultRecordFlag`, `playerRecordFlag`, `arcadeRecordFlag` (old `field_0x0[0..1]`, `field_0x2`, `field_0x3`) |
| Parameters | 31 rows (20 distinct names) | see below |

32 distinct identifiers in total. That clears the round-2 *intended names* for
the statics (they had been applied and reverted because of the symbol map), the
write-only class-label texts that round 2 deferred, the four unnamed
`InputKeyState` flag bytes, and every `param_N` of the functions defined in this
file group except one unused `int` of a menu callback whose declaration lives in
`FrontendMenus.h`.

## The `CFrontend` statics and the `FASTCMP_SYMS` bridge

All five are declared in `Frontend.h` and used only inside this file group
(`Frontend.cpp`, `FrontendScreens.cpp`); the full bridge is:

```
FASTCMP_SYMS="CFrontend::m_countryFrontendArchive=0x818260,CFrontend::m_pCarLiveryTextures=0x818530,CFrontend::m_carClassLabelText=0x81853c,CFrontend::m_pCarPreviewBackTextures=0x8182cc,CFrontend::m_pCarPreviewFrontTextures=0x81884c"
```

Without it the stale learned map loses exactly the functions round 2 warned
about (5 in `Frontend.cpp`, 2 in `FrontendScreens.cpp`):

```
LOST 0x4d21e0 CFrontend::LoadFrontendResourceArchives      exact -> 95.93%
LOST 0x4d2590 CFrontend::LoadFrontendCarPreviewTextures    exact -> 86.96%
LOST 0x4d21b0 CFrontend::GetCopyrightFrontendArchive       exact -> 50.00%
LOST 0x4d2100 CFrontend::ReleaseLanguageFiles              exact -> 90.70%
LOST 0x4d2790 CFrontend::CacheCarClassTextLabels           exact -> 90.00%
LOST 0x4d7db0 FrontendMenu_DrawCarSetup                    exact -> 99.30%
LOST 0x4d8950 FrontendMenu_DrawPaletteSelection            exact -> 99.30%
```

With the bridge all seven are back at the baseline. `python3 scripts/build.py`
re-learns the map, after which the variable is not needed. The two plain globals
`g_carClassLabelText2/3` need no bridge: `match.py` resolves them through the
`// GLOBAL:` annotations.

Evidence for each static (all verified in `Frontend.cpp`):

* `m_countryFrontendArchive` — `LoadFrontendResourceArchives` (0x4d21e0) opens
  the country archive there (`m_feRes640CCountrySpecific`
  `"%s%sFERes640%cC.bfl"` or the uncompressed variant, region letter included),
  `GetCopyrightFrontendArchive` (0x4d21b0) returns it, `LoadSplashScreens`
  loads the `Copyright1..4.tga` pages from it and `ReleaseLanguageFiles`
  frees it with the other archives.
* `m_pCarPreviewBackTextures` / `m_pCarPreviewFrontTextures` — filled per car
  model from `m_strFrontendTexturesCarsB01` (`Cars\%sB01.tga`) and
  `m_strFrontendTexturesCarsF01` (`Cars\%sF01.tga`), blank models copying a
  loaded entry; `FrontendMenu_DrawCarSetup` and
  `FrontendMenu_DrawPaletteSelection` draw them indexed by
  `g_screenPaletteIds[pMenu->cursor]`.
* `m_pCarLiveryTextures` — the three `livery1..3.tga` textures, drawn with
  `g_paletteLiveryIndex[g_screenPaletteIds[pMenu->cursor]]` on the same two
  screens.
* `m_carClassLabelText` — `CacheCarClassTextLabels` (0x4d2790) stores
  `GetTextString(0xd0)` there. The three class-label pointers are write-only:
  the original executable contains exactly one reference to each address (the
  store: `a3 3c 85 81 00`, `a3 40 85 81 00`, `a3 44 85 81 00`), so no reader
  exists anywhere and which class each one names stays unknown without the text
  table.

## `InputKeyState`: the four flag bytes

The ten-byte per-player record starts with four one-shot flags, previously
`field_0x0[2]`, `field_0x2`, `field_0x3`. Round 2 flagged them as possibly
misleading because the *input* code never writes them. They are now named after
their only writers, the four `Frontend_MergeBest*` functions, and the struct
comment says what they do:

| field | writer | what happens next |
| --- | --- | --- |
| `rallyStageRecordFlag` (0x0) | `Frontend_MergeBestRallyStageTime` (0x4cf5b0) | merged stage-shifted into `keyMask` by `Frontend_MergeMenuKeysIntoPlayerState` when `RallyData_GetFlag30()` |
| `rallyResultRecordFlag` (0x1) | `Frontend_MergeBestRallyResult` (0x4cf660) | merged into `buttonMask` when the current stage is the mode's stage group |
| `playerRecordFlag` (0x2) | `Frontend_MergeBestPlayerResult` (0x4cf740) | counted as a held key by `Frontend_AccumulateDeviceKeyCounters` |
| `arcadeRecordFlag` (0x3) | `Frontend_MergeBestArcadeResult` (0x4cf8e0) | counted as a held key by `Frontend_AccumulateDeviceKeyCounters` |

The 2-byte array was split into two `BYTE` members (offsets 0 and 1, layout
unchanged) so that the two halves can carry their own names; all accessors were
updated. `Frontend_ClearFrontendPlayerInputCounters` / `ResetFrontendPlayerInputState`
clear them, as the comments say.

## Parameters

* `Frontend_AccumulateMinimumArcadeStageTime` and
  `FrontendRecords_CopyArcadeSplitMirror` (`Frontend.cpp`): `player`, `driver`
  — the call sites in `StageTiming.cpp` (`(car, slot)`) and the sibling
  functions in the same file use exactly that pair; `player` is unused by the
  accumulator, which the comment now states.
* `FrontendProfile_DoesDriverMatchEntry`: `recordIndex`, `pName` (a writable
  `g_cheatNames` entry, lowercased in place).
* `FrontendProfile_SetDateOfBirth`: `recordIndex`, `day`, `month`, `year`.
  `FrontendProfile_ApplyDateEntry` passes `items[2].max + 1`,
  `items[1].max + 1`, `items[0].max` and the packing is `(day & 0x1f) << 16 |
  (month & 0xf) << 8 | year`. The old comment ("5-bit shade index, 4-bit hue")
  was wrong and has been replaced.
* `FrontendMenu_LeaveProfileNameEntry`: `back` (`Menu_Update` passes 1 when the
  item is a back item or a back was requested). The first parameter stays
  `int param_1`: `FrontendMenus.h` (not in this round's file list) declares it
  as `int`, and it is unused.
* `FrontendProfile_ScrambleIdentifier` / `FrontendProfile_BuildGuestIdentifier`:
  `profileId` (0 at every `GameInfo.cpp` call site, i.e. a guest identifier),
  `number`, `checksumSeed`, `pOut`.
* `FrontendDraw_ChampionshipEntryRow`: `selectedProfile`, `rowOffset`
  (`pMenu->items[0].max` at the call site; 0 = centre row, ±i = i row widths
  left/right, used for the wrap, the fade and the visible test).
* Declaration-only parameter sync in `FrontendScreens.cpp`, mirroring the
  definitions that already have names: `RallyData_FindCheatNameIndex`
  (`recordIndex`, `pRecordFlag`), `RallyData_SaveEditedCategoryProfile`
  (`recordIndex`), `Profile_LoadAndLinkSavedRecord` (`recordIndex`,
  `fileSlot`), `RallyData_GetChampionshipMedal`/`GetRallyMedal`/
  `GetArcadeMedal` (`index`, `country`, `arcade`, `difficulty`).

## Left alone, and what is still missing

| Name | What is known / missing |
| --- | --- |
| 0x00817410-0x00817418 (`g_unk0x00817410` .. `g_unk0x00817418`) | The matching-sensitive block: renaming any of the three `short` masks makes `Frontend_SelectTextLanguage` (0x4a3c30) non-exact even though it does not reference them (MSVC6 then emits `mov ecx, [0x65aa71]; and ecx, 0xff` instead of `xor ecx, ecx; mov cl, ...`). Six name sets were tried in round 2 and all flipped it; see `readability-round-2/08-frontend.md`. Left untouched. |
| `g_unk0x00819864` | Set to 1 by `FrontendMenu_EnterCredits` next to `g_creditsScrollOffset = 0` and `g_creditsStartTime = timestamp`. The original executable contains exactly one reference to the address (`c6 05 64 98 81 00 01`, the store), so there is no reader anywhere and "credits screen entered" stays a guess. |
| `g_unk0x0081988c` | Set to -1 by `FrontendAudio_ConfigureMenuSounds` right before the menu sounds are bound. One reference in the executable (`c7 05 8c 98 81 00 ff ff ff ff`, the store) → no reader anywhere. |
| `RallyEntryList::field_0x0/0x6/0x7/0x8/0xc` | Padding of the decompiler's local row list; `field_0x6 |= 3` and `field_0x7 = 3` are list flag bytes whose meaning is not visible in the draw call. Only `count`, `selected` and `strings` are real. |
| `NetSetupPacket::field_0x1/0x14/0x1a8/0x1bc/0x1c0` | Commented with their sources (`GameInfo_GetSessionField397C`, `RallyDriverGroupTable::field_0x6d4/0x53c/0x6d0`); those source names are still unknown and owned by RallyData/GameInfo. |
| `RecordEntry::field_0x8` | Never accessed; pure layout. |
| `RallyData_FillStageSplitEditorRows` declaration (`param_1..3`) | Definition (with the same `param` names) is in `RallyData.cpp`, another owner's file. |
| the 31 distinct `g_str0x...` globals of `FrontendScreens.cpp` (86 uses) | Round 2 deferred them as "the next round", but they are literal text/format globals rather than state; naming them needs a text-id table (e.g. `g_str0x00524d0c` is `"%d%% %s"`, used from both `FrontendScreens.cpp` and `GameInfo.cpp` by address). Not touched, still the largest single readability item in this file. |

## Cross-file proposals (in the TSV as `PROPOSAL`, not applied)

| Address | Old | Proposed | Users |
| --- | --- | --- | --- |
| 0x00817ebc | `CFrontend::m_unk0x00817ebc` | `CFrontend::m_pBinkLogoTexture` | `Frontend.h`, `Frontend.cpp`, `Game.cpp` |
| 0x00817fd0 | `CFrontend::m_unk0x00817fd0` | `CFrontend::m_pSplashLogoTexture` | `Frontend.h`, `Frontend.cpp`, `Game.cpp` |
| 0x00817fd4 | `CFrontend::m_unk0x00817fd4` | `CFrontend::m_pCopyrightTextures` | `Frontend.h`, `Frontend.cpp`, `Game.cpp` |
| 0x00527378 | `g_unk0x00527378` | `g_optionPulseColour` | `GameInfo.cpp`, `OptionMenuRows.cpp` |
| 0x0052737c | `g_unk0x0052737c` | `g_optionDefaultTextColour` | `GameInfo.cpp`, `OptionMenuRows.cpp` |
| 0x00818ce4 | `g_unk0x00818ce4` | `g_localPlayerIsHost` | `Game.cpp`, `FrontendScreens.cpp` |
| 0x00819744 | `g_unk0x00819744` | `g_assignedProfileCount` | `Game.cpp`, `FrontendScreens.cpp` |
| 0x0082aa40 | `g_unk0x0082aa40` | `g_savedGameListCount` | `FrontendScreens.cpp`, `GameInfo.cpp` |
| 0x0082ac48 | `g_unk0x0082ac48` | `g_savedGameListVisibleRows` | `FrontendScreens.cpp`, `GameInfo.cpp` |
| 0x00818d84 | `g_unk0x00818d84` | `g_stageNumberTexts` | `FrontendScreens.cpp`, `FrontendNetworkRally.cpp` |
| 0x008180fa | `g_unk0x008180fa` | `g_debugOverlayChannel2` | `Frontend.cpp`, `Game.cpp` |

The nine non-static rows repeat round 2 (`031-frontend.tsv`) unchanged: each still
has a user outside this file group, so nothing was applied. The three splash
textures are new proposals: `LoadSplashScreens` loads them from
`bink.tga` / `cmr2.tga` / `Copyright%d.tga` and `Game.cpp` draws them
(`Game_DrawMovieFrameAndCredits`, `Game_DrawLogoAndLoadingSprites`), which is
the only reason they cannot be renamed here.

Note for the `g_savedGameList*` pair: `g_savedGameCount` (0x0081b154,
`GameInfo.cpp`) is the persistent count returned by `SavedGames_GetCount()`;
0x0082aa40 is the copy the saved-game list callbacks (`OptionMenu_ConsumeRefreshRequest`
and the two duplicated enter/update callbacks) refresh from it, so the two
globals are not the same value and the name keeps the `List` part.

When the three class-static rows are applied the same bridge is needed until the
next build:

```
CFrontend::m_pBinkLogoTexture=0x817ebc,CFrontend::m_pSplashLogoTexture=0x817fd0,CFrontend::m_pCopyrightTextures=0x817fd4
```

## Matching validation

```
FASTCMP_SYMS="CFrontend::m_countryFrontendArchive=0x818260,CFrontend::m_pCarLiveryTextures=0x818530,CFrontend::m_carClassLabelText=0x81853c,CFrontend::m_pCarPreviewBackTextures=0x8182cc,CFrontend::m_pCarPreviewFrontTextures=0x81884c" \
  python3 scripts/match.py FrontendScreens.cpp Frontend.cpp FrontendMenus.cpp OptionMenuRows.cpp

FrontendScreens.cpp: 280/312 exact (baseline 280)
Frontend.cpp: 68/74 exact (baseline 68)
FrontendMenus.cpp: 194/201 exact (baseline 194)
OptionMenuRows.cpp: 1/1 exact (baseline 1)
4 TUs in 1.5s
```

No exact function was lost and no fuzzy score dropped (`match.py` printed no
`worse fz`, and exits 0). Same numbers before and after each batch.

## Note on the work list

`readability_worklist.py` before → after this round:

| file | candidates | globals | members | decompiler |
| --- | --- | --- | --- | --- |
| FrontendScreens.cpp | 743 → 658 | 42 → 42 | 6 → 0 | 81 → 4 |
| Frontend.cpp | 113 → 61 | 38 → 34 | 42 → 8 | 11 → 0 |
| FrontendMenus.cpp | 4 → 4 | 0 | 0 | 0 |
| OptionMenuRows.cpp | 37 → 37 | 15 | 0 | 0 |
| Frontend.h | 8 → 3 | 0 | 8 → 3 | 2 → 0 |

Every remaining `global` is one of the eleven cross-file proposals (the count
also includes repeated occurrences), every remaining `member` is one of those
proposals or a `CGame` static of `Game.h`, and the remaining `decompiler` hits
are the one unused `int param_1` plus the `RallyData.cpp` declaration above.
`FrontendMenus.h` still declares menu callbacks with `param1`/`param2`; it is
outside this round's file list.
