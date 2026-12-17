# /// script
# dependencies = ["jsonschema"]
# ///
"""FRET sensor for MgATP2- (AT1.03) in the chloroplast stroma of Arabidopsis guard cells: S-BIAD229, which the BioImage
Archive already serves as OME-Zarr 0.5. The arrays are copied as they are; only the group metadata is rewritten.

- rfc7_atp.zarr: ids for the 5 channels and their biochemical metadata.
- mock_atp.zarr: the same + the custom relation "transfers energy to", which RFC-7 does not define, and the source's
  `omero` block as `legacy_omero`.

Run: uv run atp.py   (downloads 4 MB)
"""
import itertools
import json
import shutil
import urllib.request
from pathlib import Path

from add_rfc7 import check_builtin, check_coordinates
from to_rfc8 import LEGACY_OMERO, check_extensions, check_mock, get_node, legacy_omero, mock, multiscale, set_node, shape, uuid7

URL = ("https://livingobjects.ebi.ac.uk/bioimaging-integrator-data/S-BIAD229/0746758c-a4b5-450a-be37-108cc24227cf/"
       "4d721739-c487-48b0-a2cb-3b26e50ba50d.ome.zarr/0/")
OUT, MOCK = Path("rfc7_atp.zarr"), Path("mock_atp.zarr")
FRET = "https://example.org/fret"  # ponytail: placeholder namespace

DONOR, ACCEPTOR, EPSILON = "mseCFP", "cp173Venus", "ATP synthase epsilon subunit"
STROMA = {"name": "chloroplast stroma", "role": "target", "external_ids": ["GO:0009570"]}
MGATP = {"name": "MgATP2-", "role": "observed-entity", "external_ids": ["CHEBI:30617"]}
FUSED = [{"subject": s, "relation": "fused-to", "object": EPSILON} for s in (DONOR, ACCEPTOR)]
TRANSFER = {"subject": DONOR, "relation": FRET + "#transfers-energy-to", "object": ACCEPTOR}


def sensor(signal: str, other: str, description: str, reports: bool = True) -> dict:
    return {
        "signal_type": "fluorescence", "labeling": ["genetically-encoded"], "description": description,
        "entities": [{"name": signal, "role": "signal"}, STROMA, *[MGATP] * reports, {"name": EPSILON}, {"name": other}],
        "relationships": FUSED + [TRANSFER, {"subject": signal, "relation": "reports-on", "object": "MgATP2-"}] * reports}


CHANNELS = {  # by the channel names of the microscope; wavelengths from its metadata
    "ChS2-T1": sensor(ACCEPTOR, DONOR, "Acceptor: excitation 514 nm, emission 526-545 nm", reports=False),
    "Ch1-T2": sensor(DONOR, ACCEPTOR, "Donor: excitation 458 nm, emission 470-507 nm; decreases with MgATP2-"),
    "ChS2-T2": sensor(ACCEPTOR, DONOR, "FRET: donor excitation 458 nm, acceptor emission 526-545 nm; increases with MgATP2-"),
    "Ch2-T2": {"signal_type": "fluorescence", "description": "Chlorophyll autofluorescence: excitation 458 nm, emission 629-700 nm",
               "entities": [{"name": "chlorophyll", "role": "signal", "external_ids": ["CHEBI:28966"]}]},
    "T PMT-T2": {"signal_type": "light-modulation", "description": "Transmitted light"},
}


def get(path: str) -> bytes:
    f = OUT / path
    f.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL + path, timeout=60) as r:
        f.write_bytes(r.read())
    return f.read_bytes()


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    src = json.loads(get("zarr.json"))["attributes"]["ome"]
    [ms] = src["multiscales"]
    for ds in ms["datasets"]:
        arr = json.loads(get(ds["path"] + "/zarr.json"))
        grid = [range(-(-s // c)) for s, c in zip(arr["shape"], arr["chunk_grid"]["configuration"]["chunk_shape"])]
        for i in itertools.product(*grid):
            get("/".join([ds["path"], "c", *map(str, i)]))
        # one optical section; the source gives it a meaningless thickness of 1e-4 femtometer
        ds["coordinateTransformations"][0]["scale"][2] = 1.0
    ms["axes"][2].pop("unit")

    labels = [c["label"] for c in src["omero"]["channels"]]
    assert labels == list(CHANNELS), labels
    ids = {c: uuid7() for c in labels}

    def info(custom: bool) -> list:
        return [{"channel": ids[c], **bio, **({"relationships": [r for r in bio["relationships"] if custom or r != TRANSFER]}
                                              if "relationships" in bio else {})} for c, bio in CHANNELS.items()]

    node = multiscale(ms, "ATP sensor AT1.03 in chloroplasts of Arabidopsis guard cells",
                      [{"type": "biochemical_metadata", "channel_info": info(False)}])
    node["coordinate_systems"][0]["coordinates"] = [
        {"type": "coordinates", "id": uuid7(), "name": "channels", "referenced_axes": ["c"],
         "elements": [{"type": "channel", "id": i, "name": c} for c, i in ids.items()]}]
    set_node(OUT, node)

    mock(OUT, MOCK, [legacy_omero(list(ids.values()), src["omero"])])
    check_mock(OUT, MOCK)
    node = get_node(MOCK)
    node["traits"][0]["channel_info"] = info(True)
    set_node(MOCK, node, (LEGACY_OMERO, FRET))


if __name__ == "__main__":
    main()
    for out in (OUT, MOCK):
        node = get_node(out)
        check_coordinates(node, shape(out, node), out)
        check_builtin(node, out)
        check_extensions(out)
        print(out, shape(out, node))
    print("ok")
