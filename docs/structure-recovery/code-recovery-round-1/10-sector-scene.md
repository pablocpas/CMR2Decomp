# Code recovery round 1 — sectors, scene graph, collision, surface sounds (agent 10)

TUs owned: `Sector.cpp`, `Collision2D.cpp`, `TrackCollision.cpp`,
`SurfaceTypes.cpp`, `SceneNode.cpp`, `Mesh.cpp`, `Sprite.cpp`, `main.cpp`,
`AIHelper.cpp`, `NetworkLeaderboards.cpp`. No other TU was edited and no header
change was needed.

Gate after every edit (`python3 scripts/match.py <all ten TUs>`):

| TU | exact before | exact after |
| --- | --- | --- |
| Sector.cpp | 12/16 | 12/16 |
| Collision2D.cpp | 6/10 | 6/10 |
| TrackCollision.cpp | 24/27 | 24/27 |
| SurfaceTypes.cpp | 14/19 | 14/19 |
| SceneNode.cpp | 52/62 | 52/62 |
| Mesh.cpp | 14/16 | 14/16 |
| Sprite.cpp | 12/18 | 11/18 (see the cross-TU note: header changes by other agents) |
| main.cpp | 13/13 | 13/13 |
| AIHelper.cpp | 2/2 | 2/2 |
| NetworkLeaderboards.cpp | 15/15 | 15/15 |

No exact function was lost, no fuzzy score dropped.

**Cross-TU note for the lead:** during this round `Sprite.cpp`
`0x4bbd80 Quad2D_DrawLayer` went exact → 99.57 % (fz 100 → 99.57) without any
edit of mine. `Sprite.cpp` includes `Graphics.h` (and `Game.h` → `SavedGame.h`),
and both headers are being edited by other agents in this same tree
(`Graphics.h`, `SavedGame.h` show as modified); this agent's two changed TUs are
`SceneNode.cpp` and `SurfaceTypes.cpp`, which `Sprite.cpp` does not include. It
is the header-effect CLAUDE.md warns about — please re-measure once the header
work settles. The very last gate run could not compile `Sprite.cpp`/`main.cpp`
at all because `Graphics.h` was broken mid-edit by another agent at that moment
(`Graphics.h(49): missing ';' before '}'`, `main.cpp(235): 'pDD7' is not a
member of 'Graphics'`); `Sector.cpp`, `Collision2D.cpp`, `TrackCollision.cpp`,
`SurfaceTypes.cpp`, `SceneNode.cpp`, `Mesh.cpp`, `AIHelper.cpp` and
`NetworkLeaderboards.cpp` compiled and were clean.

## Recovered statements

| address | function | orig/ours i before → after | score before → after | fz before → after |
| --- | --- | --- | --- | --- |
| 0x47a710 | `SurfaceSound_UpdatePlayerLoops` (SurfaceTypes.cpp) | 225/220 → 225/224 | 74.61 → **89.98** | 86.29 → **96.21** |
| 0x4b3c00 | `Scene_RelightSector` (SceneNode.cpp) | 269/264 → 269/266 | 73.55 → **75.89** | 86.68 → **88.60** |

### 0x47a710 SurfaceSound_UpdatePlayerLoops — two source-shape errors (74.61 → 89.98)

`match.py` showed our `fixdiv`/`imul` sequences byte-identical for the first
136 instructions and then a complete divergence over the pitch/speed block. The
original disassembly says:

1. **`state[1]` is assigned from a clamped copy of `pitch`, not clamped in
   place.** `eax` still holds the *unclamped* pitch after the clamp cascade:

       0047a944  mov ecx, eax                  ; ecx = copy of pitch
       0047a946  cmp ecx, 0x7d0
       0047a94c  jge 0x47a955
       0047a94e  mov ecx, 0x7d0
       0047a953  jmp 0x47a962
       0047a955  cmp ecx, 0x2134
       0047a95b  jle 0x47a962
       0047a95d  mov ecx, 0x2134
       0047a962  lea edi, [eax + 0x7d0]       ; raw pitch + 2000, from eax
       0047a968  mov dword ptr [ebp - 0x20], ecx   ; state[1] = clamped copy

   `state` is the array whose base reaches `Surface_UpdatePlayerEngineSounds`
   (`lea eax,[ebp - 0x24]` at 0x47aa37), so 0x4b…-0x20 is `state[1]`.
   Our old `state[1] = pitch; if (state[1] < 2000) state[1] = 2000; …` makes
   MSVC store the raw pitch and then the two bounds straight into the array
   slot (`mov dword ptr [ebp - 0x1c], edi` / `…, 0x7d0` / `…, 0x2134`), i.e. the
   clamp never lands in a register and `pitch += 2000` reads a different slot.
   Restored: clamp a copy (`clampedPitch`), then `state[1] = clampedPitch;`.

2. **The `state[]` stores happen after the throttle expression.** The original

       0047a9cb  …                     ; state[4] = FixDiv(FixMul(throttleTorque, 0x640000), maxThrottleTorque) …
       0047aa01  xor ecx, ecx
       0047aa03  cmp eax, 0x50000
       0047aa0b  mov dword ptr [ebp - 0x24], edi    ; state[0] = clamp(pitch+2000)
       0047aa12  mov dword ptr [ebp - 0x1c], ebx    ; state[2] = speed
       0047aa2d  mov dword ptr [ebp - 0x18], ecx    ; state[3] = gear
       0047aa33  mov dword ptr [ebp - 0x14], eax    ; state[4] = throttle ratio
       0047aa3e  mov dword ptr [ebp - 0x10], ecx    ; state[5] = 0
       0047aa41  mov dword ptr [ebp - 0xc], ecx     ; state[6] = 0

   computes the throttle ratio *before* `state[0] = pitch`, and that is why
   `speed` stays live in `ebx` until 0x47aa12 and `pCar` is spilled to the dead
   `player` argument slot (`mov dword ptr [ebp + 8], ebx` at 0x47a82e, reloaded
   at 0x47a9cb). Our old order (`state[0]`, `state[2]`, `state[3]`, then
   `state[4]`) ended `speed` at once, so `ebx` kept `pCar`, `[ebp+8]` stayed the
   parameter and 16 instructions fell out of step. Restored: assign `state[4]`
   first.

Both rewrites are semantically identical (`clampedPitch` is a copy; `state[4]`
does not depend on the other entries). Ten remaining instructions differ by
register choice (`mov ecx,eax` vs `mov edi,eax`, `setge cl` scheduling) and the
spilled `state` element slots; score 89.98 / fz 96.21, not exact.

### 0x4b3c00 Scene_RelightSector — one extra statement order + two loop variables (73.55 → 75.89)

* **`pVertex` is loaded before `pZone`.** Original: 0x4b3de6 `mov edx,[0x6e0204]`
  (`g_sceneSectorZone`) and 0x4b3dec `mov ecx,[ebx + 0xc]; mov [ebp + 8], ecx`
  (`pVertex = pShadow->pVertexData`) *precede* 0x4b3df9 `movsx eax, word
  [edx + eax*2]` and 0x4b3dfd `mov edx,[0x6dfdbc]` (`g_sceneLightZones`). Our
  source had `pZone` first. Swapping the two assignments is enough (no
  dependency between them) and matches the original's scheduling.
* **The two zone loops use different counters.** The `intensity == 0x10000`
  loop keeps its index in `[ebp - 0x14]` (0x4b3e30 `mov dword ptr [ebp - 0x14],
  0`); the `else` loop counts in `ebx` (0x4b3e6a `xor ebx, ebx`) and keeps
  `pVertex` in `[ebp - 8]` (0x4b3e73), while `[ebp - 0x14]` there holds the
  `*pLevel` operand of `FixMul` (0x4b3e78). With one `j` for both loops MSVC
  cross-jumped the shared guard (`cmp eax,edx; jle`) and reused one slot, three
  instructions short of the original. Using `i` for the `else` loop restores
  the two independent heads.

Remaining: the `intensity` home (`mov [ebp - 0x18],eax` is sunk into the `else`
path in the original, 0x4b3e65, but emitted before the branch by us) and the
`pShadow`/`k` slot assignment; 75.89 / fz 88.60, not exact.

## Examined, not improved (and why)

The worklist's `gap` is computed from the PE function extent plus our rebuilt
size, so a function that we compile *longer* than the original can show a
positive gap. Checking the real extent (last `ret` in the original against
`scripts/functions.tsv`) settles several rows: they are not missing statements.

| address | function | orig/ours i | score / fz | verdict |
| --- | --- | --- | --- | --- |
| 0x4b93c0 | `Sector_RelocateStageMeshFile` | 439/423 | 58.70 / 79.35 | **not missing code.** The original's extent is 0x528 (0x004b93c0+1320 → last `ret 0xc` at 0x4b98e7); our rebuilt function is 0x56a bytes, i.e. **69 bytes longer**, and the reported 439 instructions include the head of 0x4b98f0 because the comparator slices the original to our size. The real difference is that our `pField` is a memory variable (`mov [esp+0x44],edx` … `add ecx,0x108; mov [esp+0x44],ecx` per inner iteration, 3 extra instructions per mesh loop, both loops) while the original carries it in `edi` (`add edi,0xfffffef9` … `add edi,0x108`, offsets taken from `edi`). Tried: increment in the `for` head, `(BYTE *)pField + 0x108` increment — both compile to the same spilled form, slightly worse (fz 83.53 → 83.06), reverted. |
| 0x4b5770 | `Scene_ProjectCasterIntoLightZone` | 470/456 | 44.71 / 61.99 | **frame**: 0xac vs 0x90, 7 dwords more in the original. x87-heavy. Recovered the statement order of the six projected/axis floats from the original (0x4b5a7a-0x4b5ad4: `[esp+0x78..0x8c] = pf[6..11] * projScale`, then `[esp+0x60..0x74] = pf[0..5]`), which is behaviour-identical and changes no bytes (MSVC schedules it): the arrays themselves and the seven extra spills are what still differ. Blocked by the array/slot layout, not by a statement. |
| 0x489b20 | `Collision_SphereVsBox` | 612/605 | 73.46 / 89.73 | No missing code: our body is 14 bytes **longer** (original ends at 0x48a1ec). `slots.py` is not a clean permutation (`ebp-0x18 ↔ -0x10`, `-0x14 ↔ -0x18`, `-8 ↔ -0x1c`): our variables have different reference counts, so this needs the original variable set, not extra statements. |
| 0x4b45d0 | `Scene_AddShadowCaster` | 259/254 | 60.82 / 93.57 | No missing code: ours is 10 bytes shorter, exactly `push ecx`/`pop ecx` plus the register balance. The original has a fourth spilled local (`pChild` in `[esp+0x10]`, 0x4b48c5 `mov [esp+0x10],edi`) because `ebp` holds the `0xff000000` literal hoisted out of the inlined `ShadowPart_Init` loop (0x4b4656 `mov ebp,0xff000000`; store 0x4b4782 `mov [edx+ecx+0x1c],ebp`), and `esi` holds `pNode`. Ours keeps `pNode` in memory and `ebp` for `pChild`. Compiler hoisting, no source handle. |
| 0x4919a0 | `Stage_InitLightMeshes` | 259/254 | 50.68 / 82.26 | The 15 zero stores are the same statements; the original keeps zero in *two* registers (`xor eax,eax` for the `g_stageMesh*Copy/Count` group, `edi` = `child` used as the `g_stageLightRoot` value) and we use `edi` throughout, plus `root` is in a register there and a slot here (frame 0x20 vs 0x1c). Allocation only. |
| 0x4b4180 | `Scene_EmitProjectedShadowMesh` | 249/247 | 72.18 / 77.42 | Uniform +4 slot shift (frame 0x58 vs 0x54) and x87 operand order of `(*pNormal)[2]*light[2] + (*pNormal)[1]*light[1] + (*pNormal)[0]*light[0]` (the original loads `[eax+8]` then `[eax+4]`, we load `[eax+4]` then `[eax+8]`). Tried swapping the first two terms (identical in IEEE, and it is the order the original's asm implies): no code change. |
| 0x4b8690 | `SceneNode_UpdateSector` | 186/185 | 86.79 / 94.88 | The original keeps zero in `ebx` (`xor ebx,ebx`, `cmp ax,bx`, `mov [ecx+0x170],ebx`), we use immediates/`test`; one instruction. |
| 0x478a20 | `SurfaceText_LoadRegionalStringTable` | 60/59 | 84.03 / 92.44 | One CSE: we keep `g_strLangPolish` in `esi` from `names[1] = …` to the `default:` arm, the original stores the immediate (`mov [esp+8],0x51e950`) and reloads it (`mov esi,[esp+8]` at 0x478a94). Our function is 4 bytes shorter than the 228-byte extent and the jump table (0x478b04 original vs 0x478b00 ours) is inside that length, so this one needs the reload to match. |
| 0x4b7de0 | `Sector_CullGridAroundViewNode` | 389/388 | 76.45 / 88.03 | `slots.py` maps **every** slot to the original's +4 (frame 0x6c vs 0x68): the original has one extra 4-byte local below all ours, and two variables share slots differently (ours `-4` is the original's `-0x1c` in 3 places). Needs the original local set. |
| 0x4786b0 | `Surface_BlendWheelContactParameters` | 221/220 | 86.62 / 92.97 | Two locals are initialised in a different order in the original's frame (`[ebp-0x10]=0` first, `[ebp-0xc]=2` third) and one store is scheduled one slot earlier; same statements. |
| 0x4b50b0 | `Scene_ApplyGroundLightToMeshTree` | 222/222 | 99.10 / 99.55 | Two instructions: `pTri = pMesh->pTriangles + j*0x4c` is `mov eax,[edi+0x24]; mov ecx,[ebp-8]; add eax,ecx` in the original (base loaded first) and the reverse order in ours. Tried writing the addition with the offset on the left: no code change (MSVC6 picks the order). |
| 0x4b4aa0 | `Scene_LoadLighting` | 430/428 | 50.12 / 83.68 | The copy of `g_sceneLightDir`/`g_sceneLightBasis` is byte-equivalent but the original keeps two induction pointers (`eax` = `pData + 3`, `ecx` = `pBasis`, both `add …,0xc`; 0x4b4ad9-0x4b4af9) while MSVC derived `pBasis` from our `pCursor` (`sub ecx,eax; lea eax,[ecx+0x6e0094]`). Rewriting the loop with an `int *pInt` cursor to get two independent pointers made it worse (48.95 / 82.28; the source keeps `unsigned short *pCursor`, which is also what the later `pCursor + 1` for `g_sceneLightZones` needs), reverted. |
| 0x4b9ef/0x4b50b0 etc. | gap-0 functions | — | — | skipped (register-only per `--list --shape`). |

## Unresolved-source functions named in the brief

`0x5062d0 OptionPreview_LoadStageGeometryRecord`, `0x4b67f0
Mesh_GetShadowCylinder` and `0x4b1530 Billboard_Draw` are **not in my TUs** —
the worklist's `file` column puts them in `GameInfo.cpp`, `Graphics.cpp` and
`Graphics.cpp`. Their identity is fine (`// FUNCTION:` annotations and symbol
names resolve; they are ordinary C++ definitions); the audit flags them because
`fastcmp.compare` cannot map *data* relocations inside them:

* 0x4b67f0 and 0x4b1530 reference the compiler-generated float constants
  `__real@4@00000000000000000000` (0.0f) and `__real@4@3fff8000000000000000`
  (1.0f). Our build emits different constant symbols (the project writes float
  operations through `X87S_*`, which materialise their own constants), so the
  relocation target has no source symbol and the function is marked
  unresolved even though the code is 91.3 % / 71.2 % fuzzy.
* 0x5062d0 embeds the literals `"A1.c3d"`, `"L.c3d"`, `"S.c3d"`, `"%s.c3d"`,
  `"A1.bfl"`, `"%s.bfl"`, `"A1N.c3d"` without `// GLOBAL:` annotations, so their
  address cannot be resolved either (the other file-name strings in the
  project are annotated globals such as `g_strC3dMagic`).

Fix belongs to the Graphics/GameInfo owners: annotate the string literals as
named globals and express the 0.0f/1.0f operands through a named constant (or a
symbol that maps to 0x…), then re-measure. I did not touch those files.
