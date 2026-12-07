# Code recovery round 2 — agent 4: `StageObjects.cpp`, `StageTiming.cpp`

Files owned: `CMR2Decomp/StageObjects.cpp`, `CMR2Decomp/StageTiming.cpp`.
No other TU was touched (`StageTiming.cpp` ends this round unchanged).

Gate after every edit:

    python3 scripts/match.py StageObjects.cpp StageTiming.cpp
    StageObjects.cpp: 252/354 exact (baseline 252)
    StageTiming.cpp:  208/253 exact (baseline 208)
    exit 0 — no exact function lost, no `worse`/`worse fz` line

Final state of the two TUs: **exact count unchanged (252 + 208), one function
improved, no regression**. The working tree diff for my files is a single hunk
in `StageObject_SetLighting`.

## 1. Before / after

| address | function | TU | orig i | ours i | score before | score after | fz before | fz after | result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0x460da0 | `StageObject_SetLighting` | StageObjects.cpp | 555 | 532 | 27.4149 | 27.4149 | 79.3008 | **79.6688** | improved (fuzzy +0.37) |
| 0x4744f0 | `Knockout_DrawCurrentRoundBracket` | StageObjects.cpp | 961 | 951 | 78.2427 | 78.2427 | 94.2469 | 94.2469 | shape identified, parked (fz cost) |
| 0x459790 | `StageTiming_DrawProjectedCarMarker` | StageTiming.cpp | 363 | 353 | 71.7877 | 71.7877 | 78.7709 | 78.7709 | blocked (layout, confirmed) |
| 0x45b580 | `StageTiming_SpawnWheelParticles` | StageTiming.cpp | 1198 | 1185 | 42.8871 | 42.8871 | 75.2833 | 75.2833 | blocked (instruction selection, see §5) |

`orig i` / `ours i` are the true extents from `worklist-true.tsv`; `fz` is
`match.py`'s register-ignoring similarity.

## 2. Restored: `0x460da0 StageObject_SetLighting`, the two intensities are locals

The 23-instruction gap is **not** a CFG difference: the call/conditional-jump
skeleton of the two bodies is byte-for-byte identical in order and direction
(only call targets and branch targets blanked). Everything that differs is
instruction selection inside blocks, which is why round 1 found "same 182
stores, same order" — but one block still had a recoverable source shape.

The prologue's intensity setup is two loads of the driver setting pair, then two
loads of `g_stageWeatherIntensity`. The original loads **both indices first**,
then **both intensities**, then stores both:

    00460dc4 mov ecx, dword ptr [eax + 4]     ; pWeatherPair[1]
    00460dc7 mov eax, dword ptr [eax]         ; pWeatherPair[0]
    00460dc9 mov esi, dword ptr [ebp + 8]     ; pPrimary
    00460dcc mov edx, dword ptr [eax*4 + 0x51b0b8]   ; intensity[pair[0]]
    00460dd3 mov eax, dword ptr [ecx*4 + 0x51b0b8]   ; intensity[pair[1]]
    00460dda test esi, esi
    00460ddc mov dword ptr [0x547a00], edx    ; primary.intensity
    00460de2 mov dword ptr [0x547ab4], eax    ; secondary.intensity

Our old source assigned the two globals directly from the pair, so MSVC
re-associated each store with its own index load:

    mov ecx, [eax]        ; pair[0]
    mov edx, [ecx*4+..]   ; intensity[0]
    mov [0x547a00], edx   ; store primary
    mov eax, [eax+4]      ; pair[1]
    mov ecx, [eax*4+..]
    mov [0x547ab4], ecx   ; store secondary

Writing the two intensities into locals first restores the original's shape
(both loads before both stores) and, in the same edit, aligns the whole `else`
branch: its first six instructions now match the original at 0x461307 exactly
(`mov eax,0xfff30000 / mov ecx,0xffda0000 / mov edx,0xfffb0000 / push / push /
push / mov [0x5479bc],edx / …`).

```c
    int *pWeatherPair = RallyData_GetDriverSettingPair(RallyDataStageIndex());
    {
        int primaryIntensity = g_stageWeatherIntensity[pWeatherPair[0]];
        int secondaryIntensity = g_stageWeatherIntensity[pWeatherPair[1]];
        g_stageLighting.primary.intensity = primaryIntensity;
        g_stageLighting.secondary.intensity = secondaryIntensity;
    }
```

Values are unchanged (pure copies), so behaviour is identical. Raw score is
unchanged (the diff alignment shifts with it) but the register-ignoring score
rises 79.3008 → 79.6688 and the diff shrinks from 80 to 72 differing regions.

## 3. `0x4744f0 Knockout_DrawCurrentRoundBracket`: the shape is known, the registers are not

The control-flow skeleton of this function differs in **exactly one place** (all
other calls/branches line up in order and direction): the `fading` computation.
The counts confirm it: calls 22 = 22, `ja` 1, `jl` 1, `jle` 1, `jns` 3 on both
sides, and the original has one more `je` and one more `jmp` while we have one
more `jne`.

The original does **not** initialise `fading` before the tests; it stores the
result on both arms, with the constant 1 hoisted into a register:

    004745d1 test al, al                  ; Graphics_IsRegisteredTimerRunning(&g_pauseMenus.bracketTimer)
    004745d3 mov ebx, 1
    004745d8 jne 0x4745fa                 ; -> fading = ebx
    004745da push 0x58ca8c
    004745df call 0x4bc0c0                ; Graphics_IsRegisteredTimerRunning(g_bracketFadeOutTimer)
    004745e4 test al, al
    004745e6 jne 0x4745f1                 ; -> fading = 0
    004745e8 cmp dword ptr [0x58cf7c], 6  ; g_knockoutRaceState
    004745ef je 0x4745fa                  ; -> fading = ebx
    004745f1 mov dword ptr [ebp - 0x40], 0
    004745f8 jmp 0x4745fd
    004745fa mov dword ptr [ebp - 0x40], ebx

i.e. `if (bracketTimer || (!fadeOutTimer && g_knockoutRaceState == 6)) fading = 1;
else fading = 0;` (equivalently one boolean assignment). The round-1/round-2
source `fading = 0; if (cond) fading = 1;` makes MSVC hoist the initial store
and invert the last test (`jne`), which is the single skeleton difference.

Testing the recovered shape (`if (cond) fading = 1; else fading = 0;`) produced
the original block instruction-for-instruction, including the `mov <reg>,1 /
je / jmp` layout, but **cost 0.78 fuzzy points**: with the two-store form the
compiler puts the constant 1 in `edi` and `pTable` in `ebx`, exactly the
opposite of the original (`mov edi,eax` for `pTable` at 0x4745a5, `mov ebx,1`
for the constant), and that swap re-allocates the first switch's divide
sequences too. Measured 78.20 → 93.47 fz with the correct source shape versus
78.24 → 94.25 with the current one. Per the round-2 rule (steer by fuzzy), the
current source stays; the recovered shape is recorded here as the lead for
whoever can flip `pTable` to `edi` (it needs a change that makes `i`, not
`pTable`, take `ebx`; the slot map also shows `current`/`pTable` swapped:
ours `[ebp-0x4c]/[ebp-0x50]`, original `[ebp-0x50]/[ebp-0x4c]`).

The other structural fact (round 1, still true): in the `if (bracket)` switch the
original duplicates the `KO_X`/`KO_Y` divide in every case, and our compiler
shares the common suffix of case 2 and case 3:

    original:  0x4747aa case3 (x2=KO_X(0x115), y2=KO_Y(0xcf) half, jmp 0x474840)
               0x4747e1 case2 (x2=KO_X(0x93),  y2 half, jmp 0x474840)
               0x474812 case1 (x2=KO_X(0x93),  y2 full, falls into 0x474840)
               0x474840 shared imul/sar/shr/add/store of the y2 division
    ours:      0x4747a8 case3 (x2 multiply) jmp 0x4747ca  <- into case2's block
               0x4747bd case2 (x2 multiply, shared x2 divide, y2 half) jmp 0x47481c
               0x4747ee case1 (full)

The shared x2-divide suffix (7 instructions) plus the identical `y2 = KO_Y(0xcf)`
half is what our compiler merges and the original does not; it accounts for most
of the 10-instruction gap. It is a cross-jump decision inside one function, not a
recoverable line, and rewriting the block as an `if/else` chain to break it was
much worse (see §6).

## 4. `0x459790 StageTiming_DrawProjectedCarMarker`: layout, confirmed again

The cleanup block (`if (flag == 0 && car > 0) { … SetNodeMeshAlpha ×4 … }`) is
emitted by us *before* the drawing path and at the end by the original
(0x459bd4, after the drawing path's own `ret 8` at 0x459bd1); the original's two
projection failures `je 0x459bd4` while ours fall through into the cleanup. The
skeleton diff is exactly that move (3 branches + 8 calls relocated).

I re-tested the flattened/guarded source shape with `goto cleanup` on both
failures (the CFG the original has): the compiler emits **identical** code and
the score is unchanged (71.79 / 78.77). This confirms round 1's finding that the
block order is not source-reachable; a source-shaped `goto` does not move it.

New in this round: the call multiset is *not* identical — the original has 41
calls, ours 39, and the two missing ones are both `Font_DrawText` (0x40b880,
plus their `push 0`). The original keeps three complete draw sites in the
`distance > g_float5` block:

    00459a09 push 0 / call 0x40b880   ; sprintf path, m_stringDest      (A)
    00459a36 push 0 / call 0x40b880   ; pName path                     (B)
    00459a6a push 0 / call 0x40b880   ; RallyData_GetRecord(car==0)    (C)

Our compiler tail-merges the common `push 0; call Font_DrawText` of all three
(A and B `jmp 0x459b0b`, C falls through into it). 4 of the 10 missing
instructions are this merge. The other 6 are the cleanup block's arguments,
which are a **real source difference**: the original passes the array element
and copies it back,

    00459c07 mov cl, byte ptr [edi]      ; (BYTE)g_carMeshAlpha[car], edi = &g_carMeshAlpha[car]
    00459c0d call 0x42b5f0               ; Car_Get(car)
    00459c19 call 0x465ec0               ; SetNodeMeshAlpha(node, alpha, 0)
    ...
    00459c69 mov edx, dword ptr [edi]
    00459c6b mov dword ptr [ebp], edx    ; g_carMeshAlphaApplied[car] = g_carMeshAlpha[car]

where our source passes literal `0` for the alpha of all four calls and stores a
literal `0` back. Rewriting them to `(BYTE)g_carMeshAlpha[car]` / `=
g_carMeshAlpha[car]` grows the body to 359 instructions (exactly the original's
argument pattern) but **loses 0.65 fuzzy** (78.77 → 78.12, raw 71.79 → 38.78):
growing the cleanup block moves it and re-aligns everything after it. Round 1's
pointer variant (`int *pAlpha`, `int *pApplied`) is the same story at 77.15.
Reverted; the cleanup block's position remains the blocker.

## 5. `0x45b580 StageTiming_SpawnWheelParticles`: selection, not a block

Round 1 recorded "one block-ordering difference in the `Particle_Spawn` tail,
ours emits the call inline twice". That is **not the current state**: our body
already has the original's shared tail, including the merged `push <type>;
call` (ours `jmp 0x45c4de` from the free-source path at 0x45c229 → `push esi;
call 0x4b07a0` at 0x45c4de; original `jmp 0x45c5be` at 0x45c2fc → `push ebx;
call 0x4b07a0` at 0x45c5be). The `type != 6 && type != 10 && type != 4 &&
type != 8` dispatch is also identical (`cmp ebx,6 / 0xa / 4 / 8` with `je` to
the same block), and the `leading`/`uniform` position-blend block matches
(`cmp [ebp-0x9c],5`, the two `FixVecScale(...,0x1999/0x4ccc)`, `if (!uniform)`
twice with the 0x1547a/0x30000 divisors).

The skeleton similarity is 95.8 % with 8 differences, all small branch-merging
differences around the two `Particle_Spawn` argument pushes, and the instruction
diff is a spread of 1–3-instruction selection differences over the whole body
(net +13), not one missing block. Per round 1 there is no missing statement
(call and constant multisets agree), so there is no line to recover; left parked.

## 6. Tried and reverted (all measured with `match.py` / the fair scorer)

| function | change | effect |
| --- | --- | --- |
| 0x4744f0 | `fading = 1; if (timer1 \|\| (!timer2 && state != 6)) fading = 0;` (inverted test) | 78.35 / 94.25 — looks like +0.10 raw, but it is a **behaviour change** (bracket timer on would give 0). Found by re-reading 0x4745d3/0x4745e6; reverted before it could be committed |
| 0x4744f0 | `fading = timer1 \|\| (!timer2 && state == 6);` (single boolean assignment, correct semantics) | 78.20 / 93.47, 952i — the `fading` block matches, allocation swap (const 1 in `edi`, `pTable` in `ebx`) costs 0.78 fz; reverted |
| 0x4744f0 | same, but as `if (cond) fading = 1; else fading = 0;` (correct semantics) | 78.20 / 93.47, 952i, `fading` block exact (`mov edi,1 / jne / … / je / mov [ebp-0x40],0 / jmp / mov [ebp-0x40],edi`); same fz cost; reverted (kept as the lead in §3) |
| 0x4744f0 | `if (bracket)` switch → `if/else if` chain on `round` | 75.77 / 91.26, 950i — worse; the dec/je dispatch and the case order are right, reverted |
| 0x460da0 | primary colour block without the `r/g/b` locals (inline `pPrimary->colour[0][n]`) | 24.75 / 69.44 — the locals are what makes MSVC hoist the byte loads (`xor ebx,ebx / mov bl,[esi+0x20] / xor eax,eax / mov al,[esi+0x1c] / …`), reverted |
| 0x460da0 | same block with `unsigned int r,g,b` declared at function scope | identical code (79.67) — declaration order is ignored, reverted for a minimal diff |
| 0x460da0 | primary mesh heights in locals (`heightX/Y/Z`) fed to `Track_ShiftMeshAndAmbientHeights` | 29.28 / 73.85, 531i — recovers the original's hoisted `mov eax,[esi] / mov ecx,[esi+4] / mov edx,[esi+8]` but the compiler then spills `heightZ` to `[ebp+8]` (the dead parameter home) instead of using `ebx` for the secondary loads; fz drop, reverted |
| 0x460da0 | secondary colour block given its own `r2/g2/b2` locals | 27.50 / 71.31, 536i — adds 4 instructions but re-allocates everything; reverted |
| 0x460da0 | `if (pPrimary && pSecondary)` instead of `!= NULL` | identical code; reverted |
| 0x460da0 | `unsigned int low` temp for the three `lowColour` reloads in the delta block | identical code (folded); reverted |
| 0x459790 | flattened guarded body, `goto cleanup` on both projection failures | identical code and score (71.79 / 78.77); reverted to keep the source as it was |
| 0x459790 | cleanup passes `(BYTE)g_carMeshAlpha[car]` to the four alpha calls and copies back `g_carMeshAlpha[car]` (the original's arguments) | 38.78 / 78.12, 359i — the argument pattern is right (matches `mov cl,[edi]` at 0x459c07 and the copy at 0x459c69) but growing the misplaced block re-aligns everything after it; fz drop, reverted |

## 7. What still blocks each target

- **0x460da0** (23 instructions): the call multiset (9 = 9) and the
  conditional-jump counts (`je` 2, `jne` 4, `jmp` 1 on both sides) are identical,
  so the gap is entirely instruction selection. The single lever left is the
  register holding the zero used by `if (pPrimary != NULL && pSecondary != NULL)`
  and the else branch: ours hoists `xor ebx,ebx` to the prologue and compares
  with `cmp esi,ebx`/`cmp edi,ebx`, the original uses `test esi,esi`/
  `test edi,edi` and re-zeroes `ebx` *inside* the else branch (0x46141b) because
  the if branch clobbers `ebx` as the shifted colour byte. Our if branch does
  not use `ebx` (it spills the third colour byte to `[ebp+8]`, the dead
  `pPrimary` home), so the hoist is legal for us. Making the if branch use
  `ebx` (as the original does) needs the `r/g/b` colour temporaries to take `bl`,
  which is the same allocation question as §3 — parked, not source-reachable
  with the shapes tried.
- **0x4744f0** (10): one compiler cross-jump we do and the original does not
  (case 2/3 divide suffix, §3) plus the `edi`/`ebx` swap that makes the
  recovered `fading` shape unprofitable.
- **0x459790** (10): 4 are a `Font_DrawText` tail merge we do and the original
  does not (the three draw sites' `push 0; call`), 6 are the cleanup block's
  arguments (`g_carMeshAlpha[car]` instead of the literal `0`) — both are
  losses whose cause is the cleanup block sitting before the drawing path in
  our build and at the end of the function in the original. No source shape
  moved that block (`goto cleanup`, flattened `if`s: identical code).
- **0x45b580** (13): a spread of 1–3-instruction selection differences and 8
  small branch-merging differences in the spawn tail; no missing statement.

## 8. Commands / artefacts

- `python3 scripts/match.py StageObjects.cpp StageTiming.cpp` — gate, clean.
- `python3 scripts/match.py 0x460da0` / `0x4744f0` / `0x459790` / `0x45b580`.
- `python3 scripts/slots.py 0x4744f0`, `0x459790` — slot maps quoted in §3/§4.
- A local skeleton comparator (calls + branch directions, targets blanked) was
  used to prove "same CFG, different selection" for 0x460da0 and to isolate the
  single `fading` difference in 0x4744f0; it is not part of the repo.
