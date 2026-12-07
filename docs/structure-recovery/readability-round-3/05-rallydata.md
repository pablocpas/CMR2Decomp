# Round 3, agent 5: rally data, rally timing

Files handled: `CMR2Decomp/RallyData.cpp`, `CMR2Decomp/RallyTiming.cpp`.
`RallyData.h` (out of this round's list) needed no edit; `RallyTiming.cpp` only
had the one unnamed local type.

## Names fixed

| Kind | Count |
| --- | --- |
| Globals (`g_unk0x...`) | 4 |
| String/format globals (`g_str0x...`) | 22 |
| Parameters (`param_N`, `param1/2`) | 30 |
| Local (`local_8`) | 1 |
| Local type (`Unk0x005335d8`) | 1 |
| **Applied total** | **58** |
| Cross-file proposals (left with old names) | 12 |

Rows are in `scripts/renames/038-rallydata.tsv`. Every global/type declaration
has a factual comment above its `// GLOBAL:` marker (never between the marker
and the declaration).

### The four file-local message globals

The finish/message flags of the stage HUD were left in round 2 because the text
table is not in the repository, but the writers fully determine their roles:

- `0x00536c00` -> `g_newStageRecordMessage[2]`: set only when
  `StageTiming_GetCarTimingByte84` returns the car timing record's
  `newStageRecord` bit; draws text 0x30 and flashes the record row (row 0) of
  `RallyData_DrawStageResultRows`.
- `0x00536c88` -> `g_checkpointMessage[2]`: set when
  `RallyData_UpdateCountdownAndFinishSounds` case 2 sees a new checkpoint entry;
  draws text 0xbd.
- `0x00536ec4` -> `g_splitResultRowMessage[2]`: set unconditionally at the end
  of `RallyData_SetFinishLineResultMessages`; flashes result row 3 (text 0xa5,
  the split time at the car's checkpoint group).
- `0x00536c30` -> `g_splitRowCountdown[3]`: three counters decremented together
  while flag 24/25 is set, cleared by `RallyData_ResetPlayerSplitDisplays`; the
  same routine manages the three `g_splitNearbyRankRows` rows. No writer of a
  positive value is reconstructed yet, and the comment says so.

All four are cleared together (message expiry, finish handler, stage reset), so
the names form the same family as the already-named `g_finishLeaderMessage` and
`g_finishStageRecordMessage`.

### Weather maps and route tables

The weather texture paths, the two weather symbol names that live in this file,
the Australian weather folder name, the temperature format and the route file
format were still address-suffixed decompiler names; their uses (the `sprintf`
calls and the two name tables) state exactly what each string is. The local
graphics debug overlay strings (`g_str*0x...`) were also stripped to their
meaning; the FPS format is defined in `Game.cpp`, so only `g_strFpsFormat` is a
proposal.

`g_str0x00519704` is used by the 64-bit differential test
`tests/check_64bit_route_nodes.py`; its symbol-table prelude was updated
mechanically (one line).

### Parameters and locals

- `RallyData_FillStageSplitEditorRows`: `pCallerMenu`, `pItem`, `enabled`.
  Both callers pass their menu and their callback item unchanged
  (`MenuItemAction` is `void (*)(Menu *, MenuItem *)`), and `enabled` is the
  flag stored into `items[].enabled` and passed to `Menu_SetInputStateFlag`
  (1 from the action handler, 0 when the rows are only re-enabled).
- `RallyData_DrawSelectedRallyTemperature`: `weatherSlot` (indexes
  `g_driverGroupTable.field_0x6d4` and receives `pEntry->count`). The decompiler
  reused the parameter as the clamp scratch; that scratch is now the explicit
  `alpha` local, which keeps the same code (matching unchanged).
- `RallyData_DrawRacePositionMarker`: `local_8` -> `markerX` (16.16 marker
  offset, then pixel x).
- Selection setters/getters: `value`/`nibble`/`mode`/`countryIndex`/
  `stageIndex`/`countryBits` and the record-index parameters of the four
  driver-record helpers; `RallyData_GetDriverGridRow` uses
  `positionFlag`/`gridGroup` (the first argument's parity picks the row inside
  the 4/8/10 group, the second is the caller's difficulty).
- `RallyData_SetKnockoutCountryNibble` uses `countryBits`, not
  `countryIndex`: the menu passes the encoded 1/3/5/7/8 choices.
- `RallyData_PlayAlternateStageLoopSound`: `car`, `isUp` (1 plays `up.wav`,
  0 `down.wav`).
- `RallyTiming.cpp`: `Unk0x005335d8` -> `ChampionshipRoundScores`. The three
  bytes of `g_championshipTables.rounds[car]` are written through a `char *` at
  offset `car * 3 + (RallyData_GetSelectionBits12To13() & 0xff)`, so each byte
  is one route's points. The two field names stay `field_0x0`/`field_0x2`
  because no access uses them by name (only the raw char pointer does), and the
  struct type name is not part of any mangled symbol.

## Matching validation

```
$ python3 scripts/match.py RallyData.cpp RallyTiming.cpp
RallyData.cpp: 211/246 exact (baseline 211)
  (1.2s)
RallyTiming.cpp: 31/31 exact (baseline 31)
  (0.8s)
2 TUs in 1.2s
```

No exact function lost and `match.py` reported no score changes, so no fuzzy
score dropped. No rename was rejected.

## Left alone (evidence still missing)

- `0x00531348[8]`: save-data bytes between the category profiles and
  `g_saveSlots`; no reader or writer in the reconstruction. Comment added.
- `0x005337d0`: written 0 in the fixed-group branch of
  `RallyData_FillEventSlotSelections`, never read. Likely a second event-pick
  scratch slot of the original, but the picker code uses `g_pickedEventIndex`
  for both values. Comment added.
- `0x00536be8`: one-shot latch set when graphics option bits 27-28 == 1 and
  texture memory > 0x800 KiB; no reader reconstructed. Comment added.
- `0x0058ca6c`, `0x00536fe0`, `0x00536ac8`, `0x0082c6c0`, `0x0082cb44`,
  `0x0082ca18`, `0x0053811e`, `0x0053811f`, `0x005270fc`, `0x00527100`,
  `0x00531654`: defined in files outside this assignment, so left with their
  decompiler names and documented; see the proposals below.
- `0x0082c9fc` / `0x0082c9fe`: deliberately untouched. Round 2 showed that
  renaming either of the two adjacent `short` globals splits the dword load in
  `RallyData_DrawCarSplitTimesPanel` (0x5044d0) and loses the byte-exact match.
  The comment already records the intended names `g_weatherMapX`/`g_weatherMapY`.
- `ChampionshipRoundScores::field_0x0` / `field_0x2`: never accessed by name
  (the points are written byte-wise through a `char *`), so naming them would be
  a guess. The struct comment states the layout.

## Cross-file proposals (lead should apply)

All are rows marked `PROPOSAL` in `scripts/renames/038-rallydata.tsv`.

1. `0x005270fc` -> `g_splitPanelTextColour`, `0x00527100` ->
   `g_splitPanelShadowColour` (used here and in `GameInfo.cpp:8762/8763`).
2. `0x00531654` -> `g_saveSlotLastUseTime[4]` (`FileBuffer.cpp:426-434`, here).
3. `0x00536ac8` -> `g_stageStartFadeRequest` (`GameInfo.cpp:4171`, here).
4. `0x00536fe0` -> `g_splitPositionsValid` (tentative; writer still missing;
   `StageUI.cpp:1057`, here).
5. `0x0058ca6c` -> `g_movingSectorEntryCount` (`StageObjects.cpp:1973`, here).
6. `0x0082c6c0` -> `g_optionPreviewFadeStartTime` and `0x0082cb44` ->
   `g_optionPreviewFadeFraction` (`GameInfo.cpp:2565/3711/9316-9317`, here).
7. `0x0082ca18` -> `g_optionSlotTextureSetCount`
   (`GameInfo.cpp:7304`, here).
8. `0x0053811e` -> `g_sessionFinishTimeoutFlag` and `0x0053811f` ->
   `g_networkInputTimeoutFlag` (`Race.cpp:2808/2831`, `GameInfo.cpp:4654/4678`).
9. `0x00516e14` -> `g_strFpsFormat` (defined in `Game.cpp`, used here at two
   debug-overlay sites).
