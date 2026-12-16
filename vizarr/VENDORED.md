# Vendored vizarr (RFC-7 prototype)

Copy of [biongff/vizarr](https://github.com/biongff/vizarr) at v1.3.1 (`31d7052`), MIT licensed
(see `LICENSE`, unchanged), plus local changes for the draft RFC-8 / RFC-7 examples in this repo:
RFC-8 multiscale/collection reading, RFC-7 `coordinates`, mock `legacy_omero`, built-in `biochemical_metadata`
popover (bioregistry links), label-layer bio, marks for the mock `intervals`, RGB block for `color_image`
(shared window, color_space label), 3D images without rendering metadata open in the middle of z,
and a fix for a crash when a warning is shown (`useId` in a loop). Sharded data on the viewer's own origin is read with
suffix ranges, because GitHub Pages reports gzipped sizes. Not an official vizarr release.

Run: `cd vizarr && pnpm install && pnpm dev`, then open
`http://localhost:5173/?source=<CORS server>/rfc7_2_bio.zarr`.
