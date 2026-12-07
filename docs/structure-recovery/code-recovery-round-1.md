# Code recovery round 1: restore the missing statements

The naming rounds are done (1180 renames, matching unchanged). This round works
on the other half of the readability problem: **212 of the 438 non-exact
functions have fewer instructions than the original**, about 1530 missing
instructions in total. They are not register-allocation differences; the source
is missing statements. Recovering them is what moves the matching score and
also explains the remaining write-only/odd globals.

The work list is `docs/structure-recovery/code-recovery-round-1/worklist.tsv`:
`gap` (original instructions minus ours), address, name, TU, instruction counts,
score and fuzzy score, and whether the function is still unresolved by reccmp.
Sort by `gap`; the 38 functions with `gap >= 10` come first.

## Method

1. `python3 scripts/match.py 0xADDR` compiles the TU and prints the original
   (left) and our code (right); lines marked `*` differ. Missing statements are
   the original lines with no counterpart, usually before a store or a call.
2. Read the original disassembly in context, not just the diff. The function's
   callers/callees, the struct fields it touches and the constants tell what the
   missing block does. `python3 scripts/match.py 0xADDR --full` shows every
   instruction; `-C N` changes the context.
3. Reconstruct normal C++ with the project's existing types and helpers. Follow
   the idioms in CLAUDE.md ("Missing code" and "Reading MSVC6 output"): the
   original's inline helper (`FixMul`, `FixVecDot`, ...), expression order,
   `if/else` versus duplicated tails, narrow types for table indexing.
4. Run `python3 scripts/match.py <TU.cpp>` after each function. The TU's exact
   count must not go down and no fuzzy score may drop. A function that improves
   is progress; a function that regresses must be fixed or reverted.
5. Some gaps are not missing code: a wrong struct layout, a call the decompiler
   turned into a raw cast, or an unresolved symbol can account for them. Say so
   with evidence instead of inventing statements.

## Unresolved functions

`provenance.json` lists ten functions whose source symbol does not resolve:
`0x4f4ef0`, `0x4fb400`, `0x4f5190`, `0x496e00`, `0x5062d0`, `0x4b67f0`,
`0x4b1530`, `0x424f20`, `0x4a28d0`, `0x459630`. Several have the largest gaps
(`SavedGames_LoadRecords` 175 vs 50 instructions). Their owner agent must first
make the source/annotation identity resolve (name, signature, TU), then recover
the body.

## The unread Graphics zone (agent 3)

`g_graphics` lives at `0x00660830` and `sizeof(Graphics) == 0x3cc`. The object
has named fields only up to `isFullscreen` (0x1c) and again at `pDD` (0x3b0);
the region `0x20..0x3af` is 912 bytes declared one `unsigned char fieldN_0x..`
at a time. A scan of the original `.text` finds **no absolute reference** to any
address in that range, so either it is reserved/unused space or the code reaches
it through `g_pGraphics` (`0x00520b74`) with register-relative offsets.

The task is to settle what it is and make it readable:

- find functions that load `g_pGraphics`/`&g_graphics` and then use offsets in
  `0x20..0x3af` (objdump the original, or scan our matched code);
- check whether the region is a copy of a DirectX structure: `temp.h` already
  has `DDCAPS` (0x178 bytes), the SDK has `DDCAPS_DX7`/`D3DDEVICEDESC7` in
  `third_party/dx7sdk-7001/include/ddraw.h` and `d3dcaps.h`; compare sizes,
  offsets and the `GetCaps` call sites (`ProbeDisplayDriverCapabilities` uses
  local `DDCAPS`, `CacheRenderDeviceCapabilities` fills `m_d3dDeviceDesc7`);
- if it is a struct, give it a type and name the fields used by code, keeping
  `sizeof(Graphics) == 0x3cc` and every `LayoutChecks.cpp` offset;
- if it is unused, document the evidence (no absolute reference, no
  register-relative access, no initialiser) and leave it, rather than inventing
  900 names.

Names alone never change bytes, so this part is readability; the layout checks
and the full measure are the gate.

## Ownership (disjoint TUs)

| Agent | TUs | Gap |
| --- | --- | --- |
| 1 | `GameInfo.cpp` | 261 (incl. unresolved `0x4f4ef0`, `0x4f5190`) |
| 2 | `StageObjects.cpp` | 222 |
| 3 | `Graphics.cpp`, `Graphics.h` | 142 + the unread zone |
| 4 | `Car.cpp`, `CarPhysics.cpp`, `CarEffects.cpp`, `VehiclePhysics.cpp`, `FixedPoint.cpp` | 274 (incl. unresolved `0x496e00`) |
| 5 | `FrontendScreens.cpp`, `Frontend.cpp`, `FrontendMenus.cpp`, `FrontendDraw.cpp` | 175 (incl. unresolved `0x4fb400`) |
| 6 | `RallyData.cpp`, `RallyTiming.cpp` | 122 |
| 7 | `StageTiming.cpp`, `StageUI.cpp`, `HudDash.cpp` | 99 (incl. unresolved `0x459630`) |
| 8 | `Race.cpp`, `NetRace.cpp` | 82 (incl. unresolved `0x424f20`) |
| 9 | `GameMenus.cpp`, `Game.cpp`, `Menu.cpp`, `Sound.cpp`, `Input.cpp` | 78 (incl. unresolved `0x4a28d0`) |
| 10 | `Sector.cpp`, `Collision2D.cpp`, `TrackCollision.cpp`, `SurfaceTypes.cpp`, `SceneNode.cpp`, `Mesh.cpp`, `Sprite.cpp`, `main.cpp`, `AIHelper.cpp`, `NetworkLeaderboards.cpp` | 65 (incl. unresolved `0x5062d0`, `0x4b67f0`, `0x4b1530`) |

The `file` column of the work list is the TU that compiles the function; some
names (`StageObject_UpdateMovingTransforms`, `CarPart_IntegrateSwingAndDrag`)
live in an unexpected TU, so always use the work list's file.

## Report

`docs/structure-recovery/code-recovery-round-1/NN-<theme>.md` with a table:
address, function, orig/ours instructions before and after, score/fz before and
after, what was restored, and the disassembly evidence (the original lines that
justify each new statement). List the functions examined but not improved and
what blocked them (wrong struct, unresolved symbol, helper mismatch, ...).

Do not run `build.py`, `measure.py` or `prepare_fastcmp.py`, and do not write to
git. The lead builds, measures, applies cross-TU changes and commits.

## Results

Final full measure: **2930 relocated byte-exact functions (2926 before the
round), 56.57% perfect (56.34), 94.86% fuzzy (94.63), 0 data issues**. Four
functions became exact: `SavedGames_LoadRecords`, `SavedGames_GetRecord`,
`StageLights_UpdateDirection` and `FrontendProfile_ApplyDriverProfileBlock`.
Several large functions moved without becoming exact: `SavedGames_WriteSessionImage`
46.27 -> 91.81, `Race_UpdateCarRouteAndWrongWayState` 54.02 -> 77.64,
`RallyData_DrawCarStageGapPanel` 67.65 -> 83.24, `SurfaceSound_UpdatePlayerLoops`
74.61 -> 89.98, `Car_PlaceAtStart` 79.45 -> 88.29.

The work list's `gap` is an upper bound, not a missing-statement count:
`fastcmp.compare` reads the original up to `max(annotated_size, our_length)`, so
when our body is longer it includes the next function's instructions. The
agents corrected the counts in their reports; most of the 438 non-exact
functions are complete and differ only in block layout, tail merging or
register/slot allocation.

The unread `Graphics` region is settled: `0x20..0x3b3` is three `Texture`
records of 0x130 bytes (primary surface, back buffer/frontend fill, Z buffer)
plus four bytes of padding. Spelling the types out moved unrelated functions
through MSVC6's type-id ordering, so `Graphics.h` keeps the bytes and documents
the three records. `pDD` is at 0x3b4 and `pDD7` at 0x3b8.

### Saved-game validation

The original does not validate `.rcs` images. The recovered bodies therefore
remove the checks added by `a8de5cf`; `SavedGames_IsValidSessionImage` is now
unused in this repository. CMR2Decomp follows the original (matching priority);
OpenCMR2 keeps the validation on its own load path. `tests/differential_saved_game.py`
now runs malformed images through both executables and requires identical
results instead of expecting the rebuilt one to reject them.
