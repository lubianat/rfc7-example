"""BIA S-BIAD1286 (C. albicans U-ExM, Reza et al., J Cell Sci 2024, doi:10.1242/jcs.262046, CC BY 4.0)
image 0 (Fig. 2A), levels 2-3 only -> rfc7_candida.zarr: draft RFC-8 multiscale with RFC-7 `coordinates`
(channels), `default_rendering`, `biochemical_metadata` (from the paper), `fluorescence`
(acquisition mode only) and `sample` (organism).

Run: uv run --with zarr --with scipy --with jsonschema candida.py
"""
import http.client
import itertools
import json
import shutil
import urllib.error
import urllib.request
from pathlib import Path

from add_rfc7 import BIO, DEFAULT_RENDERING, FLUORESCENCE, SAMPLE, check_coordinates
from to_rfc8 import check_extensions, manifest, multiscale, set_ome, uuid7

URL = ("https://livingobjects.ebi.ac.uk/bioimaging-integrator-data/S-BIAD1286/161956ff-9694-4f17-857d-5ae435bd4221/"
       "30143826-57fc-44c1-ae81-4bfa0c537510.ome.zarr/0")
SRC = Path("S-BIAD1286_0.zarr")  # download cache (gitignored)
OUT = Path("rfc7_candida.zarr")
LEVELS = ["2", "3"]  # ponytail: levels 0-1 are ~0.8 GB; add them if full resolution matters

# Fig. 2A (Reza et al. 2024): co-stained with BodipyTR Ceramide and DyLight 405 NHS-ester (pan-label).
# Keyed by the Zeiss track label in `omero`, which is also the channel element name.
# ponytail: no observed_entity; the paper's reading (mitochondria etc.) is per figure, not per channel.
CHANNELS = [
    ("AF5942-T1", {
        "entities": [
            {"name": "BodipyTR Ceramide", "role": "signal"},  # no ChEBI term
            {"name": "lipid", "role": "target", "external_ids": ["CHEBI:18059"]},
        ],
        "relationships": [{"subject": "BodipyTR Ceramide", "relation": "labels", "object": "lipid"}],
    }),
    ("DAPI2-T3", {
        "entities": [
            {"name": "DyLight 405 NHS-ester", "role": "signal"},  # no ChEBI term
            {"name": "protein", "role": "target", "external_ids": ["CHEBI:36080"]},
        ],
        "relationships": [{"subject": "DyLight 405 NHS-ester", "relation": "labels", "object": "protein"}],
    }),
]


def get(rel: str, tries: int = 5) -> bytes | None:
    for n in range(tries):  # the BIA server drops connections now and then
        try:
            return urllib.request.urlopen(f"{URL}/{rel}", timeout=120).read()
        except urllib.error.HTTPError as e:
            if e.code == 404:  # empty shard
                return None
            raise
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError):
            if n == tries - 1:
                raise


def download() -> None:
    if (SRC / "zarr.json").exists():
        return
    tmp = SRC.with_suffix(".part")
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp).mkdir()
    (tmp / "zarr.json").write_bytes(get("zarr.json"))
    for lv in LEVELS:
        meta = get(f"{lv}/zarr.json")
        (tmp / lv).mkdir()
        (tmp / lv / "zarr.json").write_bytes(meta)
        m = json.loads(meta)
        grid = [-(-s // c) for s, c in zip(m["shape"], m["chunk_grid"]["configuration"]["chunk_shape"])]
        for idx in itertools.product(*map(range, grid)):
            key = "c/" + "/".join(map(str, idx))
            if (data := get(f"{lv}/{key}")) is not None:
                (tmp / lv / key).parent.mkdir(parents=True, exist_ok=True)
                (tmp / lv / key).write_bytes(data)
    tmp.rename(SRC)


def main() -> None:
    download()
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(SRC, OUT)
    src = json.loads((SRC / "zarr.json").read_text())["attributes"]["ome"]
    ms = src["multiscales"][0]
    ms["datasets"] = [ds for ds in ms["datasets"] if ds["path"] in LEVELS]
    omero = src["omero"]
    assert [c["label"] for c in omero["channels"]] == [n for n, _ in CHANNELS], omero["channels"]
    ids = [uuid7() for _ in CHANNELS]
    doc = multiscale(ms, "S-BIAD1286 C. albicans U-ExM", [
        {"type": DEFAULT_RENDERING + "default_rendering", "rdefs": omero.get("rdefs", {}),
         "channels": [{"channel": i, **c} for i, c in zip(ids, omero["channels"])]},
        {"type": BIO + "biochemical_metadata",
         "channels": [{"channel": i, **bio} for i, (_, bio) in zip(ids, CHANNELS)]},
        {"type": FLUORESCENCE + "fluorescence",  # Zeiss LSM880 confocal (Methods)
         "channels": [{"channel": i, "acquisition_mode": "LaserScanningConfocalMicroscopy"} for i in ids]},
        {"type": SAMPLE + "sample", "organism": {"name": "Candida albicans", "external_ids": ["NCBITaxon:5476"]}},
    ])
    doc["coordinateSystems"][0]["coordinates"] = [
        {"type": "coordinates", "id": uuid7(), "name": "channels", "referenced_axes": ["c"],
         "elements": [{"type": "channel", "id": i, "name": n} for i, (n, _) in zip(ids, CHANNELS)]},
    ]
    doc["extensionManifest"] = manifest(DEFAULT_RENDERING, BIO, FLUORESCENCE, SAMPLE)
    set_ome(OUT, doc)


if __name__ == "__main__":
    main()
    ome = json.loads((OUT / "zarr.json").read_text())["attributes"]["ome"]
    shape = json.loads((OUT / LEVELS[0] / "zarr.json").read_text())["shape"]
    assert shape[1] == len(CHANNELS), shape
    ids = check_coordinates(ome, shape, OUT)
    assert len(ids) == len(set(ids))
    assert [d["path"]["href"] for d in ome["data"]] == [f"./{lv}" for lv in LEVELS]
    check_extensions(OUT)
    print("ok")
