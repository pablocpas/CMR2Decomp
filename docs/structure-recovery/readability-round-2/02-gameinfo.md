# Readability round 2 — `GameInfo.cpp` / `GameInfo.h` (agent 2)

Files handled: `CMR2Decomp/GameInfo.cpp` (11 483 lines) and `CMR2Decomp/GameInfo.h`
(363 lines). No other source file was edited.

Renames applied: **98** — 58 globals, 17 `CGameInfo` static members, 2 struct
types, 5 struct fields and 16 parameters. Every row is in
`scripts/renames/025-gameinfo.tsv` (8 columns); each declaration carries a short
factual comment above its `// GLOBAL:` annotation.

The block is the session/option state of the frontend: the option menu's
per-frame animation bookkeeping, the per-driver in-race (network) menu bytes,
the Bink movie player, the network chat ring and the cached frontend selections
of `CGameInfo`.

## What the names were based on

* **`CGameInfo` members**: the accessors name them on their own
  (`Get/SetGameInfoSessionFlag`, `IsInRaceMenuOpen`,
  `GameInfo_GetFrontendSessionFlag`, `SetInputPausedFlag`,
  `SaveFrontendOptionSettings` / `GameInfo_RestoreFrontendOptionSettings`,
  `InitRegionLanguageCount` + `FrontendText_LoadRegionLanguages`). The 13 cached
  selection fields are exactly the arguments of the store/restore pair, so each
  name states which getter it caches (`m_savedCountryIndex` ←
  `RallyDataCountryIndex`, `m_savedField14Bits23To26` ← `field_0x14 >> 23`, …).
* **Option menu state**: read as a group through `OptionMenu_UpdateMessagesAndRecordStates`,
  `OptionMenu_UpdateRecordTransitions`, `OptionMenu_UpdateFadeState` and the four
  leave/enter states of state 0x500c80. All timer names state their unit and
  owner (`…Delta` = `CMain::GetFrameDelta()` value, countdowns are in frames).
* **In-race menu**: `InRaceMenu_Enter…`/`Leave…`/`UpdateStateMachineFrame`
  bracket each byte (car-setup HUD flags, the three saved volumes, the camera
  menu flag, the remembered back-button mask, the cascade step counter).
* **Data tables**: named from the only code that indexes them
  (`g_damageGroupSelectorWeights` from the 11 apply/revert cases,
  `g_partRepairMinutes` from `t = table[w] * 6000` printed as minutes,
  `g_countryDirs`/`g_languageDirs` from the archive file names).
* **`OptionRecordTransition`**: the five `field_0x..` were read off
  `StartOptionRecordTransition` (time + duration) and
  `OptionMenu_UpdateRecordTransitions` (16.16 value, mode, easing curve).

## Matching validation

The TU compiles to the same 386/424 exact functions as the baseline, with no
fuzzy loss:

    $ FASTCMP_SYMS=<renamed CGameInfo members, see below> python3 scripts/match.py GameInfo.cpp
    GameInfo.cpp: 386/424 exact (baseline 386)
      (1.5s)

`match.py`/`fastcmp.py` resolves renamed *globals* through their `// GLOBAL:`
annotations, but a renamed **class static member** is keyed as
`CGameInfo::m_x` while the annotation map only stores `m_x`, so the data
relocation is left unmapped: without the bridge the TU reports 371/424 (15 exact
functions lost — `Get/SetGameInfoSessionFlag`, `SaveFrontendOptionSettings`,
`GameInfo_RestoreFrontendOptionSettings`, `Get/SetFrontendSessionFlag`,
`SetInputPausedFlag`, `Init/ReleaseFrontendSessionBuffer`,
`InitRegionLanguageCount`, `FrontendText_ReleaseRegionLanguages`,
`InRaceMenu_Open`, `InRaceMenu_Close`, `InRaceMenu_ResetAndBuildPages`,
`IsInRaceMenuOpen` — and `FrontendText_LoadRegionLanguages` 81.76% → 79.25%). `fastcmp.plain()` maps
`?m_x@CGameInfo@@…` to `CGameInfo::m_x`, hence the `FASTCMP_SYMS` bridge:

    CGameInfo::m_inRaceMenuOpen=0x0052af40
    CGameInfo::m_gameInfoSessionFlag=0x0052ea52
    CGameInfo::m_frontendSessionFlag=0x00817574
    CGameInfo::m_inputPaused=0x00520870
    CGameInfo::m_frontendSessionBuffer=0x0081777c
    CGameInfo::m_savedSecondarySelectionNibble=0x0052af80
    CGameInfo::m_savedSelectionBits10To11=0x0052af84
    CGameInfo::m_savedField14Bits27To30=0x0052af88
    CGameInfo::m_savedSelectionBits12To13=0x0052af8c
    CGameInfo::m_savedGameMode=0x0052af94
    CGameInfo::m_savedField14Bits23To26=0x0052af98
    CGameInfo::m_savedDifficulty=0x0052af9c
    CGameInfo::m_savedSelectionBits16To19=0x0052e93c
    CGameInfo::m_savedCountryIndex=0x0052e940
    CGameInfo::m_savedPlayerCount=0x0052ea44
    CGameInfo::m_savedStageIndex=0x0052ea48
    CGameInfo::m_regionLanguageCount=0x0081a754

This is only a validation aid: the lead's `build.py && measure.py &&
prepare_fastcmp.py` regenerates `entities.json` from the new names and the
bridge is not needed any more. **No rename was rejected by the gate**; the
first run without the bridge only "lost" those 15 member functions for the
reason above, and they are exact again with the addresses supplied.

Three first-pass renames were **reverted** after a HEAD-wide grep found the
globals used in `RallyData.cpp` (`g_unk0x0082c6c0`, `g_unk0x0082cb44`,
`g_unk0x0082ca18`, the preview pulse start/phase and the texture-set count);
they are cross-file and are listed as proposals below. Nothing else changed:
comments were kept *above* the `// GLOBAL:` line (a
comment between the annotation and the declaration makes reccmp drop the
annotation), verified with a check that every `// GLOBAL:` line in both files is
immediately followed by its declaration.

Candidate count for `GameInfo.cpp` from `readability_worklist.py`:
globals 518 → 143 uses (22 distinct names left: 21 are used or defined in
another file, `g_unk0x0083188c` is deferred for lack of a reader), members
25 → 6 declarations (all but one cross-file), local names 12 → 1.

## Left alone, and why

| Name | What is known | What is missing |
| --- | --- | --- |
| `CGameInfo::m_unk0x00817678` (0x00817678, BOOL) | Only ever written `FALSE`, by `InitFrontendSessionBuffer` and `ReleaseFrontendSessionBuffer`, next to `m_frontendSessionBuffer`. | No read anywhere in the tree, so "buffer loaded/closed" cannot be confirmed. Propose `m_frontendSessionBufferLoaded` only after the reader is found. |
| `g_unk0x0083188c` (0x0083188c, int) | `OptionMenu_ConfigureSoundHandles` sets it to -1; two uses only. | Nothing reads it in this TU; likely the last played option sound, but no evidence. |
| `g_unk0x00537fd4` (0x00537fd4, BYTE) | Race.cpp clears it on race entry and `Race_UpdateDriverPreRaceScene` sets it after `NetRace_SendReady()`. GameInfo only clears it in `InRaceMenu_AdvanceCascade`. | Needs Race.cpp's naming round: proposed `g_netReadySent`. |
| `g_unk0x00516b40` | Only named in a comment here (defined in Frontend.cpp as `Unk0x00516b40` with `ids/flags/dirs`). | Not owned by this file. |
| `Unk0x0059fa20` (GameInfo.h) | Not used by this TU (the enumerated-session helper uses `DPSESSIONDESC2` directly). | No evidence; leave for the network round. |
| `GameInfo::field_0x..` members | The `GameInfo` struct's own `field_0x14/0x18/0x1c/0x20/0x9c/…` bitfields already have narrow getters/setters; naming them is a separate (large) task and would change many accessors. | Out of scope for this round. |

## Cross-file proposals (leave to the lead / the owning agent)

All of these are used or defined outside `GameInfo.cpp`/`GameInfo.h`, so the
identifiers were left untouched. Evidence is from the uses in both files.

| Address | Current | Proposed | Users | Evidence |
| --- | --- | --- | --- | --- |
| 0x0082c6c0 | `g_unk0x0082c6c0` | `g_optionPreviewPulseStart` | GameInfo.cpp, RallyData.cpp | Frame delta the selected preview panel was (re)started; RallyData.cpp:4189 stores `CMain::GetFrameDelta()` in it and the 75-frame highlight pulse divides `now - it` by 0x4b0000. |
| 0x0082cb44 | `g_unk0x0082cb44` | `g_optionPreviewPulsePhase` | GameInfo.cpp, RallyData.cpp | Fractional part of that 75-frame sawtooth (`t - (t & 0xffff0000)` in GameInfo.cpp:9258); RallyData.cpp:7012/7021 scales `grow` and the alpha by it. |
| 0x0082ca18 | `g_unk0x0082ca18` | `g_optionTextureSetCount` | GameInfo.cpp, RallyData.cpp | `OptionPreview_FillTextureSetIndices` computes `count - slot + 2` and fills that many entries of `g_optionSlotTextureSets`; RallyData.cpp:7059/7086 loops to it. |
| 0x0052af58 | `g_unk0x0052af58[2]` (defined in Menu.cpp) | `g_inRaceMenuPlayer[2]` | Menu.cpp (definition), GameInfo.cpp (44) | `InRaceMenu_Open(param)` stores [0] and it is used as the `CInput::GetAvailableDeviceRecord` slot; [1] is written by `InRaceMenu_SelectPlayer` and used as the driver index of `ChaseCamera_*`, `View_*`, `Dash_Update` and `RallyData_GetDriverCameraRecord/SetDriverHudFlags`. |
| 0x0052737c | `g_unk0x0052737c` | `g_optionTextWhiteColour` | GameInfo.cpp, OptionMenuRows.cpp | Integer -1; used as `pColour1/pColour2` and the selected text colour in `OptionMenu_DrawRecordValues`/`DrawResultsRallyInfo` (it sits directly before `g_optionTextColours` at 0x527380). |
| 0x00527378 | `g_unk0x00527378` | `g_optionTextDimColour` | GameInfo.cpp, OptionMenuRows.cpp | Integer 0xff5454c6; the colour used instead of the white one while `IsOptionMenuTimeoutPulseOn()` is set (pulse/dim variant of the same rows). |
| 0x0082aa40 | `g_unk0x0082aa40` (defined in FrontendScreens.cpp) | `g_savedGameListCount` | GameInfo.cpp (9), FrontendScreens.cpp | `OptionMenu_ConsumeRefreshRequest`/`UpdateLoadGameAndNameEntry` store `SavedGames_GetCount()` in it and bound the list scroll with it. |
| 0x0082ac48 | `g_unk0x0082ac48` (defined in FrontendScreens.cpp) | `g_savedGameListVisibleCount` | GameInfo.cpp (8), FrontendScreens.cpp | Set to `min(count, 13)` by `OptionMenu_UpdateLoadGameAndNameEntry`; `OptionMenu_DrawRecordValues` loops `i < it` over the saved-game rows. |
| 0x00511cd8 | `g_unk0x00511cd8[4]` | `g_networkApplicationGuid` | GameInfo.cpp (9), Game.cpp (2) | Copied dword by dword into `g_networkSession.guidApplication`/`SESSION.guidApplication`. |
| 0x00536ac8 | `g_unk0x00536ac8` (defined in GameInfo.cpp) | `g_stageViewResetRequested` | GameInfo.cpp (2), RallyData.cpp (2) | `GameInfo_LeaveStageGroup` sets it; `RallyData_Draw…` consumes it by storing `CMain::GetFrameDelta()` in `g_unk0x00536acc` and clearing it. |
| 0x0053811d | `g_unk0x0053811d` | `g_netPlayerFinishSeen` | GameInfo.cpp (4), Race.cpp (5) | Set in `InRaceMenu_UpdateStateMachineFrame`/Race when a present player has finished; cleared on race entry and in `InRaceMenu_AdvanceCascade`. |
| 0x0053811e | `g_unk0x0053811e` | `g_netResultsDue` | GameInfo.cpp (7), Race.cpp (8), RallyData.cpp | Set when the finish delay (`GameInfo_GetSessionField398C() * 100` frames) elapsed; the results screen is built and times are sent. |
| 0x0053811f | `g_unk0x0053811f` | `g_netResultsQuit` | GameInfo.cpp (5), Race.cpp (7), RallyData.cpp | Set together with the `NetPlayers_SendType16Notification`/results-quit path; suppresses the normal results send. |
| 0x00538120 | `g_unk0x00538120` | `g_netResultsTimerRunning` | GameInfo.cpp (5), Race.cpp (6), StageTiming.cpp | Written 1 exactly when `g_unk0x00537f30` is stamped with the frame delta, so the finish delay is timed once. |
| 0x00538100 | `g_unk0x00538100` (defined in Race.cpp) | `g_netResultsQuitFade` | GameInfo.cpp (4), Race.cpp | Set when `NetRace_FadeOutPlayerScreen(…GameMenu_FinishNetworkResultsQuitFade…)` starts; later frames jump to `playerExit`. |
| 0x00537f30 | `g_unk0x00537f30` (defined in StageTiming.cpp) | `g_netResultsStartDelta` | GameInfo.cpp (4), Race.cpp (4), StageTiming.cpp | `CMain::GetFrameDelta()` stamp paired with `g_unk0x00538120`; the delay is `GetFrameDelta() - it`. |
| 0x00537f34 | `g_unk0x00537f34[2]` (defined in Race.cpp) | `g_netPlayerFlashTimestamps` | GameInfo.cpp (2), Race.cpp (4), NetRace.cpp | Two frame-delta stamps written per player/slot and compared with a hold time in Race.cpp; GameInfo writes `[0]` when the results are due. |
| 0x00537fd4 | `g_unk0x00537fd4` (defined in Race.cpp) | `g_netReadySent` | GameInfo.cpp (2), Race.cpp | Race sends `NetRace_SendReady()` once while it is 0 and then sets it; cleared on race entry and in `InRaceMenu_AdvanceCascade`. |
| 0x005270fc | `g_unk0x005270fc` (defined in RallyData.cpp) | `g_rallyInfoTextColour` | GameInfo.cpp (2), RallyData.cpp (4) | 0xff4f4f4f; copied into `textColour` and passed to `Font_DrawText` for the rally information panel. |
| 0x00527100 | `g_unk0x00527100` (defined in RallyData.cpp) | `g_rallyInfoTextShadowColour` | GameInfo.cpp (2), RallyData.cpp (2) | 0x804f4f4f; copied into `shadowColour` next to the text colour and passed as `pColour2`. |
| 0x005a0060 | `CGameInfo::m_unk0x005a0060` | `m_sessionStateFlag` | GameInfo.cpp, Game.cpp | `Network_GetSessionStateFlag`/`Network_SetSessionStateFlag` wrap it; cleared by `ResetNetworkSessionState`. |
| 0x005a01bc | `CGameInfo::m_unk0x005a01bc` | `m_enumeratedSessionCount` | GameInfo.cpp, Game.cpp | Count of enumerated sessions: `if (it >= 20) return`, `index < it` guards the session table, incremented per enumerated session, reset to 0. |
| 0x005a1814 | `CGameInfo::m_unk0x005a1814` | `m_sessionEnumResult` | GameInfo.cpp, Game.cpp | `HRESULT` of the DirectPlay enumeration (`= hr`, `= TRUE` on early success), tested as "enumeration finished" and cleared by `ResetNetworkSessionState`. |
| 0x005a00b8 | `CGameInfo::m_unk0x005a00b8[0x104]` | `m_sessionNameBuffer` | GameInfo.cpp, Game.cpp | The buffer behind `g_networkSession.lpszSessionNameA`; header already comments it "session name". |
| 0x005a02c0 | `CGameInfo::m_unk0x005a02c0[0x104]` | `m_sessionPasswordBuffer` | GameInfo.cpp, Game.cpp | The buffer behind `g_networkSession.lpszPasswordA`; header already comments it "session password". |

## Notes for the next round

* `g_unk0x005270b8` turned out to be `g_recordGroupWeights[1..11]` repeated in
  its own table (0x17700 = 96000 … 0x5dc0 = 24000); the values were the check.
* `GameInfo.h`'s `GameInfo` struct is the other half of the session state and
  still has ~20 `field_0x..` members with getters/setters. Naming those would
  touch many accessors and is best done as its own pass.
* The in-race menu globals `g_unk0x0052af58[0]`/`[1]` are the last big
  obstacle in this file (44 uses); the rename is blocked only by the
  definition living in `Menu.cpp`.
