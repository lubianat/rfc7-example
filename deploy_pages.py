"""Build vizarr + validator, add the hydrated examples, and force-push it all to the gh-pages branch.

    uv run deploy_pages.py

Needs hydrated examples (README, Hydrate), pnpm and npm. The branch is one orphan commit, replaced
on every deploy. Site: index.html, viewer/, validator/, data/<name>.zarr.
"""

import html
import shutil
import subprocess
import tempfile
from pathlib import Path

from to_rfc8 import get_node, located

RFC7 = [  # (store, title, what to look for)
    ("rfc8_image", "RFC-8 base", "starting point: the image as an RFC-8 multiscale, before RFC-7"),
    ("rfc7_1_coordinates", "Coordinates", "an id for each channel"),
    ("rfc7_2_bio", "Biochemical metadata", "click a channel name for its id and biochemical metadata"),
    ("rfc7_candida", "Candida", "real 3D data, two channels with biochemical metadata from the paper"),
    ("rfc7_zebrahub", "Zebrahub", "implicit channel: the image has no c axis, but its one channel still gets an id and biochemical metadata"),
    ("rfc7_dca", "DCA organoid", "biochemical metadata converted from DCA; ids for timepoints and channel x timepoint pairs"),
    ("rfc7_ablation", "Laser ablation", "a calcium sensor and transmitted light, with biochemical metadata; nothing here says when the ablation happened"),
    ("rfc7_fret", "Complex case: FRET", "donor, FRET and acceptor channels; the FRET channel lists both fusion proteins and the complex it reports on"),
    ("rfc7_atp", "Complex case: FRET sensor for ATP", "a FRET sensor for MgATP²⁻ in the chloroplast stroma of guard cells: acceptor, donor, FRET, chlorophyll and transmitted light; 2 timepoints"),
    ("rfc7_halotag", "Complex case: HaloTag", "nuclear pores; the tag is an entity that links the dye (Cy5) to the protein (Nup96); implicit channel"),
    ("rfc7_cmu1_unknown", "Color, unknown", "color_image: H&E as stored by the scanner, ICC profile dropped"),
    ("rfc7_cmu1_srgb", "Color, sRGB", "color_image: the same crop converted to sRGB through the slide's ICC profile"),
]
MOCK = [  # extended: the same documents, plus traits that are not part of RFC-7
    ("mock_rendering", "Biochemical metadata + rendering", "legacy_omero: the old omero block (colors and windows)"),
    ("mock_zebrahub", "Zebrahub + stages", "intervals: somite stages as T slider marks; developmental_stage on each one (click the stage name); legacy_omero"),
    ("mock_dca", "DCA organoid + statistics", "normalization statistics per channel and per channel x timepoint, timestamps, legacy_omero"),
    ("mock_fret", "FRET + energy transfer", "fret: a custom relation that says CFP transfers energy to YFP (click DA); legacy_omero"),
    ("mock_atp", "FRET sensor for ATP + energy transfer", "fret: mseCFP transfers energy to cp173Venus (click Ch1-T2 or ChS2-T2); legacy_omero: the source's own colors and contrast"),
    ("mock_ablation", "Laser ablation + ROI", "intervals: before and after the ablation, marked on the T slider; rois and microbeam_manipulations after the OME model: the ablated ellipse and what was done there; key_value_annotations: the original Leica metadata; legacy_omero (opens on the Ca2+ wave)"),
]
CREDITS = """IDR 6001240 (idr0062, CC BY 4.0); Zebrahub ZSNS001, Lange et al., Cell 2024 (CC BY 4.0);
S-BIAD1286, Reza et al., J Cell Sci 2024 (CC BY 4.0); LS1 organoid, de Medeiros et al., Nat Commun 2022
(CC BY 4.0); S-BIAD1521, Ma et al., EMBO Rep 2025 (CC0); S-BIAD229, Lim et al., Nat Commun 2022 (CC0); S-BIAD2406 (CC0); S-BIAD8, Thevathasan et al.,
Nat Methods 2019 (EMBL-EBI terms of use); CMU-1.svs, OpenSlide test data (CC0). Some metadata values are demo placeholders, see the README."""
REPO = "https://github.com/lubianat/rfc7-example"


def run(*cmd, cwd="."):
    subprocess.run(cmd, cwd=cwd, check=True)


def examples(rows: list, tag: str = "") -> str:
    return "".join(f"""<article id="{n}"><h3>{html.escape(t)} {tag}</h3><p>{html.escape(d)}</p>
<a data-v="{n}">view image</a> · <a data-c="{n}">validate</a>
<details data-json="data/{n}.zarr/zarr.json"><summary>zarr.json</summary></details></article>
""" for n, t, d in rows)


STYLE = """body{font-family:system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;line-height:1.45}
.warn{background:#fff3cd;border:3px solid #d9534f;border-radius:8px;padding:1rem 1.2rem;font-size:1.15rem;margin:1rem 0 1.5rem}
.note{border:2px solid;border-radius:8px;padding:.7rem 1rem;margin:0 0 1rem;font-size:1.1rem}
.mock .note{background:#e7f0ff;border-color:#4a78c4}.pure .note{background:#e6f5ea;border-color:#3a8a55}
section{margin:2.5rem 0}article{border-left:6px solid;padding:.2rem 0 .2rem 1rem;margin:0 0 1.4rem}
.mock article{border-color:#4a78c4}.pure article{border-color:#3a8a55}h3,article p{margin:0 0 .25rem}
.tag{background:#2f5ca8;color:#fff;border-radius:4px;padding:.1rem .45rem;font-size:.75rem;vertical-align:middle}
summary{cursor:pointer}article>details{margin-top:.4rem}article>details>summary{font-family:monospace;font-weight:600;position:sticky;top:0;background:#fff;padding:.2rem 0}
.json{font:.82rem/1.55 ui-monospace,monospace;background:#f7f7f8;border:1px solid #ddd;border-radius:6px;padding:.6rem .8rem;
overflow-wrap:anywhere}.json details>div{padding-left:1.2rem}
.key{color:#555}.rfc7{background:#d5efdc}.ext{background:#d6e4ff}small{color:#555}"""

SCRIPT = r"""  // absolute ?source= so the page works wherever it is served
for (const a of document.querySelectorAll("a[data-v], a[data-c]")) {
  const n = a.dataset.v || a.dataset.c;
  a.href = (a.dataset.v ? "viewer/" : "validator/") + "?source=" + new URL(`data/${n}.zarr`, location.href);
}
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); e.className = cls; e.append(...kids); return e; };
const CLOSED = ["extension_manifest", "axes", "coordinate_transformations", "data"];  // RFC-8 parts start folded
function kind(key, v) {
  if (/^https:\/\/example\.org\//.test(v?.relation ?? v?.type ?? v?.id)) return "ext";
  return (key === "coordinates" && Array.isArray(v)) || ["biochemical_metadata", "color_image"].includes(v?.type) ? "rfc7" : "";
}
function tree(key, v) {  // short values on one line, the rest as native <details>
  const label = el("span", "key", typeof key === "string" ? `"${key}": ` : ""), text = JSON.stringify(v), cls = kind(key, v);
  if (v === null || typeof v !== "object" || text.length < 90 || (cls && v.relation)) return el("div", cls, label, text);
  const list = Array.isArray(v), kids = list ? v.map((x, i) => tree(i, x)) : Object.entries(v).map(([k, x]) => tree(k, x));
  const hint = list ? `[ ${v.length} ]` : `{ ${v.type ?? v.name ?? Object.keys(v).join(", ")} }`;
  const d = el("details", cls, el("summary", "", label, hint), el("div", "", ...kids));
  d.open = !CLOSED.includes(key) && kids.length <= 30;
  return d;
}
for (const d of document.querySelectorAll("details[data-json]")) d.addEventListener("toggle", async () => {
  if (!d.open || d.children.length > 1) return;
  const url = d.dataset.json, box = d.appendChild(el("div", "json", "loading…"));
  const raw = el("a", "", "raw file"); raw.href = url;
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error(r.status);
    box.replaceChildren(raw, tree("ome", (await r.json()).attributes.ome));
  } catch (e) { box.replaceChildren(`could not load (${e.message}): `, raw); }
});
"""


def page() -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>RFC-7 worked examples</title>
<style>{STYLE}</style></head>
<body><h1>RFC-7 (Channel-Level Metadata) worked examples</h1>
<div class="warn"><strong>⚠️ UNSTABLE: the underlying model may change at any time.</strong>
Everything here (the RFC-8 base, the RFC-7 layout, the trait schemas, the vocabulary and the example files)
follows drafts under active discussion. Field names, structure and allowed values can change without notice,
and files written today may stop validating or displaying tomorrow. Do not use this format for real data
or build tools against it.</div>
<p>Draft OME-Zarr metadata on the RFC-8 v3 working draft, not a released spec. Code and details: <a href="{REPO}">{REPO}</a>.</p>
<p>Two sets: <a href="#extended">extended examples</a> (RFC-7 + mock extensions) and, below them,
<a href="#pure">pure RFC-7 examples</a>. Open <code>zarr.json</code> under any example to read its <code>ome</code> metadata here, with
<span class="rfc7">RFC-7 parts in green</span> and <span class="ext">mock extensions in blue</span>.</p>
<section id="extended" class="mock"><h2>Extended examples: RFC-7 + mock extensions</h2>
<div class="note"><strong>These go beyond RFC-7.</strong> They add made-up extensions (<code>https://example.org/...</code>),
for demonstration only, to show how other metadata could point to RFC-7 ids. Colors, contrast, time intervals,
stages, timestamps, statistics and ROIs are <strong>not</strong> part of RFC-7. <strong>For pure RFC-7 behaviour, see <a href="#pure">the pure RFC-7 examples below</a>.</strong></div>
{examples(MOCK, '<span class="tag">EXTENDED · not pure RFC-7</span>')}</section>
<section id="pure" class="pure"><h2>Pure RFC-7 examples</h2>
<div class="note"><strong>Only what RFC-7 defines:</strong> ids for channels and other axis elements,
<code>biochemical_metadata</code> and <code>color_image</code>. No extensions. Colors and contrast are the viewer's defaults.</div>
{examples(RFC7)}</section>
<p><small>Data: {CREDITS}</small></p>
<script>{SCRIPT}</script></body></html>
"""


def main() -> None:
    for n, *_ in RFC7 + MOCK:
        level0 = located(Path(f"{n}.zarr"), get_node(Path(f"{n}.zarr"))["data"][0]["ref"])
        assert (level0 / "c").is_dir(), f"{n}.zarr has no chunks: hydrate first (README, Hydrate)"
    run("pnpm", "install", cwd="vizarr")
    run("pnpm", "build", cwd="vizarr")
    run("npm", "ci", cwd="validator")
    run("npx", "vite", "build", "--base", "./", cwd="validator")
    origin = subprocess.run(["git", "remote", "get-url", "origin"], check=True, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        shutil.copytree("vizarr/sites/app/dist", site / "viewer")
        shutil.copytree("validator/dist", site / "validator")
        for n, *_ in RFC7 + MOCK:
            shutil.copytree(f"{n}.zarr", site / "data" / f"{n}.zarr")
        (site / ".nojekyll").touch()
        (site / "index.html").write_text(page())
        run("git", "init", "-q", "-b", "gh-pages", cwd=site)
        run("git", "add", "-A", cwd=site)
        run("git", "commit", "-q", "-m", "Deploy viewer, validator and examples", cwd=site)
        run("git", "push", "-f", origin, "gh-pages", cwd=site)
    print("pushed gh-pages; site: https://tiago.bio.br/rfc7-example/ (Pages custom domain)")


if __name__ == "__main__":
    main()
