# Code recovery round 1 — `GameInfo.cpp` (agent 1)

Files edited: `CMR2Decomp/GameInfo.cpp` only. No header change was needed, so
no other TU is affected by a layout/prototype edit.

Gate:

    $ python3 scripts/match.py GameInfo.cpp
    GameInfo.cpp: 388/424 exact (baseline 386)
      EXACT    0x4f4e50 SavedGames_GetRecord: 51.61% -> exact
      EXACT    0x4f4ef0 SavedGames_LoadRecords: 21.33% -> exact
      better   0x4f5190 SavedGames_WriteSessionImage: 46.27% -> 91.81%

No exact function was lost and no fuzzy score dropped anywhere in the TU.

## Result table

| addr | function | orig/ours before | orig/ours after | score before → after | fz before → after | statements restored |
| --- | --- | --- | --- | --- | --- | --- |
| 0x4f4ef0 | `SavedGames_LoadRecords` | 175 / 50 | 175 / 175 | 21.33 → **exact** | 32.00 → **100** | the append body (GetGenericFileBuffer → ReallocateLockedBuffer → `rep movsd 0x1fd` → AllocateLockedBuffer(0x100) → strcpy → count++ → FreeGenericFileBuffer) written at both call sites; `AddFile(first); while (FindNextFileA()) AddFile();`; helper made `inline` (the original has no such symbol) |
| 0x4f4e50 | `SavedGames_GetRecord` | 17 / 14 | 8 / 8 | 51.61 → **exact** | 51.61 → **100** | `return &g_pSavedGames[index];` (no range test in the original) |
| 0x4f5190 | `SavedGames_WriteSessionImage` | 279 / 257 | 298 / 288¹ | 46.27 → **91.81** | 63.81 → **94.88** | no `memset`; separate driver-entryFlag loop; driver array = three `RallyData_GetDriverEntryRecord(i)` calls; separate 16-byte tieBreak loop; player loop is a pointer-walking `do/while` that re-calls `GetConfiguredPlayerCount()`; five per-bitfield `playerSetup` copies; `image.playerCarSetups[i] = *RallyData_GetPlayerCarSetup(i)`; `sprintf(image.name, name)`; `index > -1` |
| 0x503010 | `OptionMenu_RevertRallyRecordGroup` | 345 / 326 | 345 / 326 | 71.24 → 71.24 | 91.51 → 91.51 | **blocked** (byte-flag locals, see below) |
| 0x50a3f0 | `OptionMenu_DrawClampedStageTime` | 213 / 203 | 213 / 203 | 88.46 → 88.46 | 91.35 → 91.35 | **blocked** (imul operand / duplicated y expression) |
| 0x4041e0 | `InRaceMenu_DrawCarSetupChoices` | 836 / 826 | 836 / 826 | 70.52 → 70.52 | 84.36 → 84.36 | **blocked** (one extra stack local + ebx/ebp swap; 9th `Sprite_Queue` argument hoisted) |
| 0x50ee50 | `OptionMenu_DrawThreeColourGradientStrips` | 255 / 245 | 255 / 245 | 63.20 → 63.20 | 78.40 → 78.40 | **blocked** (scheduler order of the c0/c1/d01/d12 setup) |

¹ `match.py` compares against `max(original size, our size)` bytes, so once our
function is *longer* than the original the "orig" column also counts the first
instructions of the next function (here `SavedGames_MakeUnusedFileName`). The
original body is 279 instructions; our 288 are the same code plus the two
behaviour checks kept below.

## 0x4f4ef0 `SavedGames_LoadRecords` — recovered, byte-exact

The 125-instruction gap was **the helper body being out of line**. The original
has no `?SavedGames_AddFile` symbol at all: the whole append body is emitted
twice, once for the first matching file and once inside the loop.

Evidence (original disassembly, `cmr2bin/CMR2.exe`):

* `0x4f4f69..0x4f4f78` — first copy: `push 1; push &find.cFileName; call 0x4aa220`
  (`CFileBuffer::GetGenericFileBuffer(name, TRUE)`), `test ebx,ebx; je <loop test>`.
* `0x4f4f82..0x4f5031` — `ReallocateLockedBuffer(g_pSavedGames, (count+1)*0x7f4)`
  (`mov ecx,0x1fd; rep movsd` = the 0x7f4-byte record assignment), the names
  reallocation, `AllocateLockedBuffer(0x100)`, the inlined `strcpy`
  (`repne scasb`/`rep movsd`), `inc [0x81b154]`, `call 0x4aade0`
  (`FreeGenericFileBuffer`).
* `0x4f5036..0x4f5046` — `FindNextFileA(hFind, &find)` then `je <FindClose>`.
* `0x4f504c..0x4f510e` — the *same* body again; `0x4f5113..0x4f5121`
  `FindNextFileA` and `jne 0x4f504c` (loop back).
* No call to `SavedGames_IsValidSessionImage` inside either copy; the body is
  `pRecord = GetGenericFileBuffer(); if (!pRecord) return; append; Free(...)`.

So the source is

    inline void SavedGames_AddFile(char *name) { ... }      // inlined at both sites
    ...
    SavedGames_AddFile(find.cFileName);
    while (FindNextFileA(hFind, &find) != 0)
        SavedGames_AddFile(find.cFileName);

which reproduces the duplicated body, the 0x34c frame, `hFind` in its
`[esp+4]` slot and the `ebp` register of the search handle. Before the change
our build also produced an unmapped symbol (`?SavedGames_AddFile@@YGXPAD@Z`);
it is gone now.

## 0x4f4e50 `SavedGames_GetRecord` — recovered, byte-exact

Original body (`0x4f4e50..0x4f4e66`) is only

    mov eax,[esp+4] ; ... index*0x7f4 ... ; lea eax,[g_pSavedGames + edx*4] ; ret 4

i.e. `&g_pSavedGames[index]` with **no** range test. The `index < 0 ||
index >= g_savedGameCount` guard (and the `NULL` return) was added later; the
only caller (`FrontendCar_ApplyPreviewSelection`) already guards with
`if (g_savedGameListCount > 0)`, so dropping the test does not change reachable
behaviour.

## 0x4f5190 `SavedGames_WriteSessionImage` — 46.27 % → 91.81 %

Recovered from the original, in the original's order:

| restored | evidence |
| --- | --- |
| no `memset(&image, 0, 0x7f4)` | function starts at `0x4f5195` with `call 0x408d80` (`RallyData_CopyDriverStageTimesToRecords`), then the four `options` bitfield writes at `0x81a888` (`0x4f519f..0x4f5203`); no `rep stosd` |
| separate `for (i = 0; i < GetConfiguredPlayerCount(); i++) drivers[i].entryFlag = RallyData_GetDriverAutomaticGearbox(i);` | `0x4f5208..0x4f523c`, mask `0xffffffbf` / `shl 6`, bound re-read from `0x405d70` at `0x4f5230` |
| driver array loop calls `RallyData_GetDriverEntryRecord(i)` **three times** (`car`, `seconds`, `time`) | `call 0x408d60` at `0x4f5248`, `0x4f525d`, `0x4f5278`, each followed by one masked merge (`&0x3f`, `&0x1fc0<<1`, `[+4]`) |
| tieBreak is its own 16-iteration loop | `0x4f528f..0x4f52a1` (`call 0x40cfe0`, byte store at `0x81b034 + i`) |
| player loop is `i = 0; if ((BYTE)GetConfiguredPlayerCount() > 0) { p… = table; do { … } while (i < (BYTE)GetConfiguredPlayerCount()); }` with the four destination pointers advanced by 4 / 0xc / 0x148 / 7 | `0x4f52b2..0x4f52ca` load the four bases (`0x81a90c`, `0x81a91c`, `0x81a94c`, `0x81ae6c`), `0x4f538e add ebx,4`, `0x4f53a7 add ecx,0xc`, `0x4f537f add edi,0x148`, `0x4f5385 add eax,7`; bound re-read at `0x4f53ae` |
| `playerSetup` is copied **per bitfield**, six `RallyData_GetDriverCategoryProfile` calls per player | five masked read-modify-writes of `[ebx]` from `[eax+0x5c]` at `0x4f52d0..0x4f5339` (masks `0x300`, `0x38`, `0x1c00`, `0xc0`, `7`) plus the identifier copy at `0x4f533b` |
| `image.playerCarSetups` is a struct assignment, not `memcpy` | `0x4f537b..0x4f53a0` copies a dword + word + byte (7 bytes) from `RallyData_GetPlayerCarSetup` |
| `sprintf(image.name, name)` and no `name[sizeof-1] = 0` | `0x4f5473 push eax` (the `name` argument, reloaded from `[esp+0x24]`), `push 0x81a868`, `call sprintf`, `add esp,8` — two arguments only |
| overwrite branch is only `index > -1` | `0x4f548d..0x4f5494`: `mov edx,[esp+0x18]; cmp edx,-1; jle <return 0>` (no upper bound) |

Kept on purpose (deliberate behaviour fixes, asserted by
`tests/differential_saved_game.py`):

* the `GetConfiguredPlayerCount() < 1 || > 4` guard at the top
  (`for players in (0, 5, 15): … assert eax & 255 == 0 and written is None`);
* `WriteFileToDisk(...) == 1` as the return value
  (`for result in (0, 2): … assert eax & 255 == 0`). The original simply
  `call`s the writer and returns the constant 1 (`0x4f5501 mov al,1`).

Those two checks are the whole remaining gap (≈11 instructions).

Removed because the original has no such code and the guard above already
covers the case: `SavedGames_IsValidSessionImage(&image, …)` before the write,
the `memset`, the `name` truncation and the `_snprintf` (`__snprintf` and the
`"%s"` literal were unmapped symbols in our build).

## Blocked / examined without improvement

### 0x503010 `OptionMenu_RevertRallyRecordGroup` (71.24 %, fz 91.51, unchanged)

Real size 333i vs our 326i (the worklist's 345 counts trailing padding plus the
next function). The seven missing instructions are the three `case 6` flags and
their store scheduling; there is no missing statement:

* the original keeps `changed` in `bl` (`xor bl,bl` before the `0x119` tests,
  `mov bl,1` at `0x503245` and `0x50325f`) and `any`/`has104` as **byte**
  locals at `[esp+0x10]` / `[esp+0x14]` (`mov byte ptr [esp+0x10],cl`,
  `mov byte ptr [esp+0x14],1`);
* declaring them `BYTE` (or `bool`) in our source does produce byte stores but
  MSVC6 places them in different slots (`[esp+0xb]`, `[esp+0xf]`) and the
  whole block shifts: fz drops 91.51 → 88.79, so it was reverted;
* the `impacts.links[i]` reset is the same statement set, scheduled differently
  (the original moves `intensity[8] = 0` after the `push esi` that starts
  `OptionMenu_GetSlotSelector(slot)`; ours does not).

### 0x50a3f0 `OptionMenu_DrawClampedStageTime` (88.46 %, fz 91.35, unchanged)

No missing statement; 4 instructions of scheduling:

* `mov ecx,[0x5293a0]; imul ecx,[edi]` (original, `0x50a44a` / `0x50a4d1`) vs
  `mov ecx,[edi]; imul ecx,[0x5293a0]` (ours). Swapping the source operands of
  `g_optionLayoutXScale * (int)g_pGraphics->resX` does **not** change our
  codegen, and the exact neighbour `OptionMenu_DrawRightColumn` uses the same
  expression text and does produce the original's order — so the difference is
  not the expression spelling.
* the last two `OptionMenu_DrawTransitionTextShortCoords` calls: the original
  evaluates the shared `resY * 0x90 / 0x1e0` **inside each branch**
  (`0x50a621..0x50a63b`, `0x50a64f..0x50a669`) and cross-jumps only the tail;
  our compiler hoists the expression (one `mov`, plus one `jmp`), so this is a
  CSE/branch-duplication difference.

### 0x4041e0 `InRaceMenu_DrawCarSetupChoices` (70.52 %, fz 84.36, unchanged)

One extra stack local (frame 0x20 vs 0x1c, `rect` at `[esp+0x20]` instead of
`[esp+0x1c]`) and ebx/ebp take each other's roles from the first instruction
(`push ebp; xor ebp,ebp` vs `push ebx; xor ebx,ebx`); `scripts/slots.py` maps
almost every slot with a 4-byte shift. That regallocates the whole 826-instruction
body, so only the tail is discussed:

* the call *is* 9-argument (`Sprite_Queue`'s epilogue is `ret 0x24`), but the
  original pushes the 9th argument (`push 8`, `0x404a7d`) **before** the
  arrow-texture if/else and pushes the colour address as an immediate
  (`push 0x516074` / `push 0x516078` at `0x404afe` / `0x404b18`); ours loads it
  into `ecx` and pushes `ecx` inside the merged tail (`mov ecx,imm; push ecx`).
* the two 20-instruction `lea`/`imul` blocks that `difflib` reports as deleted
  are present in our code at another offset (the same `MENU_ITEM_Y` divisions
  re-ordered), not missing code.

### 0x50ee50 `OptionMenu_DrawThreeColourGradientStrips` (63.20 %, fz 78.40, unchanged)

The frame and the loop body match (`sub esp,0x60`; 240 instructions in a
byte-length-matched window, 245 ours), but the difference is the load/computation
schedule of the colour vectors: the
original loads `pColours` in the order 1, 9, 2, 4, 5, 10, 6, 0, 8
(`0x50ee7c..0x50eec5`) while ours starts from index 6 (`mov bl,[eax+6]`), and
ours spills `i` into the dead `pColours` argument slot (`[ebp+0x14]`, compared
from memory before the loop-back) where the original tests `esi`. No missing
statement found; ours is 5 instructions longer.

## Behaviour restored to the original (needs the lead's decision)

Commit `a8de5cf` ("Fix saved-game session serialization and reject invalid
images") added validation to this path and changed the instruction stream on
purpose. Recovering the original body removes it from this TU:

* `SavedGames_AddFile` no longer calls `SavedGames_IsValidSessionImage`
  (the original has no such call: the two inlined bodies go straight from
  `GetGenericFileBuffer` to the append).
* `SavedGames_WriteSessionImage` no longer calls it either (redundant with the
  kept player-count guard).
* `SavedGames_GetRecord` no longer bounds-checks.

Consequence: **`SavedGames_IsValidSessionImage` now has no caller at all**
(agent 5 removed the `FrontendScreens.cpp` call in the same round). The helper
in `SavedGame.cpp` is dead code, and the assertions in
`tests/differential_saved_game.py` that expect `0x4fb400` to reject an invalid
image no longer hold. If the behaviour fix is to be kept, the cheapest place
that costs no matching in this TU is the *apply* path (`0x4fb400`), not the
listing/save path; otherwise delete the helper and update the test.

The two checks that are still required by that test and therefore kept in
`0x4f5190` are the player-count guard and the write-result test.

## Notes for the worklist

* `gap` for `0x503010`, `0x4041e0` and `0x50ee50` in `worklist.tsv` counts the
  function's alignment padding and the first instructions of the next function;
  the real gaps are 7, 10 and 10 instructions for a byte-length-matched window.
* `0x4f4ef0` and `0x4f4e50` were listed as `unresolved`; both now resolve
  because `SavedGames_AddFile` no longer exists as a separate symbol and the
  annotation of `SavedGames_GetRecord` points at real code again.
* Also examined, no change: `0x5004c0 CGameInfo::IsOptionMenuTimeoutPulseOn`
  (90.91 %, fz 96.97). The original has one extra `and eax,0xff` between
  `not al` and `and eax,1` (`0x5004e6`); the four source spellings tried
  (`(unsigned char)~x & 1`, `~(unsigned char)x & 1`, `(~x & 0xff) & 1`, a
  byte local) all fold the mask away, so it was left as it was.
