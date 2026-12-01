"""Zebrahub ZSNS001 z-max time-lapse -> rfc7_zebrahub.zarr: draft RFC-8 multiscale with RFC-7
`coordinates` (channel + time intervals = somite stages), `default_rendering` and
`biochemical_metadata` (channel entities), a `developmental_stage` trait (ZFS stage per interval)
and a `sample` trait (organism).

Source: ZSNS001_zmax_lowres_0.5.zarr (see its AGENTS.md; Lange et al., Cell 2024, CC BY 4.0).
The frame -> hpf mapping is UNKNOWN; STAGES below is a rough DEMO mapping (see README).

Run: uv run --with zarr --with scipy --with jsonschema zebrahub.py
"""
import json
import shutil
from pathlib import Path

from add_rfc7 import BIO, DEFAULT_RENDERING, SAMPLE, check_coordinates
from to_rfc8 import check_extensions, manifest, multiscale, set_ome, uuid7

SRC = Path("ZSNS001_zmax_lowres_0.5.zarr")
OUT = Path("rfc7_zebrahub.zarr")
STAGE = "https://example.org/developmental-stage/"  # ponytail: placeholder namespace
# DEMO: linear 10.33 hpf (frame 0) -> 24 hpf (last frame); Kimmel et al. 1995 stage start times
HPF0, HPF1 = 10.33, 24.0
STAGES = [  # (start hpf, ZFS label, ZFS id)
    (10.33, "segmentation:1-4 somites", "zfs:0000023"),
    (11.66, "segmentation:5-9 somites", "zfs:0000024"),
    (14.0, "segmentation:10-13 somites", "zfs:0000025"),
    (16.0, "segmentation:14-19 somites", "zfs:0000026"),
    (19.0, "segmentation:20-25 somites", "zfs:0000027"),
    (22.0, "segmentation:26+ somites", "zfs:0000028"),
]
CHANNEL_BIO = {
    "entities": [
        {"name": "mCherry", "role": "signal", "external_ids": ["fpbase:ZERB6"]},
        {"name": "H2A.Z", "role": "target", "external_ids": ["uniprot:Q71PD7"]},  # h2az2a (h2afva)
        {"name": "nucleus", "role": "observed_entity", "external_ids": ["go:0005634"]},
    ],
    "relationships": [
        {"subject": "mCherry", "relation": "labels", "object": "H2A.Z"},
        {"subject": "H2A.Z", "relation": "located_in", "object": "nucleus"},
    ],
}


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns("AGENTS.md"))
    src = json.loads((SRC / "zarr.json").read_text())["attributes"]["ome"]
    ms = src["multiscales"][0]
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
        {"type": BIO + "biochemical_metadata",
         "channels": [{"channel": ch, **CHANNEL_BIO}]},
        {"type": STAGE + "developmental_stage",
         "intervals": [{"interval": iv["id"], "stage": {"name": label, "external_ids": [zfs]}}
                       for iv, (_, label, zfs) in zip(intervals, STAGES)]},
        {"type": SAMPLE + "sample", "organism": {"name": "Danio rerio", "external_ids": ["ncbitaxon:7955"]}},
    ])
    doc["coordinateSystems"][0]["coordinates"] = [
        {"type": "coordinates", "id": uuid7(), "name": "channels", "referenced_axes": ["c"],
         "elements": [{"type": "channel", "id": ch, "name": "H2A.Z-mCherry"}]},
        {"type": "coordinates", "id": uuid7(), "name": "somite stages", "referenced_axes": ["t"], "intervals": intervals},
    ]
    doc["extensionManifest"] = manifest(DEFAULT_RENDERING, BIO, STAGE, SAMPLE)
    set_ome(OUT, doc)


if __name__ == "__main__":
    main()
    # self-check: intervals tile the t axis, timelapse refs hit intervals, ids unique
    ome = json.loads((OUT / "zarr.json").read_text())["attributes"]["ome"]
    _, t = ome["coordinateSystems"][0]["coordinates"]
    shape = json.loads((OUT / "0" / "zarr.json").read_text())["shape"]
    n_t = shape[0]
    ivs = t["intervals"]
    assert ivs[0]["start"] == 0 and ivs[-1]["stop"] == n_t
    assert all(a["stop"] == b["start"] and a["start"] < a["stop"] for a, b in zip(ivs, ivs[1:]))
    st = next(x for x in ome["traits"] if x["type"] == STAGE + "developmental_stage")
    assert [x["interval"] for x in st["intervals"]] == [iv["id"] for iv in ivs]
    ids = check_coordinates(ome, shape, OUT)
    assert len(ids) == len(set(ids))
    assert not (OUT / "AGENTS.md").exists()
    print([(iv["name"], iv["start"], iv["stop"]) for iv in ivs])
    check_extensions(OUT)
    print("ok")
