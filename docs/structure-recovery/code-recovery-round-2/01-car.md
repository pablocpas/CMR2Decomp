# Code recovery round 2 — agent 1: car physics and effects

Exclusive files: `CMR2Decomp/Car.cpp`, `CarEffects.cpp`, `CarPhysics.cpp`,
`FixedPoint.cpp`. No headers and no other TU were touched (`FixedPoint.cpp` has
no target in this round and is unchanged).

## Result

| address | function | file | before (score / fz / ours i) | after (score / fz / ours i) | restored |
| --- | --- | --- | --- | --- | --- |
| `0x45c820` | `WheelSplash_Update` | CarEffects.cpp | 47.71 % / 63.27 / 756 | unchanged | — (blocked; new evidence below) |
| `0x4219b0` | `View_UpdateCamera` | Car.cpp | 57.14 % / 76.54 / 275 | **78.22 % / 96.05 / 291** | array-form `type` reads, `if/else` on the blend timer, decrement before the type store |
| `0x496e00` | `CarPhysics_UpdateBodyContactAndSkidTrail` | CarPhysics.cpp | 67.52 % / 79.16 / 1238 | **67.89 % / 79.98 / 1245** | two `FixVecScale` sites (shld), the trailing-point index compared against the selected bound |
| `0x443d10` | `Car_FollowGround` | Car.cpp | 82.93 % / 93.69 / 1017 | **85.73 % / 95.60 / 1018** | the `h >= -0xcccc` early return (block order), `rel`/`corner` slot-tie names |

Gate (no exact function lost, no fuzzy score dropped):

    $ python3 scripts/match.py Car.cpp CarEffects.cpp CarPhysics.cpp FixedPoint.cpp
    Car.cpp: 110/143 exact (baseline 110)
      better   0x443d10 Car_FollowGround: 82.93% -> 85.73%
      better   0x4219b0 View_UpdateCamera: 57.14% -> 78.22%
    CarEffects.cpp: 16/28 exact (baseline 16)
    CarPhysics.cpp: 5/9 exact (baseline 5)
      better   0x496e00 CarPhysics_UpdateBodyContactAndSkidTrail: 67.52% -> 67.89%
    FixedPoint.cpp: 41/46 exact (baseline 41)

The `fz` column is the register-ignoring score the work list uses; for the two
Car.cpp functions the slot-ignoring score is 96.05 % and 98.44 %, i.e. what is
left is register allocation and stack-slot ties, not statements.

## `View_UpdateCamera` (`0x4219b0`): array-form type reads, if/else, store order

Three source-shape changes, each measured alone:

1. `typeA`/`typeB` were read through the record pointers
   (`pActive->type`, `pNext->type`). The original reads the type field through
   the *strength-reduced index* it already has for the call, while still
   keeping the record pointers for the call arguments:

       00421ad6 lea ebx,[ebx+ebx*4]        ; active * 20
       00421ad9 shl ebx,2                  ; active * sizeof(CameraRecord)
       00421adc lea eax,[ebx+0x539018]     ; &g_viewRecords[active]
       00421ae3 mov [ebp+8],eax            ; pActive   (pointer kept)
       00421ae6 call Camera_Update
       ...
       00421b4a mov eax,[ebx+0x53901c]     ; g_viewRecords[active].type
       ...
       00421b84 mov eax,[ebp-0x14]         ; next * sizeof(CameraRecord)
       00421b87 mov eax,[eax+0x53901c]     ; g_viewRecords[next].type

   Writing the reads as `g_viewRecords[active].type` / `g_viewRecords[next].type`
   reproduces exactly that: the pointer locals are still materialised for the
   calls, and the type reads rematerialise from the offset. 57.14 → 74.10 %,
   275 → 291 instructions.

2. The early-out was `if (*pTimer < 0) { CameraState_Copy(...); return; }`; the
   original places that copy in a trailing block and lets the blend body fall
   through (`cmp [ecx],0 / jl` to the copy at the end of the function). Writing
   it as `if (*pTimer >= 0) { ... } else { CameraState_Copy(...); }` reproduces
   the layout (both blend exits keep their own `ret`, the copy is the last
   block). Raw score unchanged, fz 92.28 → 96.05 %.

3. Inside the "blend continues" branch the original loads `*pTimer` *before*
   storing `g_viewStates[index].type = 8`:

       00421cef mov ecx,[0x519c8c]     ; g_physicsTimeStep
       00421cf5 mov eax,[ebx]          ; *pTimer
       00421cf7 mov [edi+0x538d2c],8   ; g_viewStates[index].type = 8
       00421d01 sub eax,ecx
       00421d04 mov [ebx],eax

   `*pTimer -= g_physicsTimeStep;` before `g_viewStates[index].type = 8;`
   reproduces that schedule: 74.10 → 78.22 %.

Remaining: 291 vs 292 instructions, one `lea`/`shl` difference from MSVC
hoisting `index * sizeof(ViewState)` (two `lea`s) above the `if` in our build
while the original keeps them inside the else branch. All other differences are
register names; `rename_search.py 0x4219b0` finds nothing.

## `Car_FollowGround` (`0x443d10`): early return and a slot-tie rename

The decompiled source ended with `if (h < -0xcccc) { ...; return; } b74 = 1;`.
MSVC then emitted the whole tip-over block inline and jumped over it to the
two-instruction tail. The original has the opposite layout: `jl` over a small
then-block that ends in `ret`, with the tip-over block out of line:

    004448a2 cmp edi,0xffff3334        ; h < -0xcccc
    004448a8 jl 0x4448bd               ; tip over (out of line)
    004448aa mov edx,[0x53cc18]
    004448b0 pop edi
    ...
    004448b3 mov [edx+0xb74],ecx       ; b74 = 1
    004448b9 mov esp,ebp / pop ebp / ret
    004448bd ... tip over ...          ; field_0xb74 = 0, own epilogue

Inverting the test puts the small block first and the tip-over block last, as
the original:

    if (h >= -0xcccc) {
        g_pCurrentCar->field_0xb74 = 1;
        return;
    }
    if (g_pCurrentCar->field_0xb74 != 0) { ... }
    g_pCurrentCar->field_0xb74 = 0;

(Behaviour identical; 82.93 → 84.95 %, fz 93.69 → 94.82 %.)

The two `FixVector` locals `rel` (inverse-rotated ground normal) and `corner`
(tip-over vector) are used equally often and MSVC ordered their slots by name.
`rename_search.py 0x443d10` swaps the two names: 84.95 → 85.73 %, fz 94.82 →
95.60 %. A second pass finds nothing. Comments left describing the operation.

Remaining: 1018 vs 1028 instructions; the original spills `oldNormal.x` to a
slot (`[ebp-0x80]`) where we keep it in `edi`, and re-loads `g_pCurrentCar`
before two more `pWorld` stores. Both are allocation, and `slots.py` maps all
but those two slots cleanly (98.44 % slot-normalised).

## `CarPhysics_UpdateBodyContactAndSkidTrail` (`0x496e00`)

1. The `shld`/`shrd` imbalance from round 1 (orig 47/27, ours 41/33 = six
   `FixMul` sites that are really `FixVecScale` sites) is exactly the two
   places where we summed three `FixMul` products:

   * closing point, `p.y = FixMul(dir.y, firstAlong) + v.y; ...`
   * the bent point in the correction loop,
     `p.x = FixMul(dir.x, sideDot) + w.x; ...`

   Both are `FixVecScale(&p, &g_physPatchDir, t)` followed by component `+=`
   (with `p.y`/`p.z`/`p.x` statement order kept at the closing point). The
   `shld`/`shrd` counts now match the original (47/27). 67.52 → 67.89 %,
   fz 79.16 → 79.70 %.

2. The two ternaries that MSVC turned into `sete`/`setne` are the source's
   *condition* forms:

        if (fwd < 0 ? c == *g_physSkidCount[...] - 1 : c == 0)
        if (side < 0 ? c != *g_physSkidCount[...] - 1 : c != 0)

   The original has no `sete`/`setne`; it compares `c` against a bound that the
   branch selects:

       0049745d test edx,edx           ; fwd
       0049745f jl 0x497467
       00497461 test ecx,ecx           ; c == 0
       00497463 je 0x497481
       ...
       00497467 ... count ... dec ebx
       0049747d cmp ecx,ebx            ; c == count-1
       0049747f jne 0x49748a

   Writing them as `if (c == (fwd < 0 ? *g_physSkidCount[...] - 1 : 0))` and
   `if (c != (side < 0 ? *g_physSkidCount[...] - 1 : 0))` reproduces the
   branch-selected compare and removes both `sete`/`setne`: 1245 instructions
   (was 1254), fz 79.70 → 79.98 %. Behaviour is unchanged (the bound is only
   evaluated on the side that uses it, as in the original).

Remaining: the original's `trailEdge`/`skip` chain tests `side` first and keeps
two redundant compares (`cmp esi,ecx / jl`, then `cmp ebx,ecx / jge` in the
merged block); our source has the same four quadrants and values (checked
against the disassembly: (fwd<0,side<0)=(1,1), (fwd<0,side>=0)=(0,0),
(fwd>=0,side<0)=(2,0), (fwd>=0,side>=0)=(3,1)) but MSVC ordered the branches
the other way round and dropped the redundant compare. `rename_search.py`
finds no rename. The `__real@8@c00afff0000000000000` (-4095.0) flag from round 1
remains: it is the byte auditor's relocation probe, not a name problem (our
object is still 3984 bytes against an inventory of 4014, so the probe for every
later relocation lands ~30 bytes off).

## `WheelSplash_Update` (`0x45c820`): the duplicated tails are two calls

Round 1 left this on the duplicated signed-division tails. The rewritten source
shows what the original compiler actually saw: **two `Particle_Spawn` call
sites**, in the two arms of the `type == 0xd` test, merged by MSVC into one call
with the differing arguments pushed per arm:

    0045d13c push edx
    0045d13d push eax
    ...
    0045d158 push ecx
    0045d159 lea eax,[ebp-0x20]
    0045d15c push edx
    0045d15d push eax
    0045d15e push 0xd            ; type == 0xd arm: constant
    0045d160 jmp 0x45d197
    0045d162 ...                 ; other arm
    0045d18e lea edx,[ebp-0x64]
    0045d191 lea ecx,[ebp-0x78]
    0045d194 push edx
    0045d195 push ecx
    0045d196 push eax            ; type from the local
    0045d197 call 0x4b07a0       ; shared call

Consequently the original has 18 argument pushes before the call (ours 9), and
`pPos`/`f48` do not exist as locals in it — the position pointer and the height
argument are pushed straight from each arm (`add ecx,0xff9d0000` / `+0xffff0000`
with the `p.y`/`rel.y` slot).  Writing the call in both arms as

    if (type == 0xd) {
        vel.x = pVel->x / 3; ...
        Particle_Spawn(type, &p, &vel, p.y - 0x630000, 0, colour, ...);
    } else {
        Particle_Spawn(type, &rel, &vel, rel.y - 0x10000, 0, colour, ...);
    }

reproduces the 18 pushes, the per-arm `push 0xd`/`push eax` and the shared
`call`, but the rest of the function then grows: 782 instructions against the
original's 774, fair score 46.14 % (45.76 % as reported, where the original is
padded to our longer object) and fz 63.61 % — i.e. +0.34 fz for −1.57 raw and
+8 instructions. Per the round-2 rule that is not a trade to keep, so the
single-call source is restored (47.71 % / 63.27 %). This is the first concrete
lead for the 18-instruction gap; a later pass that also settles the frame
(ours `0xa0`, original `0x9c`) should apply it.

Also measured and reverted in this function:

* the two-call form above, kept only as the recorded lead;
* `rename_search.py --merge` suggests merging `wheel`/`type`, `front`/`k` and
  `p`/`vel` (raw 47.71 → 61.76 %), but `wheel`/`type` and `p`/`vel` are live at
  the same time (loop counter vs particle type; position vs velocity at the
  `Particle_Spawn` call), so those merges would change behaviour and were not
  applied. The report is kept here as evidence that most of the remaining 63 %
  is slot assignment, not statements.

## Tried and reverted (all TUs)

* `Car_FollowGround`: `g_pCurrentCar->angularVelocity.x += -FixMul(...)` to get
  the original's `neg eax / add` instead of `sub [mem]` — no change at all
  (MSVC canonicalises it); kept `-=`.
* `0x496e00`: the nested-`if` spelling of the `firstAlong`/`firstLat` ternary
  (67.89 → 67.25 raw, fz 79.70 → 79.38): the original's single
  `mov [firstAlong]; mov [firstLat]` block is a cross-jump that our build does
  not do, so the ternary form (one compare) is kept.
* `0x496e00`: duplicated bend body in both arms of
  `side < 0 ? c != last : c != 0` in the hope of a cross-jump: 1254 → 1428
  instructions, fz 79.16 → 59.68 %. MSVC does not merge that body.
* `View_UpdateCamera`: `rename_search.py` (112 candidates) — nothing.
* `WheelSplash_Update`: `rename_search.py` (316 candidates) and the two-call
  form above — see the numbers there.
