# Port patch: type the Graphics Texture records

`port-texture-zone.patch` types the 912 unread bytes of `Graphics`
(`0x20..0x3af`) as the three `Texture` records they are:

| offset | member | what it holds |
| --- | --- | --- |
| 0x20 | `primarySurfaceTexture` | primary-surface holder (`pSurface` 0x134) |
| 0x150 | `backBufferTexture` | back buffer and frontend 2D fill target (`pSurface` 0x264) |
| 0x280 | `zBufferTexture` | Z-buffer holder (`pSurface` 0x394) |

Each union keeps the original byte fields (and the promoted pointer aliases)
and adds the typed `Texture` member at the same address, so existing code keeps
compiling. The promoted pointer type is written as
`decltype(((Texture *)0)->pSurface)` so the same patch works with the port's
`GfxTexture*` and with the decomp's `IDirectDrawSurface7*`.

Apply after syncing `game/` with CMR2Decomp (the patch is against the synced
header, not against the port's older copy):

    git apply --directory=. docs/structure-recovery/port-texture-zone.patch

(or copy the patch into the OpenCMR2 checkout and run `git apply` there).

Why it is not in CMR2Decomp: on MSVC6 the type table changes move unrelated
functions, so the matching build keeps the bytes and only documents them. The
port uses a modern compiler, where the union is safe. On 64-bit the `Texture`
member is larger than the original 0x130 bytes; every use in the code goes
through a field name, not a raw offset into the zone, so the layout stays
self-consistent. Verify with the port's build and the layout checks on the
32-bit reference preset.

The sync itself (`tools/sync_upstream.py`) currently reports 178 conflicts in
23 files because the port checkout has local changes in those files. That merge
needs a dedicated pass; this patch is independent of it and can be applied once
the synced header is in place.
