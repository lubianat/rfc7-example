# /// script
# dependencies = ["jsonschema"]
# ///
"""Build an RFC-8 multiscale (RFC-8 v2, 2026-11-17) from 6001240_labels.zarr: a copy of the
original image with its metadata rewritten. The source's `omero` rendering is dropped (see `mock` below) and its
embedded segmentation (labels/) is left out until the labels RFC lands.

Also the helpers the other scripts share.

Output: rfc8_image.zarr/zarr.json  multiscale (arrays 0, 1, 2), no traits

Run: uv run to_rfc8.py
"""
import json
import os
import shutil
import time
import uuid
from pathlib import Path

SRC = Path("6001240_labels.zarr")
OUT = Path("rfc8_image.zarr")
VERSION = "0.x"
# ponytail: placeholder extension namespace
LEGACY_OMERO = "https://example.org/legacy-omero/"
INTERVALS = "https://example.org/intervals/"


def schema(ext: str) -> dict:
    """The JSON Schema of extension `ext`: schemas/<last id segment>.json, one $defs entry per custom type."""
    return json.loads((Path("schemas") / (ext.rstrip("/").rsplit("/", 1)[1] + ".json")).read_text())


def manifest(*ids: str) -> list:
    """RFC-8 v2 extension objects. The schema URLs are the files in ./schemas on GitHub."""
    return [{"id": i, "version": "0.1", "name": s["title"], "description": s["description"], "mustUnderstand": False,
             "homepage": "https://github.com/lubianat/rfc7-example#two-sets-of-examples",
             "schemas": [{"type": "jsonschema", "url": s["$id"]}]} for i, s in zip(ids, map(schema, ids))]


def legacy_omero(channel_ids: list, omero: dict) -> dict:
    """MOCK trait: the 0.4/0.5 `omero` block, with each channel referenced by its RFC-7 id."""
    return {"type": LEGACY_OMERO + "legacy_omero", "rdefs": omero.get("rdefs", {}),
            "channels": [{"channel": i, **c} for i, c in zip(channel_ids, omero["channels"], strict=True)]}


def intervals(axis: str, rows: list) -> dict:
    """MOCK trait: named index ranges [start, stop) along one axis, rows of (id, name, start, stop). RFC-7 defines the term
    "interval", but no object for it."""
    return {"type": INTERVALS + "intervals", "referenced_axes": [axis], "intervals": [
        {"type": INTERVALS + "interval", "id": i, "name": n, "start": a, "stop": b} for i, n, a, b in rows]}


def share_pixels(src: Path, out: Path) -> None:
    """New example `out` with the metadata of its sibling `src`; `data` points to the arrays of `src` (RFC-8 relative
    paths with `..`) instead of copying them. The folders have to stay next to each other."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    doc = json.loads((src / "zarr.json").read_text())
    for arr in doc["attributes"]["ome"]["data"]:
        href = arr["path"]["href"]  # already shared: keep pointing to the original
        arr["path"]["href"] = href if href.startswith("../") else f"../{src.name}/{href.removeprefix('./')}"
    (out / "zarr.json").write_text(json.dumps(doc, indent=2))


def mock(src: Path, out: Path, traits: list) -> None:
    """The RFC-7 example `src` as `out` (same ids and pixels) with added mock extension traits for demonstration."""
    share_pixels(src, out)
    ome = json.loads((out / "zarr.json").read_text())["attributes"]["ome"]
    exts = dict.fromkeys(t["type"].rsplit("/", 1)[0] + "/" for t in traits)
    ome = {"version": ome.pop("version"), "extensionManifest": manifest(*exts), **ome}
    ome["name"] += " (mock extensions for demonstration)"
    ome["traits"] = ome["traits"] + traits
    set_ome(out, ome)


def check_mock(src: Path, out: Path) -> None:
    """`src` has only RFC-7 built-in traits; `out` is the same document plus valid mock extensions."""
    a, b = (json.loads((d / "zarr.json").read_text())["attributes"]["ome"] for d in (src, out))
    assert not list(custom_typed(a)) and "extensionManifest" not in a, src
    n = len(a["traits"])
    assert b["traits"][:n] == a["traits"] and b["traits"][n:], out
    assert all("://" in t["type"] for t in b["traits"][n:]), out
    same = lambda d: {k: v for k, v in d.items() if k not in ("name", "traits", "extensionManifest", "data")}  # noqa: E731
    assert same(a) == same(b), out
    arrays = lambda d, ome: [(d / x["path"]["href"]).resolve() for x in ome["data"]]  # noqa: E731
    assert arrays(src, a) == arrays(out, b) and all((p / "zarr.json").exists() for p in arrays(out, b)), out
    check_extensions(out)


def check_extensions(root: Path) -> None:
    """Every custom-typed object is listed in its document's manifest and validates against its schema."""
    import jsonschema

    root_ids = {m["id"] for m in json.loads((root / "zarr.json").read_text())["attributes"]["ome"].get("extensionManifest", [])}
    for f in root.rglob("zarr.json"):
        ome = json.loads(f.read_text()).get("attributes", {}).get("ome")
        if not ome:
            continue
        ids = {m["id"] for m in ome.get("extensionManifest", [])}
        assert ids <= root_ids, f
        assert all(m["schemas"] for m in ome.get("extensionManifest", [])), f
        for t in custom_typed(ome):
            ext = next(i for i in ids if t["type"].startswith(i))  # StopIteration = not in manifest
            jsonschema.Draft202012Validator.check_schema(schema(ext))
            defs = schema(ext)["$defs"]
            assert t["type"][len(ext):] in defs, t["type"]  # RFC-8: $defs entry named like the type
            jsonschema.validate(t, {"$ref": f"#/$defs/{t['type'][len(ext):]}", "$defs": defs})


def custom_typed(x):
    """Every object below x whose `type` is a custom (URI) type: traits, paths, any
    extension point. References ({type, ref}) only name the type, they don't have it."""
    if isinstance(x, dict):
        if "://" in str(x.get("type", "")) and "ref" not in x:
            yield x
        for v in x.values():
            yield from custom_typed(v)
    elif isinstance(x, list):
        for v in x:
            yield from custom_typed(v)


def uuid7() -> str:
    # ponytail: stdlib uuid.uuid7 lands in Python 3.14; drop this then
    b = bytearray((time.time_ns() // 1_000_000).to_bytes(6, "big") + os.urandom(10))
    b[6] = (b[6] & 0x0F) | 0x70
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def path(href: str) -> dict:
    return {"type": "zarr", "format": "relative", "href": href}


def multiscale(ms: dict, name: str, traits: list, scale_path=lambda i, ds: ds["path"]) -> dict:
    """0.5 multiscales entry -> RFC-8 v2 multiscale node: `data` arrays + one transform to physical."""
    ms_id, cs_id = uuid7(), uuid7()
    # RFC-7 binds `referenced_axes` to axis names in its tables and to axis ids in its examples: with id = name, both hold
    axes = [{"name": a["name"], "id": a["name"], **a} for a in ms["axes"]]

    def st(ds):  # 0.5 per-level scale/translation (translation defaults to 0)
        t = {x["type"]: x for x in ds["coordinateTransformations"]}
        s = t["scale"]["scale"]
        return s, t.get("translation", {}).get("translation", [0] * len(s))

    s0, t0 = st(ms["datasets"][0])
    data = []
    for i, ds in enumerate(ms["datasets"]):
        arr = {"type": "array", "path": path(f"./{scale_path(i, ds)}")}
        if i:  # level i -> level 0 array space
            s, t = st(ds)
            arr["downsamplingTransformations"] = [{"type": "scale", "scale": [a / b for a, b in zip(s, s0)]}]
            if t != t0:
                arr["downsamplingTransformations"].append(
                    {"type": "translation", "translation": [(a - b) / c for a, b, c in zip(t, t0, s0)]})
        data.append(arr)
    ct = [{"type": "scale", "scale": s0, "input": ms_id, "output": cs_id}]
    if any(t0):  # v2: all transforms share one output, so scale+translation goes in one sequence
        ct = [{"type": "sequence", "transformations": [{"type": "scale", "scale": s0}, {"type": "translation", "translation": t0}],
               "input": ms_id, "output": cs_id}]
    return {
        "version": VERSION,
        "type": "multiscale",
        "id": ms_id,
        "name": name,
        "coordinateSystems": [{"type": "coordinate_system", "id": cs_id, "name": "physical", "axes": axes}],
        "coordinateTransformations": ct,
        "data": data,
        "traits": traits,
    }


def set_ome(group: Path, ome: dict | None) -> None:
    f = group / "zarr.json"
    doc = json.loads(f.read_text())
    doc["attributes"] = {"ome": ome} if ome else {}
    f.write_text(json.dumps(doc, indent=2))


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    # ponytail: RO-Crate (nested *.zarr/ro-crate-metadata.json) and labels/ are not part of this demo
    shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns(SRC.name, "labels"))
    src_ome = json.loads((SRC / "zarr.json").read_text())["attributes"]["ome"]
    img = multiscale(src_ome["multiscales"][0], "image", [])
    set_ome(OUT, img)


if __name__ == "__main__":
    main()
    # self-check: every scale is a real array
    d = json.loads((OUT / "zarr.json").read_text())["attributes"]["ome"]
    assert all(t["input"] == d["id"] and t["output"] == d["coordinateSystems"][0]["id"] for t in d["coordinateTransformations"])
    for s in d["data"]:
        assert json.loads((OUT / s["path"]["href"] / "zarr.json").read_text())["node_type"] == "array"
    check_extensions(OUT)
    print("ok")
