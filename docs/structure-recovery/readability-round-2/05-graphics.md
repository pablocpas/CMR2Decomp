# Readability round 2 — renderer state (agent 5)

Files: `CMR2Decomp/Graphics.cpp`, `Graphics.h`, `Sprite.cpp`, `SceneNode.cpp`,
`SceneNode.h`, `Mesh.cpp`, `Mesh.h`. No other source file was edited.

Every applied rename is recorded in `scripts/renames/028-graphics.tsv`
(99 applied rows plus 7 `PROPOSAL` rows for the cross-file renames, 8 columns).

    python3 scripts/check_renames.py --allow-remaining scripts/renames/028-graphics.tsv
    # 99 renames checked, 7 proposals skipped, 0 failures, 36 warnings

The 36 warnings are one false positive repeated: `check_renames.py` treats every
`field…` old name as a global symbol, but `field0x2c`, `field0x48`, `field0x50`,
`field0x58`, `field0x64`, `field0x6c`, … are also the spellings of *other*
structs' fields in `Particle.h`, `LayoutChecks.cpp`, `StageTiming.cpp` and
`StageObjects.cpp`. The renamed fields are scoped to `D3DDeviceCapsCache`, which
no longer contains any of them; without `--allow-remaining` the same 36 lines are
reported as failures.

## Names fixed, by kind

| Kind | Count | Examples |
| --- | --- | --- |
| `CGraphics` static members | 26 | `m_textureMemoryBytes` (bytes in use, `>> 10` in `GetTextureMemoryKilobytes`), `m_selectedDisplayDriverIndex`, `m_selectedRenderDeviceIndex`, `m_displayDriverDevices`, `m_renderDevices`, `m_renderDeviceCaps`, `m_cubeMapCount`, `m_cachedTexture`/`m_cachedTextureStage`/`m_cachedSrcBlend`/`m_cachedDestBlend`, `m_primaryColourBrightness`/`Contrast`, `m_vertexBufferBytes`, `m_firstDeviceSetup`, `m_displayDevicesProbed` |
| Globals | 22 (21 in `Graphics.cpp`, 1 in `Sprite.cpp`) | `g_billboardCount`, `g_billboardRunCount`, `g_billboardIndices`, `g_frameTime`/`g_previousFrameTime`/`g_fpsWindowStartTime`/`g_secondStartTime`/`g_frameTimingInitFlags`, `g_textureRunIndices`, `g_environmentTextureIndex`, `g_shadowGeometryState`, `g_flareSampleTexture`/`g_flareSampleTextureReady`/`g_flareStateValue`, `g_args`/`g_argCount`, `g_cachedTextureSurfaceCount`, `g_alphaBlendEnabled`, `g_lightingEnabled`/`g_lightingMode`, `g_cachedTextureBlendMode`, `g_screenLine2DCount` |
| Types | 3 | `Unk0x006e0bb0` → `D3DDeviceCapsCache`, `Unk0x0065ff90` → `RenderDeviceInfo`, `Unk0x00660040` → `RenderDeviceSurfaceCaps` |
| Struct members | 43 | the 42 capability flags of `D3DDeviceCapsCache` (`capCullNone`, `capTextureAddressClamp`, `capBlendOneOne`, …, `capCubeMap`, `capBumpEnvMapLuminance`, `zBufferBitDepth`) and `Entry::unk_0x00` → `description` |
| Parameters | 5 (`SceneNode.cpp`) | `nodeLightLevel` (`Scene_ApplyGroundLightToMeshTree`), `viewMask` (`Scene_ProjectCasterIntoLightZone`, `Scene_EmitNodeShadowGeometry`), `intensity` (`Scene_EmitNodeShadowGeometry`, `Scene_EmitProjectedShadowMesh` declaration) |

### Main evidence used

* **Billboards** — `Billboard_Add` refuses more than 800 quads and post-increments
  `g_unk0x006dd784` once per queued quad; `Billboard_Draw` uses it as the quad
  count and as `g_billboardRunCount`'s companion. `Particle_BuildTriangleStripIndices`
  fills the 800 × 6 index table `g_unk0x006db200` that `Billboard_Draw` passes to
  `DrawIndexedPrimitive`, and zeroes both counters.
* **Frame statistics** — `Graphics_UpdateFrameStatistics` assigns
  `CMain::GetFrameTime()` (documented as milliseconds) to `g_unk0x006dd8a4` after
  moving the previous value into `g_unk0x006dd898`; the 3000 ms average window
  starts at `g_unk0x006dd8a0`, the one-second sample at `g_unk0x006dd89c`, and
  `g_unk0x006dd894` holds the four one-time-init bits.
* **Texture runs** — `Mesh_DrawEnvMapped` and
  `Graphics_DrawCubeMappedShadowTriangles` both collect three vertex indices per
  triangle in `g_unk0x006dd9bc` and issue one `DrawIndexedPrimitiveVB` per run;
  `g_unk0x005210b8` is the texture index of the environment (reflection) map that
  both use, `-1` when `Graphics_ReserveCubeMapsAndLoadEnvironment` found none.
* **DirectX device setup** — `CacheRenderDeviceCapabilities` derives one 0/1 flag
  per capability from the `D3DDEVICEDESC7`; the source expression of each flag is
  in the row evidence (`D3DPRASTERCAPS_*`, `D3DPTBLENDCAPS_*`, `D3DPCMPCAPS_*`,
  `D3DDEVCAPS_*`, `D3DTEXOPCAPS_*`). `Graphics_GetDeviceCaps98`/`9C`/`A4` gate the
  bump-map and reflection items of the render-device options menu, which confirms
  `capSecondTextureStage`, `capBumpEnvMapLuminance` and `capCubeMap`.
* **Colour correction** — `Race.cpp` feeds `colourCorrection[0..5]` of the blended
  stage-light presets through the six setters; `SampleTGAPixel` applies the bias
  (value − 0x80) and the scale (value / 128) to car (flag 0x80) and track
  (flag 0x100) textures, which fixes `m_primary/secondaryColourBrightness` and
  `m_primary/secondaryColourContrast`.
* **Lens flare** — `Graphics_InitializeFlareTextureSurface` creates the surface of
  the raw `Texture` blob at `0x00816298` and raises `0x008164c8`; `Flare_SampleVisibility`
  blits and locks it to count the flare pixels.

## Matching validation

```
Graphics.cpp: 169/198 exact (baseline 169)
Sprite.cpp: 12/18 exact (baseline 12)
SceneNode.cpp: 52/62 exact (baseline 52)
Mesh.cpp: 14/16 exact (baseline 14)
4 TUs in 0.7s
```

No function lost its exact match and no fuzzy score dropped.

**Tool caveat the lead must know.** `match.py`/`fastcmp.py` translate
relocations using a symbol map learned from the *last full build's* object files;
it falls back to the `// GLOBAL:` annotations, which key on the bare identifier,
while a class static member is looked up under its `CGraphics::` plain name.
Renaming a `CGraphics` static therefore looked like a regression (e.g.
`SetSelectedDisplayDriverIndex: exact -> 66.67%`) *before* a rebuild, purely
because the stale map has the old mangled name. Passing the new symbols
explicitly restores the baseline, which is how the run above was validated:

    FASTCMP_SYMS="CGraphics::m_firstDeviceSetup=0x520b7c,CGraphics::m_textureMemoryBytes=0x65fa2c,..." \
        python3 scripts/match.py Graphics.cpp Sprite.cpp SceneNode.cpp Mesh.cpp

(`Graphics::<name>=<address>` pairs built from the `// GLOBAL:` lines.) After
`build.py` the map is learned from the new objects and the environment variable
is not needed. Renamed plain globals need no help: they resolve through the
`// GLOBAL:` annotation (e.g. `Graphics_UpdateFrameStatistics`, which only touches
renamed globals, stayed exact without the override).

## Left alone, and what is still missing

| Name | What is known |
| --- | --- |
| `CGraphics::m_unk0x00520b14` | Written by `Graphics_SetTextureStageState` (`StageTiming.cpp` passes 1 when `RallyData_GetFlag24()` is set, 0 otherwise). In `LoadDDSTexture`, `== 0` clears the bump-map flag of `*BODF` textures. Candidate `m_carBumpMapMode`; needs the meaning of `RallyData_GetFlag24` (championship vs single stage) to be sure. |
| `CGraphics::m_unk0x00660bfc` | Set to `TRUE` in `CreateDirect3DDevice`; never read in the analysed code. Candidate `m_deviceCreated`. |
| `g_unk0x005210d0`, `g_unk0x006dfdf8` | 0.5 and `1.0 − 0.5`, written only by the `.CRT$XCU` initialiser `Graphics_InitializeShadowGeometryStorage`; no reader in the analysed code, so the shadow projection they belong to is unknown. Candidates `g_shadowHalfScale`, `g_shadowOneMinusHalfScale`. |
| `StageObjectDraw::field_0x10/0x14/0x15/0x1c/0x30/0x44/0x54` | Never accessed in `Graphics.cpp`; the struct duplicates `Game.cpp`'s private copy (kept separate on purpose for codegen). `field_0x14` carries the note "non-zero while the object is drawn" from the decompiler. |
| 954 `fieldN_0x..` / `field0x..` members of the `Graphics` layout struct | Padding/untraced bytes of the DirectX layout; naming them would be guesswork. `D3DDeviceCapsCache::field0x0` (always 0) and `DDEnumDeviceBufferEntry::unknown18`/`unknown3C` (never accessed) also stay. |
| `MeshTriangle`/`Mesh` remaining `field_0x..` | `MeshTriangle::field_0x30` is the `textures[]` entry the reflection pass uses and `Mesh::field_0x108` holds `0xff 0xff 0xff` in the shadow meshes, but neither has enough evidence yet; see the cross-file list for `Mesh::field_0x10`. |

## Cross-file proposals (in the TSV as `PROPOSAL` rows, not applied — users outside my files)

1. `0x0067f228` `g_unk0x0067f228` → `g_stageObjectCount`.
   Users: `Sector.cpp` (appends `pHeader->objectMeshCount` and fills
   `g_stageObjects[it + i]`), `StageObjects.cpp` (copies it into the stage counters
   at 0x0058ca68/0x0058c950), `Mesh.cpp` (`Mesh_Free` decrements it, `Mesh_ReuploadAll`
   loops over `g_stageObjects` with it), `Graphics.cpp`. It is the number of live
   static stage objects.
2. `0x00597cc0` `g_unk0x00597cc0` → `g_cameraAlignedWorldMatrix`.
   Users: `Graphics.cpp` (`FixMatrix_ToFloat` target of `g_cubeFaceViewMatrix`, then
   copied into `pObject->matrix` while the cube-map faces are drawn), `Game.cpp`
   (built per viewport from the camera forward/right and set as the WORLD transform).
   A float `D3DMATRIX`.
3. `0x0059ce18` `CGame::m_unk0x0059ce18` → `m_drawnMeshTriangleCount`
   (`GetDrawnMeshTriangleCount` returns it, `Graphics.cpp` increments it per emitted
   triangle, `Game.cpp` per mesh part and resets it per view).
4. `0x0059ce20` `CGame::m_unk0x0059ce20` → `m_drawnOverlayTriangleCount`
   (`GetDrawnOverlayTriangleCount` returns it; `Sprite.cpp` adds the 2D triangle and
   sprite counts, `Graphics.cpp` adds `g_billboardCount * 2`).
5. `0x0072d56c` `CGraphics::m_unk0x0072d56c` → `m_stageSectorsBuilt`.
   `Sector.cpp` sets it to 1 after building a stage's sector grid and to 0 when the
   model is freed (`Graphics.cpp` also clears it in `CreateDirect3DDevice`);
   `Game.cpp` culls and relights sectors only when it is non-zero.
6. `0x0059be74` `g_unk0x0059be74` → `g_meshDrawIndices`. Same role as
   `g_textureRunIndices` for the shadow/reflection mesh path: `Game.cpp` and
   `Graphics.cpp` both append three indices per triangle and pass count/8 to
   `DrawIndexedPrimitiveVB`.
7. `Mesh::field_0x10` (`Mesh.h`) → `vertexCount`. `Mesh.h` already documents it as
   the vertex count; every TU passes it as the vertex count to
   `DrawIndexedPrimitiveVB`/`memcpy` of `count * 0x30` bytes. Only left alone because
   the users are spread over most of the tree.
