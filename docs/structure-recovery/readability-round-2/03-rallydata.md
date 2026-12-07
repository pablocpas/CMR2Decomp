# Round 2, agent 3: rally data, rally timing

Files handled: `CMR2Decomp/RallyData.cpp`, `CMR2Decomp/RallyData.h`,
`CMR2Decomp/RallyTiming.cpp`. Only `RallyData.cpp` needed edits; the header has
no unknown names and `RallyTiming.cpp` had none.

## Names fixed

| Kind | Count |
| --- | --- |
| Globals (`g_unk0x...`) | 54 |
| Parameters (`param_N`) | 11 |
| Test symbol-table updates (mechanical) | 4 |
| **Total** | **69 rows in `scripts/renames/026-rallydata.tsv`** |

The globals are the event-pick scratch table, the stage availability bits, the
route/model tables, the track-grip interpolation tables, the split-bar/panel
colours, the navigation sample ids, the split-message counters, the route
progress state and the weather-map globals. Each declaration has a factual
comment above it (what it holds, its units/range, who writes it). The evidence
for every row is in the TSV.

Parameters named:

- `RallyData_FindCheatNameIndex`: `recordIndex`, `pRecordFlag`.
- `RallyData_SaveEditedCategoryProfile`: `recordIndex`.
- `RallyData_DrawRacePositionMarker`: `pMarkerRects`, `player`.
- `RallyData_DrawClippedHudRectangleEdges`: `pRect`, `pColour`, `clipToPreview`.
- `RallyData_UpdateCarSplitBar`: `car`, `useStartTime` (Race.cpp passes 1 in
  car states 5/7, 0 in 8/9).
- `RallyData_DrawCarSplitTimesPanel`: `car`.

Mechanical test updates: `tests/check_64bit_route_nodes.py` (three globals) and
`tests/check_64bit_sector_object_tables.py` (one global) now use the new names.

## Matching validation

```
$ python3 scripts/match.py RallyData.cpp RallyTiming.cpp
RallyData.cpp: 211/246 exact (baseline 211)
  (0.7s)
RallyTiming.cpp: 31/31 exact (baseline 31)
  (0.4s)
2 TUs in 0.7s
```

No exact function lost, no fuzzy score dropped.

## Rejected names (codegen-sensitive)

Two groups had to be reverted because renaming a *global* changed the compiled
bytes of `RallyData_DrawCarSplitTimesPanel` (0x5044d0). This is the same
identifier-order sensitivity `CLAUDE.md` records for 0x591750: MSVC6's communal
layout moves, and a pair of adjacent `short` globals stops being merged into one
dword load.

| Address | Intended name | Result |
| --- | --- | --- |
| 0x0052f2a8 | `g_setupCountryIndex` | 0x5044d0 exact -> 98.96%. Kept the meaning with `g_lastSetupCountry`, which is exact. |
| 0x0082c9fc / 0x0082c9fe | `g_weatherMapX` / `g_weatherMapY` | 0x5044d0 exact -> 80.83%; renaming *either* one breaks it. Left as the `g_unk0x0082c9fc` / `g_unk0x0082c9fe` pair with a comment stating the intended names and why they are deferred. |

## Deferred globals (evidence still missing)

- `g_unk0x00536c00[2]`, `g_unk0x00536c88[2]`, `g_unk0x00536ec4[2]`: per-car HUD
  message flags. They gate `Race_DrawPlayerMessage` texts 0x30/0xbd and the
  result rows, but the text table is not in the repository, so the message
  semantics cannot be stated.
- `g_unk0x00536c30[3]`: three counters decremented together and reset to 0, but
  never set positive in the current reconstruction; the owner is missing.
- `g_unk0x005337d0`: written 0 once by `RallyData_FillEventSlotSelections`, never
  read anywhere.
- `g_unk0x00536be8`: set to 1 once when the graphics option/texture memory
  condition holds, never read.
- `g_unk0x00536fe0`: read by `RallyData_UpdateCarSplitDisplayRows` to choose the
  actual vs default split position, but only cleared by
  `StageUI_FitMapToRoute`; no writer of 1 exists yet.
- `g_unk0x00531348[8]`: declared, never used in the TU.
- `g_unk0x0058ca68`, `g_unk0x0058c950`: object-index range used by
  `RallyData_RebuildSectorStaticObjectTables`; defined in another file.
- `g_unk0x0082c6c0`, `g_unk0x0082cb44`, `g_unk0x0082ca18`: preview-panel timing
  and layout values shared with GameInfo.cpp.

## Cross-file rename proposals (lead should apply)

1. **0x005270fc -> `g_splitPanelTextColour`**, **0x00527100 ->
   `g_splitPanelShadowColour`**. Users: `RallyData.cpp` (0x5044d0/0x5051c0)
   and `GameInfo.cpp:8717-8718,8759-8760`. Both are passed as `pColour1` /
   `pColour2` to `OptionMenu_DrawTransitionTextShortCoords`; values are
   0xff4f4f4f (opaque grey) and 0x804f4f4f (50% grey).
2. **0x0058ca6c -> `g_movingSectorEntryCount`**. Users: `RallyData.cpp`
   (allocation and loops over `g_movingSectorEntries`) and
   `StageObjects.cpp:1937`, where `StageObject_GetLoadedVariantDataAndState`
   returns `g_movingSectorEntries` together with this count.
3. **0x00536ac8 -> `g_stageStartFadeRequest`**. Users: `GameInfo.cpp:4105,4169`
   (sets 1 when a stage starts) and `RallyData.cpp` (consumes it, stores
   `CMain::GetFrameDelta()` into `g_stageStartFadeTime`, clears it).
4. **0x00531654 -> `g_saveSlotLastUseTime[4]`**. Users: `FileBuffer.cpp:173,426,434`
   (last-use timestamps of the four save slots, compared with
   `CMain::GetFrameDelta`) and `RallyData.cpp:1392` (cleared per slot in
   `RallyData_ResetSavedPlayerRecords`).
5. **0x00536fe0 -> `g_splitPositionsValid` (tentative)**. Only cleared by
   `StageUI_FitMapToRoute`; the writer of the non-zero value is still missing,
   so this one needs more evidence before applying.

No other file uses any global renamed here (checked with `grep -rl` across
`CMR2Decomp`); the 0x005270fc/0x00527100 pair and 0x0058ca6c are the only
renamed-or-proposed symbols with external users and were left untouched.
