# Code recovery round 1 — agent 4: car physics and effects

Exclusive files: `CMR2Decomp/Car.cpp`, `CarPhysics.cpp`, `CarEffects.cpp`,
`VehiclePhysics.cpp`, `FixedPoint.cpp`. No header changes were needed and no
other TU was edited. Only `Car.cpp` changed in this round.

## Result

| address | function | file | before (score / fz) | after (score / fz) | restored |
| --- | --- | --- | --- | --- | --- |
| `0x431ff0` | `Car_PlaceAtStart` | Car.cpp | 79.45 % / 93.11 % | **88.29 % / 97.04 %** | pointer to the body right axis, and its reuse for the two normalisations |
| `0x42ce60` | `Car_StepGroundContact` | Car.cpp | 77.07 % / 86.09 % | **77.63 % / 86.48 %** | `cornerFlags[i] == 0` guard encloses the corner-distance computation |
| `0x470580` | `StageObject_UpdateMovingTransforms` | FixedPoint.cpp | 53.73 % / 71.09 % | unchanged | — (blocked, see below) |
| `0x45c820` | `WheelSplash_Update` | CarEffects.cpp | 47.71 % / 63.27 % | unchanged | — (blocked) |
| `0x4219b0` | `View_UpdateCamera` | Car.cpp | 57.14 % / 76.54 % | unchanged | — (blocked) |
| `0x496e00` | `CarPhysics_UpdateBodyContactAndSkidTrail` | CarPhysics.cpp | 67.52 % / 79.16 % | unchanged | identity explained; attempted idiom change reverted |

Gate (exit 0, no exact function lost, no fuzzy score dropped):

    $ python3 scripts/match.py Car.cpp CarPhysics.cpp CarEffects.cpp VehiclePhysics.cpp FixedPoint.cpp
    Car.cpp: 110/143 exact (baseline 110)
      better   0x431ff0 Car_PlaceAtStart: 79.45% -> 88.29%
      better   0x42ce60 Car_StepGroundContact: 77.07% -> 77.63%
    CarPhysics.cpp: 5/9 exact (baseline 5)
    CarEffects.cpp: 16/28 exact (baseline 16)
    VehiclePhysics.cpp: 5/8 exact (baseline 5)
    FixedPoint.cpp: 41/46 exact (baseline 41)

The fuzzy numbers above are the ones `measure.py` would record. The two
functions that changed also improve when the original is compared against its
true extent (original cut at the inventory size instead of being padded to our
longer object): `Car_PlaceAtStart` 94.83 → 97.04 %, `Car_StepGroundContact`
87.44 → 87.87 % shape (96.24 % ignoring stack slots).

Note on the shared tree: while this round was running another agent's in-flight
`Graphics.h` edit transiently moved `CarPhysics.cpp`'s compile
(`0x496e00` 67.52 → 67.44 % for one run). The gate above and the per-function
numbers were taken with `CarPhysics.cpp` identical to `HEAD`; that TU was not
changed by this round.

## Important finding: the worklist `gap` is inflated for these TUs

`fastcmp.compare` reads the original as

    ob_t = strip_pad(full_original[:max(inventory_size, len(our_instructions))])

so when our rebuilt function is **longer** than the inventory size, the original
side is read past the end of the function into the next function and the extra
instructions count as "original instructions", i.e. as a gap. Measuring each
assigned function against its inventory size instead gives:

| address | function | our object | inventory | original i (true) | ours i |
| --- | --- | --- | --- | --- | --- |
| `0x470580` | StageObject_UpdateMovingTransforms | 5280 | 5072 | 1717 | **1729** |
| `0x42ce60` | Car_StepGroundContact | 4112 | 4017 | 1274 | **1282** |
| `0x431ff0` | Car_PlaceAtStart | 2864 | 2874 | 778 | **776** |
| `0x45c820` | WheelSplash_Update | 2480 | 2496 | 774 | **756** |
| `0x4219b0` | View_UpdateCamera | 928 | 972 | 292 | **275** |
| `0x496e00` | CarPhysics_UpdateBodyContactAndSkidTrail | 3984 | 4014 | 1253 | **1238** |

Only `0x45c820`, `0x4219b0`, `0x496e00` (and `0x443d10`, `0x42e450` below) really
have fewer instructions than the original. `0x470580`, `0x42ce60` and the old
`0x431ff0` reading are not missing statements — our object is simply longer.
Call-target diffs confirm it: for every function checked the multiset of `call`
targets is identical, and the reported "missing" call in `0x470580`
(`FixMatrix_Interpolate`) belongs to `StageObject_InterpolateAllObjectMatrices`
at `0x471950`, the next function, which is only read because our object is
208 bytes longer than the inventory size.

Consequence for the report metric: shrinking one of these functions towards the
original length *lowers* the recorded `fz` while the code gets more correct,
because the padding/garbage the original side was matching disappears. Keep that
in mind when reviewing small `fz` drops in `measure.py`.

## What was restored

### `Car_PlaceAtStart` (`0x431ff0`): one pointer to the body right axis

The original materialises `&g_pCurrentCar->right` once and uses it for the
length-zero branch, for `FixVecScaleRecip`, for the re-orthonormalisation and
for the cross product:

    00431ffc mov ecx,[eax]                ; pHeading[0]
    00431ffe mov edx,[eax+8]              ; pHeading[2]
    00432001 mov eax,[0x53cc18]           ; g_pCurrentCar
    00432006 mov [ebp-0x14],ecx           ; v.x
    00432009 xor edi,edi
    0043200b lea ecx,[ebp-0x14]           ; &v
    0043200e lea esi,[eax+0x360]          ; &car->right   <- one pointer
    00432014 mov [ebp-0x10],edi           ; v.y = 0
    00432017 mov [ebp-0xc],edx            ; v.z
    0043201a mov [ebp-8],esi              ; pRight
    0043201d mov [ebp+0xc],ecx            ; &v into the dead pHeading slot
    ...
    004320c2 mov [esi],edi                ; l == 0: right.x/y/z through the pointer
    004320c4 mov [esi+4],edi
    004320c7 mov [esi+8],edi
    ...
    004320d2 mov ecx,[ebp-8]              ; pRight for FixVecScaleRecip
    ...
    004323a5 mov [esi],edi                ; second normalisation also through it

Our code wrote `g_pCurrentCar->right.x = 0; ...` three times and passed
`&g_pCurrentCar->right` to the helpers, so MSVC6 reloaded `g_pCurrentCar`
before every store (3× `mov reg,[0x53cc18]; mov [reg+0x360/0x364/0x368]`) and
recomputed the address in each branch.

Restored source (also assigning the pointer before the `v` stores, which the
original does at `0x43200e`):

    FixVector *pRight;
    ...
    pRight = &g_pCurrentCar->right;
    v.x = pHeading[0]; v.y = 0; v.z = pHeading[2];
    l = FixVecLength(&v);
    if (l == 0) { pRight->x = 0; pRight->y = 0; pRight->z = 0; }
    else { FixVecScaleRecip(pRight, &v, l); }
    ...
    FIX_NORMALIZE_INTO((*pRight), v);
    FixVecCross(&v, pRight, &g_pCurrentCar->up);
    pRight = &g_pCurrentCar->forward;
    FIX_NORMALIZE_INTO((*pRight), v);

This also made the rebuilt object shorter than the inventory size
(2976 → 2864 B), so the comparison no longer reads the next function.
Remaining differences are slot assignment of `&v` versus the `len` temporaries
of `FIX_NORMALIZE_INTO` (original `[ebp+0xc]`/`[ebp-8]`, ours `[ebp-4]`), and

    $ python3 scripts/rename_search.py 0x431ff0   -> "no rename helps"

### `Car_StepGroundContact` (`0x42ce60`): flag test around the corner distance

    0042ddb0 mov ecx,[0x53cc18]
    0042ddb6 mov al, byte ptr [ecx + edx + 0xb2c]   ; cornerFlags[i]
    0042ddbd test al,al
    0042ddbf jne 0x42dded                            ; skip flagged corner
    0042ddc1 mov eax,[edi + ecx + 0x274]             ; corners[i].y
    0042ddc8 mov ebx,[esi + ecx]                     ; cornerHeight[i]
    0042ddcb sub eax,ebx
    0042ddcd mov ebx,[ecx+0x958]                     ; groundHeightCorrection
    0042ddd3 cmp eax,ebx
    0042ddd5 jge 0x42dded

The flagged corners never compute the distance, so the original source is a
nested `if`, not a `&&` with a block-scoped `d` (which we had):

    for (i = 0; i < 4; i++) {
        if (g_pCurrentCar->cornerFlags[i] == 0) {
            int d = g_pCurrentCar->corners[i].y - g_pCurrentCar->cornerHeight[i];
            if (d < g_pCurrentCar->groundHeightCorrection)
                g_pCurrentCar->groundHeightCorrection = d > 0 ? d : 0;
        }
    }

The three induction variables of the original (`edx` index, `edi` = 12·i for
`corners`, `esi` = 4·i for `cornerHeight`, `inc edx; add edi,0xc`) come out
unchanged.

## Tried, measured and reverted (evidence for the lead)

These reproduce the original's *layout* but make the sequence similarity worse;
they are documented because the next round may want to retry them together.

* `t < 0xb334` → `t <= 0xb333` in `Car_StepGroundContact`. The original really
  does `cmp eax,0xb333 / jle 0x42d541`, so the source used `<= 0xb333`. With it
  alone the reported fz dropped 86.48 → 78.01 and the fair shape 87.87 → 79.26
  because the compiler then places the `useUpperCollisionCorners` body at the
  end and the whole block order shifts; the two later normalisation blocks
  (`right`, `forward`) still use the other branch order, so only one third of
  the symmetry is reproduced. Reverted.
* Inverting `if (!(groundNormalAligned == 0)) { up = groundNormal; } else
  {normalise}` to the original's `jne 0x42d1f1` layout: same effect (fair shape
  87.87 → 79.26). Reverted.
* Replacing the last `p`/`v` combination of the skid trail with two
  `FixVecScale` calls (the original does `FixVecScale(&p,&g_physPatchDir,..)`
  and `FixVecScale(&v,&g_physPatchSide,..)` with `shld`, where we did per
  component `FixMul` with `shrd`): fair fz 79.16 → 78.27 in
  `CarPhysics_UpdateBodyContactAndSkidTrail`. Reverted; the `shld`/`shrd` count
  (original 6 more `shld`) still points at this site.

## Blocked functions and why

### `0x470580 StageObject_UpdateMovingTransforms` (FixedPoint.cpp)

No missing statement. Same 27 calls, no `call` target differs once the original
is cut at 5072 bytes; our rebuilt function has 12 instructions **more** than the
original (1729 vs 1717) and is 208 bytes longer. The 0x90 frame is right, but
the original's slots are ordered `-0x90..-0x04` by use count with the vectors
and the moving-object pointer interleaved (`scripts/slots.py` maps almost no
slot cleanly), while our `FixBasis basis; FixVector vecD4, vecE0, world, ...`
declarations give MSVC6 a different reference count per variable. Blocked on
slot assignment, not on code. The `if (g_movingObjects.count == 0) return;`
before the loop is also wrong: the original sets the counter to 0 and jumps with
a single `jbe` (`mov [ebp-0x90],0 / test al,al / jbe`), which is what
`for (i = 0; i < (int)(g_movingObjects.count & 0xff); i++)` alone generates —
removing the early `return` is a candidate for the next round but touches the
prologue's frame order.

### `0x45c820 WheelSplash_Update` (CarEffects.cpp)

No missing call (`Particle_Spawn`, `Car_GetWheelSpeed`,
`StageObject_GetViewWeatherStateByte`, `FixMatrix_GetForward` all match). 18
instructions fewer than the original (756 vs 774); the slot-normalised shape is
87.71 %, so the source is right and the difference is codegen: the original
keeps the `mov ecx,edx / shr ecx,0x1f / add edx,ecx` rounding tail of each
signed division separate (`0x45d022-0x45d029`, `0x45d083-0x45d088`), while
MSVC6 merges ours into one shared tail at `0x45d093` for the `/5`, `/3` and
`/-5` variants. Also blocked on slot assignment: the original hoists `0x1e0000`
into `[ebp-0x9c]` (`0x45c86c`) for the `FixDiv(0x1e0000, speed)` at
`0x45d0a4`, our slot `-0x9c` is a different variable (`edi`).

### `0x4219b0 View_UpdateCamera` (Car.cpp)

No missing call: `View_PlaceCarCamera`, `Camera_Update ×2`,
`CameraState_Copy ×3`, `CameraState_Interpolate`, `Camera_EndLeave/EndEnter/
AfterLeave` all match. The 17-instruction gap is one duplicated epilogue
(original has 3 `ret`/`pop edi/pop esi/pop ebx`, ours 2 — MSVC6 merged the
`*pTimer -= g_physicsTimeStep` tail of the "blend continues" branch with the
"blend finished" branch) plus the original keeping `next * sizeof(CameraRecord)`
in a dword local (`[ebp-0x14] = eax` at `0x421b21`) which we fold into the
address. Merging the tail is not controllable from the source; the branch
inversions tried for `Car_StepGroundContact` would be needed here too and were
not kept. The `index`/`active`/`next` byte slots match; `pTimer` is `[ebp-4]`
in both.

### `0x496e00 CarPhysics_UpdateBodyContactAndSkidTrail` (CarPhysics.cpp) — identity

The function's identity is fine: `CarPhysics_UpdateBodyContactAndSkidTrail` is
annotated in `CarPhysics.cpp`, is called from `StageObjects.cpp:14357`, and the
byte auditor resolves it. The `provenance.json` "unresolved" flag comes from the
byte auditor's symbol map, not from the name: the only unmapped symbol is
`__real@8@c00afff0000000000000`, i.e. the double **-4095.0** (used through
`X86S_MUL` for the acos table in `Car.h:406`). The original's operand at the
matching `fmul` is `[0x511330]`, and `cmr2bin/CMR2.exe` holds exactly
`0000000000feafc0` = -4095.0 there, so the constant is correct. The lookup
fails because `fastcmp.resolve_extra` probes the original at
`function_start + object_offset`, and our object is 3984 bytes against an
inventory of 4014, so every later relocation is probed ~30 bytes off. Matching
the function's length (or teaching the auditor to use the relocation's own
address) removes the flag; there is nothing to rename. The 15-instruction gap
(1238 vs 1253) has no call difference; the `shld`(+6)/`shrd`(−6) and
`sete/setne` counts point at `FixMul` operand order and at the two
`fwd/side ? c == last : c == 0` ternaries, but neither rewrite improved the
score (see the reverted list), so it needs a joint slot/lifetime pass.

## Examined, not improved

| address | function | why |
| --- | --- | --- |
| `0x443d10` | `Car_FollowGround` | no missing call or store: the `pWorld->right = right` copy the diff shows as deleted exists in ours at `0x4443ab`; the 11-instruction difference is the `FIX_ABS`-of-`FixMul` expansion (`0x42e759..0x42e79d` computes the two absolute values in an order we do not reproduce) plus block order. |
| `0x42e450` | `Car_IntegrateWheelTravel` | the 8-instruction gap is register allocation in the two loops; our object is 1136 B against 1165 B of inventory, no call difference; the function's own comment already says MSVC6 picks other registers. |
| `0x494db0` | `CarPhysics_DrawBodyWheelAndSkidShadows` | our object 4544 B > 4510 inventory, the reported gap is the next function; same instruction count. |
| `0x497db0` | `CarPhysics_UpdateWheelContactPatches` | object 1472 B ≈ inventory 1471 B, same calls, 5 instructions of address arithmetic. |
| `0x486910` | `StageObject_RebuildMirroredTiltMatrix` | 75 vs 74 instructions, object 224 B > 206 inventory; the "gap" is padding/next function. |
| `0x45c820` neighbours | `WheelSpray_*`, `CarEffect_SpawnExhaustParticle`, `CarEffects_InitDebris` | object longer than inventory, no real gap. |
