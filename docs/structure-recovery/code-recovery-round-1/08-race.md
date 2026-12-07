# Code recovery round 1 — Race.cpp / NetRace.cpp

Agent 8. Files edited: `CMR2Decomp/Race.cpp` only. No header change, no other TU.
`CMR2Decomp/NetRace.cpp` was investigated but left byte-identical to HEAD (the
two variants tried there are documented below and were reverted because
`match.py` reported them as regressions).

Baseline: `Race.cpp` 95/108 exact, `NetRace.cpp` 40/42 exact.

## Result

| address | function | orig/ours i before | orig/ours i after | score before | score after | fz before | fz after |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0x4177d0 | Race_DrawPlayerCallSlots | 557/527 | 557/530 | 57.56% | **66.42%** | 83.76% | **89.79%** |
| 0x417090 | Race_UpdateCarRouteAndWrongWayState | 337/322 | 337/325 | 54.02% | **77.64%** | 86.19% | **90.63%** |
| 0x41e8d0 | Race_HandleStageReplayViewTransitions | 784/780 | 784/778 | 69.05% | **72.73%** | 92.46% | **92.96%** |
| 0x41e6b0 | Race_TeardownStage | 182/176 | 182/176 | 90.50% | 90.50% | 97.21% | 97.21% |
| 0x425c40 | NetRace_DecodeReceivedCarState | 568/559 | 568/559 | 61.40% | 61.40% | 74.00% | 74.00% |
| 0x424f20 | NetRace_PackCarState | 686/677 | 686/677 | 56.49% | 56.49% | 88.33% | 88.33% |

Gate (final state):

    $ python3 scripts/match.py Race.cpp NetRace.cpp
    Race.cpp: 95/108 exact (baseline 95)
      better   0x4177d0 Race_DrawPlayerCallSlots: 57.56% -> 66.42%
      better   0x41e8d0 Race_HandleStageReplayViewTransitions: 69.05% -> 72.73%
      better   0x417090 Race_UpdateCarRouteAndWrongWayState: 54.02% -> 77.64%
    NetRace.cpp: 40/42 exact (baseline 40)
    2 TUs in 0.5s

No exact function lost, no fuzzy score dropped anywhere in the two TUs. The
three functions above are improvements; the other three are unchanged.

## What was restored

### Race_UpdateCarRouteAndWrongWayState (0x417090), +11.6 score, fz +4.4

1. **`Race_QueuePlayerCallout` is written twice in the source, not once after a
   flag.** The decompiled body kept `int ok = 1`, assigned `callId`/`prevCallId`
   in both branches and then called once. The original has the *argument
   computation and the call* inside each branch and only the final
   `push player; call` shared:

   ```
   004173a6  mov edx, [ebp-8]        ; prev
   004173a9  push esi                ; 4th arg: node
   004173aa  push edx
   004173ab  call 0x421440           ; GetAvailableRouteNodeRecord(prev)
   004173b0  mov al, [eax+0x19]      ; prevCallId
   004173b3  push eax
   004173b4  push esi
   004173b5  call 0x421440           ; GetAvailableRouteNodeRecord(node)
   004173ba  mov cl, [eax+0x19]      ; callId
   004173bd  push ecx
   004173be  jmp  0x4173d5
   004173c0  push esi                ; <- the prev<=1 branch repeats the whole
   004173c1  push eax                ;    argument evaluation with prev in eax
   ...
   004173d5  push edi                ; shared: player
   004173d6  call 0x4174e0           ; Race_QueuePlayerCallout
   ```

   So the two calls are `Race_QueuePlayerCallout(player,
   (BYTE)Get(node)->callId, (BYTE)Get(prev)->callId, (BYTE)node)` under
   `if (prev <= 1)` and under `if (Get(node-1)->callId == -1)`; MSVC cross-jumps
   the identical `push player; call` tail, which is why the decompiler saw one
   call. Removing the `ok`/`callId`/`prevCallId` locals and spelling the calls
   in place is worth +22.2 score on its own (54.02 -> 76.26) and also restores
   the frame size (`sub esp, 0x1c`, was `0x20`).

2. **The missing `g_raceCallRecords[player*5+4].secondaryCallId` dispatch** at
   the tail of the function (the comment in the old source called it "un campo
   redundante … que no transcribimos"). The original tests it before the
   low-byte compare:

   ```
   00417413  mov eax, [esi+0x5371d8]  ; flags of record player*5
   00417419  test ah, 1
   0041741c  je   0x4174c0
   00417422  mov ecx, [esi+0x537204]  ; g_raceCallRecords[player*5+4].secondaryCallId
   00417428  test ecx, ecx
   0041742a  jne  0x417451
   0041742c  cmp al, 0x19              ; secondaryCallId == 0 path
   0041742e  je   0x417445
   00417430  ... flags = (flags-1^flags)&0xff^flags ...
   00417445  mov ecx, [0x537354]       ; g_pendingCalloutNodeFound
   ...
   00417451  cmp al, 0x19              ; secondaryCallId != 0 path
   00417453  jne  0x417430
   00417455  mov ecx, [0x537354]
   0041745f  ... second copy of the update ...
   ```

   Both paths are logically the same condition, but the original really
   contains the redundant test and two copies of the update, so it was written
   out as such:

   ```c
   if (g_raceCallRecords[player * 5 + 4].secondaryCallId == 0) {
       if ((BYTE)flags != 0x19)
           g_raceCallRecords[player * 5].flags = (flags - 1 ^ flags) & 0xff ^ flags;
       else if (g_pendingCalloutNodeFound != 0)
           g_raceCallRecords[player * 5].flags = (flags - 1 ^ flags) & 0xff ^ flags;
   } else {
       if ((BYTE)flags == 0x19) {
           if (g_pendingCalloutNodeFound != 0)
               g_raceCallRecords[player * 5].flags = (flags - 1 ^ flags) & 0xff ^ flags;
       } else {
           g_raceCallRecords[player * 5].flags = (flags - 1 ^ flags) & 0xff ^ flags;
       }
   }
   ```

3. **Comparison operand order.** The original compares `best` on the left, the
   decompiled source had the loaded state on the left, which produces the same
   branch but a mirrored `cmp`:

   * `0x417169 cmp ebx,eax; jge` → `if (best >= (state >> 1) || ...)`
   * `0x4171ed cmp ebx,eax; jle` → `if (best > (state >> 1) && ...)`
   * `0x4172b5 cmp esi,eax; jge` → `if (i >= (int)cnt || ...)`
   * `0x4173fa add edx,6; cmp ebx,edx; jle` → `if (best > g_playerWrongWayNode[player] + 6)`

### Race_HandleStageReplayViewTransitions (0x41e8d0), +3.7 score, fz +0.5

The "all callbacks at state 11" scan is a plain indexed loop, not an
`if (count >= 1)` around a byte-pointer walk. The original's guard is the
loop's own zero-trip test and the record pointer is the strength-reduced
induction variable, initialised *after* the guard:

```
0041e8db  mov cl, byte ptr [esi]     ; count
0041e8dd  xor eax, eax               ; i
0041e8df  test ecx, ecx
0041e8e1  push edi                   ; (callee-saved push scheduled here)
0041e8e2  jle 0x41e8f8
0041e8e4  mov edx, dword ptr [esi+4] ; records, sunk into the preheader
0041e8e7  cmp byte ptr [edx], 0xb
0041e8ea  jne 0x41f1a4               ; return
0041e8ec  inc eax
0041e8ed  add edx, 8
0041e8ef  cmp eax, ecx
0041e8f1  jl  0x41e8e7
```

The source is therefore `for (i = 0; i < count; i++) if (records[i*8] != 11)
return;` with the byte view of `records` (`CallbackStateRecord` is 8 bytes).
Writing it that way fixed the prologue, the loop and the `push edi` placement
(69.05 -> 72.73). The remaining 6 instructions are the layout of the
jump-table cases of the in-race menu block; see the blocked list.

### Race_DrawPlayerCallSlots (0x4177d0), +8.9 score, fz +6.0

The five call slots were walked through a local
`RaceCallRecord *rec = &g_raceCallRecords[base + iVar];`. Taking the address
makes MSVC materialise the *absolute* record address and use `[esi+8]` for the
fields. The original keeps the record as an **offset** and adds the array base
in each memory operand:

```
00417a0c  mov ebx, dword ptr [ebp + 8]   ; player
00417a0f  mov edx, dword ptr [ebp - 0x28] ; base = player*5
00417a12  mov edi, 0x100
00417a17  lea esi, [edx + eax]           ; base + iVar
00417a1a  lea esi, [esi + esi*2]
00417a1d  shl esi, 2                     ; *12
00417a20  test dword ptr [esi + 0x5371d8], edi   ; + flags
```

i.e. the source indexes `g_raceCallRecords[base + iVar]` directly at every
use. Rewriting the loop body that way (and deleting the `rec` local) gives
exactly `[esi+0x5371d0]`, `[esi+0x5371d4]`, `[esi+0x5371d8]` and lifted the
function 57.56 -> 66.42, fz 83.76 -> 89.79. This is also the reason the frame
addressing of the whole loop body now matches; it was 8+ instructions of
pointer materialisation apart before.

## Blocked functions

### Race_TeardownStage (0x41e6b0) — block ordering only, fz 97.21

Everything matches except the placement of `n = 2`. The original keeps it
inline after the two-call test:

```
0041e802  call 0x405d80            ; GetConfiguredGameMode
0041e807  cmp al, 4
0041e809  je  0x41e822             ; n = 2
0041e80b  call 0x407e60            ; RallyData_GetFlag25
0041e810  test al, al
0041e812  jne 0x41e822             ; n = 2
0041e814  call 0x4074f0            ; RallyDataState
0041e819  and eax, 0xff
0041e81e  mov edi, eax
0041e820  jmp 0x41e827
0041e822  mov edi, 2
0041e827  cmp edi, ebx             ; if (n > 0) …
```

Our compiler places the same block out of line *after* the `ret 0xc`
(`mov edi,2; jmp 0x417…+`), i.e. `je`/`jne` become far jumps and the fallthrough
is `n = RallyDataState()`. The source forms tried (chained `else if`, nested
`if/else`, split `else if (mode) n = 2; else if (flag) n = 2;`) all produce the
out-of-line placement; the `||` form is kept because it is the best score
(90.50 / 97.21). This is MSVC6 block ordering, not a missing statement.

### NetRace_DecodeReceivedCarState (0x425c40) — instruction reordering, fz 74.00

The 9-instruction gap is not missing code. The function is the same statement
list but MSVC schedules the x87 conversions and the sector addition differently,
and the frame is 4 bytes larger in the original (`sub esp, 0x40` vs `0x3c`):

* original: the `(float)(short)` conversion temp and the `NetRace_FloatToFix`
  `fistp` destination share `[ebp-0x14]`; the float results go to `[ebp-0xc]`
  (offX) and `[ebp-8]` (offZ) (0x425e26-0x425e82).
* ours: int temp `[ebp-0xc]`, fistp dest `[ebp-8]`, offX `[ebp-8]`, offZ
  `[ebp-4]` — every local is one 4-byte slot closer to `ebp`.

The whole frame is shifted by one slot, which means the original has one more
4-byte local (or one fewer shared slot) than the reconstruction; every
statement is present. Converting `throttleTorque` to the original `if/else`
shape (0x426332: `mov al,[0x5393a2]; shr al,7; test al,1; je …; mov
[eax+0xb8],0x10000; jmp …; … mov [edx+0xb8],ecx`) raised fz to 74.11 but the
byte score dropped 61.40 -> 61.35, so it was reverted to keep the gate clean.

### NetRace_PackCarState (0x424f20) — unresolved identity explained, not a name/TU problem

The four `unmapped symbols` that make `provenance.json` list this function as
unresolved are float-literal COMDAT relocations:

```
scripts/work/m_NetRace.obj
__real@4@4005fe00000000000000  sec 101  0000fe42   ; 255.0f
__real@4@4006ff00000000000000  sec 100  00007f43   ; 127.0f
__real@4@400efffa000000000000  sec 102  00fa7f47   ; 65530.0f
__real@4@400dfffa000000000000  sec 103  00faff46   ; 32765.0f
```

The constants are correct and exist in the original at 0x511324, 0x51133c,
0x511344 and 0x511348; fastcmp's blob fallback resolves a COMDAT constant by
reading the *original* instruction at the same function offset to learn the
original target address. Because our code is shifted by a few bytes before the
second/third use, that read lands inside a longer original instruction and
yields garbage (`0xdf005113`), so the symbol stays unresolved. Example: the
65530.0f reloc is at our offset +0x1aa = 0x4250ca, which is three bytes into the
original `0x4250c7 fmul dword [0x511344]`.

So the identity problem is downstream of the remaining stack-slot/codegen
differences, not of the symbol name, signature or TU. To confirm it, using the
named globals instead of the literals (`g_netByteScale`,
`g_netSignedByteScale`, `g_netUnsignedShortScale`, `g_netSignedShortScale`)
makes every unmapped symbol disappear (identity resolves), but the x87 operand
order flips — original `fld [value]; fmul [0x5113xx]` becomes
`fld [0x5113xx]; fmul [value]` — and the score drops from 56.49/88.33 to
54.28/86.17. That variant was reverted; it is recorded here for the lead
because it is the only way found to clear the `unresolved` flag.

The remaining differences are: the order of the first two stores
(`mov [ebp-0x30],ecx` (displacement.z) before `mov [ebp-0x28],esi`
(average.y = 0); the original has `xor edx,edx` in between, 0x424f5f-0x424f67),
the register chosen for the 0x7ffd clamp constant (`ecx` in the original,
`ebx` in ours) and the sector-addition register schedule (0x425e85-0x425ed0).

## Other observations for the lead

* `Race_UpdateCarRouteAndWrongWayState` still differs in which variable takes
  the dead parameter slot: original `[ebp+8]` = the CSE'd
  `&g_playerCalloutNode[player]` and `[ebp-4]` = `best`; ours has them swapped
  (`best` in `[ebp+8]`, address in `[ebp-4]`). Renaming `best` or declaring an
  explicit `int *pNode` did not change the bytes (the pointer is a compiler
  address-CSE either way), so it was left as source that reads naturally.
* `Race_HandleStageReplayViewTransitions`'s remaining gap is the case order of
  the `StageUI_GetRaceResultValue()`/`GetConfiguredGameMode()` jump tables
  (`0x41f1ac`, `0x41f1ec`); our case bodies are emitted in a different order
  (0x41ec07 vs 0x41ec1d tails), which is a source `switch` layout decision, not
  a missing statement. The 784 vs 778 count comes from those blocks.
* `Race_DrawPlayerCallSlots`'s H2H flag `iVar` is a memory variable in the
  original (`0x417895 mov esi,1; mov [ebp-0x30],esi`, `0x41796f
  mov [ebp-0x30],edi`, `0x417972 cmp [ebp-0x30],edi`), while our compiler
  proves it is zero on the only path that reaches the `if (iVar == 0)` block and
  jump-threads it away. Consequently `extra` stays in a register (original EDI)
  in the original but gets a stack slot in ours; that is the remaining
  slot-order difference in the prologue. Forcing it (initial `iVar = 0` plus
  `if (H2H != 0)`) changed nothing.
