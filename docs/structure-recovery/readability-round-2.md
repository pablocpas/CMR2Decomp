# Readability round 2: naming variables with evidence

Ten agents work in parallel on disjoint source files. The goal is to replace
decompiler artifacts (`g_unk0x...`, `unk...`, `local_..`, `param_N`, `iVarN`,
`fieldN_0x..`) with names that state what the value is, and to leave the
evidence for every name next to the code and in `scripts/renames/`.

This round does not change matching. The baseline is the `HEAD` build measured
before the round: **2926 relocated byte-exact functions, 56.34% perfect,
94.63% fuzzy, 0 data issues**. The lead rebuilds and measures everything when
the round ends; a lost exact function is a regression even if the new names
read better.

## Work list

    python3 scripts/readability_worklist.py <file>
    python3 scripts/readability_worklist.py <file> --kind globals   # g_unk*
    python3 scripts/readability_worklist.py <file> --kind locals    # unk*/Unk*
    python3 scripts/readability_worklist.py <file> --kind fields    # field0x*
    python3 scripts/readability_worklist.py <file> --kind raw       # *(T *)(p + n)

The tool prints every candidate with its line, nearest `// FUNCTION:` address
and declaration (with the `// GLOBAL:` address when there is one). Its data is
the same inventory as `scripts/audit_readability.py`.

## Ownership (disjoint files)

| Agent | Files | Focus |
| --- | --- | --- |
| 1 | `StageObjects.cpp` | 684 unknown globals, stage object state |
| 2 | `GameInfo.cpp`, `GameInfo.h` | game info/session state, 25 unnamed members |
| 3 | `RallyData.cpp`, `RallyData.h`, `RallyTiming.cpp` | rally/championship data |
| 4 | `Race.cpp`, `RaceRecord.h`, `NetRace.cpp`, `NetPlayers.h` | race state, network race |
| 5 | `Graphics.cpp`, `Graphics.h`, `Sprite.cpp`, `SceneNode.cpp`, `SceneNode.h`, `Mesh.cpp`, `Mesh.h` | renderer state; own only fields used inside these files |
| 6 | `SurfaceTypes.cpp`, `Collision2D.cpp`, `Collision2D.h`, `TrackCollision.cpp`, `TrackCollisionData.h` | surfaces and collision |
| 7 | `StageTiming.cpp`, `StageUI.cpp`, `StageUI.h`, `HudDash.cpp` | stage timing and HUD |
| 8 | `FrontendScreens.cpp`, `Frontend.cpp`, `Frontend.h`, `FrontendMenus.cpp`, `OptionMenuRows.cpp` | frontend screens |
| 9 | `Game.cpp`, `Game.h`, `GameMenus.cpp`, `Menu.cpp`, `Sound.cpp`, `Input.cpp`, `Input.h`, `FileBuffer.cpp` | game loop, menus, sound, input |
| 10 | `Car.cpp`, `Car.h`, `CarEffects.cpp`, `CarPhysics.cpp`, `CarPhysics.h`, `VehiclePhysics.cpp` | car physics and effects |

A file listed here is edited by that agent only. Files not listed are left for
the next round.

## Naming rules

- A name must say what the value means or does, not merely restate its type:
  `g_stageObjectDrawCount`, `pRouteNode`, `wheelSlipRatio`, not `g_value2`.
- Keep the project's prefixes: `g_` globals, `m_` members, `p` pointers,
  `b`/`is`/`has` booleans. Local names are camelCase.
- Do not rename functions in this round unless a function is still named
  `FUN_*`; function naming has its own evidence and is largely done.
- Keep declarations, order, types, annotations and layout. Never change
  behaviour or add inline assembly or pragmas.
- Do not rename a name when the evidence only supports a guess. Leave it and
  write down what is known in the report, so the next round starts there.
- A global used in more than one file is a cross-file rename: grep all users.
  If every user is in your file group, rename everywhere. If not, put the
  proposal (name, address, users, evidence) in your TSV/report and leave the
  identifier alone; the lead applies cross-file renames separately.
- A member of a header shared outside your group follows the same rule: only
  rename it if all uses are inside your files.

## Evidence

Every rename is recorded in a TSV with the same columns as
`scripts/renames/023-globals.tsv`:

    address  old_name  new_name  evidence  file  line  signature  comment

Evidence is one or two sentences that someone can check against the sources:
which functions read/write it, the range or mask of the values, the strings or
file data involved, the callee it is passed to, its role in a layout check or
a differential test. "Used in drawing code" is not enough; "index into
g_stageObjectRecords, incremented per queued draw and reset by
StageObject_StampPendingDraws" is.

For globals and struct members also add a short comment in the source above
the declaration, as the recent naming commits do. Keep it factual: what it
holds, its units/range, who owns it.

For a local or parameter, the `address` column is the address of its function
from the `// FUNCTION: CMR2` annotation. Evidence may cite the branch or call
that gives it meaning. Renaming parameters is usually matching-safe; renaming
locals can change MSVC6's stack-slot ordering when two locals have equal use
counts. When that happens, either pick a name whose tie order keeps the
original layout or revert that rename and note it.

## Matching gate

After each batch of edits, from the repository root:

    python3 scripts/match.py <your .cpp files>

The tool compiles the TU once, compares every function in it and exits 1 on a
regression. Any function that was exact must stay exact; fuzzy scores should
not drop. If a rename regresses a function, revert that rename (or fix the name
so the slot order matches) before continuing. Record the rejected name and the
function address in the report.

Do not run `scripts/build.py`, `scripts/measure.py`,
`scripts/prepare_fastcmp.py`, `git add`, `git commit`, `git checkout`,
`git reset` or `git stash`. The lead owns the build, the measure and the
commits; other agents are editing other files in the same tree.

## Report

Write `docs/structure-recovery/readability-round-2/<agent>-<theme>.md` with:

- the files handled and the number of names fixed, by kind;
- the names that were left alone and exactly what evidence is still missing;
- matching validation (the `match.py` summary lines);
- any cross-file proposal that the lead must apply.

Use a new `scripts/renames/0NN-<theme>.tsv` (next free number) for the rows.
