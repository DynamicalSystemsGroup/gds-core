import hashlib
import json
import shutil
from pathlib import Path

import pytest
from gds_sysml.structure import import_structure

from gds.spec import GDSSpec
from gds.verification.spec_checks import check_reachability

pytestmark = pytest.mark.skipif(not shutil.which("sysml"), reason="OpenSysML required")
MODEL = Path(__file__).parents[1] / "examples/structure/thermostat.sysml"
MAPPING = MODEL.with_suffix(".mapping.json")


def test_projection_preserves_only_forward_structure():
    projection = import_structure(MODEL)
    spec = projection.spec
    assert isinstance(spec, GDSSpec)
    assert not spec.validate_spec()
    assert {k: b.kind for k, b in spec.blocks.items()} == {
        "Temperature Sensor": "boundary",
        "PID Controller": "policy",
        "Room Plant": "control",
        "Update Room": "mechanism",
    }
    assert len(spec.spaces) == 4
    assert spec.spaces["RoomStateSpace"].fields["temperature"].python_type is float
    assert [w.space for w in spec.wirings["Thermostat Loop"].wires] == [
        "TemperatureSpace",
        "CommandSpace",
        "RoomStateSpace",
    ]
    assert check_reachability(spec, "Temperature Sensor", "Update Room")[0].passed
    assert not check_reachability(spec, "Room Plant", "PID Controller")[0].passed
    assert not spec.entities
    assert not projection.summary()["executable"]
    assert any(d["code"] == "UNSUPPORTED_CONNECTION" for d in projection.diagnostics)
    assert (
        projection.provenance["modelSHA256"]
        == hashlib.sha256(MODEL.read_bytes()).hexdigest()
    )


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("source_port", "block0.forward_out0", "Endpoint mismatch"),
        ("slot", "forward_out", "direction"),
        ("role", "unknown", "Invalid or incomplete"),
    ],
)
def test_stale_mapping(tmp_path, field, value, reason):
    data = json.loads(MAPPING.read_text())
    entry = next(e for e in data["elements"] if field in e)
    entry[field] = value
    path = tmp_path / "wrong.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=reason):
        import_structure(MODEL, path)


def test_reject_mismatched_payload(tmp_path):
    source = tmp_path / "changed.sysml"
    source.write_text(MODEL.read_text().replace("~Channel3", "~Channel0"))
    with pytest.raises(ValueError, match=r"Channel mismatch|error"):
        import_structure(source, MAPPING)
