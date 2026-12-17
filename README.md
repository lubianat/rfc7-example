# RFC-7 (Channel-Level Metadata) worked examples on an RFC-8 base

> [!CAUTION]
> **UNSTABLE: the underlying model may change at any time.** Everything here (the RFC-8 base, the RFC-7
> layout, the trait schemas, the vocabulary and the example files) follows drafts under active discussion.
> Field names, structure and allowed values can change without notice, and files written today may stop
> validating or displaying tomorrow. Do not use this format for real data or build tools against it.

**Online:** https://tiago.bio.br/rfc7-example/ (viewer, validator and all examples; see [Deploy](#deploy)).

> **Status: initial RFC-7 prototype, built on a draft base.** These examples do not follow any released RFC or
> OME-NGFF spec. The RFC-8 layer follows the RFC-8 **v3 working draft**
> ([ome/ngff-rfc8-revisions](https://github.com/ome/ngff-rfc8-revisions) at `f6a91f1`, 2026-12-17): the multiscale is
> the `content` of the `ome` object, next to the `extension_manifest`; keys are snake_case; *locators*
> (`{"steps": [...]}`) point to arrays and to objects with an id; custom types are named `<extension id>#<name>`.
>
> The RFC-7 layer follows the Channel-Level Metadata draft of 2026-12-11 (D1), in its version for RFC-8 v3:
> `coordinate_systems[].coordinates` holds Coordinates objects (`referenced_axes` with axis names, optionally `elements`),
> and traits point to them by id. That draft still writes its example extension types as
> `https://example.org/stats/normalization`; RFC-8 v3 wants `#` before the name, so the examples do that.
>
> Not covered yet: locators into another document, labels and collections (waiting for the
> labels RFC). ICC profiles are deferred in RFC-7, so no example stores one.

## Two sets of examples

| Set | Files | Contains |
|---|---|---|
| **RFC-7 proper** | `rfc7_*.zarr` | only what RFC-7 defines: the identifying mechanism (`coordinates`), and the built-in traits `biochemical_metadata` and `color_image` (validated against `schemas/builtin.json`) |
| **Extended, with mock extensions for demonstration** | `mock_*.zarr` | the same documents, with the same ids and pixels, plus made-up `https://example.org/...` traits that are **not part of RFC-7** |

The mock set shows how other metadata could point to RFC-7 ids. RFC-7 says how to attach such metadata, not what
it looks like, so these extensions are made up:

| Mock extension | What it holds | Example |
|---|---|---|
| `legacy_omero` | the OME-Zarr 0.4/0.5 `omero` block (colors, contrast windows), channels referenced by id; rendering is out of scope for RFC-7 | all `mock_*` |
| `intervals` | named index ranges along one axis, e.g. stages of a time-lapse | `mock_zebrahub`, `mock_ablation` |
| `developmental_stage` | a ZFS stage per interval | `mock_zebrahub` |
| `normalization` | statistics per channel, and per channel×timepoint | `mock_dca` |
| `timestamps` | seconds per timepoint | `mock_dca` |
| `transfers-energy-to` | not a trait but a custom `relation` inside `biochemical_metadata`: the donor of a FRET pair → its acceptor | `mock_fret`, `mock_atp` |
| `key_value_annotations` | the original vendor metadata as key-value pairs | `mock_ablation` |
| `rois`: `roi` objects made of `ellipse`, `rectangle`, `point`, `line`, `polyline`, `polygon` | regions of interest, after the [OME model](https://www.openmicroscopy.org/Schemas/OME/2016-06/ome.xsd) | `mock_ablation` |
| `microbeam_manipulations` | what a light beam did (photoablation, FRAP, uncaging...) and to which ROIs, after the OME model | `mock_ablation` |

Each extension follows RFC-8 v3: `https://example.org/<extension>#<name>` types, an `extension_manifest` entry, and a JSON
Schema in `schemas/<extension>.json` with one `$defs` entry per custom type. The manifest links to that file on GitHub.
The builder scripts and the validator check every custom object against it. A node has at most one trait of each type,
so traits that describe several things hold a list.

Examples with the same pixels don't store them twice. `rfc7_1_coordinates`, `rfc7_2_bio` and all `mock_*` hold only a
`zarr.json` (`mock_dca` also its statistics), whose `data` uses RFC-8 `relative` locator steps to the arrays of a sibling, e.g. `../rfc7_ablation.zarr/0`. It is a
workaround to keep the repo and the site small: these folders only work next to the one they point to.

`rfc8_image.zarr` is the starting point: an RFC-8 multiscale without any RFC-7 or extension metadata. Without
`legacy_omero`, the viewer picks its own colors and contrast for the RFC-7 set.

## RFC-7 coverage

| RFC-7 feature | Example |
|---|---|
| channel elements, `referenced_axes: ["c"]` | `rfc7_1_coordinates`, `rfc7_candida`, `rfc7_dca`, `rfc7_ablation`, `rfc7_fret`, `rfc7_atp` |
| implicit unary axis, `referenced_axes: []` | `rfc7_zebrahub` (t, y, x; no `c` axis), `rfc7_halotag` (y, x) |
| `element` type over `["t"]` | `rfc7_dca` |
| Coordinates object without listed elements (addressed as a whole) | `rfc7_dca` (`["c", "t"]`) |
| `biochemical_metadata`: entities, relationships, `signal_type`, `labeling` | `rfc7_2_bio`, `rfc7_candida`, `rfc7_zebrahub`, `rfc7_dca`, `rfc7_ablation` |
| "Complex scenarios": FRET, genetically encoded sensor, HaloTag | `rfc7_fret`, `rfc7_atp`, `rfc7_halotag` |
| `description` | `rfc7_dca`, `rfc7_fret`, `rfc7_atp` |
| an entry without `entities` (transmitted light) | `rfc7_atp` |
| conversion from DCA v0.2 | `rfc7_dca` |
| `color_image`, `color_space: "unknown"` / `"srgb"` | `rfc7_cmu1_unknown`, `rfc7_cmu1_srgb` |
| one `biochemical_metadata` entry per color component | `rfc7_cmu1_*` (H&E) |

Some ways of *using* RFC-7 need an extension, so only the mock set shows them:

| RFC-7 feature | Example |
|---|---|
| whole Coordinates object, inline values | `mock_dca` (per-channel statistics, timestamps) |
| whole Coordinates object, Zarr array values | `mock_dca` (`./stats/<stat>`, shape [c, t]) |
| locator to an id, from an extension trait | all `mock_*`, e.g. `legacy_omero` → channel |
| custom vocabulary value | `mock_fret`, `mock_atp` (`relation`) |

## Hydrate

The repo ships the source image (`6001240_labels.zarr`) in full, but only the
**metadata** (`zarr.json`) of the generated `rfc*.zarr` and `mock_*.zarr` folders. To get the array chunks back:

```sh
uv run to_rfc8.py && uv run --with jsonschema add_rfc7.py
uv run --with zarr --with jsonschema dca.py   # source committed in 001-mini/
uv run --with zarr --with jsonschema --with tifffile --with imagecodecs --with pillow cmu1.py   # downloads CMU-1.svs (177 MB)
uv run --with zarr --with jsonschema ablation.py   # downloads a 100 MB LIF
uv run --with zarr --with jsonschema --with tifffile --with scipy complex_scenarios.py   # downloads 35 MB
uv run atp.py   # downloads 4 MB
```

`zebrahub.py` and `candida.py` need their sources (see below).

This rebuilds every output from scratch, so ids (UUIDv7) differ from the committed ones.

## Examples

- `to_rfc8.py` -> `rfc8_image.zarr/`: the image as an RFC-8 multiscale (the source's `omero` block and
  embedded segmentation are left out).
- `add_rfc7.py` -> two cumulative RFC-7 examples and a mock:

| Output | Adds |
|---|---|
| `rfc7_1_coordinates.zarr` | `coordinates` inside the coordinate system (channel elements) |
| `rfc7_2_bio.zarr` | + built-in `biochemical_metadata` |
| `mock_rendering.zarr` | `rfc7_2_bio` + mock `legacy_omero` (the source's `omero` block, channels by id) |

## ⚠️ Demo values, not real metadata

Some fields were filled in **only to demonstrate the format**. They may not match the original acquisition:

- **LaminB1 signal entity**: the secondary antibody's dye is not in the source metadata;
  **"anti-Lamin B1, Alexa Fluor 555" is assumed** (the `signal` entity and its `binds` relationship).
- All extensions (`https://example.org/...`, in `mock_*.zarr`) are made up for demonstration.

## Zebrahub time-lapse example

`zebrahub.py` -> `rfc7_zebrahub.zarr` and `mock_zebrahub.zarr`: draft RFC-8 multiscale of Zebrahub **ZSNS001** (z max-projection,
low-res; H2A.Z-mCherry nuclei, 791 frames). The source's size-1 `c` axis is dropped (t, y, x), so the
single channel is an **implicit unary axis**: a Coordinates object with `referenced_axes: []` and one
`channel` element, which `biochemical_metadata` references as usual.
`mock_zebrahub.zarr` adds mock `intervals` along time (somite stages), a mock `developmental_stage` trait
that gives the ZFS stage of each one (`ZFS:0000023` 1-4 somites ... `ZFS:0000028` 26+ somites), and `legacy_omero`.

> ⚠️ **Demo time mapping.** The source has no time unit and its frame -> hpf mapping is unknown. Intervals
> assume a linear 10.33 hpf (frame 0) -> 24 hpf (last frame) and Kimmel et al. (1995) stage start times.
> They are illustrative, not staged from the images.

Source: `ZSNS001_zmax_lowres_0.5.zarr` (not committed, 94 MB), derived from
https://public.czbiohub.org/royerlab/zebrahub/imaging/single-objective/ZSNS001.ome.zarr. Cite Lange et
al., *Cell* 187, 6742–6759 (2024), https://doi.org/10.1016/j.cell.2024.09.047 (CC BY 4.0).
Build: `uv run --with zarr --with scipy --with jsonschema zebrahub.py`. View:
[rfc7_zebrahub](http://localhost:5173/?source=http://localhost:8003/rfc7_zebrahub.zarr),
[mock_zebrahub](http://localhost:5173/?source=http://localhost:8003/mock_zebrahub.zarr) (the T slider marks each stage; the stage
name below it opens a popover with its ZFS term).

## Candida albicans U-ExM example

`candida.py` -> `rfc7_candida.zarr`: image 0 of BioImage Archive **S-BIAD1286** (expanded *C. albicans*,
t,c,z,y,x, 2 channels), resolution levels 2-3 only (31 MB; levels 0-1 are left out). It carries RFC-7
`coordinates` for the two channels and `biochemical_metadata`.

The image is Fig. 2A of the paper. Channel names are the Zeiss track labels from `omero`:
`AF5942-T1` is BodipyTR Ceramide (target lipid, `CHEBI:18059`) and `DAPI2-T3` is the DyLight 405
NHS-ester pan-label (target protein, `CHEBI:36080`). Neither dye has a ChEBI term. No `observed-entity` is
given: what the stains show (e.g. mitochondria) is the paper's reading of the figure, not a channel fact.
Scales are gel (post-expansion) units, not
rescaled for the ~4.2x expansion.

Source: https://www.ebi.ac.uk/biostudies/bioimages/studies/S-BIAD1286. Cite Reza et al., *J Cell Sci* 137,
jcs262046 (2024), https://doi.org/10.1242/jcs.262046 (CC BY 4.0). Build (downloads on first run):
`uv run --with zarr --with scipy --with jsonschema candida.py`. View:
[rfc7_candida](http://localhost:5173/?source=http://localhost:8003/rfc7_candida.zarr).

## Organoid time-lapse with DCA metadata (beyond channels)

`dca.py` -> `rfc7_dca.zarr` and `mock_dca.zarr`: a mouse intestinal organoid (Liberali lab LS1 light-sheet, deconvolved,
z max-projection; t, c, z, y, x = 5, 2, 1, 389, 610). The source carries Dynamic Cell Atlas (DCA) v0.2
metadata (`dca` attribute). `rfc7_dca.zarr` has the part that RFC-7 covers:

- `dca.channels` -> `biochemical_metadata`, following the RFC's conversion table (`channel_type` ->
  `signal_type`, `marker_type: endogenous_tag` -> `labeling: ["genetically-encoded"]`, `marker` -> `signal`
  entity, `biological_target` -> `observed-entity` with a GO term, `description` kept).
- Three Coordinates objects: `channels` (`["c"]`), `timepoints` (`["t"]`, `element`s) and
  `channel x timepoint` (`["c", "t"]`, no listed elements: they are implied by `referenced_axes` and only
  addressed through the Coordinates object).

`mock_dca.zarr` adds `legacy_omero` and what those Coordinates objects are for:

- `dca.normalization_statistics` -> one mock `normalization` trait with two entries, each pointing to a *whole*
  Coordinates object: per-channel statistics inline (one value per channel), and per channel×timepoint
  statistics in Zarr arrays `./stats/<stat>` of shape [2, 5] (`mean[c, t]` is the value for that pair).
- `dca.acquisition.timestamps` -> a mock `timestamps` trait on `timepoints` (Unix seconds).

The source (`001-mini/deconv_mip-z.ome.zarr`, 2.8 MB) is committed. Cite de Medeiros et al., *Nat Commun*
(2022), https://doi.org/10.1038/s41467-022-32465-z (dataset license CC BY 4.0, per its DCA metadata). View:
[rfc7_dca](http://localhost:5173/?source=http://localhost:8003/rfc7_dca.zarr),
[mock_dca](http://localhost:5173/?source=http://localhost:8003/mock_dca.zarr).

## Laser ablation

`ablation.py` -> `rfc7_ablation.zarr` and `mock_ablation.zarr`: a Ca²⁺ wave in an *Arabidopsis* root (GCaMP3 + transmitted light;
t, c, y, x = 270, 2, 300, 600) after one cortex cell is destroyed with a laser. It is the Fig. 1D wild type
of BioImage Archive **S-BIAD1521**. The archive's pages only describe the ablation protocol in prose; the
per-image timing, laser and target region are in the header of the Leica `.lif` file.

The file holds one FRAP run in three parts. "Pre" (10 frames) and "Pb1" (260 frames) share a pixel grid
and are joined along `t`. The 5 "Bleach" frames are zoomed in 23x on the target cell, so only their metadata
is kept.

- `rfc7_ablation.zarr` has the channels and their `biochemical_metadata`. Nothing in it says when the ablation happened.
- `mock_ablation.zarr` adds mock `intervals`, `pre-ablation` [0, 10) and `post-ablation` [10, 270).
- It also has `legacy_omero` and **one `key_value_annotations` trait**: the original LIF metadata flattened to
  `"Parent|Child #2|Attribute": "value"` pairs, like the `OriginalMetadata` annotations that Bio-Formats writes
  in OME-XML. The few settings that differ between the three parts are prefixed with the part's name, e.g.
  `FRAP Bleach Series03|...` for the ablation.
- Finally, it describes the ablation with two extensions based on the OME model. **`rois`** holds the ablated
  ellipse, in pixels as in OME. **`microbeam_manipulations`** says it was a `photoablation` at 800 nm and points to the ROI.
  It happened between two stored frames, so it has no time index; `after` and `before` (not in the OME model)
  point to the two intervals instead.

Differences from OME-XML: names are snake_case, `Type` became `manipulation_types` because `type` is taken,
and the required `ExperimenterRef` and light source `ID` are left out. Drawing properties, `Mask` and `Label` shapes are not
included. The ellipse is derived from Leica's values (the position is an offset from the image center, with x mirrored), and
`ablation.py` checks it against the scar that appears in the transmitted light. The viewer doesn't draw it.

The exact timing and laser settings are in the key-value pairs as Leica wrote them, not interpreted. The `t` axis
has no unit and scale 1 (frame index), because the ablation leaves a 4.6 s gap in otherwise 0.77 s steps; the
raw time stamps are in the pairs (`TimeStampList`). Saved presets that mostly repeat the active settings are left
out; empty `SKIP` in `ablation.py` to include them.

Source: https://www.ebi.ac.uk/biostudies/BioImages/studies/S-BIAD1521 (CC0). Cite Ma et al., *EMBO Rep* 26,
3187–3203 (2025), https://doi.org/10.1038/s44319-025-00471-z. View:
[rfc7_ablation](http://localhost:5173/?source=http://localhost:8003/rfc7_ablation.zarr),
[mock_ablation](http://localhost:5173/?source=http://localhost:8003/mock_ablation.zarr) (the T slider marks
the ablation; opens 30 frames after it, on the Ca²⁺ wave; the ablated cell is the dark spot on the right).

## FRET sensor for MgATP²⁻

`atp.py` -> `rfc7_atp.zarr` and `mock_atp.zarr`, from **S-BIAD229**: the sensor AT1.03 in the chloroplast stroma of *Arabidopsis*
guard cells, 5 channels and 2 timepoints. The BioImage Archive already serves this
[image](https://beta.bioimagearchive.org/bioimage-archive/image/0746758c-a4b5-450a-be37-108cc24227cf) as OME-Zarr 0.5, so the
arrays are copied unchanged and only the group metadata is rewritten.

- `rfc7_atp.zarr` has the channel ids and the biochemical metadata. `mock_atp.zarr` adds the custom relation, mseCFP *transfers
  energy to* cp173Venus, and the source's `omero` block as `legacy_omero`.
- The source gives its single z section a thickness of 0.0001 femtometer. That is dropped: z has no unit and scale 1.

Source: https://www.ebi.ac.uk/biostudies/bioimages/studies/S-BIAD229 (CC0; Lim et al., *Nat Commun* 2022,
https://doi.org/10.1038/s41467-022-28263-2). View:
[rfc7_atp](http://localhost:5173/?source=http://localhost:8003/rfc7_atp.zarr),
[mock_atp](http://localhost:5173/?source=http://localhost:8003/mock_atp.zarr).

## Complex scenarios from the RFC

`complex_scenarios.py` -> the FRET and HaloTag "Complex scenarios" of RFC-7, on the images of the BioImage Archive studies the RFC takes them
from. The `biochemical_metadata` is the RFC's.

| Store | Image | What it shows |
|---|---|---|
| `rfc7_fret.zarr` | **S-BIAD2406**, `A549/EGFR-A549-C-1/0/{DD,DA,AA}.tif`: A549 cells with CFP-EGFR and YFP-GRB2; a 1024 x 1024 crop | FRET. Donor (DD), FRET (DA) and acceptor (AA) images as three channels; DA lists both fusion proteins and *reports on* the EGFR-GRB2 complex |
| `mock_fret.zarr` | the same | + a custom relation, CFP *transfers energy to* YFP, and `legacy_omero` |
| `rfc7_halotag.zarr` | **S-BIAD8**, `Library/Halo/Cy5/Halo_Cy5_181214_8_sml.csv`: nuclear pores of a U2OS cell, 5 nm/px | HaloTag. Cy5 *labels* HaloTag, which is *fused to* Nup96. There is no channel axis |

- **The HaloTag image is drawn from a table.** The archive has a list of single-molecule localizations, so the script counts them in
  5 nm pixels, blurs the result a little and scales it to 8 bits. Intensities are not measurements.
- Nup96 is identified by its UniProt chain (`uniprot.chain:PRO_0000019930`), because the UniProt entry P52948 is the precursor of
  both Nup98 and Nup96. HaloTag was labeled with several dyes in this study; this file is from `U2OS-Nup96-Halo-Cy5`.
- The FRET files have no pixel size, so the axes have no unit and scale 1. The crop is the raw data: no background subtraction and
  no bleed-through correction.

Sources: https://www.ebi.ac.uk/biostudies/bioimages/studies/S-BIAD2406 (CC0, https://doi.org/10.6019/S-BIAD2406),
https://www.ebi.ac.uk/biostudies/bioimages/studies/S-BIAD8 (no licence stated, so the
[EMBL-EBI terms of use](https://www.ebi.ac.uk/bioimage-archive/help-policies) apply; cite Thevathasan et al., *Nat Methods* 2019,
"Nuclear pores as versatile reference standards for quantitative superresolution microscopy"). View:
[rfc7_fret](http://localhost:5173/?source=http://localhost:8003/rfc7_fret.zarr),
[mock_fret](http://localhost:5173/?source=http://localhost:8003/mock_fret.zarr),
[rfc7_halotag](http://localhost:5173/?source=http://localhost:8003/rfc7_halotag.zarr).

## Color images: CMU-1 H&E (`color_image`)

`cmu1.py` -> two stores of one 1000 x 1000 crop of **CMU-1.svs** (Aperio H&E, OpenSlide test data,
CC0), at pyramid level 1 (4x, 1.996 µm/px from the slide's `MPP = 0.4990`), as c, y, x with 3 levels. The
R, G and B channel elements are grouped by `color_image`. Each component gets the same
`biochemical_metadata` entry (hematoxylin `CHEBI:51686`, eosin Y `CHEBI:52053`; `light-modulation`, `dye`),
because RFC-7 says a component's entry describes the whole color image.

| Store | Pixels | `color_space` |
|---|---|---|
| `rfc7_cmu1_unknown.zarr` | raw scanner RGB; the slide's ICC profile is dropped, as OME-Zarr conversions do today | `unknown` |
| `rfc7_cmu1_srgb.zarr` | the same pixels converted through the slide's "ScanScope v1" ICC profile to sRGB at export (LittleCMS via Pillow, relative colorimetric) | `srgb` |

The ICC conversion changes 99.9% of the pixels (`cmu1.py` prints this). In the analysis done while
drafting the RFC (not reproduced by `cmu1.py`), the median difference over tissue between the first two was
ΔE₀₀ ≈ 3.2, above the ~2 "visible" threshold for 96% of tissue pixels. That is the color
calibration lost when a profile is dropped. The profile itself is never stored, because RFC-7 defers ICC.
Both crops were checked pixel-for-pixel against the ones made during the RFC discussion.

A reader displays both as sRGB. The `srgb` file has been converted and says so; the `unknown` file shows
the scanner's colors, which are a little off, and admits it doesn't know.

Source: https://openslide.cs.cmu.edu/download/openslide-testdata/Aperio/CMU-1.svs (CC0). View:
[unknown](http://localhost:5173/?source=http://localhost:8003/rfc7_cmu1_unknown.zarr),
[srgb](http://localhost:5173/?source=http://localhost:8003/rfc7_cmu1_srgb.zarr).

## Viewer and validator

Two vendored tools read the draft metadata. Both run locally against the same data server:

- `vizarr/`: a copy of [biongff/vizarr](https://github.com/biongff/vizarr) (MIT, license kept)
  with draft RFC-8/RFC-7 support; see `vizarr/VENDORED.md`.
- `validator/`: a copy of [ome/ome-ngff-validator](https://github.com/ome/ome-ngff-validator)
  (BSD-2-Clause, license kept); see `validator/VENDORED.md`. It checks each `zarr.json` against
  `schemas/multiscale.json` (the RFC-8 envelope and node, and RFC-7 `coordinates`), `schemas/builtin.json` (built-in
  traits) and the extension schemas, then applies the RFC-7 rules a schema can't express: unique ids,
  one trait per type, one list of elements per set of axes, element counts against the array shape,
  interval ranges, and locators that resolve. Each result page links to the dataset in the vizarr.

### Run

Needs Node.js, pnpm, and hydrated examples (see [Hydrate](#hydrate)).

```sh
npx http-server -p 8003 --cors                  # terminal 1, in this folder: serves the .zarr examples
cd vizarr && pnpm install && pnpm dev           # terminal 2: viewer on http://localhost:5173
cd validator && npm install && npm run dev      # terminal 3: validator on http://localhost:5174
```

The links below assume these ports (vite picks the next free port if 5173 is taken; the validator
always uses 5174 and stops if it is taken).

**RFC-7 proper**

| Example | Online | Local | What to look for |
|---|---|---|---|
| RFC-8 base | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc8_image.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc8_image.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc8_image.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc8_image.zarr) · [`zarr.json`](rfc8_image.zarr/zarr.json) | starting point: the image as an RFC-8 multiscale, before RFC-7 |
| Coordinates | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_1_coordinates.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_1_coordinates.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_1_coordinates.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_1_coordinates.zarr) · [`zarr.json`](rfc7_1_coordinates.zarr/zarr.json) | an id for each channel |
| Biochemical metadata | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_2_bio.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_2_bio.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_2_bio.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_2_bio.zarr) · [`zarr.json`](rfc7_2_bio.zarr/zarr.json) | click a channel name for its id and biochemical metadata |
| Candida | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_candida.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_candida.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_candida.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_candida.zarr) · [`zarr.json`](rfc7_candida.zarr/zarr.json) | real 3D data, two channels with biochemical metadata from the paper |
| Zebrahub | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_zebrahub.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_zebrahub.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_zebrahub.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_zebrahub.zarr) · [`zarr.json`](rfc7_zebrahub.zarr/zarr.json) | implicit channel: the image has no `c` axis, but its one channel still gets an id and biochemical metadata |
| DCA organoid | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_dca.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_dca.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_dca.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_dca.zarr) · [`zarr.json`](rfc7_dca.zarr/zarr.json) | biochemical metadata converted from DCA; ids for timepoints and channel×timepoint pairs |
| Laser ablation | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_ablation.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_ablation.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_ablation.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_ablation.zarr) · [`zarr.json`](rfc7_ablation.zarr/zarr.json) | a calcium sensor and transmitted light, with biochemical metadata |
| Complex case: FRET | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_fret.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_fret.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_fret.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_fret.zarr) · [`zarr.json`](rfc7_fret.zarr/zarr.json) | donor, FRET and acceptor channels; the FRET channel lists both fusion proteins and the complex it reports on |
| Complex case: FRET sensor for ATP | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_atp.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_atp.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_atp.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_atp.zarr) · [`zarr.json`](rfc7_atp.zarr/zarr.json) | a FRET sensor for MgATP²⁻ in the chloroplast stroma of guard cells: acceptor, donor, FRET, chlorophyll and transmitted light; 2 timepoints |
| Complex case: HaloTag | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_halotag.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_halotag.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_halotag.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_halotag.zarr) · [`zarr.json`](rfc7_halotag.zarr/zarr.json) | nuclear pores; the tag is an entity that links the dye (Cy5) to the protein (Nup96); implicit channel |
| Color, unknown | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_cmu1_unknown.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_cmu1_unknown.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_cmu1_unknown.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_cmu1_unknown.zarr) · [`zarr.json`](rfc7_cmu1_unknown.zarr/zarr.json) | `color_image`: H&E as stored by the scanner, ICC profile dropped |
| Color, sRGB | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/rfc7_cmu1_srgb.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/rfc7_cmu1_srgb.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/rfc7_cmu1_srgb.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/rfc7_cmu1_srgb.zarr) · [`zarr.json`](rfc7_cmu1_srgb.zarr/zarr.json) | `color_image`: the same crop converted to sRGB through the slide's ICC profile |

**With mock extensions for demonstration (not part of RFC-7)**

| Example | Online | Local | What to look for |
|---|---|---|---|
| Biochemical metadata + rendering | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/mock_rendering.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/mock_rendering.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/mock_rendering.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/mock_rendering.zarr) · [`zarr.json`](mock_rendering.zarr/zarr.json) | `legacy_omero`: the old omero block (colors and windows) |
| Zebrahub + stages | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/mock_zebrahub.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/mock_zebrahub.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/mock_zebrahub.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/mock_zebrahub.zarr) · [`zarr.json`](mock_zebrahub.zarr/zarr.json) | `intervals`: somite stages as T slider marks; `developmental_stage` on each one (click the stage name); `legacy_omero` |
| DCA organoid + statistics | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/mock_dca.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/mock_dca.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/mock_dca.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/mock_dca.zarr) · [`zarr.json`](mock_dca.zarr/zarr.json) | normalization statistics per channel and per channel×timepoint, timestamps, `legacy_omero` |
| FRET + energy transfer | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/mock_fret.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/mock_fret.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/mock_fret.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/mock_fret.zarr) · [`zarr.json`](mock_fret.zarr/zarr.json) | fret: a custom relation that says CFP transfers energy to YFP (click DA); legacy_omero |
| FRET sensor for ATP + energy transfer | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/mock_atp.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/mock_atp.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/mock_atp.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/mock_atp.zarr) · [`zarr.json`](mock_atp.zarr/zarr.json) | fret: mseCFP transfers energy to cp173Venus (click Ch1-T2 or ChS2-T2); legacy_omero: the source's own colors and contrast |
| Laser ablation + ROI | [view](https://tiago.bio.br/rfc7-example/viewer/?source=https://tiago.bio.br/rfc7-example/data/mock_ablation.zarr) · [validate](https://tiago.bio.br/rfc7-example/validator/?source=https://tiago.bio.br/rfc7-example/data/mock_ablation.zarr) | [view](http://localhost:5173/?source=http://localhost:8003/mock_ablation.zarr) · [validate](http://localhost:5174/?source=http://localhost:8003/mock_ablation.zarr) · [`zarr.json`](mock_ablation.zarr/zarr.json) | `intervals`: before and after the ablation, marked on the T slider; `rois` and `microbeam_manipulations` after the OME model: the ablated ellipse and what was done there; `key_value_annotations`: the original Leica metadata; `legacy_omero` (opens on the Ca²⁺ wave) |

For a `color_image`, the channel list is replaced by one RGB block:
- The header names the color space: `sRGB` or `unknown (as sRGB)`. Click it for the `color_image` trait, the component → channel ids and the H&E metadata.
- One shared window slider sets R, G and B together, with a reset to the full range of the data type.
- The expander shows the per-component channel rows.

In the viewer, channel names with a dotted underline open a popover (click) with the channel
element name, id, and biochemical metadata (signal type, labeling, entities, relationships; CURIEs link to bioregistry.io); the T slider marks mock
`intervals`, and the current one is named below it.

### Deploy

```sh
uv run deploy_pages.py
```

Builds the vizarr (`pnpm build`) and the validator (`vite build --base ./`), copies the seventeen hydrated
examples into `data/`, writes a landing page, and force-pushes the result as a single commit to the
`gh-pages` branch (about 210 MB of files, replaced on every deploy). GitHub Pages serves that branch at
https://tiago.bio.br/rfc7-example/. Needs hydrated examples (see [Hydrate](#hydrate)): the chunks are not in `main`, and the
zebrahub source can't be rebuilt in CI, so the site is built locally. Pages has to be enabled once
(Settings → Pages → branch `gh-pages`, folder `/`).

## AI use

Code, metadata and this README were drafted with Claude Code (Claude Opus 5.5, `claude-opus-5-5`),
using the ponytail plugin (minimal-code style). All choices
were directed and reviewed by the human operator, who takes full responsibility for the content.
