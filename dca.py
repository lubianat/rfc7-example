"""Liberali LS1 organoid (de Medeiros et al., Nat Commun 2022, doi:10.1038/s41467-022-32465-z, CC BY 4.0),
deconvolved z max-projection with Dynamic Cell Atlas (DCA) v0.2 metadata -> rfc7_dca.zarr: draft RFC-8
multiscale (t, c, z, y, x; 5 timepoints, 2 channels) showing RFC-7 beyond channels:

- `biochemical_metadata` converted from `dca.channels` (RFC-7 "Conversion from existing schemas")
- Coordinates over ["t"] (`element` type), next to the ["c"] channels, and over ["c", "t"] with no
  listed elements (implied by referenced_axes, addressed only as a whole)
- normalization statistics referencing whole Coordinates objects: per channel inline (shorthand
  reference), per channel x timepoint in Zarr arrays ./stats/<stat> of shape [c, t] (full-form reference)
- timestamps per timepoint, inline

Stats and timestamps traits are placeholders (RFC-7 defines the mechanism, not their schemas).

Run: uv run --with zarr --with jsonschema dca.py
"""
import json
import shutil
from pathlib import Path

import numpy as np
import zarr

from add_rfc7 import DEFAULT_RENDERING, check_builtin, check_coordinates
from to_rfc8 import check_extensions, manifest, multiscale, path, set_ome, uuid7

SRC = Path("001-mini/deconv_mip-z.ome.zarr")
OUT = Path("rfc7_dca.zarr")
STATS = "https://example.org/stats/"  # ponytail: placeholder namespace
TIME = "https://example.org/time/"  # ponytail: placeholder namespace
# DCA v0.2 -> biochemical_metadata, per the RFC-7 conversion table
SIGNAL_TYPE = {"fluorescence": "fluorescence", "chromogenic": "light-modulation", "labelfree": "light-modulation"}
LABELING = {"endogenous_tag": ["genetically-encoded"], "live_cell_dye": ["dye"], "fixed_dye": ["dye"],
            "antibody": ["antibody"]}
GO = {"plasma membrane": "GO:0005886", "nucleus": "GO:0005634"}  # ponytail: lookup for this dataset only


def from_dca(ch: dict) -> dict:
    """One DCA channel -> one Channel Biochemical Info entry (without `channel`)."""
    ann = ch.get("biological_annotation", {})
    out = {"entities": []}
    if ch["channel_type"] in SIGNAL_TYPE:
        out["signal_type"] = SIGNAL_TYPE[ch["channel_type"]]
    if ch["channel_type"] == "labelfree":
        out["labeling"] = ["intrinsic"]
    elif ch["channel_type"] == "predicted":
        out["labeling"] = ["predicted"]
    elif ann.get("marker_type") in LABELING:
        out["labeling"] = LABELING[ann["marker_type"]]
    if "marker" in ann:
        out["entities"].append({"name": ann["marker"], "role": "signal"})
    if "biological_target" in ann:
        t = ann["biological_target"]
        out["entities"].append({"name": t, "role": "observed-entity", **({"external_ids": [GO[t]]} if t in GO else {})})
    if "description" in ch:
        out["description"] = ch["description"]
    return out


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(SRC, OUT)
    attrs = json.loads((SRC / "zarr.json").read_text())["attributes"]
    ms, omero, dca = attrs["ome"]["multiscales"][0], attrs["ome"]["omero"], attrs["dca"]
    n_c, n_t = len(dca["channels"]), len(dca["acquisition"]["timestamps"])
    names = [ch["name"] for ch in sorted(dca["channels"], key=lambda ch: ch["index"])]
    assert names == [ch["label"] for ch in omero["channels"]], names
    ch_ids = [uuid7() for _ in names]
    chans = {"type": "coordinates", "id": uuid7(), "name": "channels", "referenced_axes": ["c"],
             "elements": [{"type": "channel", "id": i, "name": n} for i, n in zip(ch_ids, names)]}
    times = {"type": "coordinates", "id": uuid7(), "name": "timepoints", "referenced_axes": ["t"],
             "elements": [{"type": "element", "id": uuid7(), "name": f"t{t}"} for t in range(n_t)]}
    # no elements: they are implied by referenced_axes and only addressed through this object
    ct = {"type": "coordinates", "id": uuid7(), "name": "channel x timepoint", "referenced_axes": ["c", "t"]}

    norm = dca["normalization_statistics"]
    keys = list(norm["0"]["dataset_statistics"])
    stats = zarr.open_group(OUT / "stats", mode="w")
    for k in keys:
        stats.create_array(k, data=np.array([[norm[str(c)]["timepoint_statistics"][str(t)][k] for t in range(n_t)]
                                             for c in range(n_c)], dtype="float64"))
    doc = multiscale(ms, "LS1 organoid, deconvolved, z max-projection", [
        {"type": DEFAULT_RENDERING + "default_rendering", "rdefs": omero.get("rdefs", {}),
         "channels": [{"channel": i, **c} for i, c in zip(ch_ids, omero["channels"])]},
        {"type": "biochemical_metadata",
         "channel_info": [{"channel": i, **from_dca(ch)} for i, ch in zip(ch_ids, dca["channels"])]},
        {"type": STATS + "normalization", "name": "whole time-lapse, per channel",
         "coordinates": chans["id"],  # shorthand Reference: the field only accepts coordinates
         "values": {k: [norm[str(c)]["dataset_statistics"][k] for c in range(n_c)] for k in keys}},
        {"type": STATS + "normalization", "name": "per channel and timepoint",
         "coordinates": {"type": "coordinates", "ref": ct["id"]},  # full-form Reference
         "values": {k: path(f"./stats/{k}") for k in keys}},
        {"type": TIME + "timestamps", "coordinates": times["id"], "unit": "second", "epoch": "1970-01-01T00:00:00Z",
         "values": {"time": dca["acquisition"]["timestamps"]}},
    ])
    doc["coordinateSystems"][0]["coordinates"] = [chans, times, ct]
    doc["extensionManifest"] = manifest(DEFAULT_RENDERING, STATS, TIME)
    set_ome(OUT, doc)  # drops the source `dca` attributes: everything used is now in RFC-7 form


if __name__ == "__main__":
    main()
    ome = json.loads((OUT / "zarr.json").read_text())["attributes"]["ome"]
    shape = json.loads((OUT / ome["data"][0]["path"]["href"] / "zarr.json").read_text())["shape"]
    ids = check_coordinates(ome, shape, OUT)
    assert len(ids) == len(set(ids))
    check_builtin(ome, OUT)
    coords = {co["id"]: co for co in ome["coordinateSystems"][0]["coordinates"]}
    size = dict(zip([a["name"] for a in ome["coordinateSystems"][0]["axes"]], shape))
    src = json.loads((SRC / "zarr.json").read_text())["attributes"]["dca"]["normalization_statistics"]
    for t in ome["traits"]:
        if not t["type"].startswith((STATS, TIME)):
            continue
        r = t["coordinates"]
        assert isinstance(r, str) or r["type"] == "coordinates", t
        co = coords[r if isinstance(r, str) else r["ref"]]  # KeyError = unresolved reference
        for k, v in t["values"].items():
            if isinstance(v, list):  # inline: one value per element, in element order
                assert len(v) == len(co["elements"]), (t["name"], k)
            else:  # Zarr array: shape = sizes of referenced_axes; value at [c, t]
                a = zarr.open_array(OUT / v["href"], mode="r")
                assert list(a.shape) == [size[x] for x in co["referenced_axes"]], k
                assert all(a[c, i] == src[str(c)]["timepoint_statistics"][str(i)][k]
                           for c in range(a.shape[0]) for i in range(a.shape[1])), k
    check_extensions(OUT)
    print("ok")
