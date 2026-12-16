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

EXAMPLES = [  # (store, title, what to look for)
    ("rfc8_image", "RFC-8 base", "the image as an RFC-8 multiscale, no RFC-7"),
    ("rfc7_1_coordinates", "RFC-7 coordinates", "channel elements and a z interval, no traits"),
    ("rfc7_2_bio", "RFC-7 + bio", "channel names from the channel elements; id and biochemical metadata in the popover"),
    ("rfc7_3_rendering", "RFC-7 + rendering", "+ default_rendering (colors and windows)"),
    ("rfc7_candida", "Candida", "real 3D data, two channels with biochemical metadata from the paper"),
    ("rfc7_zebrahub", "Zebrahub", "implicit channel (no c axis), somite-stage time intervals as T slider marks"),
    ("rfc7_dca", "DCA organoid", "metadata converted from DCA; statistics and timestamps are in the metadata (validator)"),
    ("rfc7_ablation", "Laser ablation", "Ca2+ wave after a laser ablation: pre/post intervals on the T slider; the original LIF metadata as key-value pairs"),
    ("rfc7_cmu1_unknown", "Color, unknown", "H&E as stored by the scanner, ICC profile dropped"),
    ("rfc7_cmu1_srgb", "Color, sRGB", "the same crop converted to sRGB through the slide's ICC profile"),
]
CREDITS = """IDR 6001240 (idr0062, CC BY 4.0); Zebrahub ZSNS001, Lange et al., Cell 2024 (CC BY 4.0);
S-BIAD1286, Reza et al., J Cell Sci 2024 (CC BY 4.0); LS1 organoid, de Medeiros et al., Nat Commun 2022
(CC BY 4.0); S-BIAD1521, Ma et al., EMBO Rep 2025 (CC0); CMU-1.svs, OpenSlide test data (CC0). Some metadata values are demo placeholders, see the README."""
REPO = "https://github.com/lubianat/rfc7-example"


def run(*cmd, cwd="."):
    subprocess.run(cmd, cwd=cwd, check=True)


def page() -> str:
    rows = "".join(
        f'<tr><td>{html.escape(t)}</td><td><a data-v="{n}">view</a> · <a data-c="{n}">validate</a> · '
        f'<a href="data/{n}.zarr/zarr.json">zarr.json</a></td><td>{html.escape(d)}</td></tr>\n'
        for n, t, d in EXAMPLES)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>RFC-7 worked examples</title>
<style>body{{font-family:system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}}
td{{padding:.3rem .8rem;border-bottom:1px solid #ddd}}
.warn{{background:#fff3cd;border:3px solid #d9534f;border-radius:8px;padding:1rem 1.2rem;font-size:1.15rem;margin:1rem 0 1.5rem}}small{{color:#555}}</style></head>
<body><h1>RFC-7 (Channel-Level Metadata) worked examples</h1>
<div class="warn"><strong>⚠️ UNSTABLE: the underlying model may change at any time.</strong>
Everything here (the RFC-8 base, the RFC-7 layout, the trait schemas, the vocabulary and the example files)
follows drafts under active discussion. Field names, structure and allowed values can change without notice,
and files written today may stop validating or displaying tomorrow. Do not use this format for real data
or build tools against it.</div>
<p>Draft OME-Zarr metadata on an RFC-8 v2 base, not a released spec. View opens the RFC-7 vizarr,
validate opens the RFC-7 ome-ngff-validator. Code and details: <a href="{REPO}">{REPO}</a>.</p>
<table>{rows}</table>
<p><small>Data: {CREDITS}</small></p>
<script>  // absolute ?source= so the page works wherever it is served
for (const a of document.querySelectorAll("a[data-v], a[data-c]")) {{
  const n = a.dataset.v || a.dataset.c;
  a.href = (a.dataset.v ? "viewer/" : "validator/") + "?source=" + new URL(`data/${{n}}.zarr`, location.href);
}}
</script></body></html>
"""


def main() -> None:
    for n, _, _ in EXAMPLES:
        assert any(Path(f"{n}.zarr").glob("*/c")), f"{n}.zarr has no chunks: hydrate first (README, Hydrate)"
    run("pnpm", "install", cwd="vizarr")
    run("pnpm", "build", cwd="vizarr")
    run("npm", "ci", cwd="validator")
    run("npx", "vite", "build", "--base", "./", cwd="validator")
    origin = subprocess.run(["git", "remote", "get-url", "origin"], check=True, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        shutil.copytree("vizarr/sites/app/dist", site / "viewer")
        shutil.copytree("validator/dist", site / "validator")
        for n, _, _ in EXAMPLES:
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
