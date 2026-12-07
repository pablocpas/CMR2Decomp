# Code recovery round 2 — `Graphics.cpp` (agent 2)

Files edited: `CMR2Decomp/Graphics.cpp` only. `Graphics.h` is unchanged and no
other TU was touched. (An intermediate experiment changed `Texture.h`'s
`WORD depths[4]` to `short depths[4]`; it was reverted because the same codegen
is reachable through local casts and the header is shared with ten TUs, several
of them being edited by other agents.)

Gate:

    $ python3 scripts/match.py Graphics.cpp
    Graphics.cpp: 169/198 exact (baseline 169)
      better   0x4a52d0 CGraphics::BlendPixel: 44.75% -> 45.73%
      better   0x4bc490 Flare_SampleVisibility: 39.21% -> 43.48%
      better   0x4a6710 CGraphics::LoadTGATexture: 58.17% -> 58.89%

No exact function was lost. Every change is statement/declaration order or a
local type/cast; no behaviour changed.

## Result table

| addr | function | orig/ours before | orig/ours after | score before → after | fz before → after | outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 0x4a52d0 | `CGraphics::BlendPixel` | 303 / 278 | 303 / 283 | 44.75 → **45.73** | 63.34 → **66.55** | byte channel inputs restored, depth casts |
| 0x4a6710 | `CGraphics::LoadTGATexture` | 567 / 547 | 567 / 547 | 58.17 → **58.89** | 76.84 → **77.38** | assignment order before/inside the loops |
| 0x4bc490 | `Flare_SampleVisibility` | 439 / 423 | 439 / 435 | 39.21 → **43.48** | 67.98 → **83.98** | `short clip[4]` copied as two dwords + slot names |
| 0x4a91b0 | `CGraphics::EnumTextureFormatsCallback` | 394 / 381 | 394 / 381 | 42.84 → 42.84 | 81.03 → 81.03 | unchanged: register allocation only |

## 0x4bc490 `Flare_SampleVisibility` — the big one (fz +16)

### The shape

The original keeps the clipped rectangle as **four adjacent shorts**, and
copies it from `g_flareRect` as **two dwords**:

    4bc5bb  mov  edx,[0x8164d0]      ; g_flareRect[0], g_flareRect[1]
    4bc5c1  mov  eax,[0x8164d4]      ; g_flareRect[2], g_flareRect[3]
    4bc5ca  mov  [esp+0x10],edx      ; x, y
    4bc5d1  mov  [esp+0x14],eax      ; w, h
    ...
    4bc5dd  test dx,dx               ; x
    4bc60d  mov  ax,[esp+0x12]       ; y
    4bc617  mov  dx,[esp+0x16]       ; h
    4bc603  mov  bx,[esp+0x14]       ; w
    4bc608  mov  cx,[esp+0x10]       ; x

Round 1 declared `short y; short w;` but wrote the four assignments one by one:
the compiler then merged the *loads* into two dword loads but not the *stores*,
and the frame came out 4 bytes short (0xe8 vs 0xec). Declaring the four as one
array and copying them as two dwords makes both the loads and the stores match:

    short clip[4];
    ...
    ((DWORD *)clip)[0] = ((DWORD *)g_flareRect)[0];
    ((DWORD *)clip)[1] = ((DWORD *)g_flareRect)[1];

The array also guarantees the adjacency; the direct `*(DWORD *)&x` form (below)
does not. With this, ours stores/reads x/y/w/h at exactly 0x10/0x12/0x14/0x16,
`resY` at 0x18, `count` 0x20 and `resX` 0x24 like the original, and the frame is
0xec, i.e. identical to the original's. `short` (not `int`) for all four is
required: the original tests and writes them with word ops throughout.

### Slot tie of the three bit counts

After the array the only remaining slot mismatch was the pair of bit counts
(`gBits`/`bBits` in our source): MSVC6 orders equal-use slots by variable name.
`scripts/rename_search.py` found that naming the green/blue counts `n` and `k`
reproduces the original slots (the two decompiled-but-unused `int k, n` locals
take the old names). Score 40.14 → 43.48 and fz 75.94 → 83.98, frame 0xe8 → 0xec.
The rename is documented in the declarations; the two unused locals keep the
frame size (the original has them too: the decompiler emitted them unused).

### What was tried and reverted

* `*(DWORD *)&x = *(DWORD *)&g_flareRect[0];` with four separate `short`
  declarations: fz 73.64, but it **miscompiles**. MSVC6 does not track that a
  4-byte store to `x` initialises `y`: the generated code kept the pair in a
  register, then in the `x < 0` else-path did `xor eax,eax` (zeroing `y`) and
  later tested `y` from the slot that holds `area`, which is never written as a
  word there. The code is not the original function, so the score rise is not
  progress. Reverted; the array form is the same shape without the UB.
* `short y; short w;` with four separate assignments (round 1): 429/439,
  fz 66.13. Re-measured; superseded by the array form.
* `Texture.h`: `WORD depths[4]` → `short depths[4]` gave the same BlendPixel gain
  below (the original sign-extends depths), but the header is included by ten
  other TUs and other agents are editing several of them, so it was reverted in
  favour of local `(short)` casts.

## 0x4a52d0 `CGraphics::BlendPixel` (fz +3.2)

The source colour is read into **byte** variables, then widened into the `int`
r/g/b that the packing uses; the float blend multiplies the byte channels:

    BYTE cr, cg, cb;
    ...
    cr = pColour[0];
    cb = pColour[2];
    cg = pColour[1];
    r = cr;
    b = cb;
    g = cg;
    ...
    r = (int)FTOI(__int64, X87S_ADD(X87S_MUL(X87S_FILD(float, cr), f), ...));

Evidence for the byte inputs: in the blend the original widens each source
channel from a byte before the `fild` (`mov eax,[esp+0x1c]; and eax,0xff;
mov [esp+0x44],eax; fild [esp+0x44]` for g, `[esp+0x14]` for b) and the red
channel lives in `eax` as a byte from the entry (`mov al,[pColour]; ... and
eax,0xff`). The blend *results* are ints: the original does `fistp qword
[esp+0x28]; mov edi,[esp+0x28]` and packs `edi` directly. That is exactly
"byte inputs, int results", which the source above produces; it also reproduces
the two dword stores per channel the original makes when widening:
`mov [esp+0x20],edx; mov [esp+0x1c],edx` (r), etc.

The other change is the destination channel extraction. The original reads the
depth with a **sign-extending word load**:

    4a53e0  movsx ecx, WORD PTR [esi+0x65ab22]   ; depths[1]
    4a53fe  movsx ecx, WORD PTR [esi+0x65ab24]   ; depths[2]
    4a5405  ...
    4a541b  neg   ecx

Our source cast them to `(BYTE)`, which compiles to `xor ecx,ecx; mov cx,WORD`
(two instructions, zero-extended). Writing `(short)` on the depth in the three
`dst[]` statements gives the original's single `movsx`, without touching the
shared `LockedTexture::depths` declaration. (Same behaviour; stored depths are
0..7 in practice, and the original sign-extends whatever is there.)

### What was tried and reverted

* `BYTE r, g, b;` for all three channels, results written back to the bytes
  (round 1): 312 instructions, fz 59.84 — the blend results must be ints.
* `int r, g, b` with `X87S_FILD(float, (BYTE)r)` (no byte locals): 292
  instructions, fz 64.54. The blend then matches (each operand is homed to a
  temp) but the entry/exit is further away.
* All four shift declarations `unsigned short` (see LoadTGATexture below):
  fz 62.98.

Remaining gap: 20 instructions, spread over the entry block (the original keeps
the red byte in `eax` and pushes `edi` before loading `resX`, ours reloads it
after the byte stores) and the two blend blocks, whose input homes differ
(original homes every widened channel in the `pColour` argument slot at 0x44,
ours uses 0x18/0x20/0x28 because more of our channels stay in slots). The
source shapes that would move those homes (no byte locals, or byte results)
were measured above and score lower.

## 0x4a6710 `CGraphics::LoadTGATexture` (fz +0.54, score +0.72)

Complete function; the gap is in how the shift/depth loops are spelled.

1. The four shift loops assign `mask` **before** `i`:

       mask = rMask;                                   // was: for (i = 0, mask = rMask; ...)
       for (i = 0; i < 32 && !(mask & 1); i++)
           mask >>= 1;
       rShift = (BYTE)i;

   The original's loop head is `mov ecx,edx; xor eax,eax; test cl,1`, i.e. the
   mask load precedes `i = 0`. The depth loops keep the comma form: their head
   in the original is `xor eax,eax` before `mov ecx,edx`, the opposite order.
   Score 58.17 → 58.71 on its own (same instruction count).

2. The 16-bit sampling loop assigns the channels in the original's order,
   `b` (p[2]) first, then `r` (p[0]), then `g` (p[1]):

       4a6a3c  mov cl,[eax+2]      ; b = p[2]
       4a6a3f  mov dl,[eax]        ; r = p[0]
       4a6a4d  mov bl,[eax+1]      ; g = p[1]

   Score 58.71 → 58.89, same fz.

### What was tried and reverted

* All four shifts `unsigned short` (round 1): 554 instructions, 55.13, fz 62.98.
  The `and 0xffff` hoists appear (partially) but the mask/shift/depth slots move
  and the fuzzy score collapses; the mixed `short`/`unsigned short`
  declarations are closer to the original's frame layout. Re-measured with the
  reordered loops: 55.66, fz 63.51 — still worse.
* `scripts/rename_search.py 0x4a6710`: 297 candidates, no rename helps.
* The 32-bit branch preheader still hoists only the `aShift` copies instead of
  the original's five (`aShift` twice, `bShift`, `gShift`, `rShift`); the
  unsigned-short variant above produces more of them but loses the frame. Left
  as documented by round 1.

## 0x4a91b0 `CGraphics::EnumTextureFormatsCallback` — no change

The instruction diff is register allocation (eax/ecx/edx/esi/edi permutations)
plus the two `rBits`/`bBits` slots being exchanged (0x10/0x28). The 13 missing
instructions are one duplicated epilogue (ret/pops) and four `mov eax,1` in the
return tails, but every attempt to force them is a no-op or worse:

* `return result;` → `return D3DENUMRET_OK;` (the constant): no change (the
  compiler already knows `result` is 1).
* `HRESULT result = D3DENUMRET_OK;` initialised at the declaration instead of a
  separate assignment: no change.
* `unsigned int rBits/gBits/bBits/aBits` → `int`: no change at all.
* `scripts/rename_search.py 0x4a91b0`: 126 candidates, no rename helps. The
  0x10/0x28 swap is an allocator tie that the names cannot move.

Left as it is: the function is complete (same calls, same stores), fz 81.03.
