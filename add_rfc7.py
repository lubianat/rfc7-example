"""Two cumulative examples (EXAMPLES) that share the pixels of rfc8_image.zarr and add the RFC-7 draft
channel/axis reference mechanism (ngff#580): `coordinates` inside the coordinate system, one
Coordinates object with a `channel` Element per channel (referenced_axes ["c"]), then the built-in
biochemical_metadata trait (BIO_CHANNELS). MOCK is the last one plus the source's omero rendering as a mock extension.

Run after to_rfc8.py: uv run add_rfc7.py  (reuses uuid7 from to_rfc8.py)
"""
import json
from collections import Counter
from pathlib import Path

from to_rfc8 import SRC as SOURCE, check_mock, get_node, legacy_omero, mock, set_node, shape, share_pixels, uuid7

SRC = Path("rfc8_image.zarr")
# Two cumulative examples, all built on the RFC-8 multiscale
EXAMPLES = {
    Path("rfc7_1_coordinates.zarr"): set(),
    Path("rfc7_2_bio.zarr"): {"bio"},
}
MOCK = Path("mock_rendering.zarr")  # rfc7_2_bio + legacy_omero
# Biochemical metadata per channel, keyed by the omero channel label (RFC-7 built-in trait:
# entities + CURIEs in external_ids, relationships between entity names, signal_type, labeling)
BUILTIN = json.loads(Path("schemas/builtin.json").read_text())["$defs"]
BIO_CHANNELS = {
    "Dapi": {
        "signal_type": "fluorescence",
        "labeling": ["dye"],
        "entities": [{"name": "DAPI", "role": "signal", "external_ids": ["CHEBI:51231"]},
                     {"name": "DNA", "role": "target", "external_ids": ["CHEBI:16991"]},
                     {"name": "nucleus", "role": "observed-entity", "external_ids": ["GO:0005634"]}],
        "relationships": [{"subject": "DAPI", "relation": "binds", "object": "DNA"},
                          {"subject": "DNA", "relation": "located-in", "object": "nucleus"}],
    },
    "LaminB1": {
        "signal_type": "fluorescence",
        "labeling": ["antibody"],
        # DEMO signal: the secondary antibody's dye is not in the source metadata, Alexa Fluor 555 assumed
        "entities": [{"name": "anti-Lamin B1, Alexa Fluor 555", "role": "signal"},
                     {"name": "Lamin B1", "role": "target",
                      "external_ids": ["uniprot:P14733"]},  # mouse LMNB1 (Mus musculus, IDR/paper)
                     {"name": "nuclear lamina", "role": "observed-entity", "external_ids": ["GO:0005652"]}],
        "relationships": [{"subject": "anti-Lamin B1, Alexa Fluor 555", "relation": "binds", "object": "Lamin B1"},
                          {"subject": "Lamin B1", "relation": "located-in", "object": "nuclear lamina"}],
    },
}


def channels(node: dict) -> list:
    """Channel element ids, in axis order, from the coordinate system's `coordinates`."""
    return [e["id"] for co in node["coordinate_systems"][0].get("coordinates", [])
            for e in co.get("elements", []) if e["type"] == "channel"]


def source_omero() -> dict:
    return json.loads((SOURCE / "zarr.json").read_text())["attributes"]["ome"]["omero"]


def add_coordinates(group: Path, features: set) -> None:
    node = get_node(group)
    cs = node["coordinate_systems"][0]
    axes = cs["axes"]
    c = next(a["name"] for a in axes if a["type"] == "channel")
    labels = [ch["label"] for ch in source_omero()["channels"]]
    values = [uuid7() for _ in labels]
    cs["coordinates"] = [{
        "type": "coordinates", "id": uuid7(), "name": "channels", "referenced_axes": [c],
        # element names: human-readable omero labels
        "elements": [{"type": "channel", "id": v, "name": n} for v, n in zip(values, labels)],
    }]
    if "bio" in features:
        node["traits"].append({
            "type": "biochemical_metadata",  # built-in: no extension_manifest entry
            "channel_info": [{"channel": v, **BIO_CHANNELS[n]} for v, n in zip(values, labels)],
        })
    set_node(group, node)


def main() -> None:
    for out, features in EXAMPLES.items():
        share_pixels(SRC, out)
        add_coordinates(out, features)
        print(out, sorted(features))
    mock(out, MOCK, [legacy_omero(channels(get_node(out)), source_omero())])


def check_coordinates(node: dict, shape: list, where) -> None:
    """RFC-7 Coordinates rules."""
    cs = node["coordinate_systems"][0]
    size = {a["name"]: n for a, n in zip(cs["axes"], shape, strict=True)}
    kinds = {a["name"]: a["type"] for a in cs["axes"]}
    ids, listed = [], []
    for co in cs["coordinates"]:
        ax = co["referenced_axes"]
        assert co["type"] == "coordinates" and len(set(ax)) == len(ax) and set(ax) <= set(size), where
        assert set(co) <= {"type", "id", "name", "referenced_axes", "elements"}, where  # no elements = implied, no ids
        ids.append(co["id"])
        if "elements" in co:
            listed.append(frozenset(ax))
            n = 1
            for x in ax:
                n *= size[x]
            assert len(co["elements"]) == n, where
            kind = "channel" if not ax or [kinds[x] for x in ax] == ["channel"] else "element"
            assert all(set(e) <= {"type", "id", "name"} and e["type"] == kind for e in co["elements"]), where
            ids += [e["id"] for e in co["elements"]]
    if not any(t == "channel" for t in kinds.values()):  # implicit channel: one unary Coordinates
        assert any(co["referenced_axes"] == [] for co in cs["coordinates"]), where
    assert len(listed) == len(set(listed)), where  # an element has one id: no two lists over the same axes
    assert len(ids) == len(set(ids)), where


def check_builtin(node: dict, where) -> None:
    """RFC-7 built-in traits (biochemical_metadata, color_image): schema (schemas/builtin.json) + rules a schema can't express."""
    import jsonschema

    cs = node["coordinate_systems"][0]
    channels = {e["id"] for co in cs.get("coordinates", []) for e in co.get("elements", []) if e["type"] == "channel"}
    ref = lambda r: r if isinstance(r, str) else r["steps"][-1]["id"]  # noqa: E731
    for t in node.get("traits", []):
        if t["type"] == "color_image":
            jsonschema.validate(t, {"$ref": "#/$defs/color_image", "$defs": BUILTIN})
            comps = [ref(r) for r in t["components"].values()]
            assert len(set(comps)) == 3 and set(comps) <= channels, where  # distinct channel elements
            continue
        if t["type"] != "biochemical_metadata":
            continue
        jsonschema.validate(t, {"$ref": "#/$defs/biochemical_metadata", "$defs": BUILTIN})
        refs = [ref(e["channel"]) for e in t["channel_info"]]
        assert set(refs) <= channels and len(refs) == len(set(refs)), where  # resolves, one entry per channel
        for e in t["channel_info"]:
            names = Counter(x["name"] for x in e.get("entities", []))
            assert max(names.values(), default=1) == 1, where  # entity names unique within the entry
            assert all({r["subject"], r["object"]} <= set(names) for r in e.get("relationships", [])), where


def check(out: Path, features: set) -> None:
    """One channel id per channel, all ids unique, only the asked-for traits."""
    node = get_node(out)
    check_coordinates(node, shape(out, node), out)
    check_builtin(node, out)
    assert [t["type"] for t in node["traits"]] == ["biochemical_metadata"] * ("bio" in features), out


if __name__ == "__main__":
    main()
    for out, features in EXAMPLES.items():
        check(out, features)
    check_mock(out, MOCK)
    print("ok")
