# RFC-8 + RFC-7 worked example (IDR image 6001240, idr0062 Blin et al.)

> **Status: initial RFC-7 prototype, built on an imaginary base.** These examples do not follow any
> released RFC or OME-NGFF spec. The RFC-8 layer follows RFC-8 v2 (2026-11-17, under review):
> collection/multiscale nodes, `data` arrays with `downsamplingTransformations`, `{type, ref, path}`
> references, camelCase keys, URI-typed traits with an `extensionManifest`. Labels are deferred to a
> sub-RFC in v2, so here they are a placeholder `https://example.org/embedded-labels/labels` trait. The RFC-7
> parts will be rebased on whatever collection + extension mechanism RFC-8 settles on.
>
> The RFC-7 layout follows the Channel-Level Metadata draft: `coordinateSystems[].coordinates` holds Coordinates objects (`referenced_axes` + `elements` or `intervals`), traits reference channels by id string; plus a placeholder `acquisition/fluorescence` trait with demo wavelengths.
>
> Scope within RFC-7: **`coordinates`** (channel/axis references) and **`biochemical_metadata`** are the
> core. **`default_rendering`** is a stretch goal. The
> **labels** (`embedded_labels`, segmentations) and the **collection**
> are not official and not part of RFC-7. They are included only to show the RFC-7 pieces in a realistic context.

## Hydrate

The repo ships the source image (`6001240_labels.zarr`) in full, but only the
**metadata** (`zarr.json`) of the generated `rfc*.zarr` folders. To get the array chunks back:

```sh
uv run to_rfc8.py && uv run --with zarr --with scipy --with jsonschema add_rfc7.py
```

This rebuilds every output from scratch, so ids (UUIDv7) differ from the committed ones.

## Examples

- `to_rfc8.py` -> `rfc8_collection.zarr/`: RFC-8 collection with nodes `image/` (with its original
  segmentation embedded at `image/labels/0`), `seg_dapi/` and `seg_laminb1/` (simple Otsu segmentations).
  `seg_dapi`/`seg_laminb1` are z,y,x and show the **implicit channel** (`referenced_axes: []`,
  one channel element); `default_seg` keeps the original size-1 `c` axis (explicit form).
- `add_rfc7.py` -> five cumulative RFC-7 examples:

| Output | Root | Adds |
|---|---|---|
| `rfc7_1_coordinates.zarr` | multiscale | image only: `coordinates` inside the coordinate system (channel elements, z interval); omero rendering dropped |
| `rfc7_2_bio.zarr` | multiscale | + `biochemical_metadata` extension |
| `rfc7_3_rendering.zarr` | multiscale | + `default_rendering` (omero rendering, channels by UUID) |
| `rfc7_4_labels.zarr` | multiscale | + embedded default segmentation (`labels/0`, `embedded_labels` extension, with its `biochemical_metadata`) |
| `rfc7_5_collection.zarr` | collection | + collection: the image as `image/`, new `seg_dapi/`, `seg_laminb1/` nodes and `scene` |

## ⚠️ Demo values, not real metadata

Some fields were filled in **only to demonstrate the format**. They may not match the original acquisition:

- **Channel fluorophores and wavelengths** (`fluorescence` trait excitation/emission):
  not present in the TIFF metadata. DAPI uses textbook peaks (ex 358 / em 461 nm). The LaminB1 secondary
  antibody dye is unknown; **Alexa Fluor 555 (ex 555 / em 565 nm) is assumed**. The same assumed dye is the
  LaminB1 `signal` entity (and its `labels` relationship) in `biochemical_metadata`.
- All extension namespaces (`https://example.org/...`) are placeholders.

## Zebrahub time-lapse example

`zebrahub.py` -> `rfc7_zebrahub.zarr`: draft RFC-8 multiscale of Zebrahub **ZSNS001** (z max-projection,
low-res; H2A.Z-mCherry nuclei, t,c,y,x, 791 frames) with RFC-7 `coordinates` for the channel and a **time
axis with somite-stage intervals**, `default_rendering`, and `biochemical_metadata` (channel only), a
placeholder `developmental-stage` extension annotating each interval with a ZFS stage (`ZFS:0000023`
1-4 somites ... `ZFS:0000028` 26+ somites), and a placeholder `sample` trait with the organism
(`NCBITaxon:7955`; the IDR examples carry `NCBITaxon:10090`).

> ⚠️ **Demo time mapping.** The source has no time unit and its frame -> hpf mapping is unknown. Intervals
> assume a linear 10.33 hpf (frame 0) -> 24 hpf (last frame) and Kimmel et al. (1995) stage start times.
> They are illustrative, not staged from the images.

Source: `ZSNS001_zmax_lowres_0.5.zarr` (not committed, 94 MB), derived from
https://public.czbiohub.org/royerlab/zebrahub/imaging/single-objective/ZSNS001.ome.zarr. Cite Lange et
al., *Cell* 187, 6742–6759 (2024), https://doi.org/10.1016/j.cell.2024.09.047 (CC BY 4.0).
Build: `uv run --with zarr --with scipy --with jsonschema zebrahub.py`. View:
[rfc7_zebrahub](http://localhost:5173/?source=http://localhost:8003/rfc7_zebrahub.zarr) (T slider marks
each stage; the stage name below it opens a popover with its ZFS term).

## Candida albicans U-ExM example

`candida.py` -> `rfc7_candida.zarr`: image 0 of BioImage Archive **S-BIAD1286** (expanded *C. albicans*,
t,c,z,y,x, 2 channels), resolution levels 2-3 only (31 MB; levels 0-1 are left out). It carries RFC-7
`coordinates` for the two channels, `default_rendering` (from `omero`), `biochemical_metadata`,
`fluorescence` (acquisition mode only) and a `sample` trait (`NCBITaxon:5476`).

The image is Fig. 2A of the paper. Channel names are the Zeiss track labels from `omero`:
`AF5942-T1` is BodipyTR Ceramide (target lipid, `CHEBI:18059`) and `DAPI2-T3` is the DyLight 405
NHS-ester pan-label (target protein, `CHEBI:36080`). Neither dye has a ChEBI term. No `observed_entity` is
given: what the stains show (e.g. mitochondria) is the paper's reading of the figure, not a channel fact.
Excitation and emission bands are
not given per image, so they are left out. Scales are gel (post-expansion) units, not
rescaled for the ~4.2x expansion.

Source: https://www.ebi.ac.uk/biostudies/bioimages/studies/S-BIAD1286. Cite Reza et al., *J Cell Sci* 137,
jcs262046 (2024), https://doi.org/10.1242/jcs.262046 (CC BY 4.0). Build (downloads on first run):
`uv run --with zarr --with scipy --with jsonschema candida.py`. View:
[rfc7_candida](http://localhost:5173/?source=http://localhost:8003/rfc7_candida.zarr).

## Viewer

`vizarr/` is a vendored copy of [biongff/vizarr](https://github.com/biongff/vizarr) (MIT, license kept)
with draft RFC-8/RFC-7 support; see `vizarr/VENDORED.md`.

### See the metadata in vizarr

Needs Node.js + pnpm, and hydrated examples (see [Hydrate](#hydrate)).

```sh
npx http-server -p 8003 --cors      # terminal 1, in this folder: serves the .zarr examples
cd vizarr && pnpm install && pnpm dev   # terminal 2: viewer on http://localhost:5173
```

Then open (ports as above; vite picks the next free port if 5173 is taken):

- [RFC-7 + bio](http://localhost:5173/?source=http://localhost:8003/rfc7_2_bio.zarr) ([`zarr.json`](rfc7_2_bio.zarr/zarr.json)): channel names from the channel elements, id and biochemical metadata in the popover
- [RFC-7 multiscale, full mock](http://localhost:5173/?source=http://localhost:8003/rfc7_4_labels.zarr) ([`zarr.json`](rfc7_4_labels.zarr/zarr.json)): + `default_rendering`, fluorescence acquisition, organism and the embedded segmentation as a label layer
- [RFC-7 + RFC-8, split segmentation](http://localhost:5173/?source=http://localhost:8003/rfc7_5_collection.zarr) ([`zarr.json`](rfc7_5_collection.zarr/zarr.json), nodes: [`image`](rfc7_5_collection.zarr/image/zarr.json), [`seg_dapi`](rfc7_5_collection.zarr/seg_dapi/zarr.json), [`seg_laminb1`](rfc7_5_collection.zarr/seg_laminb1/zarr.json)): collection: image + `seg_dapi` / `seg_laminb1` as label layers
- [RFC-7 Candida](http://localhost:5173/?source=http://localhost:8003/rfc7_candida.zarr) ([`zarr.json`](rfc7_candida.zarr/zarr.json)): real 3D data, two channels with biochemical metadata from the paper
- [RFC-7 Zebrahub](http://localhost:5173/?source=http://localhost:8003/rfc7_zebrahub.zarr) ([`zarr.json`](rfc7_zebrahub.zarr/zarr.json)): time intervals as T slider marks, stage popover with ZFS terms

What to look for: channel names with a dotted underline open a popover (click) with the channel
element name, id, and biochemical metadata (CURIEs link to bioregistry.io); label names under
"labels:" do the same for segmentations; the Z slider marks the labelled interval, named below it.

## AI use

Code, metadata and this README were drafted with Claude Code (Claude Opus 5.5, `claude-opus-5-5`),
using the ponytail plugin (minimal-code style). All choices
were directed and reviewed by the human operator, who takes full responsibility for the content.
