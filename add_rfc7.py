"""Copy rfc8_collection.zarr into five cumulative examples (EXAMPLES) and add the RFC-7 draft
channel/axis reference mechanism (ngff#580) to every multiscale: `coordinates` inside the
coordinate system, one Coordinates object with a `channel` Element per channel (referenced_axes
["c"], or [] for the implicit channel of a segmentation). The omero rendering trait becomes a
`default_rendering` extension trait referencing those channel ids, and the image gets a z
Coordinates object with one interval (Z_INTERVALS), a biochemical_metadata extension trait
(BIO_CHANNELS), a sample trait (organism) and a fluorescence acquisition trait (FLUO).

Run after to_rfc8.py: uv run add_rfc7.py  (reuses uuid7 from to_rfc8.py)
"""
import json
import shutil
from pathlib import Path

from to_rfc8 import IMAGE, add_ext, check_extensions, rollup, uuid7

SRC = Path("rfc8_collection.zarr")
# Five cumulative examples, all built on the RFC-8 collection
EXAMPLES = {
    Path("rfc7_1_coordinates.zarr"): set(),
    Path("rfc7_2_bio.zarr"): {"bio"},
    Path("rfc7_3_rendering.zarr"): {"bio", "rendering"},
    Path("rfc7_4_labels.zarr"): {"bio", "rendering", "labels"},
    Path("rfc7_5_collection.zarr"): {"bio", "rendering", "labels", "collection"},
}
RENDERING = "https://example.org/omero-rendering/"
# Sparse labels on the z axis of the image (the image node): index range at scale 0, half-open
# [start, stop) like Python slices, so planes 100..150 inclusive -> stop 151.
# ponytail: index space of scale 0; physical-unit intervals if downsampled-z pyramids show up
Z_INTERVALS = [{"start": 100, "stop": 151, "name": "middle of the organoid"}]
# Biological metadata per channel, keyed by the omero channel label (draft from ngff#580,
# entities + GO/UniProt/ChEBI CURIEs/URIs in external_ids, relationships between entity names)
BIO = "https://example.org/biochemical-metadata/"  # ponytail: placeholder namespace (RFC-7)
SAMPLE = "https://example.org/sample/"  # ponytail: placeholder namespace
FLUORESCENCE = "https://example.org/acquisition/fluorescence/"  # ponytail: placeholder (RFC-7)
DEFAULT_RENDERING = "https://example.org/default-rendering/"  # ponytail: placeholder namespace
BIO_CHANNELS = {
    "Dapi": {
        "entities": [{"name": "DAPI", "role": "signal", "external_ids": ["CHEBI:51231"]},
                     {"name": "DNA", "role": "target", "external_ids": ["CHEBI:16991"]},
                     {"name": "nucleus", "role": "observed_entity", "external_ids": ["GO:0005634"]}],
        "relationships": [{"subject": "DAPI", "relation": "binds", "object": "DNA"},
                          {"subject": "DNA", "relation": "located_in", "object": "nucleus"}],
    },
    "LaminB1": {
        # DEMO signal: dye assumed, not biological
        # but completes the signal -> target chain; antibodies in between are unknown
        "entities": [{"name": "Alexa Fluor 555", "role": "signal"},
                     {"name": "Lamin B1", "role": "target",
                      "external_ids": ["uniprot:P14733"]},  # mouse LMNB1 (Mus musculus, IDR/paper)
                     {"name": "nuclear lamina", "role": "observed_entity", "external_ids": ["GO:0005652"]}],
        "relationships": [{"subject": "Alexa Fluor 555", "relation": "labels", "object": "Lamin B1"},
                          {"subject": "Lamin B1", "relation": "located_in", "object": "nuclear lamina"}],
    },
}
# Fluorescence acquisition per omero channel label. DEMO values (LIF original metadata, see README)
FLUO = {
    "LaminB1": {"excitation": {"center": 555, "unit": "nanometer"}, "emission": {"center": 565, "unit": "nanometer"},
                "acquisition_mode": "LaserScanningConfocalMicroscopy"},
    "Dapi": {"excitation": {"center": 358, "unit": "nanometer"}, "emission": {"center": 461, "unit": "nanometer"},
             "acquisition_mode": "LaserScanningConfocalMicroscopy"},
}
# Segmentations (node name -> entities of their single channel): what each one segments
SEG_BIO = {
    # original manual Nessys segmentation (IDR: segmented channel LaminB1)
    "default_seg": [{"name": "nucleus", "role": "observed_entity", "external_ids": ["GO:0005634"]}],
    "seg_dapi": [{"name": "nucleus", "role": "observed_entity", "external_ids": ["GO:0005634"]}],
    "seg_laminb1": [{"name": "nuclear lamina", "role": "observed_entity", "external_ids": ["GO:0005652"]}],
}


def load(group: Path) -> dict:
    return json.loads((group / "zarr.json").read_text())


def multiscales(group: Path):
    """Yield every multiscale group reachable from the collection: nodes + embedded_labels."""
    ome = load(group)["attributes"]["ome"]
    if ome["type"] == "multiscale":
        yield group
    for n in ome.get("nodes", []):
        yield from multiscales(group / n["path"]["href"])
    for t in ome.get("traits", []):
        if t["type"].endswith("/embedded_labels"):
            for n in t["nodes"]:
                yield from multiscales(group / n["path"]["href"])


def channels(ome: dict) -> list:
    """Channel element ids, in axis order, from the coordinate system's `coordinates`."""
    return [e["id"] for co in ome["coordinateSystems"][0].get("coordinates", [])
            for e in co.get("elements", []) if e["type"] == "channel"]


def add_coordinates(group: Path, features: set) -> None:
    doc = load(group)
    ome = doc["attributes"]["ome"]
    cs = ome["coordinateSystems"][0]
    axes = cs["axes"]
    c = next((i for i, a in enumerate(axes) if a["type"] == "channel"), None)
    n = load(group / ome["data"][0]["path"]["href"])["shape"][c] if c is not None else 1
    values = [uuid7() for _ in range(n)]
    omero = next((t for t in ome["traits"] if t["type"] == RENDERING + "rendering"), None)
    # element names: human-readable omero labels; segs (implicit channel) use their node name
    names = [ch["label"] for ch in omero["channels"]] if omero else [ome["name"]]
    cs["coordinates"] = [{
        "type": "coordinates", "id": uuid7(), "name": "channels",
        "referenced_axes": [axes[c]["name"]] if c is not None else [],  # [] = implicit unary channel
        "elements": [{"type": "channel", "id": v, "name": nm} for v, nm in zip(values, names, strict=True)],
    }]
    # omero rendering extension -> default_rendering, channels by id instead of index
    if omero:  # only the image (the image node) has it
        cs["coordinates"].append({
            "type": "coordinates", "id": uuid7(), "name": "z regions", "referenced_axes": ["z"],
            "intervals": [{"type": "interval", "id": uuid7(), **iv} for iv in Z_INTERVALS]})
        ome["traits"].remove(omero)
        ome["extensionManifest"] = [m for m in ome["extensionManifest"] if m["id"] != RENDERING]
        if not ome["extensionManifest"]:
            del ome["extensionManifest"]
        # ponytail: before the rendering step the omero block is just dropped (no rendering at all)
        if "rendering" in features:
            ome["traits"].append({
                "type": DEFAULT_RENDERING + "default_rendering",
                "rdefs": omero["rdefs"],
                "channels": [{"channel": v, **ch} for v, ch in zip(values, omero["channels"], strict=True)],
            })  # omero["id"] (OMERO server image id) dropped: not rendering
            add_ext(ome, DEFAULT_RENDERING)
        if "bio" in features:
            ome["traits"].append({
                "type": BIO + "biochemical_metadata",
                "channels": [{"channel": v, **BIO_CHANNELS[ch["label"]]}
                             for v, ch in zip(values, omero["channels"]) if ch["label"] in BIO_CHANNELS],
            })
            add_ext(ome, BIO)
            # organism is about the sample, not a channel: node-level trait
            ome["traits"].append({"type": SAMPLE + "sample",
                                  "organism": {"name": "Mus musculus", "external_ids": ["NCBITaxon:10090"]}})
            add_ext(ome, SAMPLE)
            ome["traits"].append({  # RFC-7 companion fluorescence acquisition extension
                "type": FLUORESCENCE + "fluorescence",
                "channels": [{"channel": v, **FLUO[ch["label"]]} for v, ch in zip(values, omero["channels"])],
            })
            add_ext(ome, FLUORESCENCE)
    if "bio" in features and ome["name"] in SEG_BIO:
        add_seg_bio(ome, values)
    (group / "zarr.json").write_text(json.dumps(doc, indent=2))


def add_seg_bio(ome: dict, values: list) -> None:
    """Label the single channel of a segmentation with what it segments."""
    ome["traits"].append({
        "type": BIO + "biochemical_metadata",
        "channels": [{"channel": values[0], "entities": SEG_BIO[ome["name"]]}],
    })
    add_ext(ome, BIO)


def strip_labels(img: Path) -> None:
    """Drop the embedded default segmentation (labels/0 + embedded_labels trait) from the image."""
    doc = load(img)
    ome = doc["attributes"]["ome"]
    ome["traits"] = [t for t in ome["traits"] if not t["type"].endswith("/embedded_labels")]
    ome["extensionManifest"] = [m for m in ome["extensionManifest"] if "embedded-labels" not in m["id"]]
    (img / "zarr.json").write_text(json.dumps(doc, indent=2))
    shutil.rmtree(img / "labels")


def image(out: Path, features: set) -> Path:
    return out / IMAGE if "collection" in features else out


def main() -> None:
    for out, features in EXAMPLES.items():
        shutil.rmtree(out, ignore_errors=True)
        # ponytail: examples 1-4 are the bare image multiscale (no collection around it)
        shutil.copytree(SRC if "collection" in features else SRC / IMAGE, out)
        if "labels" not in features:
            strip_labels(out)
        for g in multiscales(out):
            add_coordinates(g, features)
        rollup(out)
        print(out, sorted(features))


def check_coordinates(ome: dict, shape: list, where) -> list:
    """RFC-7 Coordinates rules; returns every declared id (coordinates, elements, intervals)."""
    cs = ome["coordinateSystems"][0]
    size = {a["name"]: n for a, n in zip(cs["axes"], shape, strict=True)}
    kinds = {a["name"]: a["type"] for a in cs["axes"]}
    ids = []
    for co in cs["coordinates"]:
        ax = co["referenced_axes"]
        assert co["type"] == "coordinates" and len(set(ax)) == len(ax) and set(ax) <= set(size), where
        assert ("elements" in co) != ("intervals" in co), where  # exactly one
        ids.append(co["id"])
        if "elements" in co:
            n = 1
            for x in ax:
                n *= size[x]
            assert len(co["elements"]) == n, where
            kind = "channel" if not ax or [kinds[x] for x in ax] == ["channel"] else "element"
            assert all(set(e) <= {"type", "id", "name"} and e["type"] == kind for e in co["elements"]), where
            ids += [e["id"] for e in co["elements"]]
        else:
            assert len(ax) == 1, where
            assert all(set(iv) <= {"type", "id", "name", "start", "stop"} and iv["type"] == "interval"
                       and 0 <= iv["start"] < iv["stop"] <= size[ax[0]] for iv in co["intervals"]), where
            ids += [iv["id"] for iv in co["intervals"]]
    if not any(t == "channel" for t in kinds.values()):  # implicit channel: one unary Coordinates
        assert any(co["referenced_axes"] == [] for co in cs["coordinates"]), where
    return ids


def check(out: Path, features: set) -> None:
    """Each multiscale got one channel id per channel, all ids unique, only the asked-for traits."""
    ids, types = [], set()
    img = image(out, features)
    assert (out / "seg_dapi").exists() == ("collection" in features), out
    assert (img / "labels").exists() == ("labels" in features), out
    for g in multiscales(out):
        ome = load(g)["attributes"]["ome"]
        shape = load(g / ome["data"][0]["path"]["href"])["shape"]
        ids += check_coordinates(ome, shape, g)
        elements = channels(ome)
        assert not any(t["type"].startswith(RENDERING) for t in ome["traits"]), g
        types |= {t["type"] for t in ome["traits"]}
        for t in ome["traits"]:
            if t["type"] == BIO + "biochemical_metadata":
                assert {ch["channel"] for ch in t["channels"]} <= set(elements), g
                for ch in t["channels"]:  # relationships only name entities of the same channel
                    names = {e["name"] for e in ch["entities"]}
                    assert all({r["subject"], r["object"]} <= names for r in ch.get("relationships", [])), g
            if t["type"] == FLUORESCENCE + "fluorescence":
                assert [ch["channel"] for ch in t["channels"]] == elements, g
            if t["type"] == DEFAULT_RENDERING + "default_rendering":
                assert [ch["channel"] for ch in t["channels"]] == elements, g
    assert len(ids) == len(set(ids))
    trait = {"bio": BIO + "biochemical_metadata", "rendering": DEFAULT_RENDERING + "default_rendering"}
    assert types & set(trait.values()) == {trait[f] for f in features if f in trait}, (out, types)


if __name__ == "__main__":
    main()
    for out, features in EXAMPLES.items():
        check(out, features)
        check_extensions(out)
    print("ok")
