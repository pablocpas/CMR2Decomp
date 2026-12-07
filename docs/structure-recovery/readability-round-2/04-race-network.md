# Readability round 2 — race state and network race replication

Agent 4. Files handled: `CMR2Decomp/Race.cpp`, `CMR2Decomp/NetRace.cpp`,
`CMR2Decomp/RaceRecord.h`, `CMR2Decomp/NetPlayers.h`.

The two `.cpp` files were the only ones edited in `CMR2Decomp/`. The two headers
contain no member that is used exclusively inside these four files
(`RaceRecord` is consumed by `RallyData.cpp`, `NetPlayers.h` by
`NetPlayers.cpp`), so their unnamed members are listed as cross-file proposals
below and were left alone.

## Names fixed

| kind | Race.cpp | NetRace.cpp | total |
| --- | --- | --- | --- |
| globals (`g_unk0x…`) | 50 | 11 | 61 |
| parameters (`param_N`) | 7 in 5 functions | 5 in 3 functions | 12 in 8 functions |

`scripts/readability_worklist.py` candidates went from **372 to 139** in
`Race.cpp` (global 372 → 96) and from **89 to 33** in `NetRace.cpp`
(global 89 → 17).

Every rename is recorded in `scripts/renames/027-race-network.tsv` (73 rows:
one per identifier) with its evidence, declaration line, signature and the
comment added to the source.

### Race state (`Race.cpp`)

The pre-race/race state machine was reconstructed from the update handlers:

- countdown: `g_restartCountdown` (0x537f08), `g_countdownFrames` (0x537fc0,
  0..500, clamped to 499 for the callout blocks), `g_countdownBaseTime`
  (0x537f00), `g_netFrameCounter` (0x537f24, also the car packet sequence),
  `g_engineNoteFalloff` (0x537f60), `g_raceSettleFrames` (0x53811c);
- per-player start/finish bookkeeping: `g_playerStartFired` (0x537f98),
  `g_playerTimedOutFinish` (0x537fbc), `g_playerHoldExpired` (0x537fd8),
  `g_playerHoldCount` (0x537fcc), `g_playerRecordSaved` (0x537ff8),
  `g_timeoutDriverIndex` (0x5191a0);
- requests set by the menus/packets and consumed by the race handlers:
  `g_inRaceMenuResumeRequest`, `g_inRaceMenuQuitRequest`,
  `g_stageRestartRequest`, `g_raceQuitRequest`, `g_networkSessionClosed`,
  `g_finalReplayDone`, `g_raceClockResyncRequest`;
- frame update scratch: `g_raceSimulationSteps`, `g_raceCarIndex`,
  `g_effectInterpolation`, `g_carRaceState` (packed state that selects the input
  handler), `g_raceCarOrder`, `g_raceCarOrderCount`;
- route/co-driver state: `g_playerCalloutNode`, `g_playerWrongWayNode`,
  `g_routeStartQueued`, `g_routeBlockCalloutDone`, `g_stageGridBlock`;
- sound: `g_carSoundSelectionScale`, the four per-slot arrays
  (`g_carSoundListener/StartTime/Volume/View`), `g_carSoundPan`,
  `g_raceMessageDrawn`;
- file names: `g_stageCountryPath`, `g_stageBasePath`, `g_stageReplayPath`,
  `g_demoRunPath`, `g_stageTrackFilePath`, `g_countryCodes`,
  plus `g_newRecordStage/Country/Saved` and `g_profilePlayTimeBase`.

Two globals hold a duplicated literal `0xacb49c` (opaque teal) that is the
colour argument of `NetRace_FadeOutPlayerScreen`: `g_netFadeColour` (0x5191a4)
and `g_networkFadeColour` (0x5199b0, referenced from `NetRace.cpp`). They match
`GameMenus`' `g_netMenuFadeColour` (0x516090) / `g_stageEndMenuFade` (0x516034) and
`StageObjects`' 0x51c9a8; the lead may want to fold them into one global.

### Network race (`NetRace.cpp`)

- `g_netLastPacketSeq` (0x5393ac): per-player packet sequence; validated,
  stored and averaged by `NetRace_PollPlayerStatisticsPackets`, then used as the
  integration tick of `NetRace_IntegrateRemoteCarBody`;
- the flash/fade overlay of each player: `g_playerFlashColour` (0x53a00c),
  `g_playerFlashTime` (0x53a04c), `g_playerFlashTimePrev` (0x53a02c),
  `g_playerFlashIntensity` (0x53a06c), `g_playerFlashDuration` (0x53a0ec),
  `g_playerFlashLayer` (0x53a20c), `g_playerFlashCheck` (0x53a0cc). The roles
  were derived from the argument order of
  `NetRace_FadeOutPlayerScreen → NetRace_StartPlayerFade` and from the two
  consumers (`Sprite_FillRect` layer, alpha = intensity * 0xff >> 16);
- attenuation scratch: `g_listenerViewPosition`, `g_listenerViewDelta`,
  `g_listenerCameraPosition` (0x539ee0..0x539f00).

### Parameters

`NetRace_ScaleViewAngleByDistance` (`view`, `car`, `angle`),
`NetRace_ClampRemoteCarDisplacement` (`delta`),
`NetRace_IntegrateRemoteCarBody` (`frameSeq`),
`Race_UpdateCarRouteAndWrongWayState` (`player`),
`Race_UpdatePlayerViewAndDrivenCars` (`raceState`, `inputActive`),
`Race_UpdateFrameEffects` (`interpolation`),
`Race_ComputeWheelSurfaceSoundVolumes` (`car`, `listener`),
`Race_UpdatePlayerSelectionCursor` (`player`).

## Matching validation

    $ python3 scripts/match.py Race.cpp NetRace.cpp
    Race.cpp: 95/108 exact (baseline 95)
      (1.0s)
    NetRace.cpp: 40/42 exact (baseline 40)
      (0.9s)
    2 TUs in 1.0s
    exit=0

No exact function was lost and no fuzzy score changed; `match.py` printed no
score changes at all. Three batches were gated this way (globals, parameters,
declaration comments) with the same result.

One name was rejected during the round: `g_unk0x00537394` was first mapped to
`g_carSoundVolumeScale`, which already exists as a *different* global (0x537664,
the surface-sound scale). The clash made the TU stop compiling; it was renamed
to `g_carSoundSelectionScale` instead (0x537394 is set by
`Race_SetCarSoundSelectionState` from effects volume * 0xaaaa / 100, 0x537664 by
`Race_SetSurfaceSoundScale` from effects volume * 0x10000). `Race.cpp` now
carries a one-line comment on both so the pair is not confused again.

Mechanical adapter: agent 10 renamed `Car::field_0x964` to `Car::heightPrev`
while this round was running, which broke `NetRace.cpp:825`
(`field_0x960 - field_0x964`). The single use was updated to `heightPrev`; no
other `Car` member used by `NetRace.cpp` changed name.

## Tests touched (mechanical identifier updates only)

The `check_64bit_*` differential fixtures paste production function bodies into a
synthetic prelude, so the prelude must use the new identifiers:

- `tests/check_64bit_route_nodes.py`: `GLOBALS`/prelude now use
  `g_playerCalloutNode`, `g_playerWrongWayNode`, `g_stageGridBlock`,
  `g_routeStartQueued` (addresses unchanged).
- `tests/check_64bit_race_state_pointers.py`: prelude now uses
  `g_networkSessionClosed`, `g_raceQuitRequest`, `g_stageRestartRequest`,
  `g_inRaceMenuResumeRequest`, `g_inRaceMenuQuitRequest`.
- `tests/check_64bit_codriver_calls.py`: `g_stageGridBlock`.

These fixtures cannot be run in this container: the original-binary oracle needs
the `unicorn` Python module, which is not installed. They were also already
failing to compile before this round because their prelude lacks symbols
introduced by other agents' renames (`g_routeNodeCount`,
`g_pendingCalloutNodeFound`, `g_timingSplitCount`) — none of them mine. The names
above were checked by extracting the production bodies and comparing them with
the prelude declarations.

## Left unnamed (evidence still missing)

| address | what is known | what is missing |
| --- | --- | --- |
| 0x00537f78 (`int[7]`, `Race.cpp` + `StageUI.cpp`) | one array holding four different things: `[0..3]` per-player flags cleared with `g_playerEventAwardFlags`, `[4]` counter of drivers whose start event fired, `[5]` "session input cleared" latch, `[6]` "player 0 is the primary start driver" (from `Stage_GetPrimaryStartDriver`). | a single name cannot describe it; splitting the array or naming it `g_raceStartFlags` needs the `StageUI.cpp` user, so it is deferred. |
| 0x00538850 (`int`, Race.cpp) | only read by `Race_ReleaseStageFile` to decide whether to call `StageObject_FreeAll`; never written in the reconstructed sources. | who sets it (probably `StageObjects`), and whether the original initialises it. |
| 0x00538130 (`extern BYTE[0x40]`, Race.cpp + GameMenus.cpp) | stage file-name buffer built by `Race_BuildSelectionPaths` (`"%s\\%s%.2d"` / `"%s\\%s%sc"`); the `// GLOBAL:` annotation says 0x00519468, which is the `"hi"` string, so the address is suspect. | the real address/owner; deferred as cross-file. |
| 0x00539ed4 (`int`, NetRace.cpp) | used once as the fade colour of packet 14 in the non-mode-8 branch; BSS zero and never written anywhere in the tree. | whether the original initialises it (data check in the EXE). |
| 0x005393a8, 0x005393cc, 0x005393d0 (NetRace.cpp) | set to -1 by `NetRace_ResetStateAndTriangleTable`, never read. | the readers live in code that is not reconstructed (probably in-race menu selection indices). |
| 0x00539394 (NetRace.cpp) | declared, never used; the comment above it ("sector index of the last packet") is unverified. | any use at all. |
| `RaceRecord.h` `field_0x8/0xc/0x10/0x14/0x16` | reached only through `offsetof` arithmetic in `RallyData.cpp` and the layout checks. | those uses are outside this group. |
| `NetPlayers.h` `NetPlayer::field_0x8/0xc/0x7c`, `NetResult::field_0x4/8/c/14/18`, `NetStats::field_0x18/1a/1c` | read in `NetPlayers.cpp`, which no agent owns this round. | owner of the semantics. |

## Cross-file proposals for the lead

1. **0x00538100 → `g_networkTimeoutFadeIssued`** (users: `Race.cpp` 13 uses,
   `GameInfo.cpp` 6 uses). Cleared by `Race_EnterCurrentModeScene` and
   `Race_TeardownStage`; set when the session-timeout fade has been issued, so
   the second call takes the `goto fade/playerExit` path
   (`Race_UpdateDriverPreRaceScene`, `Race_UpdateDriverCountdown`,
   `Race_UpdateDriverReadyAndRecordState`, `Race_UpdateInterStageFadeJobs`,
   `GameInfo.cpp:4677-4684`).
2. **0x00537f78 → describe the block** (users: `Race.cpp`, `StageUI.cpp`), see
   the table above. Either split it into the four logical globals or keep the
   array with the slot comment used here.
3. **0x00537f34[2] → `g_playerEventTime`** (users: `Race.cpp`, `NetRace.cpp`,
   `GameInfo.cpp`). Frame time of the player's last start/finish event: stored
   when the start event fires and when a network player has not finished, and
   compared with `CMain::GetFrameDelta()` for the 400/800-frame hold and the
   network packet 0x10 timeout.
4. **0x00537f0c[6]** (users: `Race.cpp`, `StageUI.cpp`, `GameMenus.cpp`): slots
   0..4 are bounded state/cursor values, slot 5 the saved callback machine. It
   already has a 64BIT comment; a name (`g_raceTransitionState`) would need all
   three files.
5. **0x00538130** (users: `Race.cpp`, `GameMenus.cpp`): stage file-name buffer,
   probable name `g_stageFileName`, but the address annotation is wrong (see
   above) — fix the annotation first.
6. **Colour duplicates**: 0x5191a4, 0x5199b0, 0x516090, 0x516034 and 0x51c9a8 all
   hold `0xacb49c`; consider one shared `g_netMenuFadeColour`.
7. **`RaceRecord`/`NetPlayers.h` members** listed above.

## Lead integration note

`g_unk0x005199b0` -> `g_networkFadeColour` was applied in `Race.cpp` but six
uses and the extern in `NetRace.cpp` were still spelled with the old name.
The lead renamed them mechanically; `check_renames.py` now reports 0 failures
and `match.py NetRace.cpp` keeps 40/42 exact.
