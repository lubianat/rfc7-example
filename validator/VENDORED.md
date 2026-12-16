# Vendored ome-ngff-validator (RFC-7 prototype)

Copy of [ome/ome-ngff-validator](https://github.com/ome/ome-ngff-validator) at `4478b93` (2026-11-27),
BSD-2-Clause (see `LICENSE`, unchanged), without `test_samples/` and `netlify.toml`.
Local changes, for the draft RFC-8 v2 / RFC-7 examples in this repo:

- `src/rfc7.js` (new): an RFC-8 node (`"type": "multiscale"`) is validated against this repo's
  `schemas/` (`multiscale.json`, `builtin.json`, one file per extension), bundled at build time,
  plus the RFC-7 rules a schema can't express: unique ids, element counts against the array shape,
  element types, interval ranges, references resolving to objects of the right type, and the
  `color_image` / `biochemical_metadata` rules. Mirrors the checks in `add_rfc7.py` and `to_rfc8.py`.
- `src/JsonValidator/index.svelte`: uses it for RFC-8 nodes; "Open in the RFC-7 vizarr" link (localhost:5173 in dev, `../viewer/` when deployed by `deploy_pages.py`) and a note listing mock extensions.
- `src/utils.js`: recognises RFC-8 nodes. `vite.config.js`: port 5174, read access to the repo root.

Other OME-Zarr versions are validated exactly as upstream does. Not an official release.

Run: `cd validator && npm install && npm run dev`, then open
`http://localhost:5174/?source=<CORS server>/rfc7_dca.zarr`.
