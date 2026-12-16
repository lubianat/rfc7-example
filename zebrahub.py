"""Zebrahub ZSNS001 z-max time-lapse -> rfc7_zebrahub.zarr: draft RFC-8 multiscale (t, y, x) with
RFC-7 `coordinates` (the implicit channel, referenced_axes [], + time intervals = somite stages),
`default_rendering`, the built-in `biochemical_metadata` and a placeholder `developmental_stage`
trait (ZFS stage per interval). The source's size-1 c axis is dropped to show the implicit channel.

Source: ZSNS001_zmax_lowres_0.5.zarr (see its AGENTS.md; Lange et al., Cell 2024, CC BY 4.0).
The frame -> hpf mapping is UNKNOWN; STAGES below is a rough DEMO mapping (see README).

Run: uv run --with zarr --with scipy --with jsonschema zebrahub.py
"""
import json
import shutil
from pathlib import Path

import zarr

from add_rfc7 import DEFAULT_RENDERING, check_builtin, check_coordinates
from to_rfc8 import check_extensions, manifest, multiscale, set_ome, uuid7

SRC = Path("ZSNS001_zmax_lowres_0.5.zarr")
OUT = Path("rfc7_zebrahub.zarr")
STAGE = "https://example.org/developmental-stage/"  # ponytail: placeholder namespace
# DEMO: linear 10.33 hpf (frame 0) -> 24 hpf (last frame); Kimmel et al. 1995 stage start times
HPF0, HPF1 = 10.33, 24.0
STAGES = [  # (start hpf, ZFS label, ZFS id)
    (10.33, "segmentation:1-4 somites", "ZFS:0000023"),
    (11.66, "segmentation:5-9 somites", "ZFS:0000024"),
    (14.0, "segmentation:10-13 somites", "ZFS:0000025"),
    (16.0, "segmentation:14-19 somites", "ZFS:0000026"),
    (19.0, "segmentation:20-25 somites", "ZFS:0000027"),
    (22.0, "segmentation:26+ somites", "ZFS:0000028"),
]
CHANNEL_BIO = {
    "signal_type": "fluorescence",
    "labeling": ["genetically-encoded"],
    "entities": [
        {"name": "mCherry", "role": "signal", "external_ids": ["fpbase:ZERB6"]},
        {"name": "H2A.Z", "role": "target", "external_ids": ["uniprot:Q71PD7"]},  # h2az2a (h2afva)
        {"name": "nucleus", "role": "observed-entity", "external_ids": ["GO:0005634"]},
    ],
    "relationships": [
        {"subject": "mCherry", "relation": "fused-to", "object": "H2A.Z"},
        {"subject": "H2A.Z", "relation": "located-in", "object": "nucleus"},
    ],
}


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    src = json.loads((SRC / "zarr.json").read_text())["attributes"]["ome"]
    ms = src["multiscales"][0]
    # drop the size-1 c axis: t, c, y, x -> t, y, x (the implicit channel of RFC-7)
    c = next(i for i, a in enumerate(ms["axes"]) if a["type"] == "channel")
    drop = lambda xs: xs[:c] + xs[c + 1:]  # noqa: E731
    ms["axes"] = drop(ms["axes"])
    for ds in ms["datasets"]:
        ds["coordinateTransformations"] = [{**t, "scale": drop(t["scale"])} for t in ds["coordinateTransformations"]]
    g, a = zarr.open_group(OUT, mode="w"), zarr.open_group(SRC, mode="r")
    for ds in ms["datasets"]:
        arr = a[ds["path"]]
        g.create_array(ds["path"], data=arr[:, 0], chunks=drop(list(arr.chunks)))
    n_t = json.loads((SRC / ms["datasets"][0]["path"] / "zarr.json").read_text())["shape"][0]

    frame = lambda h: round((h - HPF0) / (HPF1 - HPF0) * (n_t - 1))  # noqa: E731
    starts = [frame(h) for h, *_ in STAGES] + [n_t]
    intervals = [{"type": "interval", "id": uuid7(), "name": label, "start": a, "stop": b}
                 for a, b, (_, label, _) in zip(starts, starts[1:], STAGES)]
    ch = uuid7()
    omero = src["omero"]
    # source window spans 0-65535 (uint16 range); data max is ~570, so narrow the slider range
    omero["channels"][0]["window"] = {"min": 0, "max": 375, "start": 0, "end": 75}
    omero["channels"][0]["color"] = "FF0000"  # mCherry (em ~610 nm)
    doc = multiscale(ms, ms["name"], [
        {"type": DEFAULT_RENDERING + "default_rendering", "rdefs": omero.get("rdefs", {}),
         "channels": [{"channel": ch, **omero["channels"][0]}]},
        {"type": "biochemical_metadata", "channel_info": [{"channel": ch, **CHANNEL_BIO}]},
        {"type": STAGE + "developmental_stage",
         "intervals": [{"interval": iv["id"], "stage": zfs}
                       for iv, (_, label, zfs) in zip(intervals, STAGES)]},
    ])
    doc["coordinateSystems"][0]["coordinates"] = [
        {"type": "coordinates", "id": uuid7(), "name": "channel", "referenced_axes": [],  # implicit unary axis
         "elements": [{"type": "channel", "id": ch, "name": "H2A.Z-mCherry"}]},
        {"type": "coordinates", "id": uuid7(), "name": "somite stages", "referenced_axes": ["t"], "intervals": intervals},
    ]
    doc["extensionManifest"] = manifest(DEFAULT_RENDERING, STAGE)
    set_ome(OUT, doc)


if __name__ == "__main__":
    main()
    # self-check: intervals tile the t axis, timelapse refs hit intervals, ids unique
    ome = json.loads((OUT / "zarr.json").read_text())["attributes"]["ome"]
    unary, t = ome["coordinateSystems"][0]["coordinates"]
    shape = json.loads((OUT / "0" / "zarr.json").read_text())["shape"]
    n_t = shape[0]
    ivs = t["intervals"]
    assert ivs[0]["start"] == 0 and ivs[-1]["stop"] == n_t
    assert all(a["stop"] == b["start"] and a["start"] < a["stop"] for a, b in zip(ivs, ivs[1:]))
    st = next(x for x in ome["traits"] if x["type"] == STAGE + "developmental_stage")
    assert [x["interval"] for x in st["intervals"]] == [iv["id"] for iv in ivs]
    ids = check_coordinates(ome, shape, OUT)
    check_builtin(ome, OUT)
    assert len(shape) == 3 and unary["referenced_axes"] == []  # t, y, x: implicit channel
    assert len(ids) == len(set(ids))
    print([(iv["name"], iv["start"], iv["stop"]) for iv in ivs])
    check_extensions(OUT)
    print("ok")
