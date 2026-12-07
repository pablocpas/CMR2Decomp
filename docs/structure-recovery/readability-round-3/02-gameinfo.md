# Readability round 3 — `GameInfo.cpp` / `GameInfo.h` (agent 2)

Files handled: `CMR2Decomp/GameInfo.cpp` and `CMR2Decomp/GameInfo.h`. No other
source file was edited.

Renames applied: **48** — 27 parameters, 12 `GameInfo` fields and 9 locals
(2 unions, 3 pointers and 4 counters/indices). The parameters include the
`FrontendProfile_ScrambleIdentifier` forward-declaration parameter left
unnamed by round 2. Every row is in
`scripts/renames/035-gameinfo.tsv`. All comments sit **above** the `// GLOBAL:`
markers (checked: each marker is immediately followed by its declaration).

Round-3 work list (`readability_worklist.py`), before → after:

| Kind | Before | After |
| --- | --- | --- |
| globals (`g_unk*`) | 143 uses / 21 distinct | 143 / 21 (all cross-file, see below) |
| decompiler (`param_N`/`iVarN`/`local_XX`/…) | 471 | 112 (the reused scratch slots of `FrontendRecords_BuildScrambledBestTimeTables`) |
| fields (`field0x*`) | 27 | 15 |
| members (`m_unk*`) | 6 | 6 (all cross-file) |

## Parameters named

* **Car setup** — `OptionMenu_SetCarSetupChoice(slot, option, value)`,
  `OptionMenu_RevertCarSetupValue(slot, option)`,
  `OptionMenu_IsEntryCarSetupChoice(slot, option, value)`. `slot` is always
  `CGameInfo::GetActiveOptionSlot()`; `option` is the 0..6
  `OptionMenu_GetColumnUnitId` switch over the seven `CarSetup` members;
  `value` is the menu item's `max` (options 2..6 are stored ×10).
* **Damage/repair groups** — `OptionMenu_ApplyRallyRecordGroup(slot, group)` and
  `OptionMenu_RevertRallyRecordGroup(slot, group)`: `group` is the 1..11 switch
  that copies/clears one driver record group and adds/subtracts
  `g_damageGroupSelectorWeights[group - 1]`.
* **Preview/layout** — `OptionMenu_ToggleValueAnimation(show, hide)` (a `show`
  call animates to one, `hide` only hides a visible panel, neither toggles);
  `OptionMenu_AnimateLayoutRectangleEdge(transition, rect)` (transition index +
  the animated `g_gameInfoDrawRect`); `OptionMenu_SelectDisplaySlot(slotIndex)`
  and `OptionMenu_SelectAndAnimateSlot(slotIndex, unused)` (the second argument
  is never read; both callers pass 1).
* **Pane drawing** — `selected` in `OptionMenu_DrawRecalledRallyEntry`,
  `OptionMenu_DrawGameInfoLayout` and `OptionMenu_DrawResultsOptions`: non-zero
  switches the row colour from the dim state colour to `g_unk0x0052737c` (white)
  and adds the animated outline of the active pane; `damagePane` in
  `OptionMenu_DrawResultsRallyInfo` (1 = damage list with text 0x134 and
  `GetColumnWeight`, 0 = car setup with text 0x135 and `GetColumnLabelId`).
* **Stage summary** — `OptionMenu_DrawStageSummaryPanel(country, stage)` and
  `OptionMenu_DrawResultRows(country)`: the arguments are the `row`/`column` of
  `FrontendRecords_GetStageName`/`GetStageEntry`/`GetStageEntryPayload` and of
  `RallyData_GetIndexedStageScoreScale`; the callers pass
  `RallyDataCountryIndex()` and the stage count.
* **Declaration** — the forward declaration of
  `FrontendProfile_ScrambleIdentifier` now uses the definition's `profileId`
  name (`FrontendScreens.cpp:8083`).

## Fields named in `GameInfo.h`

`frontendRecords` (0xa4), `recordFlags` (0x38f0), `totalPlayTime` (0x38f4),
`stageOptionStates` (0x38f8, `[country * 11 + stage]`), `sessionName` (0x3950),
`sessionPassword` (0x3965), `timeLimitMinutes` (0x397c),
`lastNetworkGameMode` (0x3980), `networkRallyId` (0x3984),
`networkStageIndex` (0x3988), `finishDelaySeconds` (0x398c),
`maxNetworkPlayers` (0x3990).

Only fields whose every user is in `GameInfo.cpp`/`.h` were renamed. Evidence:

* `timeLimitMinutes` is compared against `GetFrameDelta() - inputDelta` with a
  `* 6000` factor in `Race.cpp`/`StageTiming.cpp` and the countdown prints
  `(remaining / 100) / 60`.
* `finishDelaySeconds` is stored from the host's session user value 2 and used
  as `value * 100` frames before the results are sent.
* `networkRallyId`/`networkStageIndex` are the getter/setter pair used by the
  network rally menu (`g_networkRallySelectIds`, menu item + 1 / − 1).
* `maxNetworkPlayers` is the accepted `Session_SetMaxPlayers` count.
* `totalPlayTime` is what `Race.cpp` adds `GetFrameDelta() -
  g_profilePlayTimeBase` to when a race is quit, and what
  `FrontendScreens.cpp` tests `> 180000` to unlock options.
* `stageOptionStates` is the array `Get/SetStageOptionState` index and the
  block `ApplyStageOptionUnlockFlags` walks 0xb bytes at a time.

## Locals named

`codeTag` (`CodeTag` union: kind/driver tag), `code` (`CodeWord` union: packed
best-time word), `difficulty` (0..2 outer index of the rally-result pass) and
`pEventText` (destination of the event-record pass) in
`FrontendRecords_BuildScrambledBestTimeTables`; `groupIndex`, `bitMask`,
`optionIndex`, `pStageOptions`, `pEnd` in `ApplyStageOptionUnlockFlags`.

The remaining 112 decompiler names in the best-time function are the scratch
slots the original reuses for different roles in its five passes (documented in
`BestTimeRecords.h`). Renaming them would state a role they do not keep, so a
comment block above the declarations records what each one holds per pass
instead. Four dead locals were removed (`bVar1`, `bVar6` in
`ApplyStageOptionUnlockFlags`, `iVar4` and `temp_field0x3bc` in
`LoadGameInfo`); the TU still matches exactly.

## Matching validation

No class static member was renamed this round, so no `FASTCMP_SYMS` bridge is
needed:

    $ python3 scripts/match.py CMR2Decomp/GameInfo.cpp
    GameInfo.cpp: 386/424 exact (baseline 386)

Fuzzy scores did not drop for the touched functions —
`CGameInfo::ApplyStageOptionUnlockFlags` stays 85.99%,
`FrontendRecords_BuildScrambledBestTimeTables` stays 66.25%,
`CGameInfo::LoadGameInfo` stays exact. **No rename was rejected by the gate.**

## Left alone, and why

| Name | What is known | What is still missing |
| --- | --- | --- |
| `GameInfo::field_0x14/0x18/0x1c/0x20/0x34` | Bitfields of the game mode, sound, network and graphics options (many narrow getters/setters). | Used by `Game.cpp`, `FrontendScreens.cpp`, `RallyData.cpp`, `Race.cpp`, `Graphics.cpp`, … — cross-file, and the accessors already name the bits. |
| `GameInfo::field_0x98` / `field_0x9a` | 32-bit selected car id: `GameInfo_GetField98` initialises `g_saveCarRecords[].car` / `g_saveProfiles[].car`, `SetGameInfoField98` stores the car selected in `RallyData_SetDriverCarSelection`. | Two `short` members are accessed as one dword; renaming only one would misstate the type and changing them to `int` alters the declaration. Commented instead. |
| `GameInfo::field_0xa0` | 5-bit word per rally group, tested by `ApplyStageOptionUnlockFlags` against the unlock bit of each group. | The three groups of five bits are presumably per difficulty, but no reader names them; commented only. |
| `GameInfo::field_0x1368` / `field_0x262c` | The two per-player record tables: `GetPlayerRecordTable(1)` / `(0)` returns them and `Race.cpp` keeps best stage times in `rallyStageRecordTimes`. | The caller's flag is `GetGraphicsOptionBits27To28() == 0`; what distinguishes the two tables is not established. Commented with the accessor mapping. |
| `GameInfo::field_0x397a` | Never read or written. | No evidence; probably padding. |
| `FixInterp::field_0x48` | Union with `count` (low byte), which no code in the tree reads through `field_0x48`. | No real access; leave. |
| `Unk0x0059fa20::field_0x0/0x4/0x10` | The struct is declared but never instantiated or used. | No evidence; leave. |
| `CGameInfo::m_unk0x00817678` | Written `FALSE` by `Init/ReleaseFrontendSessionBuffer`. | Still no reader. |

## Cross-file proposals (notes for the lead / other agents)

These are unchanged from round 2 (`025-gameinfo.tsv`); the identifiers were not
touched because their definition or users live outside this file. Applying them
still requires a full build + `prepare_fastcmp.py`, not a `match.py` bridge
(globals resolve through their `// GLOBAL:` annotations).

| Address | Current | Proposed | Users |
| --- | --- | --- | --- |
| 0x0052af58 | `g_unk0x0052af58[2]` | `g_inRaceMenuPlayer[2]` | Menu.cpp (def), GameInfo.cpp (45) |
| 0x0052737c | `g_unk0x0052737c` | `g_optionTextWhiteColour` | GameInfo.cpp, OptionMenuRows.cpp |
| 0x00527378 | `g_unk0x00527378` | `g_optionTextDimColour` | GameInfo.cpp, OptionMenuRows.cpp |
| 0x00511cd8 | `g_unk0x00511cd8[4]` | `g_networkApplicationGuid` | GameInfo.cpp, Game.cpp |
| 0x0082aa40 | `g_unk0x0082aa40` | `g_savedGameListCount` | GameInfo.cpp, FrontendScreens.cpp (def) |
| 0x0082ac48 | `g_unk0x0082ac48` | `g_savedGameListVisibleCount` | GameInfo.cpp, FrontendScreens.cpp (def) |
| 0x0053811e | `g_unk0x0053811e` | `g_netResultsDue` | GameInfo.cpp, Race.cpp, RallyData.cpp (def) |
| 0x0053811f | `g_unk0x0053811f` | `g_netResultsQuit` | GameInfo.cpp, Race.cpp, RallyData.cpp (def) |
| 0x00538120 | `g_unk0x00538120` | `g_netResultsTimerRunning` | GameInfo.cpp, Race.cpp, StageTiming.cpp (def) |
| 0x0053811d | `g_unk0x0053811d` | `g_netPlayerFinishSeen` | GameInfo.cpp, Race.cpp |
| 0x00538100 | `g_unk0x00538100` | `g_netResultsQuitFade` | GameInfo.cpp, Race.cpp (def) |
| 0x00537f30 | `g_unk0x00537f30` | `g_netResultsStartDelta` | GameInfo.cpp, Race.cpp, StageTiming.cpp (def) |
| 0x00537f34 | `g_unk0x00537f34[2]` | `g_netPlayerFlashTimestamps` | GameInfo.cpp, Race.cpp (def), NetRace.cpp |
| 0x00537fd4 | `g_unk0x00537fd4` | `g_netReadySent` | GameInfo.cpp, Race.cpp (def) |
| 0x00536ac8 | `g_unk0x00536ac8` | `g_stageViewResetRequested` | GameInfo.cpp (def), RallyData.cpp |
| 0x005270fc | `g_unk0x005270fc` | `g_rallyInfoTextColour` | GameInfo.cpp, RallyData.cpp (def) |
| 0x00527100 | `g_unk0x00527100` | `g_rallyInfoTextShadowColour` | GameInfo.cpp, RallyData.cpp (def) |
| 0x0082c6c0 | `g_unk0x0082c6c0` | `g_optionPreviewPulseStart` | GameInfo.cpp (def), RallyData.cpp |
| 0x0082cb44 | `g_unk0x0082cb44` | `g_optionPreviewPulsePhase` | GameInfo.cpp (def), RallyData.cpp |
| 0x0082ca18 | `g_unk0x0082ca18` | `g_optionTextureSetCount` | GameInfo.cpp (def), RallyData.cpp |

`g_unk0x0083188c` (0x0083188c) is still only written (`-1` by
`OptionMenu_ConfigureSoundHandles`) and has no reader, so it remains unnamed.

`CGameInfo::m_unk0x00817678`, `m_unk0x005a00b8`, `m_unk0x005a02c0`,
`m_unk0x005a0060`, `m_unk0x005a1814` and `m_unk0x005a01bc` are class static
members used by `Game.cpp` as well; their round-2 proposals
(`m_frontendSessionBufferLoaded`, `m_sessionNameBuffer`,
`m_sessionPasswordBuffer`, `m_sessionStateFlag`, `m_sessionEnumResult`,
`m_enumeratedSessionCount`) stay in the lead's queue.
