# Code recovery round 2 — frontend (agent 5)

Files: `CMR2Decomp/FrontendMenus.cpp` (only file edited). `FrontendDraw.cpp`,
`FrontendScreens.cpp` and `Frontend.cpp` are byte-identical to their state at
the start of the round (they were edited during experiments and restored).
No cross-TU change, no header change, no build/measure/git write.

Targets: `docs/structure-recovery/code-recovery-round-1/worklist-true.tsv`
0x4ff0f0 (+33) and 0x4d2cd0 (+13).

## Before/after

| Address | Function | TU | orig/ours instr. before | after | score before | after | fz before | after | slots before | after |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0x4ff0f0 | `FrontendControls_DrawAxisCalibrationBar` | FrontendMenus.cpp | 264 / 231 | **264 / 262** | 70.71 % | **80.61 %** | 82.42 | **93.54** | 86.87 | **93.54** |
| 0x4d2cd0 | `FrontendDraw_ScrollerRow` | FrontendDraw.cpp | 511 / 498 | unchanged | 77.30 % | unchanged | 88.01 | unchanged | 93.56 | unchanged |

TU gate after the batch:

```
FrontendMenus.cpp:  194/201 exact (baseline 194)   BETTER 0x4ff0f0 70.71% -> 80.61%
FrontendDraw.cpp:     8/12  exact (baseline 8)     no change
FrontendScreens.cpp: 281/312 exact (baseline 281)  no change
Frontend.cpp:        68/74  exact (baseline 68)    no change
```

No exact function was lost and no other function of the four TUs changed score:
`match.py` reports the target as the only delta.

## 0x4ff0f0 `FrontendControls_DrawAxisCalibrationBar` — the two dead width divisions found

Round 1 measured 7 `(int)(g_pGraphics->resX * 200) / 640` divisions in the
original against 5 in our source and concluded that the two extra quotients
were "a scheduling artefact" with no C statement behind them. This round found
the source shape: **the original's two `saturation[0]` statements contain an
`int` half-bar term that cancels**, and MSVC6 removes the cancelling add/sub
but keeps the division it already expanded.

### Evidence: which source constructs leave an unused quotient

A standalone probe TU compiled with the same flags (`/O2 /Gz /MD /GX`) shows
that MSVC6 deletes every ordinary form of unused value completely — a dead
store to an array element, a `(void)` cast, an expression statement, and a
`short`/`int` local that is assigned then overwritten all compile to nothing
(the *whole* division disappears). Algebraically cancelling terms behave
differently:

| probe | source | code |
| --- | --- | --- |
| `x - a + a - (short)(v / 2)` with `a` a `short` cast | `x + (short)(W / 2) - (short)(W / 2) - (short)(v / 2)` | division **removed** (fully folded) |
| same with `int` terms | `x - W / 2 + W / 2 - (short)(v / 2)` | division **kept**, quotient dead |
| `short h = W / 2; x - h + h - ...` (variable) | | division **removed** (variable dead) |

So the artefact needs *two textual* `int` half-bar divisions whose `+`/`-`
uses cancel; a variable holding the half-bar or a `(short)` cast of it lets the
optimizer remove the division as well.

### The shape now in the source

```c
// The mark is centred on x. The original reaches x from the bar's left
// edge and half the bar, (x - half the bar) + half the bar; the two
// half-bar terms cancel, but MSVC6 still emits the first division (the
// original has 7 bar-width divisions here, 5 without the cancelling
// terms). See docs/structure-recovery/code-recovery-round-2/05-frontend.md
saturation[0] = x - (int)(g_pGraphics->resX * 200) / 640 / 2
                  + (int)(g_pGraphics->resX * 200) / 640 / 2 - (short)(v / 2);
...
saturation[0] = x - (int)(g_pGraphics->resX * 200) / 640 / 2
                  + (int)(g_pGraphics->resX * 200) / 640 / 2 + (short)(v / 2);
```

`x - W/2 + W/2` is exactly `x` (both terms are the same `int`, |W/2| < 100 so
no overflow), and `(short)(v / 2)` is kept from the previous source, so the
observable value and every store are unchanged. With it the two sequences round
1 identified as dead are emitted again:

```
orig 4ff2ac..4ff2e5                       ours (after)
mov eax,[0x520b74] / mov eax,[eax]        lea/shl/imul 0x66666667 ...
lea ecx,[eax+eax*4] / lea ecx,[ecx+ecx*4] sar eax,8 / mov ecx,eax / shr / add
shl ecx,3 / mov eax,0x66666667 / imul     cdq / sub eax,edx / sar eax,1   <- W/2, dead
mov eax,edx / sar eax,8 / mov ecx,eax     mov eax,<v>                      <- overwritten
shr ecx,0x1f / add eax,ecx                cdq / sub eax,edx / sar 1        <- v/2
mov cx,[deadzone[2]] / cdq / sub eax,edx  mov edx,<x> / sub edx,edi
mov [saturation[2]],cx / sar eax,1        mov [saturation[0]],dx
mov eax,<v>
```

The same happens at 0x4ff3a8..0x4ff3dd before the second saturation fill.

### The second half of the gap: store order of the rect elements

With only the cancelling terms the function reached 75.29 % (fz 87.45). The
rest of the gap was store order. The original's emitted order (deadzone
`[0],[2],[1],[3]`, saturation `[2],[1],[0],[3]`, position `[3],[1],[0],[2]`)
is not the source order — MSVC6 reorders these stores — so the source order has
to be recovered by sweeping. The natural ascending order is the one that
reproduces the original's interleaving:

```c
deadzone[0] = x - half;
deadzone[1] = ...;
deadzone[2] = 2;
deadzone[3] = ...;
...
v = FrontendControls_MultiplyScaledPercent(...);
deadzone[0] = half + x;          /* the update comes first, before saturation[] */
saturation[0] = ...;             /* 0, 1, 2, 3 ascending */
saturation[1] = deadzone[1];
saturation[2] = deadzone[2];
saturation[3] = deadzone[3];
position[0] = ...;               /* 0, 1, 2, 3 ascending */
position[1] = deadzone[1];
position[2] = deadzone[2];
position[3] = deadzone[3];
```

The order change is behaviour-preserving: each element is written once, the
only cross-statement reads are `saturation[1..3]`/`position[1..3]` from
`deadzone[1..3]` (which the `deadzone[0]` update does not touch), and the
deadzone rect is only filled after all of them. Sweeps (24 deadzone orders × 24
position orders, and 24 saturation orders with the deadzone update before/after)
put this order first on both metrics:

| store order | instr. | score | fz | slots |
| --- | --- | --- | --- | --- |
| saturation order swept, deadzone/position ascending, update last (23 orders) | 263 | 70.97–74.76 % | 91.84–93.36 | 91.8–94.88 |
| saturation order swept, deadzone/position ascending, update first | 262 | 73.52–80.61 % | 87.62–93.54 | 91.3–93.54 |
| deadzone × position orders swept (576) with the chosen saturation order/update | 260–262 | 64.5–80.61 % | 80.0–93.54 | 82.8–93.54 |
| **deadzone/saturation/position ascending, update first (chosen)** | **262** | **80.61 %** | **93.54** | **93.54** |

The instruction-shape multiset now differs only by register/slot noise. Against
the original, our 262 instructions are short by: two `mov r,[global]` loads and
one `mov r,[r]` (the original reloads `g_pGraphics` once more instead of keeping
it in a callee-saved register across the fills), two `mov r,r` (register
copies), and one `mov r,[r-N]`; our build instead has one extra spill store and
one extra spill load. That is exactly the two-instruction gap — no statement is
missing.

### What still differs (register allocation only)

* `x` is in `esi` on both sides. The original keeps `y` in `edi` and the
  deadzone half in `ebx`; our build loads `y` at function entry (right after
  `push edi`, before `push 1`) into `ebx` and therefore gives the half `edi`
  and `v / 2` `ebx`. The original loads `y` at its first use (4ff155).
* Slot assignment: our `position[]` lands six bytes higher (esp+0x36..0x3c vs
  esp+0x30..0x36) and `deadzone[0]`'s update lands in a different slot; the
  original also keeps one fewer spilled temporary.
* The two deadzone/saturation fills at the end are interleaved slightly
  differently around the last position stores.

### Experiments measured and reverted

| experiment | result |
| --- | --- |
| `saturation[0] = (short)(x - v / 2)` (cast outside) and the `+ x` mirror | identical code (231i), no change |
| `short vHalf = (short)(v / 2)` used by both fills / `int barHalf = W/2` variable | identical (231i) — the division is optimised away |
| `(short)` casts on the cancelling half-bar terms | identical (231i) — fully folded |
| `bar[0] + W/2 ∓ (short)(v/2)` (bar's left edge loaded) | 263i but score 60.34 %, fz 78.56 — the original does not load `bar[0]` |
| `x - deadzone[0] + deadzone[0] ∓ ...` | identical (231i) |
| `half` declared `int` | 262i, score 76.81 % but fz 82.89 — rejected |
| `bar[4]` aggregate initialiser / declaration reorders (`bar` first, `half` last, …) | identical code — no gain |
| term order inside the cancelling expression (`v/2 + W/2 - W/2`, `x + W/2 - W/2 - v/2`, …) | all produce the same code (262i) — chose the `x - W/2 + W/2` spelling |
| saturation store permutations with the deadzone update last (24, deadzone/position ascending) | best fz 93.36 at score 74.76 — beaten by ascending + update first (93.54 / 80.61) |
| `deadzone[0] = half + x;` placed after one of the saturation stores | score 71.7–74.8 %, fz 90.3–93.4 — worse |
| deadzone / position store permutations (24 × 24, chosen saturation order) | ascending is the best on both score (80.61 %) and fz (93.54); the rest reach at most fz 92.0 / score 78.3 |
| round 1's `position[]` store order `pos3,pos1,pos0,pos2` | round 1 measured 69.64 %; superseded by the sweep |

## 0x4d2cd0 `FrontendDraw_ScrollerRow` — examined, no source shape found

Round 1 called this allocator-driven (20 calls on both sides, same divisions,
no original-only block). The mnemonic census refines "same divisions": the
**original has two more `(int)(g_pGraphics->resY * 384) / 480` sequences**
(`imul`, `sar r,8`, `shr r,1f`, `shl r,7`, `lea r,[r+r*2]` each 2 more often)
and two more `je`; our build has two more `push`, three more
`jne`/`mov al`/`test al`, two more `mov r,[mem]`/`mov r,[r+4]` and one more
`movsx r,[r+r*4+off]` (net +13 instructions on the original).

The two extra divisions sit in the two `Font_DrawText` if/else pairs that are
inside the `while` loops (0x4d2fba..0x4d302c and 0x4d31b6..0x4d3228). There the
original computes the **second** term of `CAROUSEL_Y()` (the
`resY * 384 / 480` one) separately in each branch, pushes the colour in each
branch, and only computes the first term plus the call after the branches
merge:

```
4d2fb4 push 0x11                  ; hoisted out of the branch
4d2fba test [eax+0x1a],1          ; items[i].enabled
4d2fbe mov ecx,[0x520b74] / mov esi,[ecx+4]   ; resY loaded once
4d2fc7 je  0x4d2feb               ; -> disabled branch
4d2fc9   push pSep                ; enabled branch: colour + resY*384/480
4d2fd0   shl edi,7 ... sar ecx,8 ... add ecx,eax
4d2fe9   jmp 0x4d300b
4d2feb   push g_colourDim0x00524970  ; disabled branch: same division again
...
4d300b shl esi,5 ...              ; resY*32/480, once
4d3023 push eax / push ebx / push m_stringDest / push 2 / call Font_DrawText
```

Our build pushes `0x11` inside each branch and computes the whole
`CAROUSEL_Y()` after the merge (2 fewer divisions, 2 more pushes). Everything
else (call targets, the `SCROLLER_TEXT` copy, the `pSep`/`pColour` selection,
the `Sprite_FillRect` pairs with their cross-jumped second fill) matches.

A source shape that makes MSVC6 duplicate the half expression was not found;
the experiments below all either change nothing or shrink the function:

| experiment | result |
| --- | --- |
| flip `if (!enabled)` to `if (enabled)` on the right-loop Font pair | 498i, 77.11 %, fz 88.01 (fz unchanged, score down) |
| same on the left-loop Font pair | 498i, 77.11 %, fz 88.01 |
| both Font pairs flipped (round 1's experiment) | 498i, 76.91 %, fz 88.01 |
| one call with a ternary colour (`enabled ? pSep : g_colourDim`) | 494i, 78.01 %, fz 87.76 (right loop only); fz down |
| ternary in both loops | 486i, 71.41 %, fz 84.45 |
| `int yText = CAROUSEL_Y();` before the if | 495i, 78.53 %, fz 86.48 |
| colour selected into `pColour`, one call | 494i, 77.21 %, fz 88.36, slots 93.73, fz +0.35 but four instructions further from the original's 511 and the per-branch call structure is lost — documented, not applied |
| `CAROUSEL_Y()` expanded inline (both term orders, one/both branches) | identical code (498i) — the compiler normalises the spelling |

Conclusion: the residual gap is the compiler splitting `A + B` around the
branch merge (two `resY*384/480` copies instead of zero) and the register/slot
allocation that follows from it, not a missing statement. Left at baseline.

## Note on the neighbouring function comments

`FrontendControls_DrawAxisCalibrationBar`'s header comment said `match 62%`
(stale — it measured 70.71 % before this round); it now says `match 80%`.
