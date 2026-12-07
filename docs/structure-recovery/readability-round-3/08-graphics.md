# Readability round 3 — renderer and mesh state (agent 8)

Files: `CMR2Decomp/Graphics.cpp`, `Graphics.h`, `Sprite.cpp`, `SceneNode.cpp`,
`SceneNode.h`, `Mesh.cpp`, `Mesh.h`. No other source file was edited.

Every rename is recorded in `scripts/renames/041-graphics.tsv` (38 applied rows
plus 11 `PROPOSAL` rows, 8 columns).

    python3 scripts/check_renames.py --allow-remaining scripts/renames/041-graphics.tsv
    # 38 renames checked, 11 proposals skipped, 0 failures, 1 warning

The warning is the `BillboardDef::field_0x20` row: its declaration is in
`Graphics.h`, but the only annotation available for the owning type is the
`GLOBAL` of the `g_glowDef` instance (0x006a2a70) in `Graphics.cpp`. The row
is correct; `check_renames.py` only looks for that address in the recorded
file.

## Names fixed, by kind

| Kind | Count | Names |
| --- | --- | --- |
| `CGraphics` static members | 2 | `m_keepBodfTextureFormat` (0x00520b14), `m_deviceCreated` (0x00660bfc) |
| Struct fields | 2 | `BillboardDef::rotation` (old `field_0x20`), `BillboardQuad::rotation` (old `field_0x54`) |
| Parameters | 34 | see below |

### CGraphics statics

* **`m_keepBodfTextureFormat`** — `Graphics_SetTextureStageState` (0x4a3dc0) is
  its only writer and `LoadDDSTexture` its only reader. At zero the loader
  clears the DXT flags (0x6000) of textures whose name ends in `BODF` and sets
  the uncompressed alpha format (bit 0); `StageTiming.cpp` passes 1 when
  `RallyData_GetFlag24()` is set, 0 otherwise, immediately before loading a car
  model. The name states the effect verified in the loader, not the unknown
  meaning of bit 24.
* **`m_deviceCreated`** — set TRUE by `CreateDirect3DDevice` (0x4a8450) after
  the first-device setup. No code reads it, so only the write proves it; the
  old round-2 candidate is now unambiguous enough to apply.

### Billboard rotation

`Billboard_Add` copies `BillboardDef::rotation` into `BillboardQuad::rotation`;
`Billboard_Draw` uses it as a 12-bit angle about the view axis
(`g_sinTable[angle & 0xfff]` and `[(angle + 0x400) & 0xfff]`). Both fields are
used only inside `Graphics.cpp`, so they were applied directly.

### Parameters

`param1`-style parameters of the functions defined in `Graphics.cpp`, renamed
with the value they carry (the declaration in `Graphics.h` was updated where
the function belongs to `CGraphics`):

* display/driver plumbing: `RecreateGraphicsDeviceAndResources`
  (`displayDriverIndex`, `renderDeviceIndex`), the two `SetSelected*Index`
  setters, `EnumerateAndProbeDisplayDevices` (`pDeviceBuffer`) and the four
  capability accessors (`displayDriverIndex`);
* stage-light colour setters: the six `Set*Colour*` methods (`value`);
* timer and texture-loader helpers: `Graphics_StartShapedInterpolationTimer`
  (`delay`, `holdAtEnd` — stored in the `InterpolationTimer` members of those
  names), `Graphics_LoadTextureRecordList` (`pRecord`, `pTextureDirectory`,
  `recordCount`, `recordType`), `Graphics_InitializeFlareTextureSurface`
  (`pRect`, whose `[2]`/`[3]` are the width/height), `Glow_AllocateEntryTable`
  (`capacity`, matching the already-named declaration in `Glow.h`),
  `ParticleEdit_SetField2CAndFlag5` (`value`);
* render-state setters: `Graphics_SetTextureStageState` (`keepFormat`) and
  `SetCachedSourceDestinationBlend` (`srcBlend`, `destBlend`);
* parameters the body never reads: `ConfigureDefaultRenderStates`
  (`unused1`, `unused2`), `CreateDirect3DDevice` (`unused1..3`) and
  `Graphics_CopyIntoFreeTextureSlot` (`unused`);
* the `Game_QueueVisibleSectorNodes` declaration in `Graphics.cpp` (`bit`; the
  only call in this file passes the view mask, and `Game.cpp` defines the same
  per-view bit).

## Matching validation

The parameter and field renames need no help. The two `CGraphics` statics need
the round-2 `FASTCMP_SYMS` bridge until the next full build (the symbol map in
`match.py` still has their old mangled names):

```
FASTCMP_SYMS="CGraphics::m_keepBodfTextureFormat=0x520b14,CGraphics::m_deviceCreated=0x660bfc" \
    python3 scripts/match.py Graphics.cpp Sprite.cpp SceneNode.cpp Mesh.cpp

Graphics.cpp: 169/198 exact (baseline 169)
Sprite.cpp: 12/18 exact (baseline 12)
SceneNode.cpp: 52/62 exact (baseline 52)
Mesh.cpp: 14/16 exact (baseline 14)
4 TUs in 1.2s
```

Without the bridge the stale map makes `CreateDirect3DDevice` (exact ->
99.59%), `LoadDDSTexture` (fz 81.76% -> 81.53%) and
`Graphics_SetTextureStageState` (exact -> 66.67%) look worse; with it they are
back at the baseline. `python3 scripts/build.py` re-learns the map, after which
the environment variable is not needed.

## Left alone, and what is still missing

| Name | What is known / missing |
| --- | --- |
| `g_unk0x005210d0`, `g_unk0x006dfdf8` | 0.5 and `1.0 - 0.5`, written only by the `.CRT$XCU` initialiser `Graphics_InitializeShadowGeometryStorage`; no reader in the analysed code, so the shadow quantity they scale is unknown. |
| `CGraphics::m_unk0x0072d56c`, `CGame::m_unk0x0059ce18/ce20`, `g_unk0x00597cc0`, `g_unk0x0067f228`, `g_unk0x0059be74`, `g_unk0x005210ac` | Fully traced, but every one has users outside this file group; they are `PROPOSAL` rows below. |
| `Mesh::field_0x104[4]`, `field_0x108[4]`, `field_0x111`, `field_0x118`, `field_0x11c`, `field_0x2c` | Copied/cloned or zeroed by `Mesh_CloneInto`, `Mesh_Alloc` and SceneNode's shadow-mesh setup, never read. `field_0x108` only serves as the LOD-record stride via `offsetof`. |
| `Mesh::field_0x0[0xc]`, `field_0x1c`, `MeshTriangle::field_0x2`, `field_0x46`, `MeshPart::field_0x4`, `field_0x18` | No access at all in the tree. |
| `SceneNode::field_0x2e`, `field_0x34[0x24]`, `field_0x15c[0x10]`, `field_0x17d[3]` | No access in the tree; pure layout. |
| `StageObjectDraw::field_0x10/0x14/0x15/0x1c/0x30/0x44/0x54` | Never accessed in `Graphics.cpp`; the struct is the private drawing copy of `Game.cpp`'s. |
| `D3DTextureManager::field_0x344`, `field_0x348` | `field_0x348` is only cleared in `StageObject_FreeAll` (next to the `vertexBufferFill[]` reset); `field_0x344` is never accessed. Candidate "vertex buffer usage" but not provable. |
| `D3DDeviceCapsCache::field0x0`, `DDEnumDeviceBufferEntry::unknown18`/`unknown3C`, `RenderDeviceInfo::field_0xb0` | Never accessed (`field0x0` only memset). |
| 904 `fieldN_0x..` members of `Graphics` | Padding/untraced bytes of the DirectX layout. Six are actually used: the four words at 0x26c and the two DWORDs at 0x13c/0x140 hold a full-screen `(0, 0, resX, resY)` rectangle copied as two packed pairs. They were left under the `fieldNNN` scheme because the surrounding blob is still untraced; the evidence is recorded here so the next round can lift them as a `RECT` member. |
| `iHorzRes`, `iVertRes`, `iVar6`, `cx` in `CreateSelectedDisplayAndRenderDevice` | Declared and initialised to 0, never referenced afterwards. Renaming `iVar6` would be a guess and removing them risks the frame layout, so they stay. |

## Cross-file proposals (in the TSV as `PROPOSAL`, not applied)

| Address | Old | Proposed | Users |
| --- | --- | --- | --- |
| 0x0059ce18 | `CGame::m_unk0x0059ce18` | `CGame::m_drawnMeshTriangleCount` | `Game.h/.cpp`, `Graphics.cpp` |
| 0x0059ce20 | `CGame::m_unk0x0059ce20` | `CGame::m_drawnOverlayTriangleCount` | `Game.h/.cpp`, `Sprite.cpp`, `Graphics.cpp` |
| 0x0072d56c | `CGraphics::m_unk0x0072d56c` | `CGraphics::m_stageSectorsBuilt` | `Graphics.h/.cpp`, `Game.cpp`, `Sector.cpp` |
| 0x00597cc0 | `g_unk0x00597cc0` | `g_cameraAlignedWorldMatrix` | `Graphics.cpp`, `Game.cpp` |
| 0x0067f228 | `g_unk0x0067f228` | `g_stageObjectCount` | `Graphics.cpp`, `Mesh.cpp`, `Sector.cpp`, `StageObjects.cpp` |
| 0x0059be74 | `g_unk0x0059be74` | `g_meshDrawIndices` | `Graphics.cpp`, `Game.cpp` |
| 0x005210ac | `g_unk0x005210ac` | `g_fpsWarmup` | `Graphics.cpp`, `main.cpp` |
| 0x0067b124 | `Mesh::field_0x10` | `Mesh::vertexCount` | `Mesh.h/.cpp`, `Graphics.cpp`, `Game.cpp`, `SceneNode.cpp`, `Sector.cpp`, `StageObjects.cpp` |
| 0x0067b124 | `MeshTriangle::field_0x2c` | `MeshTriangle::drawTextureIndex` | `Mesh.h`, `Mesh.cpp`, `Graphics.cpp`, `Game.cpp` |
| 0x0067b124 | `MeshTriangle::field_0x30` | `MeshTriangle::reflectionTextureIndex` | `Mesh.h`, `Graphics.cpp`, `Game.cpp` |
| 0x0067b124 | `Mesh::field_0x114` | `Mesh::cameraDistance` | `Mesh.h`, `Game.cpp`, `Graphics.cpp` |

When the two class-static rows are applied, the same bridge is needed for them
until the next build:

```
CGame::m_drawnMeshTriangleCount=0x59ce18,CGame::m_drawnOverlayTriangleCount=0x59ce20,CGraphics::m_stageSectorsBuilt=0x72d56c
```

Plain globals resolve through their `GLOBAL` annotations and struct fields need
no bridge. `g_fpsWarmup` already exists as a macro alias in `Graphics.cpp`
(`#define g_fpsWarmup g_unk0x005210ac`); applying the proposal removes the
macro.

## Note on the work list

`readability_worklist.py Graphics.cpp` reports 29 unknown *identifier
occurrences*, which are 11 distinct symbols: 2 were applied here
(`m_keepBodfTextureFormat`, `m_deviceCreated`), 7 are cross-file proposals
above (`m_stageSectorsBuilt`, the two `CGame` counters, four globals) and 2 are
the no-reader shadow constants. There is no second set of hidden globals in
these files; the bulk of the round-3 work in this group is the field/parameter
cleanup recorded in the TSV.
