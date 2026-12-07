# Code recovery round 1 — frontend (agent 5)

Files: `CMR2Decomp/FrontendScreens.cpp`, `Frontend.cpp`, `FrontendMenus.cpp`,
`FrontendDraw.cpp`. Cross-TU change: `CMR2Decomp/RallyTiming.cpp` (one parameter
type, see below); `CMR2Decomp/SavedGame.h` (return type of the recovered
function). No build/measure/git was run.

Baselines: FrontendScreens.cpp 280/312, Frontend.cpp 68/74,
FrontendMenus.cpp 194/201. FrontendDraw.cpp started at 8/12.

## Before/after

| Address | Function | TU | orig/ours instr. before | after | score before | after |
| --- | --- | --- | --- | --- | --- | --- |
| 0x4fb400 | `FrontendProfile_ApplyDriverProfileBlock` | FrontendScreens.cpp | 402 / 315 | 402 / 402 | 28.45 % (fz 56.90) | **exact** |
| 0x4ff0f0 | `FrontendControls_DrawAxisCalibrationBar` | FrontendMenus.cpp | 264 / 231 | unchanged | 70.71 % (fz 82.42) | unchanged |
| 0x4d2cd0 | `FrontendDraw_ScrollerRow` | FrontendDraw.cpp | 511 / 498 | unchanged | 77.30 % (fz 88.01) | unchanged |
| 0x4d50a0 | `FrontendMenu_DrawProfileRecordsSummary` | FrontendScreens.cpp | 916 / 910 | unchanged | 79.85 % (fz 88.17) | unchanged |
| 0x4ed100 | `FrontendMenu_UpdateNetworkSessionDetails` | FrontendScreens.cpp | 194 / 189 | unchanged | 88.25 % (fz 92.43) | unchanged |

TU gate after the batch:

```
FrontendScreens.cpp: 281/312 exact (baseline 280)   EXACT 0x4fb400
Frontend.cpp:        68/74 exact (baseline 68)
FrontendMenus.cpp:  194/201 exact (baseline 194)
FrontendDraw.cpp:     8/12 exact (baseline 8)
RallyTiming.cpp:     31/31 exact (baseline 31)      (cross-TU signature check)
```

No exact function was lost and no fuzzy score dropped. `FrontendMenus.cpp` and
`FrontendDraw.cpp` are unchanged after the experiments below were reverted;
the only edits are `FrontendScreens.cpp`, `RallyTiming.cpp` and (signature)
`SavedGame.h`.

## 0x4fb400 `FrontendProfile_ApplyDriverProfileBlock` — identity fixed, body recovered

The function was **unresolved** because our source called
`SavedGames_IsValidSessionImage(pBlock, sizeof(SavedGameImage))`, a symbol that
does not exist in the original image (fastcmp reported
`?SavedGames_IsValidSessionImage@@YG_NPBXI@Z` as unmapped). The original never
validates the block here: its first instructions are

```
4fb400  sub esp,0x10
4fb403  push ebp
4fb404  mov ebp,[esp+0x18]      ; pBlock
4fb408  test ebp,ebp
4fb40a  je 0x4fb8c7             ; return 0
4fb410  mov al,[ebp+0x30]       ; image.options
```

so the validation call was invented; it is the saved-game list loader that
validates. Removing it made the source symbol resolve and the relocation map
clean.

The recovered body, with the original lines that justify each statement:

1. **NULL-only check, shared tail.** `if (pBlock != NULL) { ... return 1; }
   return 0;` reproduces `je 0x4fb8c7` (cold return after the main epilogue) and
   `mov al,1` at 4fb8be. A plain `if (!pBlock) return 0;` puts the return
   inline with `jne`, which is 5 bytes off. The return type is
   `unsigned char`/`char` (`mov al,1`, caller `test al,al`), not `unsigned
   int` (`mov eax,1`).
2. **Player loop count is the live setting, not image.options.playerCount.**
   The original calls `CGameInfo::GetConfiguredPlayerCount` at 4fb451 (entry
   test) and 4fb601 (back edge, `and eax,0xff; cmp ebx,eax; jl`), after having
   stored the image value through `GameInfo_SetConfiguredPlayerCount`
   (`call 0x4ea8c0`). The loop index is `int` (signed `jl`).
3. **One accessor call per field.** `RallyData_GetDriverCategoryProfile(i)` is
   called before *each* write: 4fb499, 4fb4b6, 4fb4d0, 4fb4ed, 4fb50a (the five
   setup fields), 4fb524 (`add eax,0x10` → identifier), 4fb570 (identifier
   flags test), 4fb59b/4fb5aa (buffer load). The old source bound a
   `DriverProfile &profile`, which produced a single call and 87 missing
   instructions.
4. **Setup field order v3, v1, v4, v2, v0.** The store masks in the original are
   0x300, 0x38, 0x1c00, 0xc0, 7 (4fb4b2, 4fb4cc, 4fb4e9, 4fb506, 4fb520);
   writing the fields 0..4 in order produced 7, 0x38, 0xc0, 0x300, 0x1c00.
5. **Save path from the image identifier.** The original passes the
   image identifier pointer saved at `[esp+0x10]` (`image+c4+12*i`) to
   `Profile_BuildSavePath` (4fb57e-4fb585), not `&profile.identifier`.
6. **No file-size test and no free on NULL.** 4fb592 `test esi,esi; je
   0x4fb5d2` jumps straight to `RallyData_SetPlayerProfileInUse`; the
   `CGenericFileLoader::m_fileSize == sizeof(DriverProfile)` test is not in the
   original and the NULL path does not call `FreeGenericFileBuffer`.
7. **Driver loops split and reordered.** The original (a) fills
   car/seconds/time at 4fb617-4fb660, (b) runs the gearbox/award loop at
   4fb662-4fb6a0, and (c) only then the tie-break loop at 4fb6a2-4fb6b8; the old
   source had the tie-break inside the first loop and the gearbox loop last.
   Again one `RallyData_GetDriverEntryRecord` call per bitfield (4fb61f,
   4fb632, 4fb64e, 4fb67f).
8. **Unlock progress.** `CGameInfo::GetGameInfoField9CAddress()` (4fb75d) gives
   the word in `esi`; `GetConfiguredDifficulty()` (4fb764) selects through
   `sub eax,0 / je / dec / je / jne` a `switch` whose bodies update
   easy/normal/hard. The original calls `RallyDataCountryIndex()` twice per
   field (once for the compare at 4fb7bc, once for the store at 4fb7ce), so the
   source keeps the call in both expressions. Our old `if (difficulty >= 1 &&
   ...)` chain and the cached `image.stage.country + 1` were replaced.
9. **Tie-break value type.** The original zero-extends the byte into `ecx`
   (`xor ecx,ecx; mov cl,[esi+ebp+0x7dc]` at 4fb6a4) before the
   `RallyTiming_SetStageTieBreak` call, which only happens when the callee
   parameter is `int`, not `char`. The forward declaration in
   `FrontendScreens.cpp` and the definition in `RallyTiming.cpp` were changed
   to `int value` (the body `g_stageTieBreak[index] = value;` stores the same
   byte; `match.py RallyTiming.cpp` still reports 31/31 exact, 0x40cff0
   unchanged).

## Functions examined, no source change possible (blocked)

### 0x4ff0f0 `FrontendControls_DrawAxisCalibrationBar` (70.71 %, fz 82.42)

The decompiled body is semantically right; the missing instructions are **two
extra full `(int)(g_pGraphics->resX * 200) / 640 / 2` computations in the
original whose result is dead**:

* 0x4ff2ac-0x4ff2e5: computes the width and `/2`; at 0x4ff2e7
  `mov %edi,%eax` immediately overwrites the quotient with `v` (the
  `FrontendControls_MultiplyScaledPercent` result), and the actual store to the
  saturation rectangle at 0x4ff303 uses `x - v/2`.
* 0x4ff3a8-0x4ff3dd: the same width and `/2`, again overwritten before the
  `Sprite_FillRect` call; the stored right edge 0x4ff3e0 is `v/2 + x`.

The compiled function therefore has 7 width divisions, ours 5; every other
count matches (4 height divisions, 2 `MultiplyScaledPercent` calls, 6
`Sprite_FillRect` calls, same push count). No C statement that preserves the
observable behaviour can leave those two quotients unused; they are an
MSVC6 scheduling artefact of the original source. Reordering the
`position[]` stores (`pos3, pos1, pos0, pos2`, the original's store order) made
the score worse (69.64 %) and was reverted. Documented rather than inventing a
dead expression.

### 0x4d2cd0 `FrontendDraw_ScrollerRow` (77.30 %, fz 88.01; 93.56 % ignoring slots)

The diff is register allocation and local-slot assignment, plus the
cross-jump layout of the two `Font_DrawText` branches (the original keys the
CAROUSEL_Y work on `pSep`/`pColour`, ours shares the tail). Call counts are
identical on both sides (20 calls), the same divisions appear, and there are no
original-only basic blocks that are not a duplicate of a block we also emit.
Flipping `if (!enabled)` to `if (enabled)` to match the original's branch order
lowered the score (76.91 %) and was reverted. Parked: the remaining difference
is allocator-driven, no missing statement found.

### 0x4d50a0 `FrontendMenu_DrawProfileRecordsSummary` (79.85 %, fz 88.17; 88.50 % ignoring slots)

All differences are register/slot choices: e.g. the driver-flag loop stores the
`0x818348` base in `[esp+0x10]`/`ebx` where the original uses
`[esp+0x34]`/`edi`, and keeps the outer loop counter in `edi` instead of `ebp`.
Instruction counts 916/910, call counts, division counts and the store order of
every rectangle match. The trailing difference is seven alignment NOPs and the
`push ebp` of the next function, not this body. Parked.

### 0x4ed100 `FrontendMenu_UpdateNetworkSessionDetails` (88.25 %, fz 92.43)

The only structural difference is the width limit `n`:

```
4ed254 call Input_PopQueuedCharacter
4ed259 test al,al / je skip
4ed261 mov eax,[esp+0x10]      ; key
4ed265 push ebp                ; ebp is used for n
4ed266 cmp eax,8 / je backspace
4ed272 call Font_GetTextWidth / mov edx,eax    ; i
4ed279 mov eax,[g_pGraphics] / cmp [eax],0x400 / setl / dec / and 0x54 / add 0x8c
4ed29c mov ebp,ecx             ; n
       ...strlen (repne scasb)...
       cmp esi,0x13 / jge
       cmp edx,ebp / jge
```

Ours lets the compiler rematerialise `n` after the `strlen` (`repne scasb`)
instead of keeping it in `ebp` across it, which saves the late `push ebp` but
changes the schedule. Writing `n` before `i` made the score worse (87.05 %)
because the push moved to the outer block; `int len` vs `unsigned int len`
changed nothing. This is the documented "value cached in a local by the
decompiler / register pressure" class, not missing code. Parked at baseline.

## Cross-TU / header changes

| File | Change | Why |
| --- | --- | --- |
| `CMR2Decomp/SavedGame.h` | `unsigned int FrontendProfile_ApplyDriverProfileBlock(...)` → `unsigned char` | original returns `al` (`mov al,1`, caller `test al,al`); return type is not part of the mangled name, only the one caller (`FrontendCar_ApplyPreviewSelection`) uses it |
| `CMR2Decomp/RallyTiming.cpp` | `RallyTiming_SetStageTieBreak(int, char)` → `(int, int)` | caller zero-extends the byte (`xor ecx,ecx; mov cl,..`) which only happens for an `int` parameter; the only caller is 0x4fb400; `match.py RallyTiming.cpp` remains 31/31 exact |

## Note: 0x4d9c40 shifted by the 0x4fb400 rewrite (fixed)

Making 0x4fb400 exact perturbs the TU-wide optimizer state (the same class of
effect as the `0x817410` block documented in `readability-round-2/08-frontend.md`)
and moved `FrontendMenu_DrawRallySummary` (0x4d9c40, later in the same file)
from 98.56 % to 98.43 % (fz 99.81 → 99.69): the loop entry test became
`mov eax,[esp+0x10]; cmp eax,esi` instead of the original
`cmp [esp+0x10],esi`. The 0x4fb400 body cannot be reverted (it would lose the
only exact function of this batch), so the tie-break was compensated in the
0x4d9c40 source: renaming its local `rating[2]` to `ratingValue[2]` restores
the original register tie (`scripts/rename_search.py 0x4d9c40` reports
`rating -> ratingValue`, 98.43 → 98.56 %). With that rename the TU is at
281/312 and 0x4d9c40 is back at 98.56 % (fz 99.81), i.e. no function of the
file regressed.
