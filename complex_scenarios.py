"""The "Complex scenarios" of RFC-7 on the real BioImage Archive images that the RFC takes them from:

- rfc7_fret.zarr: S-BIAD2406, FRET between CFP-EGFR and YFP-GRB2 in an A549 cell; donor, FRET and acceptor
  images as three channels. mock_fret.zarr adds the custom relation "transfers energy to", which RFC-7 does not
  define, and `legacy_omero`.
- rfc7_halotag.zarr: S-BIAD8, Nup96-HaloTag labeled with Cy5. The archive has a list of localizations, part of which
  is drawn here as an image of 5 nm pixels. It has no channel axis, so the channel is implicit.
- rfc7_sensor.zarr: S-BIAD2971, the lactate sensor CanlonicSF in the cyst cells of a Drosophila testis; one optical
  section, 4 channels, of which only the sensor is described.

The biochemical metadata is the RFC's.

Run: uv run --with zarr --with jsonschema --with tifffile --with scipy complex_scenarios.py   (downloads 35 MB)
"""
import shutil
from pathlib import Path

import numpy as np
import tifffile
import zarr
from scipy.ndimage import gaussian_filter

from add_rfc7 import check_builtin, check_coordinates
from to_rfc8 import LEGACY_OMERO, check_extensions, check_mock, fetch, get_node, legacy_omero, mock, multiscale, set_node, shape, uuid7

BIA = "https://ftp.ebi.ac.uk/biostudies/fire/S-BIAD"
SRC = Path("bia-src")  # download cache (gitignored)
FRET = "https://example.org/fret"  # ponytail: placeholder namespace
HALO_FIELD = (34280, 45720)  # x, y of the top left corner in nm
TRANSFER = {"subject": "CFP", "relation": FRET + "#transfers-energy-to", "object": "YFP"}

EGFR, GRB2 = ({"name": n, "external_ids": [i]} for n, i in (("EGFR", "uniprot:P00533"), ("GRB2", "uniprot:P62993")))
CFP_EGFR = {"subject": "CFP", "relation": "fused-to", "object": "EGFR"}
YFP_GRB2 = {"subject": "YFP", "relation": "fused-to", "object": "GRB2"}
GENETIC = {"signal_type": "fluorescence", "labeling": ["genetically-encoded"]}

FRET_CHANNELS = {
    "DD": {**GENETIC, "description": "DD: donor excitation, donor emission",
           "entities": [{"name": "CFP", "role": "signal"}, {**EGFR, "role": "target"}], "relationships": [CFP_EGFR]},
    "DA": {**GENETIC, "description": "DA: donor excitation, acceptor emission; not corrected for spectral bleed-through",
           "entities": [{"name": "YFP", "role": "signal"}, {**GRB2, "role": "target"}, {"name": "CFP"}, EGFR,
                        {"name": "EGFR-GRB2 complex", "role": "observed-entity", "external_ids": ["GO:0070436"]}],
           "relationships": [CFP_EGFR, YFP_GRB2, {"subject": "YFP", "relation": "reports-on", "object": "EGFR-GRB2 complex"}]},
    "AA": {**GENETIC, "description": "AA: acceptor excitation, acceptor emission",
           "entities": [{"name": "YFP", "role": "signal"}, {**GRB2, "role": "target"}], "relationships": [YFP_GRB2]},
}
HALO_CHANNELS = {"Nup96-Halo-Cy5": {
    "signal_type": "fluorescence", "labeling": ["genetically-encoded", "dye"],
    "entities": [{"name": "Cy5", "role": "signal", "external_ids": ["CHEBI:37989"]},
                 {"name": "HaloTag"},
                 {"name": "Nup96", "role": "target", "external_ids": ["uniprot:P52948"]},
                 {"name": "nuclear pore", "role": "observed-entity", "external_ids": ["GO:0005643"]}],
    "relationships": [{"subject": "Cy5", "relation": "labels", "object": "HaloTag"},
                      {"subject": "HaloTag", "relation": "fused-to", "object": "Nup96"},
                      {"subject": "Nup96", "relation": "located-in", "object": "nuclear pore"}]}}
# Channel names of the microscope, from the Zeiss metadata in the TIFF
SENSOR_CHANNELS = {"AF488-T1": {
    **GENETIC,
    "entities": [{"name": "CanlonicSF", "role": "signal"},
                 {"name": "lactate", "role": "observed-entity", "external_ids": ["CHEBI:24996"]},
                 {"name": "cyst cell of testis", "external_ids": ["FBbt:00004931"]}],
    "relationships": [{"subject": "CanlonicSF", "relation": "reports-on", "object": "lactate"},
                      {"subject": "CanlonicSF", "relation": "located-in", "object": "cyst cell of testis"}]},
    "AF647-T1": None, "AF405-T2": None, "LTR99-T2": None}


def fret() -> np.ndarray:
    for c in FRET_CHANNELS:
        fetch(f"{BIA}/406/S-BIAD2406/Files/A549/EGFR-A549-C-1/0/{c}.tif", SRC / f"S-BIAD2406_{c}.tif", 8388859)
    # the quarter of the field with a cell that is bright in all three
    return np.stack([tifffile.imread(SRC / f"S-BIAD2406_{c}.tif") for c in FRET_CHANNELS])[:, 1024:, 1024:]


def halotag() -> np.ndarray:
    csv = SRC / "S-BIAD8_Halo_Cy5_181214_8_sml.csv"
    fetch(f"{BIA}/S-BIAD0-99/S-BIAD8/Files/Library/Halo/Cy5/Halo_Cy5_181214_8_sml.csv", csv, 1579803)
    x, y = np.loadtxt(csv, delimiter=",", skiprows=1, usecols=(0, 1), unpack=True)  # nm
    # a 5.12 um field full of pores, in 5 nm pixels
    x0, y0 = HALO_FIELD
    counts = np.histogram2d(y, x, [np.arange(1025) * 5 + y0, np.arange(1025) * 5 + x0])[0]
    # ponytail: one blur for all localizations; use the precision of each one if the picture matters
    im = gaussian_filter(counts, 1)
    return (np.minimum(im / np.percentile(im[im > 1e-3], 90), 1) * 255).round().astype("uint8")  # dense spots saturate


def sensor() -> np.ndarray:
    raw, n = SRC / "S-BIAD2971_4B_z9.raw", 4 * 1024 * 1024 * 2
    # ImageJ hyperstack: pixels start at byte 826084, big-endian, 4 channels per section; section 9 of 32
    fetch(f"{BIA}/971/S-BIAD2971/Files/Bioimage%20Archive/my_submission/Images/Control_CanlonicSF_2/4B.tif", raw, n, 826084 + 8 * n)
    return np.fromfile(raw, ">u2").reshape(4, 1024, 1024).astype("uint16")


EXAMPLES = {  # store: (name, pixels, um per pixel, channels)
    Path("rfc7_fret.zarr"): ("FRET, A549 cell with CFP-EGFR and YFP-GRB2", fret, None, FRET_CHANNELS),
    Path("rfc7_halotag.zarr"): ("Nup96-HaloTag with Cy5, U2OS nuclear pores (localizations)", halotag, 0.005, HALO_CHANNELS),
    Path("rfc7_sensor.zarr"): ("Lactate sensor CanlonicSF in Drosophila testis cyst cells", sensor, 0.0990358, SENSOR_CHANNELS),
}
FRET_OUT, FRET_MOCK = Path("rfc7_fret.zarr"), Path("mock_fret.zarr")


def write(out: Path, name: str, data: np.ndarray, um: float | None, chans: dict) -> None:
    shutil.rmtree(out, ignore_errors=True)
    has_c = data.ndim == 3
    zarr.open_group(out, mode="w").create_array("0", data=data, chunks=(1,) * has_c + (512, 512))
    ids = {c: uuid7() for c in chans}
    unit = {"unit": "micrometer"} if um else {}  # the FRET TIFFs have no pixel size
    axes = [{"name": "c", "type": "channel"}] * has_c + [{"name": a, "type": "space", **unit} for a in "yx"]
    node = multiscale(
        {"axes": axes, "datasets": [{"path": "0", "coordinateTransformations": [{"type": "scale", "scale": [1.0] * has_c + [um or 1.0] * 2}]}]},
        name, [{"type": "biochemical_metadata", "channel_info": [{"channel": ids[c], **bio} for c, bio in chans.items() if bio]}])
    node["coordinate_systems"][0]["coordinates"] = [
        {"type": "coordinates", "id": uuid7(), "name": "channels", "referenced_axes": ["c"] * has_c,
         "elements": [{"type": "channel", "id": i, "name": c} for c, i in ids.items()]}]
    set_node(out, node)


def main() -> None:
    SRC.mkdir(exist_ok=True)
    for out, (name, pixels, um, chans) in EXAMPLES.items():
        write(out, name, pixels(), um, chans)
    [chans] = get_node(FRET_OUT)["coordinate_systems"][0]["coordinates"]
    mock(FRET_OUT, FRET_MOCK, [legacy_omero([e["id"] for e in chans["elements"]], {"rdefs": {"model": "color"}, "channels": [
        {"label": n, "color": c, "active": True, "window": {"min": 0, "max": 65535, "start": a, "end": b}}
        for n, c, a, b in (("DD", "00FFFF", 250, 600), ("DA", "FF0000", 700, 1400), ("AA", "FFFF00", 110, 1200))]})])
    check_mock(FRET_OUT, FRET_MOCK)
    node = get_node(FRET_MOCK)
    node["traits"][0]["channel_info"][1]["relationships"].append(TRANSFER)
    set_node(FRET_MOCK, node, (LEGACY_OMERO, FRET))


if __name__ == "__main__":
    main()
    for out in (*EXAMPLES, FRET_MOCK):
        node = get_node(out)
        check_coordinates(node, shape(out, node), out)
        check_builtin(node, out)
        check_extensions(out)
        print(out, shape(out, node))
    print("ok")
