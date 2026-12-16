# Working on CMR2Decomp

Matching decompilation: every `// FUNCTION: CMR2 0x...` must compile (MSVC6 SP3,
`/O2 /Gz /MD /GX`, `/QIfist` per TU) to the original bytes. Progress is measured
by the relocated byte audit (`CMR2PROGRESS/bytes.json`), not the reccmp percentage,
with two size-weighted metrics (`measure.py` prints both, `provenance.json` keeps them):

- **Perfect match**: % of code bytes in byte-exact functions (the headline).
- **Fuzzy match**: size-weighted similarity with registers and branch targets
  ignored (`fz` per function), the one that steers the work: pick functions by
  missing bytes, fix structure, verify behaviour. A function at 100% fuzzy that
  is not exact differs only in register allocation; leave it parked.

## Setup (fresh Linux / cloud session)

    scripts/setup_linux.sh

Installs Wine, MSVC6 + SP3 (outside the repo, in `../msvc600`), the original EXE,
reccmp; builds, measures and prepares fastcmp. It should report the same
byte-exact count as `CMR2PROGRESS/provenance.json`. Never put the toolchain inside
the repo: reccmp scans the whole tree as source and the results change.

## Matching loop

    python3 scripts/match.py --list --shape [--file X.cpp] [--max-size N]  # pick targets (~5 s)
    python3 scripts/match.py 0xADDR                                        # compile + diff, ~1 s
    python3 scripts/match.py --changed                                     # gate before commit
    python3 scripts/helper_hints.py [--file X.cpp]                         # inline-helper mismatches
    python3 scripts/entropy.py run --seeds 0-29                            # entropy builds, ~4 min
    python3 scripts/diagnose.py 0xADDR | --tu X.cpp | --all --summary       # kind + source line of each difference
    python3 scripts/diagnose.py --gaps                                     # .text not covered by functions.tsv

`entropy.py` builds every TU under random force-included headers of unused
declarations (isledecomp's entropy builds). Fragile functions are exact only by
luck of the compiler's hidden state; recoverable ones are exact under some seed,
so their code is already right.

`diagnose.py` names the kind of every difference (registers, reload,
extra-reload, missing-store, extra-store, call, args, branch, constant,
constant-reg, offset, stack-slot, frame, x87, copy, order, mixed) and the source
line of ours it falls on, from the compiler's /FAsc listing (the listing's own
copy of the line text can be wrong: the tool reads the file). It also flags
original code that no jump reaches and functions where only one side keeps 0 in
a register. First full run (2026-12-08, 425 functions): the largest kinds are
re-reads of memory (extra-reload 15% of differing instructions, reload 12%),
then stack slots, x87, calls and kept constants; no function had unreachable
original code inside its size.

`match.py` compiles the TU once, byte-compares every function in it against the
baseline and prints new exact matches, score changes, regressions (exit 1) and the
side-by-side diff (original | ours) of the requested functions. The header also
gives the score with registers ignored: 100% there means only register
allocation differs. New or renamed globals resolve through their `// GLOBAL:`
annotation, so no full build is needed to try them.

Automated search (on a snapshot, writes a patch to review and `patch -p1`):

    python3 scripts/permute_batch.py --output /tmp/x --min-score 0 --max-bytes 100000 \
        --limit 1000 --mutation-kinds idiom          # PERMUTE_IDIOMS=a,b to restrict

## What has worked on the remaining functions

- Separate globals instead of one blob addressed through offset macros: MSVC6
  must assume a store into one view may change another and reloads it.
- The original's inline helper rather than equivalent C: `FixMul(a, b) >> 16`
  vs `FixMulShift32`, `FixVecLength`, `FixVecDot`, `FixVecScaleRecip`, and
  `FixMul` operand order. `helper_hints.py` lists where the counts differ.
- A clamp after an assignment as a min() of a temporary, `t = e; x = t < k ? t : k;`
  rather than `x = e; if (x >= k) x = k;`: only then MSVC6 compares the stack
  copy of x directly (FrontendMenu_DrawRallySummary/Report). permute_batch
  family `clamp`.
- MSVC6 assumes a pointer parameter cannot point to the function's own
  address-taken locals, even after inlining, but a pointer loaded from memory
  (`pSpot = &g_spots[i]` through a global pointer) can. So when the original
  reads `pSpot->field`s ahead of stores into a local whose address is passed
  on, that code sat in an inline helper taking pSpot as a parameter
  (View_PlaceTracksideCameraAtSpot, View_RestartTracksideCameraDolly).
- Runs of stores that differ only in a constant index can be a loop MSVC6
  unrolled; the unrolled stores are scheduled differently from written-out
  ones (SurfaceSound_ResetPlayerParameters, Stage_InitLightMeshes).
  permute_batch family `reroll`. A read-modify-write loop (`a[i] |= b`) is
  not unrolled, so such runs stay written out.
- Indexing vs stepping a pointer: `pMenu->items[i].x` and `table[pair][0]`
  are scheduled differently from `pItem->x; pItem++` (FrontendMenu_EnterCheats,
  StageTiming_PairPlayerOpponentSlots). permute_batch family `unwalk`.
  Pointers that step together only match once all of them are indexed
  (FrontendScroller_InitRallyStageSelection), and an array hidden behind two
  struct fields is one array (`Car::cameraBlocked[2]`,
  Car_MarkHiddenFromCameras). The compiler's own strength reduction shows
  as an end test on a field address (`&p->pMenu < &g_menuScrollers[12].pMenu`)
  or as `if (n > 0) { p = base; do ... while (--n); }`: both are plain
  `for (i = 0; i < n; i++) base[i]...` loops (FrontendScroller_RecomputeAllAttached,
  Race_TeardownStage). A walk down from `&a[n - 1]` with a separate count is
  `for (i = n - 1; i >= 0; i--)`.
- A zeroing loop, even when MSVC6 turns it into rep stosd, sets up its
  registers in another order than memset (CarDamage_SetupOrderedCarParts,
  FrontendRecords_ResetEventPoints). permute_batch family `memset-loop`.
- MSVC6 lays out a TU's globals by name (hash order), not by declaration. A
  BYTE or short global that ends up 4-aligned in our object is read as
  `mov r, dword ptr [g]; and r, 0xff`; the original's `xor r, r; mov rl, byte
  ptr [g]` needs an extern or an unaligned definition. Move such a global's
  definition to SharedData.cpp (Stage_SetHeightColours); diagnose.py reports
  these.
- `c ? 0xff : 0` for the `setcc/dec/and` pattern, case order and shared tails
  in switches, statement order for stores.
- Editing one function can shift register allocation in later functions of the
  same TU; `match.py` reports every function of the TU for that reason. Any
  floating-point code earlier in a TU changes some later integer functions, and
  even declaring an unused inline function in a shared header moved code in
  other TUs. Any new struct defined in SavedGame.h (the first include of
  GameInfo.cpp), or a sixteenth member of DriverProfile, flips an addition in
  OptionMenu_DrawResultsRallyInfo: put new save-data types in
  ChampionshipDriver.h / TyreWear.h. The same flip (which makes
  FrontendText_LoadRegionLanguages exact instead) follows a struct defined in
  GameInfo.cpp, one removed from a header it includes (RallyData.h, Input.h),
  or some member renames there: keep such a type (DriverCarRecord,
  ControllerDataUnk0x210) and try each header edit alone. Renaming a global can do the same:
  every name for 0x591750 except ones starting `g_unk0x00591750` loses seven
  exact functions of StageObjects.cpp, so check `match.py` after renames. The original has ~193 C++ objects (Rich header); a function that
  only matches in a different neighbourhood can move to its own TU with
  `scripts/split_tu.py` (OptionMenuRows.cpp).

## Slot tools

- `match.py` prints a third score that also ignores stack offsets: near 100%
  means the code is right and only the frame layout differs.
- `scripts/slots.py 0xADDR` maps each of our frame slots to the original's.
- `scripts/rename_search.py 0xADDR [--merge] [--apply]` tries local/parameter
  renames (slot ties) and, with --merge, merging two locals (check lifetimes).

## Register-only differences

Register ties (eax or ecx, esi or edi, the operand order of a cmp or of a
sum) are decided by C2 from the IL that C1XX gives it, not from hidden
state. Removing earlier functions of the TU, other compiler options and
random names for the symbols a function uses never changed them (tested
2026-12-08 on 17 functions). What does change them, each one found on a
real function:
- Use counts. eax goes to the value with the most uses, and C2 merges
  identical blocks only after choosing registers: `case 1: case 10: f(p);`
  and two separate `f(p); return;` blocks give the same layout but different
  registers (Camera_EndEnter, Camera_SnapTo; also a switch whose default
  repeats a case, CGraphics::ProbeDisplayDriverCapabilities).
- A call result in a local: `f(i, g(h(i)))` and `v = g(h(i)); f(i, v);`
  (StageTiming_ResetOrderedCarRoadBooks, View_UpdateTracksideAimTarget).
- Where a store sits: a store moved after the last use of what it indexes
  keeps that value live longer (RallyData_SetDriverCategoryOption).
- The type of a local: `short lines` and `int lines` give the same
  instructions, but C2 put the terms of a sum in another order
  (GameMenu_DrawStagePenalties).
- The order of two function declarations: in `f() != g()` the call evaluated
  first and the operand order of the `cmp` follow the order in which the TU
  declares f and g, not the order in the expression
  (StageObject_SetupWeatherRamps: swap the two prototypes).
- A condition computed as a value before it is tested (next section).
permute_batch has a family for each: case-split, hoist, store-move,
local-type, cond-flag. Still not understood: the base/index order of an address
(CarPart_ResetAttachedNodes, CGraphics::EvictManagedTextureResources) and
the operand order of `cmp r8, r8` (StageObject_AssignMatchingCarClassSlots).

## Conditions, switches and helpers (round 5)

- `if (a && b) X else Y` always gives the same code as its negation with the
  branches swapped. When the original places the two blocks the other way round
  (or the second block after the function's `ret`), the condition was a value
  first: `BYTE flag = a && (b || c); if (!flag) Y else X`, or `(a && b) == 0`
  / `!= 0`. C2 threads the jumps again but keeps the other layout, and the
  registers change with it (CarDamage_StepClimbingCarRecords,
  CarLight_BuildPointGlows, Scene_ApplyGroundLightToMeshTree,
  StageTiming_AdvanceJitteredClock). A switch whose cases set such a flag and an
  `if (!flag)` after it replaces decompiled `goto ok; goto fail;`
  (Knockout_ApplyCarGroundMaterials). permute_batch family `cond-flag`.
- A `cmp` with no jump after it before `xor eax, eax; ret`, or `jle` to the
  default block, in a compare tree: the source has a `case` for that value (or
  for one more value below the `jle` constant) that returns the same as the
  default. List the API's documented error codes
  (CGameInfo::EnumerateNetworkSessions needed DPERR_GENERIC and
  DPERR_INVALIDPARAMS), put `default: return 0;` before `case DP_OK:`, and nest
  the switch in `if (pDP != NULL) { ... } return 0;`
  (Network_HostNamedSession).
- `mov eax, [g]; lea ecx, [eax+k]; jmp` in every case of a switch, with the copy
  shared below, is a struct assignment in each case (`*pRect = g_p[6]; break;`),
  not a pointer set per case (Race_DecodeCallSlotIcon).
- The same call in each branch, `if (c) f(-x); else f(x);`, loads the condition
  before x; a `v = -v` before one call loads x first (CarInterior_AnimateWipers).
  permute_batch family `call-branch`.
- `v = e; v = FixMul(v, k);` instead of `v = FixMul(e, k)`, also for FixDiv: the
  argument home and v share one slot (Car_IntegrateWheelRotation,
  RallyData_InterpolateGroupGrip, which reuses one `t` four times). `v = a;
  v += b;` is the same for sums. permute_batch family `split-assign`.
- `neg cx; push ecx` or `push dword ptr [ebp+0x10]` of a narrow value is a
  short parameter of the callee; `unsigned short f()` gives `mov cx, ax; and
  ecx, 0xffff`. In the callee, FixSin(angle) (the cast to unsigned short) keeps
  `mov eax, [ebp+0x10]` without a movsx (FixMatrix_FromAxisAngle,
  Frontend_ComputeRippleHeight).
- Byte-offset macros of the decompiler (`(T *)((BYTE *)g_rows + off)`) change
  the order of commutative operands: index the array (CarInterior_AnimateWipers).
- Loads of a vector pair in the other order: source order is ignored, but a
  record pointer stepped in the `for` (`i++, pRec++`) instead of an index
  changed it (StageObject_InterpolateHeadlightGlows). Conversely a pointer to
  the enclosing struct (`pBox = &g_boxes[i]; pBox->points[j]`) makes MSVC6 reload
  globals that an access through the global array keeps in registers
  (StageObject_MoveRecursiveBoxCorners).
- `row++` before `p += k` at the end of a loop (or the reverse) decides which
  counter is loaded first (FrontendDraw_RipplingDotIcon).
- Locals that load from a parameter's slot for no reason (`mov esi, [esp+0x2c]`
  three times) are uninitialised on that path (Race_QueuePlayerCallout,
  InRaceMenu_RebuildMainPage).
- A shift loop that our code jumps into one instruction late (`jne` to the
  `push` instead of the `lea`) is a bug of ours, not an oddity of the original:
  `for (i = 4; i > slot; i--) merge(&rec[i], &rec[i - 1])`
  (FrontendRecords_InsertStageDeviceRecord copied one entry onto itself).

## Loops, flags and helpers (round 6)

- One plain loop can become two. `for (i = 0; i < 6; i++) { active[i] = 1; *pFlag
  = 0; cars[i] = Car_Get(i); }` compiles to a `rep stosd` plus the loop with the
  call: MSVC6 takes the constant fill out. Sign: the index is zeroed before the
  `rep stosd`, and the second loop stores by index (`[ebp+esi*4-0x40]`) where a
  loop of its own would walk a pointer (AI_SelectCarsWithinOvertakeWindow,
  AI_FindClosestCarInAngleWindow).
- `dec esi; cmp esi, 0xd; ja` at a switch on a variable, where ours has `lea eax,
  [esi-1]`: the switch has a `default: break;`, even if it does nothing
  (Race_AssignSlotsFromCallRecord, where one `default` also fixed the next
  large switch).
- Callee-saved pushes after the first early return (shrink wrapping), where ours
  pushes everything at the entry: the last part of the function has one shared
  tail, so its cases end in `break` and the common last statement is written
  once, not `tail(); return;` in every case
  (FrontendMenu_BuildPagesAndSelectInitial,
  FrontendProfile_ApplyStageSelectionAndAdvance). A two-value switch written as
  two cases with the same body (`case 2: f(); break; case 3: f(); break;`) gives
  `sub eax, 2; je; dec eax; je`; `case 2: case 3:` gives a range test.
- A constant store sunk below a call and above its test (`call f; test al, al;
  mov [g], 0; je`) is the same first statement in both branches of the `if`,
  hoisted by C2.
- A helper called with the same expression twice is often an inline helper with
  two pointer parameters: `[ebp-4]` and `[ebp+8]` both hold the address of one
  vector. `Normalize(FixVector *pOut, FixVector *pIn)` called as
  `Normalize(&v, &v)` matched where `FIX_NORMALIZE_INTO(v, v)` did not
  (Vehicle_UpdateMotion, Collision_BuildCarBox).
- The dot product or FixMul result handed to another helper:
  `FixVecScale(&d, &n, FixVecDot(&a, &n))` and `len = FixVecDot(&a, &n);
  FixVecScale(&d, &n, len);` home the value in different slots. When only such
  slots differ, try both forms, also reusing a variable that already exists
  (Collision_SeparateCarBoxes, Car_UpdateGroundContact, Vehicle_UpdateMotion).
- `x = expr_with_call - y` split into steps when the original subtracts one by
  one: `t = side[1]; force -= t; t = side[0]; force -= t;` keeps `sub; sub`
  where `force -= side[0]; force -= side[1];` is regrouped into one sum
  (ForceFeedback_ComputeSteeringForce).
- A frame 4 bytes too small or too large: locals that are one array in the
  original (`int side[3]`, Tri2D_Contains), or a FixVector whose z is never used
  that is really `int screen[2]` (StageObject_DrawProjectedViewIcon).
- Several 0/0xff fills, then field writes: the order `memset(&a); a.dwSize = n;
  memset(&b); b.dwSize = n;` matters (CGraphics::GenerateBumpMap). Bytes cleared
  with `mov dword; mov word; mov byte` are one `memset(p, 0, 7)`
  (StageObject_ResetCarNodeViewFlags). A 4-byte colour copied from a local array
  is `memcpy(p, colour, 4)` (CarEffects_Init).
- A store in a run of constant stores placed one later than ours: move the one
  assignment in the source, the register stays the same
  (Collision_FindQuadEdgeOverlap: `found = 1;` after the last expression,
  CarPart_InitMovingSlot: x, y, z order of every branch, Car_StepAll,
  InRaceMenu_UpdateStateMachineFrame: order of four `step = a - b;`).
- Two pointers to fields of the same record, each from its own call
  (`pTime = &f(0)->rec[i / 3][i % 3].time; pFlags = &f(0)->rec[i / 3][i % 3].header;`)
  show as two calls with the index kept between them
  (FrontendMenu_DrawProfileChampionshipRecords). The same function calls another
  function before it fills a local array: declare the array after the call.
- `int car = order[i]; p = Car_Get(car);` rather than `Car_Get(order[i])` turned
  the registers of a whole 1.8 KB function (Car_UpdateViewNodes).
- `x /= 128` / `x *= 128`, not `x <<= 7`: the shift works on the stack slot
  (`shl [ebp-4], 7`), the product loads it first (Car_UpdateViewNodes).
- Single-bit fields set from a char parameter are bitfield assignments: they load
  the whole dword (`mov eax, [esp+0x14]; and eax, 1`)
  (RallyData_SetPlayerProfileInUse).
- `and eax, 0xff` before one push but not before another is the prototype: `char`
  or `BYTE` parameters take the raw register, `int` ones do not. Fix the
  definition and every declaration together.
- An early exit whose target differs by a few instructions is a real difference
  in behaviour, not noise: InRaceMenu_UpdateStateMachineFrame jumped past a test
  that the original still makes. `diagnose.py` lists it as a branch.

Name sensitivity is the order of globals: C1XX writes the TU's globals to
C2 in its own hash order, a global's name only moves its place in that
list, and C2's choices can depend on the place (m_unk0x005a02c0: one place
out of ~260 passes). Patching a same-length name into C1's output changes
nothing.

## Loops, branches and fresh variables (round 7)

Read the side-by-side diff of one function and undo what the decompiler did;
the permuter found none of these. Each entry names functions that went from
the given score to exact.

- Write list loops as `for (i = 0; i < pMenu->itemCount; i++)` over
  `pMenu->items[i].field`, with no `pItem` pointer, no `i = 0; if (n > 0) { do
  ... while }` and no hand-stepped counters: `index = 0x1b3; ... index--` is
  `0x1b3 - j`. The same in other arrays: `pContact->points[i].x`
  (CarShadow_OffsetPointsTowardsCamera), `pMesh->pParts[count - 1]->f` instead of
  `ppPart` (Mesh_BuildParts, 85%). Where the original does step a pointer, it is
  set per iteration: `pItem = &pMenu->items[i];` (InRaceMenu_DrawMenuRows, 79%).
- Code after a choice belongs in both branches: `if (single == 0) { draw(sub[j]);
  strcpy(dest, sub[j]); } else { draw(sub[1 - j]); strcpy(dest, sub[1 - j]); }`.
  C2 merges the tails again, but the variables count twice, which changes the
  registers of the whole function (InRaceMenu_DrawNetworkPlayerList, 88%;
  InRaceMenu_DrawLabelAndValueRows, 78%). A constant argument that differs is two
  calls, `if (max == 0) f(.., pColour); else f(.., &g_dim);`
  (InRaceMenu_DrawSliderRows 64%, InRaceMenu_DrawCarSetupChoices 70%).
- Assign every variable in every branch. `pUnselected = pColour;` after the `if`
  gave other stack slots than one assignment per branch
  (FrontendMenu_DrawGraphicsOptions).
- `c = x == j ? a : b` (or `if/else`) is not `c = a; if (x != j) c = b;`.
- A slot used for two purposes: one variable reused, or two variables with fewer
  uses each. All slots right except a swap of the two most used ones: give the
  inner loop its own variable (`pChoiceColour` beside `pColour`,
  FrontendMenu_DrawAdvancedGraphicsOptions), or drop the second one
  (`pSubColour`, InRaceMenu_DrawCarSetupChoices).
- In floating-point code a reused variable keeps fewer values on the x87 stack:
  give each result its own (`dx`, `dy`, `dist`,
  StageObject_UpdateProjectedDistanceFade). `d.x = (int)FTOI(..) - a.x` for x, y
  and z is a vector loaded first and subtracted after: `b.x = ..; b.y = ..;
  b.z = ..; d.x = b.x - a.x; ...` (CarDamage_PickRandomTriangleEdgePoint, 63%).
  Three fields read before three stores are three assignments to a local vector
  (`pos.x = m.position.x; ...`), not a struct copy (CarEffect_SpawnExhaustParticle,
  66%); reads through a pointer to the source (`mov edx, edi; mov eax, [edx]`)
  are a struct copy (Fireworks_Update).
- A result whose value goes to a register before other work and to its slot later
  is a temporary: `n = f(a); start = f(b); a = n;` (Fireworks_Init, 82%).
- `lea edi, [idx*4 + table]` kept in a register: `int *pSin = &g_sinTable[..];`.
- An instruction that computes a value nobody reads (`add cx, di` at a loop end)
  is a dead statement of the original: `rect[0] += cellW;` before the loop that
  assigns rect[0] again (StageUI_DrawStageGrid, 71%).
- `add eax, edx; inc eax; push eax` where ours has `lea eax, [eax + edx + 1]`: the
  `+ 1` is in the argument, the sum in a local (InRaceMenu_DrawHeaderBar).
- A shared epilogue: one `return best;` at the end, not a return per branch. MSVC6
  copies it, and an early path then returns the register that still holds the
  initial value (StageObject_FindClosestMeshVertex).
- A jump table with 4 bytes per entry where ours has a byte table in front: each
  `case` has its own body, `case 5: x = 8; break; case 7: x = 8; break;`. The
  order of the cases also decides which of the equal bodies survives; a hill
  climb over the order found it (WheelSpray_GetEffect, 81%).
- Two values computed by one call each, and only the final fields stored, can be
  written `pTime = &f(0)->t[r][i].time; pRecord = &f(0)->t[r][i].header;`
  (FrontendMenu_DrawProfileBestStageTimes, 70%; see also round 6).
- A BYTE global read as `mov ecx, dword ptr [g]; and ecx, 0xff` for an index is
  defined in the same TU and aligned; `extern` gives the byte load
  (Collision_ClassifyFaceVertices).
- Loads of a pointer parameter ahead of stores into an address-taken local: the
  code sat in an inline helper (View_UpdateTracksideZoomAndShake, as round 2).
- `memset(&a[i], ...)` first and `p = &a[i];` after it, not the other way
  (OptionPreview_RebuildMeshRecord).
- Inside CGraphics methods the constants are written `m_65536` without the class
  name: use the literals there too (CGraphics::SetProjection, 85% to 98%).
- `-(a * b) / c` divides first and negates after; `(-(a * b)) / c` keeps
  `fchs; fdiv`.

## Reading MSVC6 output

- Stack slots: ordered by reference count, most-referenced nearest the frame
  base (`ebp`, or `esp` without a frame). Declaration order is ignored, but
  ties depend on the variables' names (renaming `ab, cb, cd, ad` to
  `edge1, edge3, edge4, edge2` fixed Car_UpdateGroundNormal), so when only
  equal-use slots are swapped, try other names; variables with disjoint lifetimes can share a slot. A slot
  mismatch means a variable is used a different number of times, or the
  original reuses one variable where we have two (or the reverse).
- Inline-asm helpers (`FixMul`, `FixVecScale`, ...) need their arguments in
  memory: a plain variable is used in place, any other expression gets a
  temporary home (often a dead parameter's slot). `FIX_ABS(FixMul(...))`
  expands the call three times. A helper call whose result is unused is still
  emitted.
- `&global` as an inline-asm argument is used in place (`mov esi, imm`), but
  `&global[1]` / a member at a non-zero offset gets a home first
  (`mov [ebp-x], imm`). A homed constant address means the vector is part of
  a larger object (Graphics_DrawLayerQuad: g_glowBasis[3]).
- A local that MSVC6 can keep in a dead parameter's slot (depth in `[ebp+0xc]`)
  is how `x = e; x = FixMul(x, k)` shows up: the asm operand is the variable's
  own slot (`mov [ebp-4], eax; mov eax, [ebp-4]`), where `FixMul(e, k)` homes
  `e` in a temp slot. Likewise a value stored in a variable before being
  passed (`d = FixVecDot(..); FixVecScale(.., d)`) is homed in that variable's
  slot. The order of the two homes of `FixVecDot(a, b)` shows which argument
  is which, so swap them when only those two stores differ.
- Corner/vertex blocks: `q2 = q0 - A; q1 = q0 + B; q0 -= B; q3 = q2 - B;
  q2 += B` (the first q2 store is dead and vanishes, its value stays in
  registers) rather than each corner written out from q0
  (Graphics_DrawProjectedQuad, Graphics_DrawLayerQuad).
- `c ? 0xff : 0` gives `setcc/dec/and`; `x -= k; f(x)` gives `sub` where
  `f(x - k)` gives `add x, -k`; a `return` inside an `if` duplicates the
  epilogue where `if/else` shares it.
- `shl r, 2` once, then `[r + table]` addressing: the index is a `char` or
  `BYTE` local (`BYTE i = (BYTE)player;`, `char car = g_partCar->index;`); an
  `int` index gives `[r*4 + table]` at each use instead. A value loaded once and used by two helper calls is
  a local (`int zoom = table[i];`), not two reads of the table.
- A caller that pushes a narrow local as a raw dword (no `movzx`/`and`) is
  calling a function whose parameter is `BYTE`/`char` too; fix the prototype
  (and the definition, so the mangled names agree).
- A load placed above a loop's own guard (`mov` before `test n; jle`) comes
  from a plain `for (i = 0; i < n; i++) p[i * k] = ...` loop; an explicit
  `if (n > 0)` around a pointer loop keeps the load inside.
- Caching a read in a local changes nothing by itself: MSVC6 reuses a loaded
  value until the next store or call (`permute_batch.py`'s `inline` family
  tried every provable case on all non-exact functions, with no change). The
  original's extra loads are re-reads after a store or call, so the local
  must go exactly there; that is not provable syntactically, so do it by hand.
- Stores through a pointer cannot move past loads of other globals; stores to
  a global by name can. When the original schedules a store early, write it
  to the global directly (`g_order[i] = a;`, not `p[0] = a;`), and keep
  globals that live in one struct/blob in the repo as separate globals.
- Splitting a blob into separate globals: uninitialised C++ globals are
  communal and the linker scatters them. If code reads across a neighbour
  (`g_netStageBest[stage - 1]`), initialise them (`= { 0 }`) so they stay in
  definition order in `.data`.
- MSVC6 duplicates a short common tail (`last = now; return x;`) into each
  branch. Decompiled code with the same statements repeated before several
  returns usually matches as one if/else followed by a single tail.
  The reverse also happens: MSVC6 cross-jumps identical ends of two branches,
  so the original may have a call in each branch (different registers before
  the shared tail mean two calls in the source). Two calls of one function
  with different arguments in an if/else are often one call with the
  differing arguments computed into locals first.
- The reverse of that: when only a branch's register rotation is shifted, write
  the whole common tail INTO the first branch and end it with `return`. MSVC6
  still cross-jumps the shared target, but the register numbering changes
  (RallyData_FillEventSlotSelections, GameMenu_DrawStageWinner).
- `CGraphics::m_65536`, `m_oneOver65536` and the `g_netOne` / `g_float*` /
  `g_minus65536` / `g_fixedDegreesToAngle12` constants are really compiler
  literals (0x5112e0 sits in `.rdata`): use the literal (`65536.0`,
  `1.0 / 65536.0`, `X87S_MUL(x, 65536.0)`) instead of the global, which changes
  C2's register choices (StageTiming_AdvanceTimedLapCheckpoint,
  CarDamage_BuildPartVertexBuffer, StageTiming_PerturbComputerSplitDeltas).
- `push ebx/edi` inside a branch instead of in the prologue (or the reverse)
  is MSVC6 placing callee-saved pushes: decompiled `if (!flag) return;`
  before a shared tail often matches as `if (flag) tail;` with no return.
- A `volatile` that forces a reload is usually covering for tail duplication:
  `if (c) { a = f(); } else { a = 0; } b = x + a;` gives the reload of `a` in
  the copied tail (StageObject_UpdateThirdRouteRamp).
- `add r, -k` where `sub r, k` was expected: the subtraction is part of a
  larger expression (`v = (s < 0 ? -s : s) - k;`).
- Decompiled block-scoped temporaries (`int d = ...; int s = ...;`) are
  often one reused variable in the original (`step = FixVecDot(...)`): the
  inline-asm homes then land in that variable's slot. A pointer to a member
  (`pUp = &car->right`) taken just before its first use, with the arithmetic
  before it spelled `car->right.x`, matches where the decompiler hoisted it.
- A decompiled `do { p = pRows; ...; pRows++; } while (--i);` whose
  original keeps the pointer biased (`[ebp+8]` = row + 8, fields at `-4`,
  `-8`) is an indexed loop: `for (i = 0; i < 3; i++) f(&pRows[i]);
  pRows[i].x += ...` (FixBasis_Integrate). Likewise `rec[player * 5 + i]`
  rather than a pointer walk when the induction pointer is at a field.
- A value the original keeps in a register across stores to globals (and
  writes to its global only after the branches) is a local:
  `type = g_a[i]; ... if (type == 0) type = other; g_type = type;`. A load
  reused after stores (`movsx edi, [esi+6]` then `sub eax, edi`) means the
  expression using it came before those stores in the source.
- Calls with constant arguments pushed per branch (`push 4; push edi; jmp
  call` / `push 3; ...`) are separate calls in an if/else; a ternary argument
  becomes `setcc` arithmetic instead. A condition the original tests twice
  (`cmp eax, 1` again after a branch on it) is written twice in the source,
  on a value the compiler cannot prove (`flags[i] == 1 && ...` then
  `else if (flags[i] == 1 && ...)`).
- A tail jump past alignment padding (`jmp X` then `nop`s, X a 16-aligned
  address inside the inventory size) means the original has two functions;
  split it and fix `scripts/functions.tsv` (CGame::UpdateFrontendCallbackMachine).
- A parameter the function keeps updating (a running x position) that the
  original loads into a register at entry, before any other work, is copied
  into a local first (`px = x;`, then only `px` is used): the copy also frees
  the parameter's stack slot, so a small local (`BYTE colour[4]`) lands there
  (Game_DrawFadingBootLabel, FrontendDraw_BreadcrumbItem, RallyData_DrawListItem).
- `T s = {0};` stores the first member and zero-fills the rest from its end;
  dword stores that cover the whole struct from offset 0 are `memset(&s, 0,
  sizeof(s))` (Sound_CreatePcmSampleBuffer).
- A copy into a block-scoped local (`{ int t = g.right; g.right = FixMul(t, d); }`)
  lands in the same frame slot as the compiler's own temporary homes, where a
  function-level local gets a slot of its own (Glow_Draw: the original homes
  right and left in the slot of an earlier FixMul argument).
- A frame 4+ bytes larger than the original, where an array of the original
  shares its slot with a spill temp of an earlier loop, means the array is
  declared in the block that uses it (`if (drawScene) { short rect[4]; ... }`,
  RallyData_DrawLoadingProgress).
- Bytes of a .data string copied into a stack array and the rest zeroed is a
  literal initialiser: `char names[8][10] = { "Finland", ... }`, `char
  gears[] = "RN123456"` (declaration order picks the copy order); not
  `memcpy` from a global or a struct copy.
- An array's size changes where it lands in the frame: `char number[6]`
  matched where `[8]` did not (StageUI_DrawHudRouteMap). Struct copies that
  keep three separate 12-byte slots are an array `FixVector c[3]`; separate
  locals get packed with other variables.
- A value computed before a call's left arguments (Font_DrawText(x, y)
  pushes y first) is a local: `x = MAP_X; y = MAP_Y; f(x, y)`.
- `dec r; je; dec r; jne` dispatch is a `switch` (cases emitted in reverse
  source order); jump-table `switch`es emit their cases in source order, so
  the table gives the original case order (Race_AssignSlotsFromCallRecord).
- `sub cx, si` on a short field is `dst.y = ...; dst.y -= h;`, not `dst.y =
  ... - h` (FrontendMenu_DrawCarSetup).
- A constant kept in memory and reloaded on the else paths (`mov edi,
  [ebp-0x14]`) is one variable that is only lowered inside nested ifs ending in
  a single return (Collision_RayQuad).
- An exit test on a derived value while the index still increments is
  `for (i = 0; i < n; i++)` with `k0 - i * step` in the body (MSVC replaces
  the test).
- A narrow argument computed in 8 bits (`add dl, bl`) where the original
  pushes a full register means the callee takes an int (Race_TeardownStage:
  Replay_SwapPendingSlotValue's flag).
- A choice between two values is usually an `if/else` in the original, not a
  default followed by an overriding `if`: `if (enabled) c = text; else c =
  dim;` closed two "registers only" menu screens. Also try the ternary.
- `cdq; xor; sub` is `abs()`; a hand-written `d < 0 ? b - a : d` where the
  original reuses one register is `FIX_ABS(a - b)`.
- Sibling functions share idioms: Car_UpdateRideHeight matched once its axle
  loads were accumulated like Car_UpdateEngineSpeed's (`x = FixMul(..); x +=
  FixMul(..); x /= 2;`).
- A global array re-read (as a word/dword) after unrelated byte stores is
  read through a pointer in the original (`BYTE *pText = g_colourText;`),
  so MSVC6 assumes the stores may alias it (FrontendDraw_HelpText).
- Runtime-library code (type_info's deleting destructor) is compiled /O1 in
  its own TU (`CRT_O1` in build.py): `pop ecx` instead of `add esp, 4`.
- MSVC6 fully unrolls small constant loops. Stores of one constant spread
  over several registers (`xor eax, eax; xor ecx, ecx`, one register per
  statement, reused by each copy) are `for (i = 0; i < 2; i++) { a[i] = 0;
  b[i] = 0; }` written out by the decompiler. Each statement of the body
  gets its own register, so the grouping gives the body and the statement
  order; try every order (RallyData_ResetStageClockAndRecords,
  Race_ResetPlayerCallState).
- A loop over a pointer compared with `jl` (signed) is an `int` index loop
  that MSVC6 strength-reduced; a source pointer comparison gives `jb`.
- A call repeated in the original (`call GetConfiguredPlayerCount` in each
  loop test and index) was cached in a local by the decompiler; call it
  again where the original does (FrontendChampionship_RestoreStageTimes).
- A parameter passed by address as an out-value (`GetLevels(car, &param,
  &param)`) where the original keeps the parameter in a register from the
  start is a separate local of the original (`int light; Get(&light);`): it
  lands in the dead parameter slot and frees the parameter
  (StageObject_PositionSplitViewNodes, StageObject_PositionRearViewLightNodes).
- `pop edi` (or another epilogue pop) scheduled one store later than ours
  after a run of stores through a cached `pController`: those stores went
  through the array again (`m_controllerInfo[index].mask = ...`)
  (CInput::InitDetectedControllerSlot).
- A child chain re-read from the global (`g_sky->pFirstChild->pNext`) whose
  `pObject` load the original keeps ahead of the `visible` store was written
  through the whole chain each time, no cached `node` (StageObjects_LoadSkyAndGround).
- `|a| - |b|` tested and then negated in the other branch is
  `FIX_ABS(FIX_ABS(x) - FIX_ABS(z))` on the fields directly
  (CarPhysics_UpdateWheelSlipAndVelocityDamping).
- `Car_Get(Car_GetOrder()[slot])` whose result is reloaded one register
  earlier in the original: `int driver = Car_GetOrder()[slot];` first
  (CarInput_UpdateRaceOrderSlot, as StageObject_ResetCarStartControls).
- A constant store placed between a test's computation and its jump
  (`call f; ...; mov [g], 0; jne skip; mov [g], 1`), with `g = 1` shared by
  an outer branch, is one `if (A && f() % 4 != 0) g = 0; else g = 1;`,
  not `g = 0; if (...) g = 1;` nested in an else (OptionMenu_EnterStartState).
  Putting the value in a local instead leaves a dead store to its stack slot.
- Two halves of one array copied into each other (`a[i] = a[i + 4]` field by
  field) whose original loads three fields before storing them are two
  globals (OptionMenu_LoadCarSetups: g_optionEnteredCarSetups).
- FixMul arguments homed in swapped slots around a block-scoped temporary:
  the original reused one function-level variable for several values
  (Car_UpdateWheelLoads: maxHeightOffset doubles as the height term).
- A strength-reduced loop whose pointer starts at a middle field
  (`mov eax, &rec[0].field_8`, stores at `[eax-8]`..`[eax+4]`) under a
  signed `jl` end test is an `int` loop with a per-iteration pointer:
  `for (i...) { p = &arr[i]; p->a = 0; ... }` (RallyData_LoadSelectedRouteNodes);
  plain `arr[i].a` and a walking pointer pick other biases. A biased pointer
  with its own down-counter (`dec edi; jne`) is an index stepped by hand,
  `j += 6` in a `do ... while (--remaining)` (Particle_BuildTriangleStripIndices).
- A device field read through a pointer stepped by 20 next to a loop index is
  the array indexed: `pDev->joystick.bindings[axis].present`
  (FrontendControls_EnterCalibration).
- A register holds 0 (`xor ecx, ecx`, used by stores) but the compares beside
  it still `test eax, eax`: the zero stores are an unrolled loop
  (`for (i = 17; i < 21; i++) t[i] = 0;`), whose constant C2 does not share
  (RallyData_PickUnexcludedGroupEvent).
- A whole function with two registers swapped can come from a duplicated
  tail far below: `if (c) { a = 1; n++; return; } n++; b++;` as
  `if (c) a = 1; else b++; n++;` fixed every register of
  StageObject_QueueTimedEventDraw.
- A switch without `default` whose default path loads a pointer from a stack
  slot (`mov esi, [esp+8]`): the original leaves the pointer unset there and
  the per-case arrays are separate initialised locals
  (`char *region0[5] = { ... };`), SurfaceText_LoadRegionalStringTable.
- A small array copied from a global and then re-read from the stack slots
  (`movsx ecx, word ptr [esp+4]`) is `memcpy(rect, g_rect, sizeof(rect))`,
  not dword-cast copies (RallyData_EnterSelectedOptionPanel).
- An expression computed early and kept in a slot (`mov ecx, ebx; neg ecx;
  ... sub ecx, eax; mov [ebp-0xc], ecx` before a call) is its own statement
  before the call (`high = -low - high; r = rand();`), and it only matched
  together with the literal constants (StageTiming_RandomizeAndSortDriverTimeTuning).
  Likewise a call result homed in a slot before an unrelated FixDiv is
  `t = f(); FixMul(FixDiv(..), t)` (StageTiming_EstimateElapsedStageTime).
- `abs` before the signed-mod sequence (`neg` ahead of `and 0x800003ff;
  dec; or; inc`) is `FIX_ABS(x) % 1024`, not `x %= 1024; x = FIX_ABS(x)`
  (CarPart_UpdateVibrationAngle).
- `mov ecx, eax; and ecx, ebp; test cl, 0x1f` next to `and edx, 0x1f; test
  al, dl`: the second form's term was cast to BYTE
  (`bitMask & (BYTE)(field >> 5 & 0x1f)`), CGameInfo::ApplyStageOptionUnlockFlags.
- `push a; push 1; push 0x10000; jmp call` / `push 0; push 0; push 0` with
  one shared call: two calls of the same function in an if/else, not locals
  set per branch and one call (StageObject_SetupWeatherRamps). A call result
  the original compares as a 16-bit temporary (`mov di, ax`) came straight
  from the call inside the comparison; a `short` local gives `mov edi, eax`.
- `cmp al, 0xff` after a call with no jump following: an if/else on
  `f() == -1` whose two branches are identical; MSVC6 merges them and keeps
  the compare (StageObject_FormatAnimatedLapTime).

## Missing code

A function far from the original with more original instructions than ours
(`scripts/helper_hints.py`, or comparing instruction counts) may have lost
statements in decompilation: StageObject_TestHeadlightGlowsAgainstCarBox had
dropped `dir.y += 0x6666; FixVecScale(&dir, &dir, 0x60000);`. Read the
original disassembly and restore them; that fixes behaviour as well.
A missing brace is a related bug: a decompiled `if (c) x = ...; x -= 1;` may
have been one statement, so a store runs unconditionally where the original did
it only inside the clamp. Check unbraced `if` bodies when a store looks
over-eager (Sprite_FillRect: `h = (short)g_pGraphics->resX - y - 1;`).

zlib (Zlib*.cpp) is compiled as C (`/TC`, as in the original's Rich header),
except ZlibZutil.cpp, which needs a C++ static member and uses extern "C".

## Before committing a batch

    python3 scripts/build.py && python3 scripts/measure.py && python3 scripts/prepare_fastcmp.py

The full measure must not lose any exact function. Commit the updated
`CMR2PROGRESS/` with the source. Commit messages state the function and the score
change, e.g. `Sprite_FillRect byte-exact (24.8% -> exact): ...`.

## Rules

- Keep annotations, struct offsets, declaration order; do not rename while matching.
- Behaviour must stay identical; no inline asm, no `#pragma` tricks to fake bytes.
- A change that makes one function exact but breaks another in the TU is not progress.
- Floating point follows the original's x87: a float-to-integer conversion is
  `FTOI(type, x)` (FloatToInt.h), and an add, subtract, multiply, divide or
  `sqrt` of double type, or one with an integer operand converted to float, is
  `X87S_ADD/SUB/MUL/DIV`, `X87S_SQRT`, `X87S_FILD`/`X87S_LOAD` (X87Single.h):
  the game ran them at single precision once Direct3D existed. MSVC6 compiles
  both as the plain code. After writing new code, run OpenCMR2's
  `tools/ftoi_rewrite.py` and `tools/x87s_rewrite.py`; a second run finds nothing.
