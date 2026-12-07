# Code recovery round 2: the real instruction gaps

Round 1 recovered the four functions that were actually incomplete and showed
that the original work list overstated the gaps: `fastcmp.compare` reads the
original up to `max(annotated_size, our_length)`, so a longer body includes the
next function. The corrected list is
`docs/structure-recovery/code-recovery-round-1/worklist-true.tsv`: 63 functions
with a true gap >= 5, 25 with >= 10.

This round works only on those. Most of them were examined in round 1; read the
corresponding report first and do not repeat an experiment that was measured and
reverted. The target is the source shape the original compiler saw: duplicated
tails, hoisted loads, widened temporaries, loop forms, not new behaviour.

Baseline after round 1: **2930 byte-exact, 56.57% perfect, 94.86% fuzzy, 434
non-exact**. Full measure by the lead; the Unicorn suite is unavailable here.

## Targets (true gap in instructions)

| Agent | TUs | Functions |
| --- | --- | --- |
| 1 | `Car.cpp`, `CarEffects.cpp`, `CarPhysics.cpp`, `FixedPoint.cpp` | 0x45c820 +18, 0x4219b0 +17, 0x496e00 +15, 0x443d10 +11 |
| 2 | `Graphics.cpp`, `Graphics.h` | 0x4a52d0 +25, 0x4a6710 +20, 0x4bc490 +16, 0x4a91b0 +13 |
| 3 | `GameMenus.cpp`, `GameInfo.cpp`, `Game.cpp` | 0x44bcd0 +49, 0x503010 +19, 0x50ee50 +10, 0x4041e0 +10, 0x50a3f0 +10, 0x41b060 +10 |
| 4 | `StageObjects.cpp`, `StageTiming.cpp` | 0x460da0 +23, 0x45b580 +13, 0x459790 +10, 0x4744f0 +10 |
| 5 | `FrontendMenus.cpp`, `FrontendDraw.cpp`, `FrontendScreens.cpp`, `Frontend.cpp` | 0x4ff0f0 +33, 0x4d2cd0 +13 |
| 6 | `Race.cpp`, `NetRace.cpp`, `RallyData.cpp`, `SceneNode.cpp` | 0x4177d0 +27, 0x417090 +12, 0x4069c0 +13, 0x40f0c0 +13, 0x4b5770 +14 |

## Method

`python3 scripts/match.py 0xADDR` shows original | ours with `*` on differences;
the original instruction count in that output is the inflated one, so use
`worklist-true.tsv` for the real gap. Read the original block layout, the call
and global multisets, and the round-1 report for what was already tried.

Gate: `python3 scripts/match.py <TU>` must not lose an exact function and must
not lower any fuzzy score. A function whose fuzzy score rises is progress even
if its raw sequence score dips (the project steers by fuzzy). Do not trade a
large exact-text score drop for a tiny fuzzy gain; leave it and document.

Report in `docs/structure-recovery/code-recovery-round-2/NN-*.md` with the
before/after instruction counts, score/fz, the restored shape and the evidence;
list what was tried and reverted. No build/measure/git writes; no other TUs
except a minimal mechanical declaration change (report it).

## Results

Full measure after the round: **2930 byte-exact (unchanged), 56.57% perfect,
94.93% fuzzy (94.86 before), 0 data issues**. No function became exact, but the
fuzzy score rose and no function regressed:

- `View_UpdateCamera` 57.14 -> 78.22 (fz 76.54 -> 96.05)
- `FrontendControls_DrawAxisCalibrationBar` 70.71 -> 80.61 (fz 82.42 -> 93.54)
- `Flare_SampleVisibility` 39.21 -> 43.48 (fz 67.98 -> 83.98)
- `Race_UpdateCarRouteAndWrongWayState` 77.64 -> 79.88
- `OptionMenu_RevertRallyRecordGroup` 71.24 -> 78.03
- `Car_FollowGround` 82.93 -> 85.73, `CarPhysics_UpdateBodyContactAndSkidTrail`
  67.52 -> 67.89, `RallyData_InitKnockoutBracket` 62.49 -> 64.50,
  `BlendPixel` 44.75 -> 45.73, `LoadTGATexture` 58.17 -> 58.89,
  `RallyData_UpdateViewFrameAndDebugOverlay` 71.62 -> 71.68.

The remaining functions on the true-gap list are allocator/scheduler bound, not
missing code: every structural probe was measured and reverted, and the reports
record the exact experiment and its numbers so the next round does not repeat
them.
