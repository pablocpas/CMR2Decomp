# Readability round 3 — race state machine and network packet handlers

Agent 4. Files handled: `CMR2Decomp/Race.cpp`, `CMR2Decomp/NetRace.cpp`,
`CMR2Decomp/NetPlayers.h`.

Only the two `.cpp` files were edited, plus comments. `NetPlayers.h` is shared
with `NetPlayers.cpp` (no owner this round) and every unnamed member is read
there, so its nine renames are PROPOSALS: applying one without editing
`NetPlayers.cpp` would not compile.

Evidence: `scripts/renames/037-race-network.tsv` (34 applied rows, 25 proposal
rows).

## Names fixed

| kind | Race.cpp | NetRace.cpp | total |
| --- | --- | --- | --- |
| globals (`g_unk0x…`) | 1 | 1 | 2 |
| stage path/member format strings (`g_str0x…` / `g_str*0x…`) | 24 | 0 | 24 |
| parameters (`param_N`) | 2 | 1 | 3 |
| locals (`bVar2`, `first`, `second`, `cond`, `flag`) | 5 | 0 | 5 |

`readability_worklist.py` candidates: `Race.cpp` **139 → 104** (globals 96 → 92,
decompiler 35 → 4), `NetRace.cpp` **33 → 19** (globals 17 → 9, decompiler 6 → 0).
The four decompiler candidates left in `Race.cpp` are parameter names inside
forward declarations of functions owned by other files
(`StageTiming_PlaceEventStartingGrid`, `StageTiming_ResetParticipatingDriverRecords`,
`RallyData_UpdateCarSplitBar`).

### Race state machine (`Race.cpp`)

- `g_unk0x00538110` → `g_demoRunLoaded`: `Replay_LoadSelectedRun` sets it when it
  loaded a `DemoRuns/*.rpl` recording into player 0's slot; `Race_LeaveAndFadeOut`
  clears it and re-selects the replay lane (also sets `g_raceClockResyncRequest`).
- `Race_SetPartSurfaceAndRefreshVisuals(param_1, param_2)` → `(car, listener)`: the
  first argument indexes `g_carSoundViewSet` and is the car argument of the six
  per-car sound updates, the second is the listener passed to
  `View_GetActiveCameraMode` and `NetRace_GetListenerDistanceAttenuation`. The
  old comment ("surface byte of slot param_1 from the car part param_2") was
  wrong and was rewritten.
- `Race_DrawPlayerCallSlots`'s `bVar2` → `hasSecondaryIcon` (1 only when
  `Race_DecodeCallSlotIcon` accepted the secondary call).
- `Race_UpdatePlayerViewAndDrivenCars`'s `first`/`second` →
  `playbackActive`/`dashRefresh` (the playback-camera suppression and the
  `StageTiming_ConsumeDashRefreshLatch` value; the match-68% comment was updated).
- `Race_UpdateDriverCountdown`'s `cond` → `inputActive` (the argument the countdown
  function passes to `Race_UpdatePlayerViewAndDrivenCars`) and `flag` →
  `atTargetPosition` (the name of the `StageTiming_GetCheckpointField1A` field it
  loads, `g_playerCheckpointRecords[index].atTargetPosition`).
- Prototypes in the frame-update block now use the parameter names of their
  definitions (`Race_UpdateCarRouteAndWrongWayState(player)`,
  `Race_SetPartSurfaceAndRefreshVisuals(car, listener)`,
  `Race_UpdateFrameEffects(interpolation)`,
  `Race_UpdatePlayerSelectionCursor(player)`).
- The network finish/timeout block is now documented in one place (comment above
  `Race_UpdateDriverCountdown`) and at the three declaration sites, including the
  `GameInfo_GetSessionField398C() * 100` finish grace, the type-16 input timeout
  and the fact that `0x537f5c` is both the saved callback depth and the address
  just past `g_playerReplayStreams`.

### Stage selection file names (`Race.cpp`)

`Race_BuildSelectionPaths` / `Race_LoadSelectedStage` / `Replay_LoadSelectedRun`
still used raw `g_str0x…` identifiers for every path format. All 24 are defined
and used only in `Race.cpp`, so they were named after what they build:

- challenge branch: `g_strChallengeTrackPathFormat` (`%s\%s\%s%st.bfl`),
  `g_strChallengeReplayLow/HighFormat` (`...-chL/-chH`),
  `g_strChallengeDemoRunFormat`, `g_strChallengeStageNameFormat`,
  `g_strChallengeStagePathFormat` (`...\cha%.2d%s`),
  `g_strChallengeCountryPathFormat` (`...\chall`), `g_strChallengeUkCode` ("UKi");
- rally branch: `g_strStageTrackPathFormat`, `g_strStageReplayLow/HighFormat`,
  `g_strStageDemoRunFormat`, `g_strStageNameFormat`,
  `g_strStageBasePathFormat`, `g_strReplayVariantLow/High` ("lo"/"hi");
- stage archive members: `g_strStageXhiFormat`/`TreFormat`/`TscFormat`,
  `g_strStageModelName` ("TEMP.C3D");
- recordings/music: `g_strDemoRunLow/HighFormat` (`%sL.rpl`/`%sH.rpl`),
  `g_strGhostReplayFormat` (`%s.grp`), `g_strArcadeMusicFormat`
  (`%s\arcade%d.adp`).

This batch does not move the `g_unk*` metric of `audit_readability.py` (the
tool only counts `g_unk*`, `param_N`, `local_*`, `field0x*` and raw accesses),
but it is the same kind of rename other files already got
(`g_strSurfSndIn`, `g_strCarD3Format`, …).

### Network race (`NetRace.cpp`)

- `g_unk0x00539ed4` → `g_netCloseFadeColour`: the fade colour that packet 14
  passes to `NetRace_FadeOutPlayerScreen` when the game mode is not 8 (every
  other path passes `g_networkFadeColour`). The data is zero, so that close
  fades to black; no other user in the tree.
- `NetRace_HandleDeviceNotification`'s `param_2` → `pMessage`: the notification
  buffer whose first dword is the id (5 = player left, 0x101 = session changed)
  and whose `+2` dwords are the player id handed to the removal helpers.

## Matching validation

    $ python3 scripts/match.py Race.cpp NetRace.cpp
    Race.cpp: 95/108 exact (baseline 95)
    NetRace.cpp: 40/42 exact (baseline 40)
    2 TUs in 1.0s
    exit=0

No exact function was lost and `match.py` printed no score change at all. Four
batches were gated (globals, path formats, locals/parameters, comments): same
result each time. No test or script touched an identifier that changed here
(`grep` for the two old `g_unk*` names and the 24 old `g_str0x*` names finds no
.cpp/.h/.py user outside `Race.cpp`).

## Cross-file proposals for the lead (TSV rows marked PROPOSAL)

Applying these to the old names requires editing the user files listed; the
comments in `Race.cpp` already describe the roles so the old names are usable
until then.

1. **`0x00538100` → `g_networkTimeoutFadeIssued`** (defined in `Race.cpp`, 6 uses
   in `GameInfo.cpp`). Round-2 proposal 1, still open.
2. **`0x0053811d` → `g_netFirstFinishSeen`** (`GameInfo.cpp` defines).
3. **`0x0053811e` → `g_netFinishWaitElapsed`** (`RallyData.cpp` defines).
4. **`0x0053811f` → `g_netInputTimeoutSent`** (`RallyData.cpp` defines).
5. **`0x00538120` → `g_netFinishWaitArmed`** and **`0x00537f30` →
   `g_netFinishWaitStart`** (`StageTiming.cpp` defines both).
6. **`0x00537fd4` → `g_netReadyPacketSent`** (defined in `Race.cpp`, used by
   `GameInfo.cpp`).
7. **`0x00537f34` → `g_playerEventTime`** (round-2 proposal 3, still open;
   users `Race.cpp`, `NetRace.cpp`, `GameInfo.cpp`).
8. **`0x00537f5c` → `g_raceCallbackDepth`** (defined in `Game.cpp`; used by
   `Race_ReleaseFrameResources`).
9. **`0x00538130` → `g_championshipTransitionState`** (defined in `GameMenus.cpp`
   at 0x538130). In `Race.cpp` the `extern` sits directly under the "hi" string
   declaration, so reccmp read it as annotated 0x00519468; a comment with the
   real address was added. `GameMenus.cpp` already has the correct annotation.
10. **`0x00537564` → `g_surfaceSoundInSample`** and **`0x00537dc8` →
    `g_surfaceSoundOutSample`**: both are *defined* in `Race.cpp` but assigned by
    `StageUI.cpp` (`StageSound_LoadSurfaceVariations` stores `Sound_GetSampleCount()`
    there just before loading `SurfSnd\30_i00.wav` / `30_o00.wav`), and `0x537dc8`
    is also declared in `StageUI.h`, so all three files must change together.
    Race plays the inside id in sound slot 8 and the outside id in slot 9 as the
    independent engine sample.
11. **`0x005199c8` → `g_carTypeRideHeight`**, **`0x00519a00` →
    `g_carTypeRideHeightDelta`**: already proposed by the Car agent
    (`033-car.tsv` rows 67-68); they are defined in `Race.cpp`, so only the
    `Car.cpp` uses block the rename.
12. **`0x00537f78` and `0x00537f0c`**: keep the old array names but split them
    eventually. Their slots are now documented in `Race.cpp`:
    - `0x537f78[0..3]` category award bit of each player,
      `[4]` drivers started this countdown, `[5]` results input queue still to
      clear, `[6]` primary-start-driver digit of the CPU run name;
    - `0x537f0c[0..3]` car index unlocked for each player, `[4]` simulation-step
      loop counter of `Race_UpdatePlayerViewAndDrivenCars`, `[5]` callback machine
      saved by `Race_EnterCurrentModeScene`. Splitting changes the symbol layout
      of a 24-byte block that ends at `g_netFrameCounter`, so it needs a build
      and data check, not a rename.
13. **`NetPlayers.h` members** (all read by `NetPlayers.cpp`, which no agent owns;
    table below). `NetPlayer::field_0x8` is the race car index of the player
    (`NetPlayers_GetPlayerField8` is used as a car index in `NetRace.cpp` and as
    the `car` argument of `Replay_InitCarStreamState` in `Race.cpp`).

| member | proposed name | why |
| --- | --- | --- |
| `NetPlayer::field_0x8` | `carIndex` | set/get/find by `NetPlayers_*PlayerField8`, used as the car index by `NetRace`/`Race` |
| `NetPlayer::field_0xc` | `packetsReceived` | incremented for every packet of the player in `NetPlayers_ReceiveStatistics`; result-sort tiebreak |
| `NetPlayer::field_0x7c` | `totalTime` | finish message's accumulated total, copied to `g_netStandings[].time` |
| `NetStats::field_0x18` | `routeNode` | low 10 bits = `NetCarPacket.node` = `StageTiming_GetCheckpointField0`; `& 0x3ff` into `NetResult.field_0x4` |
| `NetResult::field_0x4` | `routeNode` | route node of the car, first sort key, fraction for `StageTiming_AdvancePlayerHalfLapCounter` |
| `NetResult::field_0x8` | `progressPercent` | `FixMulShift32(0x19645, (stats.speed >> 10) * 0x10000)` capped at 99: the packet's 6-bit progress in percent |
| `NetResult::field_0xc` | `stageIndex` | `(stats.field_0x1a >> 11) & 0xf` with sign bit 15; `StageTiming_AdvancePlayerHalfLapCounter` increments it |
| `NetResult::field_0x14` | `finished` | player finished flag; finished players sort first and by time |
| `NetResult::field_0x18` | `stageTime` | finish time (`NetPlayers.time` / `StageTiming_GetValidStartTime(0)`) |

## Left unnamed (evidence still missing)

| address | what is known | what is missing |
| --- | --- | --- |
| `0x00538850` (`int`, Race.cpp) | only read by `Race_ReleaseStageFile` to decide whether to call `StageObject_FreeAll`; never written in the reconstructed sources. | who sets it (probably `StageObjects`), and whether the original initialises it. Comment added saying exactly this. |
| `0x005393a8`, `0x005393cc`, `0x005393d0` (NetRace.cpp) | set to -1 by `NetRace_ResetStateAndTriangleTable`, never read. | the readers live in code that is not reconstructed (probably in-race menu selection indices). |
| `0x00539394` (NetRace.cpp) | declared, never used; the comment above it ("sector index of the last packet") is unverified. | any use at all. |
| `0x00537660` (Race.cpp) | declared here but only used by `StageUI.cpp` (`StageSound_ResetRecordsAndRegisterCleanup` sets it to 0, nothing else reads it). | owned by the StageUI agent; no evidence from this file. |
| `Race_DrawPlayerCallSlots`'s `iVar` | first a head-to-head flag (0/1), then the call-slot loop index (0..4): two variables in the original, one in the decompiled body. | splitting it changes the frame slots and needs a matching attempt; renaming it to `slot` would be wrong for the first use. |
| `NetStats::field_0x1a`, `field_0x1c` | `0x1a` is the packed word `steer(7) | steerFollow | flagC00 | shaking | menuOpen | stage(4) | stageBehind`; only bits 11-15 are read (as the stage index). `0x1c` is never read. | a name for the whole word would describe only one sub-field; leave the packing documented. |
| `NetCarPacket::field_0x1c` (NetRace.cpp) | last word of the 0x1e-byte packet, never read or written. | any use. |
| `NetPlayerInfo::field_0x8/0xc` | copied verbatim into the first 16 bytes of a `NetPlayer` by `NetPlayers_AddOrUpdatePlayerInfo`; the producer (join/player-info packet) is not reconstructed. | what the sender puts there. |

## Rejected / reverted names

Nothing was reverted: all batches kept 95/108 and 40/42 with no fuzzy change.
The two names rejected by design are `g_raceStartScratch`/`g_raceTransitionScratch`
for the two heterogeneous arrays (proposal 12): naming one array after one of its
slots would be worse than the current `g_unk0x…` plus a slot table.

## Tests touched

None. No test or script referenced `g_unk0x00538110`, `g_unk0x00539ed4`, the
`bVar2`/`cond`/`first`/`second`/`flag` locals or any of the 24 renamed format
strings (`bVar2` appears in `scripts/renames/002-all-exact.tsv` only, and
check_renames excludes `.tsv` columns from the residue check).
