"""BIA S-BIAD1521 (Ma et al., EMBO Rep 2025, doi:10.1038/s44319-025-00471-z, CC0), Fig. 1D wild type:
Ca2+ wave in an Arabidopsis root (GCaMP3) after single-cell laser ablation -> rfc7_ablation.zarr,
a draft RFC-8 multiscale (t, c, y, x) with RFC-7 `coordinates` (channels, pre/post-ablation intervals),
`biochemical_metadata`, `default_rendering` and one placeholder `key_value_annotations` trait: the Leica
(LIF) metadata flattened to key-value pairs, like the OriginalMetadata that Bio-Formats writes in OME-XML.

The LIF holds one FRAP run in three parts: "Pre" (10 frames), "Bleach" (5 frames, zoomed in 23x on the
target cell) and "Pb1" (260 frames). Pre and Pb1 share a pixel grid and are joined along t; the Bleach
frames don't, so only their metadata is kept.

Run: uv run --with zarr --with jsonschema ablation.py   (downloads a 100 MB LIF on first run)
"""
import json
import shutil
import struct
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import numpy as np
import zarr

from add_rfc7 import DEFAULT_RENDERING, check_builtin, check_coordinates
from to_rfc8 import check_extensions, manifest, multiscale, set_ome, uuid7

URL = "https://www.ebi.ac.uk/biostudies/files/S-BIAD1521/" + urllib.parse.quote(
    "Regional calcium wave hormone responses upon laser ablation in Arabidopsis/Source data. Fig1/"
    "Fig. 1D orignial images for prepring figure/Fig 1D. WT. representative.lif")
LIF, SIZE = Path("S-BIAD1521_fig1d_wt.lif"), 100406177  # download cache (gitignored)
OUT = Path("rfc7_ablation.zarr")
PARTS = {"pre": "FRAP Pre Series01", "ablation": "FRAP Bleach Series03", "post": "FRAP Pb1 Series02"}
# ponytail: placeholder namespace
KEY_VALUE = "https://example.org/key-value-annotations/"
# Saved presets that repeat the active HardwareSetting (~95% identical values), 4000 of 5750 pairs.
# ponytail: left out to keep zarr.json small; empty this tuple for a complete dump
SKIP = ("LDM_Block_Sequential", "Block_FRAP_Master")

CHANNELS = [  # (name, biochemical metadata, rendering)
    ("GCaMP3", {
        "signal_type": "fluorescence",
        "labeling": ["genetically-encoded"],
        "entities": [
            {"name": "GCaMP3", "role": "signal"},  # no FPbase entry
            {"name": "calcium(2+)", "role": "observed-entity", "external_ids": ["CHEBI:29108"]},
            {"name": "cytosol", "external_ids": ["GO:0005829"]},
        ],
        "relationships": [
            {"subject": "GCaMP3", "relation": "reports-on", "object": "calcium(2+)"},
            {"subject": "calcium(2+)", "relation": "located-in", "object": "cytosol"},
        ],
        "description": "UBQ10pro::GCaMP3 in Arabidopsis thaliana Col-0 (wild type).",
    }, {"color": "00FF00", "window": {"min": 0, "max": 255, "start": 2, "end": 40}}),
    ("Transmitted light", {
        "signal_type": "light-modulation",
        "labeling": ["intrinsic"],
        "entities": [{"name": "root", "role": "observed-entity", "external_ids": ["PO:0009005"]}],
    }, {"color": "FFFFFF", "window": {"min": 0, "max": 255, "start": 50, "end": 250}}),
]


def download() -> None:
    if LIF.exists():
        return
    tmp = LIF.with_suffix(".part")
    for _ in range(30):  # the BIA server drops and refuses connections now and then: resume
        have = tmp.stat().st_size if tmp.exists() else 0
        if have == SIZE:
            break
        try:
            req = urllib.request.Request(URL, headers={"Range": f"bytes={have}-"})
            with urllib.request.urlopen(req, timeout=60) as r, tmp.open("ab" if r.status == 206 else "wb") as f:
                shutil.copyfileobj(r, f)
        except OSError as e:
            print("retrying:", e)
            time.sleep(5)
    assert tmp.stat().st_size == SIZE, "incomplete download, run again"
    tmp.rename(LIF)


def read_lif() -> tuple[dict, dict]:
    """{part: <Image> XML element}, {part: uint8 array (t, c, y, x)}"""
    b = LIF.read_bytes()
    n = 2 * struct.unpack_from("<I", b, 9)[0]
    root = ET.fromstring(b[13:13 + n].decode("utf-16-le"))
    blocks, p = {}, 13 + n  # memory blocks: 0x70, int32, '*', uint64 size, '*', uint32 name length, name, data
    while p < len(b):
        magic, _, s1, size, s2, chars = struct.unpack_from("<IIcQcI", b, p)
        assert (magic, s1, s2) == (0x70, b"*", b"*"), p
        start = p + 22 + 2 * chars
        blocks[b[p + 22:start].decode("utf-16-le")] = (start, size)
        p = start + size
    images, pixels = {}, {}
    for part, name in PARTS.items():
        el = next(e for e in root.iter("Element") if e.get("Name") == name)
        images[part] = el.find("Data/Image")
        start, size = blocks[el.find("Memory").get("MemoryBlockID")]
        d = dims(images[part])
        pixels[part] = np.frombuffer(b, np.uint8, size, start).reshape(
            int(d["4"]["NumberOfElements"]), len(CHANNELS), int(d["2"]["NumberOfElements"]), int(d["1"]["NumberOfElements"]))
    return images, pixels


def dims(im: ET.Element) -> dict:  # Leica DimID: 1 = x, 2 = y, 4 = t
    return {d.get("DimID"): d.attrib for d in im.iter("DimensionDescription")}


def flatten(e: ET.Element, path: str = "") -> dict:
    """XML -> {"Parent|Child #2|Attribute": "value"}; `#n` only where siblings share a tag.
    <Attachment Name="X"> is keyed by X, its real name."""
    out = {f"{path}{k}": v for k, v in e.attrib.items()}
    if text := (e.text or "").strip():
        out[path.rstrip("|") or e.tag] = text
    tag = lambda c: c.get("Name") if c.tag == "Attachment" else c.tag  # noqa: E731
    total, seen = Counter(map(tag, e)), Counter()
    for c in e:
        t = tag(c)
        seen[t] += 1
        if t in SKIP:
            continue
        sub = flatten(c, f"{path}{t}" + (f" #{seen[t]}" if total[t] > 1 else "") + "|")
        assert not sub.keys() & out.keys(), sub.keys() & out.keys()  # never lose a pair
        out |= sub
    return out


def original_metadata(images: dict) -> dict:
    """One dump for the whole LIF run. A setting that differs between the parts is prefixed with the part's name."""
    kv = {PARTS[part]: flatten(im) for part, im in images.items()}
    first = next(iter(kv.values()))
    shared = {k: v for k, v in first.items() if all(p.get(k) == v for p in kv.values())}
    return shared | {f"{name}|{k}": v for name, p in kv.items() for k, v in p.items() if k not in shared}


def main() -> None:
    download()
    images, pixels = read_lif()
    n_pre, n_post = len(pixels["pre"]), len(pixels["post"])
    shutil.rmtree(OUT, ignore_errors=True)
    g = zarr.open_group(OUT, mode="w")
    # ponytail: one level, 600 x 300 pixels need no pyramid
    data = np.concatenate([pixels["pre"], pixels["post"]])
    g.create_array("0", data=data, chunks=(1, 1, *data.shape[2:]))

    d = dims(images["pre"])
    # Leica lengths run from the first to the last pixel center
    um = [float(d[i]["Length"]) * 1e6 / (int(d[i]["NumberOfElements"]) - 1) for i in ("2", "1")]
    ch = [uuid7() for _ in CHANNELS]
    # t has no unit and scale 1 (frame index): the ablation leaves a gap in the frame times
    doc = multiscale(
        {"axes": [{"name": "t", "type": "time"}, {"name": "c", "type": "channel"},
                  {"name": "y", "type": "space", "unit": "micrometer"}, {"name": "x", "type": "space", "unit": "micrometer"}],
         "datasets": [{"path": "0", "coordinateTransformations": [{"type": "scale", "scale": [1.0, 1.0, *um]}]}]},
        "Ca2+ wave after single-cell laser ablation, Arabidopsis root (WT)", [
            {"type": "biochemical_metadata", "channel_info": [{"channel": i, **bio} for i, (_, bio, _) in zip(ch, CHANNELS)]},
            {"type": DEFAULT_RENDERING + "default_rendering", "rdefs": {"defaultT": n_pre + 30, "model": "color"},
             "channels": [{"channel": i, "label": name, "active": True, **r} for i, (name, _, r) in zip(ch, CHANNELS)]},
            {"type": KEY_VALUE + "key_value_annotations", "name": "LIF metadata",
             "namespace": "openmicroscopy.org/OriginalMetadata", "values": original_metadata(images)},
        ])
    doc["coordinateSystems"][0]["coordinates"] = [
        {"type": "coordinates", "id": uuid7(), "name": "channels", "referenced_axes": ["c"],
         "elements": [{"type": "channel", "id": i, "name": name} for i, (name, *_) in zip(ch, CHANNELS)]},
        {"type": "coordinates", "id": uuid7(), "name": "ablation phases", "referenced_axes": ["t"], "intervals": [
            {"type": "interval", "id": uuid7(), "name": "pre-ablation", "start": 0, "stop": n_pre},
            {"type": "interval", "id": uuid7(), "name": "post-ablation", "start": n_pre, "stop": n_pre + n_post}]},
    ]
    doc["extensionManifest"] = manifest(DEFAULT_RENDERING, KEY_VALUE)
    set_ome(OUT, doc)


def check() -> None:
    images, pixels = read_lif()
    ome = json.loads((OUT / "zarr.json").read_text())["attributes"]["ome"]
    a = zarr.open_array(OUT / "0", mode="r")[:]
    n = len(pixels["pre"])
    assert (a[:n] == pixels["pre"]).all() and (a[n:] == pixels["post"]).all()
    ids = check_coordinates(ome, list(a.shape), OUT)
    assert len(ids) == len(set(ids))
    check_builtin(ome, OUT)
    check_extensions(OUT)
    values = ome["traits"][-1]["values"]
    for part, name in PARTS.items():  # every setting of every part can be read back
        assert all(values.get(f"{name}|{k}", values.get(k)) == v for k, v in flatten(images[part]).items()), part
    print(len(values), "key-value pairs")


if __name__ == "__main__":
    main()
    check()
    print("ok")
