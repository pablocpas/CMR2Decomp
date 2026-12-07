# Code recovery round 1 — `Graphics.cpp` / `Graphics.h` (agent 3)

Files edited: `CMR2Decomp/Graphics.cpp` and `CMR2Decomp/Graphics.h`. The
header change is a comment block only (see "The unread zone"): the typed
version was written and measured but reverted because it moved code in
unrelated functions. No other TU was touched and every user of `Graphics`
compiles and scores unchanged.

Gate:

    $ python3 scripts/match.py Graphics.cpp
    Graphics.cpp: 169/198 exact (baseline 169)
      better   0x4a6e30 CGraphics::LoadDDSTexture: 56.31% -> 57.46%
      worse fz 0x4a6e30 CGraphics::LoadDDSTexture: 81.76% -> 80.85%

The exact count is kept. The one fz dip is the restored `LoadDDSTexture`
statements, explained in its section: the new instructions have exact
counterparts in the original but `match.py` counts the differing stack offsets
of both sides once the instruction is present, while a *missing* instruction is
cheaper for the fuzzy ratio. It is the only way I found to write the statements
whose offsets land 8 bytes lower than the original's frame; the other candidate
shapes (two extra `Texture` locals, cached member addresses) were tried and
scored worse (see below). If the strict "no fuzzy drop" rule outranks the
recovery, deleting the four added lines of the bump branch is the whole revert;
nothing else in `Graphics.cpp` changed.

## Result table

| addr | function | orig/ours before | orig/ours after | score before → after | fz before → after | outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 0x4a6e30 | `CGraphics::LoadDDSTexture` | 453 / 435 | 453 / 445 | 56.31 → **57.46** | 81.76 → 80.85 | **restored** 4 statements in the bump-map branch |
| 0x4a52d0 | `CGraphics::BlendPixel` | 303 / 278 | 303 / 278 | 44.75 → 44.75 | 63.34 → 63.34 | complete; gap is widened copies/slots of the channels |
| 0x4a6710 | `CGraphics::LoadTGATexture` | 567 / 547 | 567 / 547 | 58.17 → 58.17 | 76.84 → 76.84 | complete; gap is hoisted word zero-extensions |
| 0x4bc490 | `Flare_SampleVisibility` | 439 / 423 | 439 / 423 | 39.21 → 39.21 | 67.98 → 67.98 | complete; x/y/w/h are `short` in the original |
| 0x4a91b0 | `EnumTextureFormatsCallback` | 394 / 381 | 394 / 381 | 42.84 → 42.84 | 81.03 → 81.03 | complete; gap is duplicated bit-loop `mov`s |
| 0x4b0110 | `Particle_UpdateAll` | 307 / 298 | 307 / 298 | 47.27 → 47.27 | 74.71 → 74.71 | complete; original uses `&p->age` as loop base |
| 0x4b0480 | `Particle_DrawAll` | 203 / 196 | 203 / 196 | 56.64 → 56.64 | 80.20 → 80.20 | complete |
| 0x4b11c0 | `Billboard_Add` | 243 / 237 | 243 / 237 | 71.67 → 71.67 | 84.17 → 84.17 | complete |
| 0x4a8c30 | `CGraphics::EnumeratePreferredHalDevices` | 94 / 88 | 94 / 88 | 69.23 → 69.23 | 87.91 → 87.91 | complete |
| 0x4b67f0 | `Mesh_GetShadowCylinder` | 395 / 389 | 395 / 389 | 63.78 → 63.78 | 91.33 → 91.33 | complete |
| 0x4a6370 | `CGraphics::LoadTGABumpMap` | 276 / 271 | 276 / 271 | 63.62 → 63.62 | 83.36 → 83.36 | complete |
| 0x4a4d30 | `CGraphics::RemapTextureAlpha` | 234 / 230 | 234 / 230 | 67.24 → 67.24 | 84.05 → 84.05 | complete |
| 0x4b1530 | `Billboard_Draw` | 301 / 297 | 301 / 297 | 58.86 → 58.86 | 71.24 → 71.24 | complete |
| 0x49c680 | `Graphics_DrawMeshTextureBatches` | 99 / 98 | 99 / 98 | 89.34 → 89.34 | 93.40 → 93.40 | complete; one local pair swapped |
| 0x4b9910 | `Graphics_LoadTextureRecordList` | 151 / 150 | 151 / 150 | 86.38 → 86.38 | 92.36 → 92.36 | complete |
| 0x4b06a0 | `Particle_Interpolate` | 88 / 87 | 88 / 87 | 50.29 → 50.29 | 88.00 → 88.00 | complete |

For every one of the 16 the *call count* of the original and of our code is
identical (`call` instructions on both sides of `match.py`), which is the
strongest single indicator that no call, and normally no statement, is missing.
The `gap` column of the work list is dominated by `mov`s, by stack-slot
placement and by loop-invariant values the original keeps in a frame slot.

## 0x4a6e30 `CGraphics::LoadDDSTexture` — recovered

The bump-map branch of the original (`0x4a721f..0x4a726b`) after the
`memset(&desc, 0, sizeof(desc))` (`mov ecx,0x1f; xor eax,eax; rep stosd`):

    4a722c  8b 4c 24 24      mov ecx,[esp+0x24]        ; width
    4a7230  8b 44 24 1c      mov eax,[esp+0x1c]        ; height
    4a7234  89 4c 24 34      mov [esp+0x34],ecx        ; desc.dwWidth
    4a7238  8b 0d 78 0b 52 00   mov ecx,[0x520b78]     ; m_pTextureManager
    4a723e  c7 44 24 28 7c 00 00 00   mov dword [esp+0x28],0x7c   ; desc.dwSize
    4a7246  c7 44 24 2c 07 10 00 00   mov dword [esp+0x2c],0x1007 ; desc.dwFlags
    4a724e  89 44 24 30      mov [esp+0x30],eax        ; desc.dwHeight
    4a7252  c7 84 24 90 00 00 00 00 18 00 00   mov dword [esp+0x90],0x1800 ; ddsCaps.dwCaps
    4a725d  8b b1 54 03 00 00   mov esi,[ecx+0x354]    ; textureInfo2
    4a7263  ...             rep movsd                 ; dpf = textureInfo2->desc.ddpfPixelFormat
    4a727a  c7 44 24 70 20 00 00 00   mov dword [esp+0x70],0x20  ; dpf.dwSize

0x1007 = `DDSD_CAPS|DDSD_HEIGHT|DDSD_WIDTH|DDSD_PIXELFORMAT`, 0x1800 =
`DDSCAPS_TEXTURE|DDSCAPS_SYSTEMMEMORY`. Our source only had the `ddsCaps` and
the pixel format, so `CreateSurface` was called with a zeroed `dwFlags`,
`dwSize`, `dwWidth` and `dwHeight`. Restored:

    memset(&desc, 0, sizeof(desc));
    desc.dwSize = sizeof(desc);
    desc.dwFlags = DDSD_CAPS | DDSD_HEIGHT | DDSD_WIDTH | DDSD_PIXELFORMAT;
    desc.dwHeight = height;
    desc.dwWidth = width;
    desc.ddsCaps.dwCaps = DDSCAPS_TEXTURE | DDSCAPS_SYSTEMMEMORY;
    ...

That is also the only place where the function's `width`/`height` locals are
read again; in our version they were dead after the dimensions check.

### Why the remaining 8 instructions and the 0.9 fz are not recovered

Original frame `sub esp,0x2f4`; ours `sub esp,0x1b8`. Laying the two out:

* original: `desc` at 0x28, a full `Texture` at 0xa4 (its `pSurface` at 0x1b8
  is the staging surface — the code passes `&local` to `CreateSurface` and uses
  `[esp+0x1b8]` as the pointer everywhere), `tmpTexture` at 0x1d4..0x303;
* ours: `desc` at 0x24, a plain `IDirectDrawSurface7 *pTemp` at 0x1b8,
  `tmpTexture` at 0x98..0x1c7.

So the original declares **two `Texture` locals** and uses the first one's
`pSurface` directly instead of a pointer. I tried exactly that
(`Texture stagingTexture;` with `stagingTexture.pSurface` in place of `pTemp`):
the frame became `0x2ec` and every slot moved 8 bytes closer (the remaining 8
bytes are the two cached `&pDDS->desc.dwWidth`/`&pDDS->desc.dwHeight` addresses
the original keeps at 0x10/0x14 and reloads at both `CreateTextureSurface`
calls). With that structure `LoadDDSTexture` scored 55.23 / fz 80.40, i.e.
worse than the plain-pointer form, and explicitly forcing the two cached
addresses (`DWORD *pWidth = &pDDS->desc.dwWidth;`) folded back to direct loads
and scored 55.23 / fz 80.18. All four variants restore the statements; the
plain-pointer one (57.46) is the best of them, so that is the one kept.

## The other recovered candidates, examined but not improved

* **0x4a52d0 `BlendPixel`** — the source body is complete (same calls, same PACK_CHANNEL
  chain, same blend). What the original does that ours does not is keep three
  widened copies of the channels: `r` at `[esp+0x20]` and `[esp+0x24]`, `g` as
  a dword at `[esp+0x28]` *and* as a byte at `[esp+0x1c]`, `b` as a dword at
  `[esp+0x30]`/`[esp+0x10]` and as a byte at `[esp+0x14]`; the blend reads the
  input channel with `mov eax,[esp+0x1c]; and eax,0xff` (0x4a5446, 0x4a545b,
  0x4a5480). Declaring the three channels `BYTE` (only the inputs are bytes; the
  blend result still goes through a dword `fistp`) raises our code from 278 to
  312 instructions against the original's 313 — the statement/instruction
  structure is then right. It drops fz to 59.84 because the frame is then
  `0x18` against the original's `0x28` and every r/g/b slot differs, so it was
  reverted. This is the best lead for a later round: `BYTE r, g, b;` plus the
  four missing dword temporaries.
* **0x4a6710 `LoadTGATexture`** — nothing is missing. The 20 instructions live
  in the 32-bit branch preheader: the original hoists five word zero-extensions
  out of the y loop, `mov eax,[esp+0x54]; and eax,0xffff; mov [esp+0x40],eax`
  (aShift twice), `... [esp+0x28] ... 0x2c` (bShift), `... [esp+0x1c] ... 0x34`
  (gShift), `... [esp+0x5c] ... 0x44` (rShift), at 0x4a69c8..0x4a6a0d, after
  `cmp ax,0x20; jne`. Our compiler loads/sign-extends the same locals at each
  use inside the loop. The 16-bit branch has the same hoist for aShift
  (0x4a6980). Making the four shifts `unsigned short` in the source does not
  reproduce it and costs score (58.17 → 55.13 / fz 76.84 → 62.98), so the
  mixed `short`/`unsigned short` declarations are unchanged.
* **0x4bc490 `Flare_SampleVisibility`** — complete (all calls and stores
  match). The original keeps `x`, `y`, `w`, `h` as four adjacent **shorts**:
  it writes `mov word [esp+0x10],cx` (x), `[esp+0x14],bx` (w), `[esp+0x12],ax`
  (y), `[esp+0x16],dx` (h) and tests them with word compares
  (0x4bc5e9..0x4bc650). Our source has `short x; int y; int w; short h;`, which
  is why 16 instructions are shorter. Changing `y`/`w` to `short` gives 429/439
  instructions but fz 66.13 (from 67.98); reverted. The same shape also shows
  the original caching `resX` (edi) and `resY` (`[esp+0x18]`) at entry.
* **0x4a91b0 `EnumTextureFormatsCallback`** — complete. The 13-instruction gap is
  the original's duplicated `mov`/`shr` copies for each of the four bit counts
  and its `BOOL result = TRUE` materialised at entry (`mov eax,1` before the
  first `push`, 0x4a91b0) instead of in the epilogue. Nothing to add.
* **0x4b0110 `Particle_UpdateAll`** — complete; no missing statement. The
  original's induction pointer is biased to `&p->age`: `lea edi,[eax+0x44]`
  (0x4b0132) and `add edi,0x68` (0x4b0467), so members appear as `[edi-0x44]`,
  `[edi-0x1c]`, `[edi+0x13]`, ...; ours walks `p` from offset 0. The nine extra
  instructions are two `mov` copies in the `type0x52 = type0x56` block
  (0x4b02a9..0x4b02b4) and the `&p->position` reload
  (`lea eax,[edi-0x40]; mov ebx,[eax]; mov ecx,[eax+4]; mov eax,[eax+8]`,
  0x4b026b). Rewriting the loop as an indexed one did not change valid code
  generation here and was not kept.
* **0x49c680 `Graphics_DrawMeshTextureBatches`** is the closest non-exact
  function in the TU (stack slots 99.49%): `total` and the loop-local `texture`
  occupy swapped dwords (`[esp+0x18]`/`[esp+0x10]`) and the `cmp` operands are
  exchanged. Renaming `total`, `count` and `texture` (8 names), hoisting
  `texture` to function scope, changing its type to `unsigned int` and moving
  the declarations around all leave the allocation identical, so this is a
  register-allocator tie, not missing code.

## The unread zone: three `Texture` records

**Conclusion: `0x20..0x3b3` is three 0x130-byte `Texture` records** (the
primary-surface holder, the back-buffer/frontend-fill holder and the Z-buffer
holder), plus four bytes of padding before `pDD`. It is *not* a DirectX
capability structure and it is not unused.

Evidence:

1. **No direct reference, one pointer only.** A scan of the original `.text`
   finds no absolute reference to `0x660830..0x660bfc`: the only dword equal to
   `&g_graphics` in the whole image is the initialiser of `g_pGraphics` at
   `0x520b74`. `g_graphics` itself is in BSS (the PE file image ends at
   `0x52a000`; `0x660830` is beyond `.data`), so it is zero-filled and has no
   initialiser to inspect.
2. **Register-relative access.** Following every `mov reg,ds:0x520b74` until
   `reg` is overwritten leaves exactly these accesses inside `0x20..0x3af`:
   `0x134`, `0x13c`, `0x140`, `0x264`, `0x26c`, `0x26e`, `0x270`, `0x272`,
   `0x394`. (A first, looser pass also reported `call [reg+0x20]`/`[+0x50]`,
   `0x2c`, `0x30`, `0x46`, `0x120`, `0x122`, `0x350`..`0x364`, `0x370`: those
   instructions run on `m_pTextureManager` (`0x520b78`), on a `Texture*` or
   were objdump sliding through data, and are not accesses to `Graphics`.)
3. **Size arithmetic.** `sizeof(Texture) == 0x130` (verified by compiling a
   probe with the project's MSVC6). Three of them occupy `0x20..0x3af`
   (`3 * 0x130 == 0x390`), leaving `0x3b0..0x3b3` before `pDD`. The three
   "surface pointer" fields sit at exactly `block + 0x114` =
   `offsetof(Texture, pSurface)`:
   `0x20 + 0x114 = 0x134` (`pPrimarySurface`),
   `0x150 + 0x114 = 0x264` (`pBackBufferSurface`),
   `0x280 + 0x114 = 0x394` (`pSurface3`).
4. **The block's members are the Texture's members.**
   * `0x26c/0x26e` are written as two words and read as one dword
     (`field590_0x26c`/`field591_0x26e`), i.e. `Texture::field_0x11c`/
     `field_0x11e`;
   * `0x270/0x272` are set from `resX`/`resY` (`CreateSelectedDisplayAndRenderDevice`,
     0x4a7fca/0x4a7fda): `Texture::width`/`height`;
   * the primary block's `0x13c/0x140` receive a dword copy of those four words
     (`LPDWORD pField590AsDword = (LPDWORD)&g_pGraphics->field590_0x26c;` at
     0x4a7fe6/0x4a7ff2), i.e. the first Texture's `field_0x11c` pair and
     `width`/`height` pair;
   * the third block's `pSurface` is created from a Z-buffer descriptor
     (`CreateDirect3DDevice`, `CreateSurface(&zBufferDesc, &g_pGraphics->pSurface3)`,
     0x4a8450 sequence) and attached to the back buffer.
5. **Why the second record is addressed as a byte.** 315 call sites pass
   `&g_pGraphics->field309_0x150` to `Sprite_FillRect(BYTE *unused, ...)`. The
   address taken is `g_graphics + 0x150`, i.e. the address of the second
   `Texture`; the decompiler kept the first byte of it as `field309_0x150`
   because the callee's parameter is a `BYTE *`. That is the frontend's 2D fill
   target, which is why the second record's width/height are kept equal to the
   display resolution.
6. Everything else in the three records (the texture id, the 122-byte name,
   blend mode, the per-format flags, the archive pointer) is never read or
   written by any analysed code; the object is zeroed at load. That is exactly
   the run of one-byte `fieldN_0x..` declarations the round started from.

### What was typed, and why it is not in the header

`Graphics.h` documents the three records in a comment instead of spelling out
the types. I wrote the typed version first — three `Texture` members in
anonymous unions, so that the promoted names the rest of the tree uses stay
valid at the same offsets and no call site anywhere has to change — and it
compiled to the same instructions for `Graphics.cpp`'s own functions. But any
change to the type table of this header moves *other* TUs through MSVC6's
type-id ordering, exactly as `CLAUDE.md` warns for shared headers:

* typing all three records: `Sprite.cpp` lost `Quad2D_DrawLayer`
  (`mov esi,[esp+0x10]` hoisted one line, exact → 99.57);
* typing only the first two / first+third / last two: no change;
* typing the first two plus the third with another byte-field spelling:
  `Graphics.cpp` lost `Graphics_DrawMeshLOD` (exact → 98.90).

Each individual record and every pair is safe, but some combinations are not,
and which line moves depends on the spelling of the byte fields, i.e. it is a
type-ordering tie, not semantics. Losing an exact function elsewhere is not
acceptable, so the types stay in the comment; the layout below is exact and can
be dropped in if a later round accepts rebuilding the type order:

    union {
        Texture primarySurfaceTexture;                  // 0x20
        struct {
            unsigned char field14_0x20[0x114];          // Texture header/name
            IDirectDrawSurface7 *pPrimarySurface;       // 0x134 = pSurface
            unsigned char field294_0x138[4];            // 0x138 blendMode
            DWORD field295_0x13c;                       // 0x13c field_0x11c+0x11e
            DWORD field296_0x140;                       // 0x140 width+height
            unsigned char field297_0x144[0xc];          // 0x144 flags/pArchive
        };
    };
    union {
        Texture backBufferTexture;                      // 0x150
        struct {
            unsigned char field309_0x150;               // 0x150 textureId
            ... (0x113 bytes)
            IDirectDrawSurface7 *pBackBufferSurface;    // 0x264 = pSurface
            ...
            WORD field590_0x26c; ... field593_0x272;    // 0x11c/0x11e/width/height
        };
    };
    union {
        Texture zBufferTexture;                         // 0x280
        struct {
            unsigned char field882_0x280[0x114];
            IDirectDrawSurface7 *pSurface3;             // 0x394 = pSurface
            unsigned char field883_0x398[0x18];
        };
    };
    unsigned char field907_0x3b0; ... field910_0x3b3;   // padding
    LPDIRECTDRAW7 pDD;                                  // 0x3b4

Names chosen from the evidence: `primarySurfaceTexture` (its `pSurface` is the
DD primary surface), `backBufferTexture` (its `pSurface` is the back buffer and
it is the sprite-fill target whose width/height are the screen size) and
`zBufferTexture` (its `pSurface` is created from the Z-buffer descriptor and
attached to the back buffer).

### Offset/size verification

`LayoutChecks.cpp` (which contains `sizeof(Graphics) == 0x3cc` and
`offsetof(Graphics, field309_0x150) == 0x150`) compiles, and compile probes
give: `offsetof(pPrimarySurface)=0x134`, `pBackBufferSurface=0x264`,
`pSurface3=0x394`, `field590_0x26c=0x26c`, `field295_0x13c=0x13c`,
`field309_0x150=0x150`, `pDD=0x3b4`, `pDD7=0x3b8`, `field913_0x3bc=0x3bc`,
`sizeof(Graphics)=0x3cc`.

Note for the round brief: the named field that resumes the object is **`pDD`
at 0x3b4**, not 0x3b0 (the original accesses `pDD7` as `[g_pGraphics+0x3b8]`,
e.g. in `LoadDDSTexture`). The four bytes at `0x3b0..0x3b3` are padding; they
are kept as `field907_0x3b0..field910_0x3b3`.

## Left as they are

* The three `Texture` records keep the byte fields (the typed version was
  measured and reverted, see above). No original name for their unused members
  can be recovered: nothing reads them; `Graphics.h` now documents the three
  records and their used members in a comment.
* The 4-byte padding `0x3b0..0x3b3`.
* `BlendPixel`'s channel types (`int r, g, b;`): the `BYTE` variant is the
  likely original but loses 3.5 fz points on slot placement (see above).
* `Flare_SampleVisibility`'s `int y`/`int w`: the original's four `short`s are
  proven by the word stores but the change loses 1.85 fz points.
* `LoadTGATexture`'s shift declarations: the original hoists their
  zero-extensions; reproducing that from the source makes the score worse.
