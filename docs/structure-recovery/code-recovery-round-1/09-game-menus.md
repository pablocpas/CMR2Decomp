# Round 1, agent 9: game loop, menus, sound, input

Files: `CMR2Decomp/GameMenus.cpp`, `Game.cpp`, `Menu.cpp`, `Sound.cpp`,
`Input.cpp` (no header change was needed; no other TU was touched).

Baselines after the round are identical to the baselines before it:

```
GameMenus.cpp: 66/73 exact (baseline 66)
Game.cpp:     146/150 exact (baseline 146)
Menu.cpp:      26/27 exact (baseline 26)
Sound.cpp:     74/76 exact (baseline 74)
Input.cpp:     78/82 exact (baseline 78)
```

Every source edit described below was reverted: each one either lowered the
exact-text score (the `match.py` "worse" gate) or changed no code at all. The
important result of the round is that **none of the five assigned gaps is
missing code**: the statements are present, and the gaps are compiler block
layout, register allocation, or duplicated-tail decisions. The evidence for
that is collected here, with the one source shape that *does* restore the
missing instructions (DrawSplitTimes) kept as a patch the lead can apply if
the fuzzy metric is preferred over the exact-text score.

## Before/after table

| address | function | orig/ours i before | orig/ours i after | score before → after | fz before → after | outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 0x44bcd0 | `GameMenu_DrawSplitTimes` | 1426 / 1377 | unchanged | 74.92 → 74.92 | 91.05 → 91.05 | statements complete; gap is a compiler tail merge. A patch that duplicates the ghost path restores the block (ours 1428 i) and raises fz to 91.63 but drops score to 71.60 via a header/split register swap; left to the lead (patch below). |
| 0x41b060 | `CGame::UpdateInRaceCallbackMachine` | 202 / 192 | unchanged | 78.68 → 78.68 | 91.88 → 91.88 | statements complete; gap is the second `RallyData_GetUsableRecordCategory` call tail folded once by our build and duplicated (partly) by the original. |
| 0x44a1b0 | `GameMenu_SetupStageResults` | 879 / 873 | unchanged | 73.74 → 73.74 | 87.44 → 87.44 | statements complete; gap is block ordering/branch polarity around the switch and the two `minPos` scans. |
| 0x4a28d0 | `CSound::OpenStreamingMusicFile` | 108 / 104 | unchanged | 73.58 → 73.58 | 81.13 → 81.13 | identity resolves; the "unresolved" flag is two unmapped SEH relocations. Gap is constant propagation of `m_musicStreamReady` on the success path. |
| 0x4a0570 | `Menu_Update` | 479 / 475 | unchanged | 71.91 → 71.91 | 94.13 → 94.13 | statements complete; gap is keeping the `char` cursor in a register (`mov al,[esi+7]` + `movsx`) vs reloading it, plus the `push ebp` position shifting the frame. |
| 0x40bc90 | `CInput::SetControllerQuickForceUpdate` | 16 / 14 | unchanged | 66.67 → 66.67 | 80.00 → 80.00 | statements complete; the `unsigned short` local lives in `cx` in the original (double mask) and in `ax` in ours. |

Examined as well (same TU group, gap 1, no source fix found):

| address | function | orig/ours i | score / fz | outcome |
| --- | --- | --- | --- | --- |
| 0x44ec30 | `GameMenus_DrawRowFrame` | 270 / 269 | 92.39 / 94.25 | `row`/`g_gameMenuRowYOffset`/`yOffset` evaluation order only. |
| 0x49f6d0 | `CInput::SetupJoystick` | 318 / 317 | 86.30 / 94.49 | biased-pointer loop (`mov eax,[esi-4]` vs `cmp [edi-4],0`) and register roles only. |
| 0x4a0ec0 | `Network_HostNamedSession` | 110 / 109 | 80.37 / 92.24 | switch search tree: original keeps two redundant compares (`0x8877000A`, `0x88770078`); case-set and case-order experiments were worse. |

## 0x44bcd0 GameMenu_DrawSplitTimes (1426 / 1377)

The 49 instructions are one block: the ghost car's total. The source already
has the statement, but the compile merges it into the non-ghost path:

- Original ghost path, 0x44c5e1-0x44c675 (51 instructions): `/6000` magic
  `0x57619f1`, `push 0x519f58; push 0x663b60; call 0x405620` (sprintf), then a
  complete copy of the position computation `0x44c602-0x44c675` ending in
  `jmp 0x44c485`.
- Original non-ghost path, 0x44c3f1-0x44c492: the same `/6000`+sprintf+draw
  sequence (0x44c412-0x44c484 is instruction-for-instruction identical to
  0x44c602-0x44c674).
- Ours: the ghost block ends at `mov ecx,[eax*4 + 0x541ab8]; jmp 0x44c402`,
  i.e. the compiler merged the ghost `/6000` suffix into the non-ghost
  sprintf, and both paths share the single draw at the `draw_total` label.

So the source is semantically complete; the original's *source* had a second
`Font_DrawText` call in the `isGhost` branch (MSVC6 tail-merged only its last
seven instructions into the non-ghost copy).

Patch that restores the block (from `/tmp` experiment, applies to the current
file; `match.py`: ours 1428 i, all structural deletes gone, score 71.60, fz
91.63, stack 93.23):

```diff
@@ -875,7 +875,11 @@
                     sprintf(CFrontend::m_stringDest, g_minSecMSECFormatString,
                             g_ghostSplits[GetStageSplitCount()] / 6000,
                             (g_ghostSplits[GetStageSplitCount()] / 100) % 60, g_ghostSplits[GetStageSplitCount()] % 100);
-                    goto draw_total;
+                    Font_DrawText(1, CFrontend::m_stringDest, x,
+                                  (int)(g_pGraphics->resY * 0x19) / 480 + (int)(g_pGraphics->resY * 0x91) / 480 + header +
+                                      ((int)(g_pGraphics->resY * 0x1e) / 480) * split,
+                                  (int *)pColour, 0x11);
+                    continue;
                 }
@@ -898,7 +902,6 @@
             sprintf(CFrontend::m_stringDest, g_minSecMSECFormatString, StageTiming_GetValidStartTime(car) / 6000,
                     (StageTiming_GetValidStartTime(car) / 100) % 60, StageTiming_GetValidStartTime(car) % 100);
-        draw_total:
             Font_DrawText(1, CFrontend::m_stringDest, x,
                           (int)(g_pGraphics->resY * 0x19) / 480 + (int)(g_pGraphics->resY * 0x91) / 480 + header +
                               ((int)(g_pGraphics->resY * 0x1e) / 480) * split,
```

Why it is not kept: the extra draw makes MSVC6 allocate `header` to `ebp` and
`split` to `ebx` (the original has `header`=ebx at 0x44c13e/0x44c665 and
`split`=ebp at 0x44c447/0x44c637), which also moves `push ebx` from the
prologue to 0x44be10, so every `[esp+0x..]` operand shifts by four and the
exact-text score falls. The if/else formulation of the same code (ghost draw in
the `if`, non-ghost in the `else`) gives identical numbers, so the effect is
not the `continue`.

## 0x41b060 CGame::UpdateInRaceCallbackMachine (202 / 192)

All four `case` bodies are present, each with the two
`RallyData_GetUsableRecordCategory` tests. The gap is call folding:

- Original keeps the second `call 0x408500` + `cmp al,0xff` + `je fail` +
  `mov level`/`jmp` tail at three sites: 0x41b141 (case 0), 0x41b187 (case 1,
  shared with case 2 via `jmp 0x41b187`), 0x41b1e5 (case 3).
- Ours funnels all four cases into 0x41b141 (`jmp 0x41b141` from cases 1, 2 and
  3), saving two copies (2 × ~5 instructions = the 10-instruction gap).
- Case order from the original jump table at 0x41b2e4:
  `[0]=0x41b112, [1]=0x41b158, [2]=0x41b19a, [3]=0x41b1cc`, same case order as
  the source.

Rewriting the cases in the positive `!= -1 || != -1` form compiled to exactly
the same 192-instruction function, so the folding is not driven by the
condition's spelling.

## 0x44a1b0 GameMenu_SetupStageResults (879 / 873)

No missing statement. The 6-instruction gap and the 87.44 fz come from block
ordering/branch polarity:

- Inner flag store: original `mov byte [0x540898],0` at 0x44a2ad, i.e. after
  `call GetConfiguredPlayerCount` + `call StageUI_GetRaceEndEventCount`; ours
  has it at 0x44a295, directly after the `IsConfiguredMultiplayer` branch. Same
  source statement (`g_stageResultsComplete = 0;` before the nested `if`), moved
  by the scheduler.
- Switch case layout: original puts case 3 at 0x44abae (after cases 8-11 at
  0x44ab33-0x44ab9a); ours puts case 3 at 0x44aab4 (before cases 8-11). The
  jump table at 0x44af20 is identical (`case 0/1→0x44a7e0, 2→0x44aa2e,
  3→0x44abae, 4→0x44acef, 5→0x44adb7, 6/7→0x44ae62, 8→0x44ab33, 9→0x44aaf7,
  10→0x44aacd, 11/12→0x44ab13`).
- `if (minPos > 5)` is `cmp ebx,5; jle 0x44a8b7` in the original (zero branch to
  A) and `cmp ebx,5; jg` in ours (zero branch to B).

Experiments (all reverted): swapping the two `minPos` branches
(`if (minPos <= 5)`) → 73.52 / 86.99; writing `minPos < 6` → 72.37 / 86.99.
Multiset comparison of the normalized instructions finds only register-vs-
constant forms left (`mov [0x541408], r` vs `..., imm`, etc.), i.e. the same
statements.

## 0x4a28d0 CSound::OpenStreamingMusicFile (108 / 104, "unresolved")

**Identity resolves already**: `CMR2PROGRESS/entities.json` maps
`0x4a28d0 → [4967088, "CSound::OpenStreamingMusicFile"]` and `bytes.json` has
`symbol_name = CSound::OpenStreamingMusicFile`; `build/Sound.obj` defines
`?OpenStreamingMusicFile@CSound@@SGXPAD@Z` (section 6). Note also
`CMR2PROGRESS/nonmatching.tsv` lists it at 0.825 matching, not as unnamed.

The `unresolved` flag comes from the auditor's unknown relocations
(`bytes.json`: `unknown: ["$L56132", "__except_list"]`), i.e. from the SEH frame
the function genuinely has in the original:

```
004a28d0  push -1
004a28d2  push 0x51060b          ; $L56132 / FUN_0051060b SEH thunk
004a28d7  mov eax, dword ptr fs:[0]
004a28dd  push eax
004a28de  mov dword ptr fs:[0], esp
```

`__except_list` is the absolute `fs:0` symbol (must resolve to 0);
`FUN_0051060b` is the shared compiler thunk
`mov eax,0x513f20; jmp 0x4c66d0`. In the fresh object both are unresolved:
`__except_list` is UNDEF/ABS (`sec=0`), `$L56132` is a local label in section 7
while the function is in section 6, so `fastcmp.compare`'s
`ss['sec'] == sym['sec']` path does not apply and `resolve_extra` falls through
to the 0xEE placeholder. This is an auditor fix, not a source fix:

- map `__except_list` (and `__security_cookie`-style absolutes) to 0; and
- map the per-TU `$L…` EH thunk to `FUN_0051060b` (or match its 16-byte body).

The 4-instruction gap is constant propagation:

- Original success path ends `jmp 0x4a29fa`, and the shared final check reloads
  the flag: `mov eax,[0x5a2730]; pop edi; cmp eax,ebx; pop esi;
  jne 0x4a2a0b; push ebx; call 0x4a2b50`.
- Ours proves `m_musicStreamReady == TRUE` after the inline `strcpy` and jumps
  straight to a duplicated epilogue (`pop edi; pop esi; pop ebx; mov ecx,
  [esp+4]; ...; ret 4`), so that path has no reload/compare; the test remains
  only on the failure paths (`cmp dword ptr [0x5a2730], ebx`).
- All source statements are present. Experiments: moving `strcpy` before the
  flag stores → 50.23 / 74.42; `!flag`, `== 0`, `!= TRUE` → unchanged;
  explicit `{ Close...; return; } return;` → unchanged. Reverted.

## 0x4a0570 Menu_Update (479 / 475)

Only register forms differ. The original keeps the item count in `bl`
(`mov bl,[esi+6]` at 0x4a06a0) and the cursor in `al`
(`mov al,[esi+7]`; `movsx ecx,al`; `cmp al,bl`; `inc al`), re-sign-extending on
each use; ours keeps the count in `ebp` (`movsx ebp, byte [esi+6]`) and
sign-extends the cursor by reloading (`movsx eax, byte [esi+7]`), and moves
`push ebp` from 0x4a06d1 to 0x4a06a0, which shifts every frame offset
(`[esp+0x14]` original vs `[esp+0x18]` ours). The statement set is identical;
the multiset diff has only `movsx r,r` vs `movsx r,[r+7]`, `add r,r` vs
`add r,[r+6]` and equivalent forms.

## 0x40bc90 CInput::SetControllerQuickForceUpdate (16 / 14)

Same statement, different register assignment of the `unsigned short` local:

```
original: mov cx, word ptr [eax*2 + 0x5168f4]   ; value in cx (upper bits live)
          mov eax, ecx
          and ecx, 0xffff                        ; argument copy
          and eax, 0xffff                        ; array index copy
          push ecx
          ...
ours:     mov ax, word ptr [eax*2 + 0x5168f4]
          and eax, 0xffff                        ; one masked copy reused
          push eax
```

Source is `controllerIndex = CInput::m_playerControllers[controllerSlot];
SetQuickForceUpdate(m_controllerInfo[controllerIndex].quickForceUpdate =
quickUpdate, controllerIndex);`. Experiments: `int` local → 53.33 / 73.33;
split into two statements (store then call) → same 66.67; inlining the table
lookup twice → 53.33 / 73.33; `(unsigned short)` cast on the index → same.
No missing code; the original's extra pair is the second widening of a value
kept in `cx`.

## Summary

- 0 source statements restored; 6 assigned functions + 3 gap-1 functions
  examined.
- All 5 TUs are bit-identical to HEAD after the round; the gate keeps the
  baselines (66/146/26/74/78 exact).
- 0x4a28d0's "unresolved" identity is an auditor symbol-map issue
  (`__except_list`, `$L…` SEH thunk), documented above with the exact fix.
- The one structural patch (DrawSplitTimes ghost total, +51 instructions,
  fz 91.05 → 91.63) is written out above for the lead: it trades exact-text
  score for structure because MSVC6 then swaps `header`/`split` between
  ebx/ebp. That is a register-allocation-only difference at the statement
  level, i.e. the CLAUDE.md "100 % fuzzy, leave parked" category.
