# Round 2, agent 3: game menus and `GameInfo.cpp`

Files: `CMR2Decomp/GameMenus.cpp`, `GameInfo.cpp`, `Game.cpp` (exclusive).
No header change, no other TU touched.

Gate (identical before and after the round apart from the one improvement):

```
$ python3 scripts/match.py GameMenus.cpp GameInfo.cpp Game.cpp
GameMenus.cpp: 66/73 exact (baseline 66)
GameInfo.cpp: 388/424 exact (baseline 388)
  better   0x503010 OptionMenu_RevertRallyRecordGroup: 71.24% -> 78.03%
Game.cpp:     146/150 exact (baseline 146)
```

## Result table

| addr | function | orig/ours before | orig/ours after | score | fz | outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 0x503010 | `OptionMenu_RevertRallyRecordGroup` | 345 / 326 | 345 / 324 | 71.24 -> **78.03** | 91.51 -> **92.08** | **improved**: `changed` is a byte local (kept in `bl`), the other two stay `int` |
| 0x44bcd0 | `GameMenu_DrawSplitTimes` | 1426 / 1377 | unchanged | 74.92 | 91.05 | ghost block restored gives 1428 / 71.60 / 91.63: still swaps ebx/ebp, reverted |
| 0x41b060 | `CGame::UpdateInRaceCallbackMachine` | 202 / 192 | unchanged | 78.68 | 91.88 | probe shapes all compile to the same 192 instructions or worse |
| 0x50ee50 | `OptionMenu_DrawThreeColourGradientStrips` | 255 / 245 | unchanged | 63.20 | 78.40 | real gap 715 B / 255 i vs ours 678 B / 245 i; difference is the original's extra memory reloads (allocation), no missing statement |
| 0x4041e0 | `InRaceMenu_DrawCarSetupChoices` | 836 / 826 | unchanged | 70.52 | 84.36 (slots 56.92) | `i`/`pItem` and the early `push edi` come from the allocator; reorderings and `rename_search` do not move them |
| 0x50a3f0 | `OptionMenu_DrawClampedStageTime` | 213 / 203 | unchanged | 88.46 | 91.35 | the `imul` operand order is canonicalised and the duplicated y expression cannot be forced |

## 0x503010 `OptionMenu_RevertRallyRecordGroup` — recovered (+3.44 fz)

Change (one line, `case 6`):

```diff
             int any = 0;
-            int changed = 0;
+            BYTE changed = 0;
             int has104 = 0;
```

Evidence (original, `cmr2bin/CMR2.exe`): `case 6` (0x5031b0) starts

```
mov dl,[eax+0x119] ; push ebx ; xor ecx,ecx ; xor bl,bl
cmp dl,cl ; mov byte [esp+0x10],cl ; mov byte [esp+0x14],cl ; jne ...
...
mov bl,1                       ; changed = 1   (0x503245, 0x50325f)
...
cmp byte [esp+0x10],cl         ; any
jne L
cmp bl,cl                      ; changed
jne L
cmp byte [esp+0x14],cl         ; has104
je skip
```

so the three flags are **bytes**: `changed` lives in `bl` (`xor bl,bl` / `mov bl,1` /
`cmp bl,cl`) and `any` / `has104` sit in the two dead parameter slots
`[esp+0x10]` (the `slot` argument) and `[esp+0x14]` (the `group` argument), with no
local frame. Only one of the three wins a register and the compiler's choice is
the type: with `int changed` the variable is a dword in `ebp`
(`xor ebp,ebp` / `mov ebp,1`), which also steals `ebp` from the two
`lineGrounded` / `partHidden` pointer-walk counters and forces an early
`push ebp`, shifting every slot by four.

Declaring it `BYTE` produces exactly the original's `bl` allocation and the
second loop's counter/pointer registers:

```
ours (after)                                   original
xor bl,bl                                      xor bl,bl
mov byte [esp+0x14],cl  (has104)               mov byte [esp+0x14],cl
mov byte [esp+0x10],cl  (any)                  mov byte [esp+0x10],cl
...
push ebp ; lea edi,[eax+0x13c] ; mov ebp,3     push ebp ; lea edi,[eax+0x13c] ; mov ebp,3
```

What is left (`fz` 92.08) is register-only: the second pointer-walk uses
`edx`/`edi`/`ebp` in our build where the original uses `edi`/`ebp`/`edx`, the
`has104` test is `cmp byte [eax+0x104],cl` instead of `mov dl,...; cmp dl,cl`,
the zero constant of the 20-iteration `links[]` loop is `ecx` instead of
`edx` (`xor edx,edx` before the byte stores), and `case 3`/`case 5` schedule the
`push esi` of `OptionMenu_GetSlotSelector` before the fourth `intensity[] = 0`
store instead of after it. `rename_search.py 0x503010` finds no rename that
moves any of them.

### Reverted experiments on 0x503010

| variant | score / fz |
| --- | --- |
| `int any, int changed, int has104` (baseline) | 71.24 / 91.51 |
| all three `BYTE` (or `char`, or `bool`) | 69.32 / 88.79 — the third byte local needs a frame (`push ecx`) and `changed` moves to memory |
| `BYTE any, int changed, BYTE has104` | 71.75 / 91.48 — the two bytes land in the right parameter slots but `changed` takes `ebx` (dword) and `push ebx` moves to the case entry |
| declarations moved to function scope | identical in every case (allocation is lexical) |
| `if (any || changed || has104)` instead of `!= 0` | identical |
| `(BYTE)any` / `(BYTE)has104` casts in the test | back to 69.32 |

## 0x44bcd0 `GameMenu_DrawSplitTimes` — still blocked

Round 1's ghost-total patch (a second `sprintf` + `Font_DrawText` in the
`isGhost` branch, `continue` instead of `goto draw_total`) reproduces again
exactly as reported: ours 1428 i, score 71.60, fz 91.63, stack 93.23.

The two blocks agree instruction-for-instruction; the whole loss is that the
allocator exchanges the two callee-saved roles:

```
unpatched  push ebx,push ebp,push esi,push edi ; header=ebx, split=ebp   (original)
patched    push ebp,push esi,push edi          ; split=ebx, header=ebp   (0x44c557 imul edx,ebx,
                                                                          0x44c567 mov eax,ebp)
```

The second use of each variable in the new block does not change their order:
with `int split`/`int header` the allocator's weight comparison tips to
`split`, and both are still register-resident (no spill), so the drop is purely
the ~47 instructions that name the other register. Tried and reverted, all
identical to the round-1 result:

* `continue` vs the equivalent `if (isGhost) draw; else { valid; draw; }`;
* `header = 0; yAdjust = 0;` swapped, and `yAdjust = header = 0;`;
* removing the decompiler's `base` local (the original recomputes
  `GetConfiguredGameMode() == 4 ? resY*0xe6 : resY*0x91` at every use,
  `0x44bfe9`, `0x44c04e`, ...): 71.29 / 90.71 without the ghost block and worse
  with it;
* `rename_search.py 0x44bcd0 --limit 4` on the patched build: no rename helps;
* moving `i = 0` / `pItem = pMenu->items` (in 0x4041e0, see below) had no
  effect either.

Left as HEAD (74.92 / 91.05): the ghost block is real but the register pairing
cannot be steered from the source with any shape probed, and 74.92 -> 71.60 is
too large an exact-text loss for +0.58 fz.

## 0x41b060 `CGame::UpdateInRaceCallbackMachine` — no shape found

All four cases are present. The 10-instruction gap is that the original keeps
three copies of the second `RallyData_GetUsableRecordCategory` test + tail
(`0x41b141` case 0, `0x41b187` case 1 with case 2 jumping into it, `0x41b1e5`
case 3) and *two* `level = 2` bodies:

```
0x41b14e mov byte [esp+0x14],2 ; jmp 0x41b231   (case 0's second-call fallthrough)
0x41b190 mov byte [esp+0x14],2 ; jmp 0x41b231   (shared by the four first-call successes
                                                 and case 1's second call)
```

Case 3's second call even flips polarity (`jne 0x41b190`) because the shared body
is behind it. Our build merges all four second calls into `0x41b141` and keeps a
single body.

Probes:

| shape | result |
| --- | --- |
| `if (A != -1) level = 2; else if (B != -1) level = 2; else goto fail; goto state1;` per case | 204 / 200 i, 76.73 / 87.62 — each case gets its own two bodies inline, no cross-jump |
| nested `if (A == -1) { if (B == -1) goto fail; } level = 2; goto state1;` | identical 192 i, 78.68 / 91.88 (flattened back to the `&&` form) |
| positive `!= -1 ||` spelling (round 1) | identical 192 i |

The partial cross-jump of the original (case 0's fall-through body kept, the
other three shared) could not be reproduced; left as HEAD.

## 0x50ee50 `OptionMenu_DrawThreeColourGradientStrips` — no missing statement

Corrected sizes: original 715 bytes / 255 instructions, ours 678 bytes /
245 instructions, so this one *is* 10 instructions short. The normalised
multiset diff is nevertheless pure load/store form:

```
orig 33  ours 28   mov R, dword ptr [R - C]
orig  6  ours  5   mov R, dword ptr [R + C]
orig  2  ours  1   add R, C
orig 18  ours 17   shl R, C
orig 14  ours 13   xor R, R
ours  4  orig  0   imul R, dword ptr [C]     (the resX/scale imul operand order)
ours  4  orig  0   mov R, dword ptr [R]
```

The extra original instructions are reloads of `c`/`c0`/`c1` from their stack
slots around the inline-asm `FixVecScale` helpers (`0x50efe6..0x50f002`
reloads `[ebp-0x30]`, `[ebp-0x60]`, `[ebp-0x5c]`, `[ebp-0x28]`, `[ebp-0x58]`
and even executes a dead `add ecx,ebx`), i.e. the original kept fewer values in
registers; our build keeps `c0.x` in `edi` and `t` in `esi` across the
iteration. `scripts/slots.py` shows the five `FixVector`s permuted among
`[ebp-0x60]..[ebp-0x2c]` (c0/c1/d01/d12/c in declaration order in the original,
shifted by 4 in ours).

Tried and reverted: swapping `n = count & 0xff` / `half = ...` to after the
`d12` assignments (78.00), `c0.y,c0.z,c0.x` assignment order (identical code),
aggregate initialisers (compile error / 48.00), `if (i <= half)` with the two
bodies exchanged (64.00). The setup schedule is insensitive to statement order:
MSVC re-schedules the nine `pColours[i] << 16` chains identically. Left as HEAD.

## 0x4041e0 `InRaceMenu_DrawCarSetupChoices` — allocator cascade

The original's prologue is `sub esp,0x1c; ...; push ebp; xor ebp,ebp` and only
`push ebx/push esi/push edi` after the `pMenu->itemCount > 0` test
(`0x404285`). Ours pushes `ebx` and `edi` before the `rect[]` stores because the
compiler keeps `g_pGraphics` in `edi` across the `rect[0]` computation; that
shifts `rect[]` from `[esp+0x1c]` to `[esp+0x20]`, which is what the 56.92
stack-slot score is measuring. The paired registers are swapped the whole way:
original `ebp = i`, `ebx = pItem` (`lea ebx,[eax+0x1e]`); ours `ebx = i`,
`ebp = pItem` (`lea ebp,[eax+0x1e]`). The remaining instruction-count delta is
the original's reload of `g_pGraphics` (`mov ecx,[0x520b74]` three times) where
ours caches it.

Tried and reverted: `pItem = pMenu->items;` moved before `i = 0;` and outside
the `if`, both identical; `rename_search.py 0x4041e0 --limit 12` (85 candidates)
finds no rename help. Left as HEAD.

## 0x50a3f0 `OptionMenu_DrawClampedStageTime` — canonicalised

Two differences, both outside source control:

1. `imul` operand order. Original: `mov ecx,[0x5293a0]; imul ecx,[edi]` (loads
   the scale, multiplies by `resX`). Ours: `mov ecx,[edi]; imul ecx,[0x5293a0]`
   at all four sites. The exact neighbour `OptionMenu_DrawRightColumn`
   (0x50a680) has the same expression and *does* produce the original order, so
   it is context (which register holds the base pointer / the value numbers),
   not spelling. Reverted probes that leave the generated code unchanged:
   `(int)g_pGraphics->resX * g_optionLayoutXScale`,
   `g_pGraphics->resX * g_optionLayoutXScale`, `(long)` cast. `unsigned` casts
   change the division and drop to 82.89 / 85.78.
2. The last `if/else` pair: the original evaluates
   `(int)(resY * 0x90) / 0x1e0` inside each branch (`0x50a621` and `0x50a64f`)
   and cross-jumps only `push edx; push esi; ...; call`; ours hoists the common
   expression above the branch. Block-scoped `int y = ...;` in each branch, and
   the cast/parenthesis spellings, all fold back to the single hoisted copy.

The `sprintf` argument block also differs only in registers (`mov edi,eax` vs
`mov esi,eax` and the `add edx,...` order). Left as HEAD (88.46 / 91.35).

## Summary

* One function improved: `0x503010 OptionMenu_RevertRallyRecordGroup`
  71.24% / 91.51 -> **78.03% / 92.08** (one declaration, `BYTE changed`), with the
  byte-in-`bl` allocation matching the original's `xor bl,bl` / `mov bl,1` /
  `cmp bl,cl` and the two dead parameter slots reused for `any` / `has104`.
* The other five are allocator/scheduler differences, not missing statements;
  for each one the probes and their measurements are listed above so round 3
  does not repeat them.
* `0x44bcd0`'s ghost total is real (ours 1428 i, fz 91.63) but the ebx/ebp
  pairing cannot be steered; left at HEAD, 71.60 -> not applied.
* `GameMenus.cpp` and `Game.cpp` are bit-identical to HEAD; only
  `GameInfo.cpp` changed (one declaration in `case 6`).
