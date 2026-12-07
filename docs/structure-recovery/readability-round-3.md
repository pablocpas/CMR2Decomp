# Readability round 3: finish the big translation units

Round 2 landed 820 renames with matching unchanged (2926 byte-exact, 56.34%
perfect, 94.63% fuzzy, 0 data issues) and left a written work list per file.
This round continues on the remaining names, still one owner per file.

Read `docs/structure-recovery/readability-round-2.md` for the evidence format
and the matching gate; the rules are the same. The most important addition from
round 2:

> Put a comment **above** the `// GLOBAL: CMR2 0x...` marker, never between the
> marker and its declaration. reccmp takes the first non-marker line as the
> symbol name; a comment there unmapped 14 CGraphics functions after the build
> even though the code was unchanged.

## Work list

    python3 scripts/readability_worklist.py <file>                  # everything
    python3 scripts/readability_worklist.py <file> --kind globals   # g_unk*
    python3 scripts/readability_worklist.py <file> --kind decompiler # param_N/local_XX/iVarN
    python3 scripts/readability_worklist.py <file> --kind fields    # field0x*
    python3 scripts/readability_worklist.py <file> --kind raw       # *(T *)(p + n)

Round 2 reports (`docs/structure-recovery/readability-round-2/NN-*.md`) list the
names that were deliberately left alone and what evidence is missing; start
there for your files instead of re-deriving them.

## Ownership (disjoint files)

| Agent | Files | Remaining focus |
| --- | --- | --- |
| 1 | `StageObjects.cpp` | 159 unknown globals, 228 `param_N`/locals |
| 2 | `GameInfo.cpp`, `GameInfo.h` | 164 globals, 341 params, 27 fields |
| 3 | `Game.cpp`, `Game.h`, `GameMenus.cpp`, `Menu.cpp`, `Menu.h` | 107 globals, menu state |
| 4 | `Race.cpp`, `NetRace.cpp`, `NetPlayers.h` | 96+11 globals, packet fields |
| 5 | `RallyData.cpp`, `RallyTiming.cpp` | 79 globals, 23 params |
| 6 | `Frontend.cpp`, `Frontend.h`, `FrontendScreens.cpp`, `FrontendMenus.cpp`, `OptionMenuRows.cpp` | 80+50 globals, 46 params |
| 7 | `StageTiming.cpp`, `StageUI.cpp`, `StageUI.h`, `HudDash.cpp` | 35+44 globals, 132+6 params |
| 8 | `Graphics.cpp`, `Graphics.h`, `Sprite.cpp`, `SceneNode.cpp`, `SceneNode.h`, `Mesh.cpp`, `Mesh.h` | 29 globals, real fields (ignore pure DirectX padding) |
| 9 | `Input.cpp`, `Input.h`, `Sound.cpp`, `Sound.h`, `FileBuffer.cpp`, `FileBuffer.h`, `VehiclePhysics.cpp` | 24 Input fields, 16 params, 31 VehiclePhysics globals |
| 10 | `Car.cpp`, `Car.h`, `CarEffects.cpp`, `CarPhysics.cpp`, `CarPhysics.h`, `Sector.cpp`, `Sector.h`, `AIHelper.cpp`, `AIReferenceRoute.h`, `AINetwork.h`, `main.cpp`, `NetworkLeaderboards.cpp` | 63 Car fields, Sector/AI helpers |

## Rules that matter in this round

- Round 2 already applied 820 names; do not undo them. Read the declarations and
  comments around a candidate before deciding it is still unnamed.
- `field0x..` padding in the DirectX layout structs of `Graphics.h` stays
  unnamed unless a real access says what it is. Naming 900 unused bytes is not
  progress.
- For a **class static member** rename, `match.py` needs a `FASTCMP_SYMS`
  bridge until the next full build (`Class::member=0xADDR`, one pair taken from
  the `// GLOBAL:` annotation). Put the complete bridge in your report, as the
  round-2 GameInfo/Graphics agents did.
- Do not apply a cross-file rename yourself: grep all users, and if any user is
  outside your file group, write the proposal in the TSV (marked `PROPOSAL`) or
  the report and leave the identifier alone.
- Evidence TSVs are `scripts/renames/034-*.tsv` ... `043-*.tsv`, reports are
  `docs/structure-recovery/readability-round-3/NN-*.md`.
- Keep doing batches and running `python3 scripts/match.py <your .cpp files>`
  after each; any exact function lost or fuzzy drop means fixing or reverting
  that name before moving on.
- No `build.py`/`measure.py`/`prepare_fastcmp.py`, no git writes, no edits to
  other agents' files. The lead builds, measures, commits and applies the
  cross-file proposals.
