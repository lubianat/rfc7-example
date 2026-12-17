# /// script
# dependencies = ["jsonschema"]
# ///
"""Build an RFC-8 multiscale (RFC-8 v3 working draft, github.com/ome/ngff-rfc8-revisions at f6a91f1, 2026-12-17) from
6001240_labels.zarr: a copy of the original image with its metadata rewritten. The source's `omero` rendering is
dropped (see `mock` below) and its embedded segmentation (labels/) is left out until the labels RFC lands.

Also the helpers the other scripts share.

Output: rfc8_image.zarr/zarr.json  multiscale (arrays 0, 1, 2), no traits

Run: uv run to_rfc8.py
"""
import json
import os
import shutil
import time
import urllib.request
import uuid
from pathlib import Path

SRC = Path("6001240_labels.zarr")
OUT = Path("rfc8_image.zarr")
VERSION = "0.x"
# ponytail: placeholder extension namespaces
LEGACY_OMERO = "https://example.org/legacy-omero"
INTERVALS = "https://example.org/intervals"


# --- RFC-8 locators ---------------------------------------------------------------------------------------------


def here(id_: str) -> dict:
    """Locator of a declaration in the same document."""
    return {"steps": [{"type": "id", "id": id_}]}


def located(root: Path, locator: dict) -> Path:
    """The folder a locator made of `relative` and `zarr` steps points to."""
    for step in locator["steps"]:
        root = root / step.get("path", "")
    return root.resolve()


def set_node(group: Path, node: dict, extensions: tuple = ()) -> None:
    """Store `node` as the content of the OME-Zarr envelope of `group`, and drop all its other attributes."""
    f = group / "zarr.json"
    doc = json.loads(f.read_text())
    ome = {"version": VERSION, **({"extension_manifest": manifest(*extensions)} if extensions else {}), "content": node}
    doc["attributes"] = {"ome": ome}
    f.write_text(json.dumps(doc, indent=2))


def get_node(group: Path) -> dict:
    return json.loads((group / "zarr.json").read_text())["attributes"]["ome"]["content"]


def shape(group: Path, node: dict) -> list:
    """Shape of the highest-resolution array."""
    return json.loads((located(group, node["data"][0]["ref"]) / "zarr.json").read_text())["shape"]


def fetch(url: str, out: Path, size: int, start: int = 0) -> None:
    """Download `size` bytes of `url` from byte `start`, unless `out` exists. The BIA server drops and refuses
    connections now and then, so this resumes."""
    if out.exists():
        return
    tmp = out.with_suffix(".part")
    for _ in range(30):
        have = tmp.stat().st_size if tmp.exists() else 0
        if have == size:
            break
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={start + have}-{start + size - 1}"})
            with urllib.request.urlopen(req, timeout=60) as r, tmp.open("ab") as f:
                assert r.status == 206, "the server ignored the byte range"
                shutil.copyfileobj(r, f)
        except OSError as e:
            print("retrying:", e)
            time.sleep(5)
    assert tmp.stat().st_size == size, "incomplete download, run again"
    tmp.rename(out)


# --- mock extensions --------------------------------------------------------------------------------------------


def schema(ext: str) -> dict:
    """The JSON Schema of extension `ext`: schemas/<last id segment>.json, one $defs entry per custom type."""
    return json.loads((Path("schemas") / (ext.rsplit("/", 1)[1] + ".json")).read_text())


def manifest(*ids: str) -> list:
    """RFC-8 extension objects. The schema URLs are the files in ./schemas on GitHub."""
    return [{"id": i, "version": "0.1", "name": s["title"], "description": s["description"], "important": False,
             "homepage": "https://github.com/lubianat/rfc7-example#two-sets-of-examples",
             "schemas": [{"type": "jsonschema", "url": s["$id"]}]} for i, s in zip(ids, map(schema, ids))]


def legacy_omero(channel_ids: list, omero: dict) -> dict:
    """MOCK trait: the 0.4/0.5 `omero` block, with a locator to each RFC-7 channel."""
    return {"type": LEGACY_OMERO + "#legacy_omero", "rdefs": omero.get("rdefs", {}),
            "channels": [{"channel": here(i), **c} for i, c in zip(channel_ids, omero["channels"], strict=True)]}


def intervals(axis: str, rows: list) -> dict:
    """MOCK trait: named index ranges [start, stop) along one axis, rows of (id, name, start, stop)."""
    return {"type": INTERVALS + "#intervals", "intervals": [
        {"type": INTERVALS + "#interval", "id": i, "name": n, "axis": axis, "start": a, "stop": b} for i, n, a, b in rows]}


def share_pixels(src: Path, out: Path) -> None:
    """New example `out` with the metadata of its sibling `src`; `data` points to the arrays of `src`.
    Saves a copy of the pixels, but `out` and `src` have to stay next to each other."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    doc = json.loads((src / "zarr.json").read_text())
    for arr in doc["attributes"]["ome"]["content"]["data"]:
        if arr["ref"]["steps"][0]["type"] == "zarr":  # else already shared: keep pointing to the original
            # a `zarr` step cannot go up, so a `relative` one does
            arr["ref"] = {"steps": [{"type": "relative", "path": f"../{src.name}/{arr['ref']['steps'][0]['path'].removeprefix('./')}"}, {"type": "zarr"}]}
    (out / "zarr.json").write_text(json.dumps(doc, indent=2))


def mock(src: Path, out: Path, traits: list) -> None:
    """The RFC-7 example `src` as `out` (same ids and pixels) with added mock extension traits for demonstration."""
    share_pixels(src, out)
    node = get_node(out)
    node["name"] += " (mock extensions for demonstration)"
    node["traits"] = node["traits"] + traits
    set_node(out, node, tuple(dict.fromkeys(t["type"].rsplit("#", 1)[0] for t in traits)))


def check_mock(src: Path, out: Path) -> None:
    """`src` has only RFC-7 built-in traits; `out` is the same document plus valid mock extensions."""
    check_extensions(src)
    assert "extension_manifest" not in json.loads((src / "zarr.json").read_text())["attributes"]["ome"], src
    a, b = get_node(src), get_node(out)
    n = len(a["traits"])
    assert b["traits"][:n] == a["traits"] and b["traits"][n:], out
    assert all("#" in t["type"] for t in b["traits"][n:]), out
    same = lambda d: {k: v for k, v in d.items() if k not in ("name", "traits", "data")}  # noqa: E731
    assert same(a) == same(b), out
    arrays = lambda d, node: [located(d, x["ref"]) for x in node["data"]]  # noqa: E731
    assert arrays(src, a) == arrays(out, b) and all((p / "zarr.json").exists() for p in arrays(out, b)), out
    check_extensions(out)


def check_extensions(group: Path) -> None:
    """Every custom type or value is listed in the manifest and valid against its schema, and the rest of the RFC-8
    rules: one trait per type, and locators that resolve (`id` steps to declarations, the others to folders)."""
    import jsonschema

    ome = json.loads((group / "zarr.json").read_text())["attributes"]["ome"]
    exts = {m["id"]: m for m in ome.get("extension_manifest", [])}
    assert all(m["schemas"] for m in exts.values()), group
    used = set()
    for name, value in custom(ome["content"]):
        ext, local = name.rsplit("#", 1)
        defs = schema(ext)["$defs"]
        assert ext in exts and local in defs, name
        jsonschema.validate(value, {"$ref": f"#/$defs/{local}", "$defs": defs}, cls=jsonschema.Draft202012Validator)
        used.add(ext)
    assert used == set(exts), (group, "manifest", set(exts) ^ used)
    types = [t["type"] for t in ome["content"].get("traits", [])]
    assert len(types) == len(set(types)), (group, types)
    ids = {o["id"] for o in objects(ome["content"]) if "id" in o and o["type"] != "id"}
    for o in objects(ome["content"]):
        if "steps" in o and o["steps"][-1]["type"] == "id":
            assert len(o["steps"]) == 1 and o["steps"][0]["id"] in ids, o
        elif "steps" in o:
            assert (located(group, o) / "zarr.json").exists(), o


def objects(x):
    """Every JSON object below x."""
    if isinstance(x, dict):
        yield x
        x = list(x.values())
    if isinstance(x, list):
        for v in x:
            yield from objects(v)


def custom(x):
    """(name, what its schema describes) of every custom type, and of every custom vocabulary value of RFC-7."""
    for o in objects(x):
        if "#" in str(o.get("type", "")):
            yield o["type"], o
        for k in ("role", "relation", "signal_type", "labeling"):
            for v in o[k] if isinstance(o.get(k), list) else [o.get(k)]:
                if "#" in str(v):
                    yield v, v


def uuid7() -> str:
    # ponytail: stdlib uuid.uuid7 lands in Python 3.14; drop this then
    b = bytearray((time.time_ns() // 1_000_000).to_bytes(6, "big") + os.urandom(10))
    b[6] = (b[6] & 0x0F) | 0x70
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def array(path: str) -> dict:
    """Locator of a Zarr array below this group."""
    return {"steps": [{"type": "zarr", "path": path}]}


def multiscale(ms: dict, name: str, traits: list, scale_path=lambda i, ds: ds["path"]) -> dict:
    """0.5 multiscales entry -> RFC-8 multiscale node: `data` arrays + one transform to physical."""
    ms_id, cs_id = uuid7(), uuid7()

    def st(ds):  # 0.5 per-level scale/translation (translation defaults to 0)
        t = {x["type"]: x for x in ds["coordinateTransformations"]}
        s = t["scale"]["scale"]
        return s, t.get("translation", {}).get("translation", [0] * len(s))

    s0, t0 = st(ms["datasets"][0])
    data = []
    for i, ds in enumerate(ms["datasets"]):
        arr = {"ref": array(f"./{scale_path(i, ds)}")}
        if i:  # level i -> level 0 array space
            s, t = st(ds)
            arr["downsampling_transformations"] = [{"type": "scale", "scale": [a / b for a, b in zip(s, s0)]}]
            if t != t0:
                arr["downsampling_transformations"].append(
                    {"type": "translation", "translation": [(a - b) / c for a, b, c in zip(t, t0, s0)]})
        data.append(arr)
    ct = [{"type": "scale", "scale": s0, "input": here(ms_id), "output": here(cs_id)}]
    if any(t0):  # one transformation from the multiscale, so scale + translation go in a sequence
        ct = [{"type": "sequence", "transformations": [{"type": "scale", "scale": s0}, {"type": "translation", "translation": t0}],
               "input": here(ms_id), "output": here(cs_id)}]
    return {
        "type": "multiscale",
        "id": ms_id,
        "name": name,
        "coordinate_systems": [{"type": "coordinate_system", "id": cs_id, "name": "physical", "axes": ms["axes"]}],
        "coordinate_transformations": ct,
        "data": data,
        "traits": traits,
    }


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    # ponytail: RO-Crate (nested *.zarr/ro-crate-metadata.json) and labels/ are not part of this demo
    shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns(SRC.name, "labels"))
    src_ome = json.loads((SRC / "zarr.json").read_text())["attributes"]["ome"]
    img = multiscale(src_ome["multiscales"][0], "image", [])
    set_node(OUT, img)


if __name__ == "__main__":
    main()
    d = get_node(OUT)
    assert all(t["input"] == here(d["id"]) and t["output"] == here(d["coordinate_systems"][0]["id"]) for t in d["coordinate_transformations"])
    check_extensions(OUT)
    print("ok")
