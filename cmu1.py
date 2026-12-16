"""CMU-1.svs (OpenSlide test data, Aperio H&E, CC0) -> two RFC-7 `color_image` examples of one
1000 x 1000 crop at 4x downsampling (slide level 1), each a draft RFC-8 multiscale (c, y, x):

  rfc7_cmu1_unknown.zarr      raw scanner RGB, ICC profile dropped (what conversions do today): "unknown"
  rfc7_cmu1_srgb.zarr         converted through the slide's ICC profile to sRGB (LittleCMS): "srgb"

R, G and B are channel elements; `color_image` groups them, and `biochemical_metadata` gives each
component the same H&E entry (RFC-7: a component's entry describes the whole color image). The ICC
profile is only used for the conversion, never stored (ICC is deferred in RFC-7).

Run: uv run --with zarr --with jsonschema --with tifffile --with imagecodecs --with pillow cmu1.py
"""
import io
import json
import re
import shutil
import urllib.request
from pathlib import Path

import numpy as np
import tifffile
import zarr
from PIL import Image, ImageCms

from add_rfc7 import check_builtin, check_coordinates
from to_rfc8 import check_extensions, multiscale, set_ome, uuid7

URL = "https://openslide.cs.cmu.edu/download/openslide-testdata/Aperio/CMU-1.svs"
SVS = Path("CMU-1.svs")  # download cache (gitignored, 177 MB)
LEVEL = 1  # pyramid level, 4x downsampled (11500 x 8228)
CROP = (2500, 7500, 1000)  # y0, x0, size at LEVEL: tissue window of the ICC comparison figure
N_LEVELS = 3
OUT = {"unknown": Path("rfc7_cmu1_unknown.zarr"), "srgb": Path("rfc7_cmu1_srgb.zarr")}
HE = {  # one H&E entry, repeated for each component
    "signal_type": "light-modulation",
    "labeling": ["dye"],
    "entities": [
        {"name": "hematoxylin", "role": "signal", "external_ids": ["CHEBI:51686"]},
        {"name": "eosin Y", "role": "signal", "external_ids": ["CHEBI:52053"]},
        {"name": "nucleus", "role": "observed-entity", "external_ids": ["GO:0005634"]},
        {"name": "cytoplasm", "role": "observed-entity", "external_ids": ["GO:0005737"]},
    ],
    "relationships": [
        {"subject": "hematoxylin", "relation": "labels", "object": "nucleus"},
        {"subject": "eosin Y", "relation": "labels", "object": "cytoplasm"},
    ],
    "description": "H&E brightfield; this channel is one component of the RGB color image.",
}


def write(out: Path, cyx: np.ndarray, color_space: str, um: float) -> None:
    shutil.rmtree(out, ignore_errors=True)
    g = zarr.open_group(out, mode="w")
    level = cyx
    for i in range(N_LEVELS):
        g.create_array(str(i), data=level, chunks=(3, 512, 512))
        # ponytail: 2x2 mean of the stored (encoded) values, not in linear light
        h, w = level.shape[1] // 2 * 2, level.shape[2] // 2 * 2
        level = level[:, :h, :w].reshape(3, h // 2, 2, w // 2, 2).mean((2, 4)).round().astype(cyx.dtype)
    ids = [uuid7() for _ in "RGB"]
    ms = {"axes": [{"name": "c", "type": "channel"}, {"name": "y", "type": "space", "unit": "micrometer"},
                   {"name": "x", "type": "space", "unit": "micrometer"}],
          "datasets": [{"path": str(i), "coordinateTransformations": [{"type": "scale", "scale": [1, um * 2**i, um * 2**i]}]}
                       for i in range(N_LEVELS)]}
    doc = multiscale(ms, f"CMU-1 H&E crop, color_space {color_space}", [
        {"type": "color_image", "model": "multi-channel-RGB", "components": dict(zip("RGB", ids)), "color_space": color_space},
        {"type": "biochemical_metadata", "channel_info": [{"channel": i, **HE} for i in ids]},
    ])
    doc["coordinateSystems"][0]["coordinates"] = [{
        "type": "coordinates", "id": uuid7(), "name": "RGB components", "referenced_axes": ["c"],
        "elements": [{"type": "channel", "id": i, "name": n} for i, n in zip(ids, "RGB")]}]
    set_ome(out, doc)


def main() -> None:
    if not SVS.exists():
        tmp = SVS.with_suffix(".part")
        urllib.request.urlretrieve(URL, tmp)
        tmp.rename(SVS)
    with tifffile.TiffFile(SVS) as tif:
        page = tif.pages[0]  # Aperio: ICC profile and MPP live on the full-resolution page
        icc = page.tags[34675].value  # InterColorProfile ("ScanScope v1")
        mpp = float(re.search(r"MPP = ([\d.]+)", page.description).group(1))
        levels = tif.series[0].levels
        um = mpp * levels[0].shape[1] / levels[LEVEL].shape[1]
        y0, x0, n = CROP
        raw = Image.fromarray(levels[LEVEL].asarray()[y0:y0 + n, x0:x0 + n])
    srgb = ImageCms.profileToProfile(raw, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"),
                                     renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC, outputMode="RGB")
    cyx = lambda im: np.moveaxis(np.asarray(im), -1, 0)  # noqa: E731  y,x,c -> c,y,x
    write(OUT["unknown"], cyx(raw), "unknown", um)
    write(OUT["srgb"], cyx(srgb), "srgb", um)


if __name__ == "__main__":
    main()
    for space, out in OUT.items():
        ome = json.loads((out / "zarr.json").read_text())["attributes"]["ome"]
        a = zarr.open_array(out / "0", mode="r")
        ids = check_coordinates(ome, list(a.shape), out)
        assert len(ids) == len(set(ids))
        check_builtin(ome, out)
        ci = next(t for t in ome["traits"] if t["type"] == "color_image")
        assert ci["color_space"] == space and space in ("srgb", "srgb-linear", "unknown")
        assert a.shape == (3, CROP[2], CROP[2]) and a.dtype == "uint8"
        check_extensions(out)
    u, s = (zarr.open_array(OUT[k] / "0", mode="r")[:] for k in ("unknown", "srgb"))
    print(f"pixels changed by the ICC conversion: {(u != s).any(0).mean():.1%}")
    print("ok")
