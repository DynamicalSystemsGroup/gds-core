import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from gds_sysml.__main__ import run
from gds_sysml.unified import check_comfort, load

MODEL = Path(__file__).parents[1] / "examples/unified.sysml"
requires_cli = pytest.mark.skipif(
    not shutil.which("sysml"), reason="OpenSysML required"
)


@requires_cli
def test_single_source(tmp_path):
    exp = load(MODEL)
    assert not exp.spec.validate_spec()
    assert set(exp.spec.entities["room"].variables) == {"temp", "energy"}
    assert exp.spec.blocks["NextC"].updates == [("room", "temp")]
    assert exp.spec.blocks["HeatKWh"].updates == [("room", "energy")]
    result = run(MODEL, tmp_path / "review", single=True)
    baseline = json.loads((MODEL.parent / "results/evidence.json").read_text())
    assert result["designs"] == baseline["designs"]
    assert result["recommendation"] == baseline["recommendation"]
    assert len(result["cases"]) == 9
    assert sum(case["comfortHolds"] for case in result["cases"]) == 4
    assert result["subject"] == "Thermostat::room"
    assert check_comfort(
        MODEL, [{"finalC": v} for v in (19.49, 19.5, 22.5, 22.51)]
    ) == [False, True, True, False]


@requires_cli
def test_requirement_controls_decision(tmp_path):
    source = tmp_path / "different.sysml"
    source.write_text(
        MODEL.read_text().replace("finalC >= targetC - toleranceC", "finalC >= 20.5")
    )
    result = run(source, tmp_path / "review", single=True)
    assert result["recommendation"] is None
    assert result["inputs"]["toleranceC"] == 1.5
    assert "proposedGain" not in (tmp_path / "review/review.sysml").read_text()


@requires_cli
def test_model_defines_axes_and_initial_state(tmp_path):
    source = tmp_path / "smaller.sysml"
    source.write_text(
        MODEL.read_text()
        .replace(
            "Real[3] ordered = (lowGain, nominalGain, highGain)",
            "Real[2] ordered = (nominalGain, highGain)",
        )
        .replace("temp : Real = initialC;", "temp : Real = 18.0;")
    )
    result = run(source, tmp_path / "review", single=True)
    assert len(result["cases"]) == 6
    assert result["experiment"]["states"]["temp"]["initial"] == 18.0
    assert {case["gain"] for case in result["cases"]} == {"nominalGain", "highGain"}


def test_unresolved_check_is_not_a_failed_design(monkeypatch):
    report = {
        "status": "fails",
        "checks": [{"subject": "Thermostat::Comfort(17.0)", "status": "unresolved"}],
    }
    monkeypatch.setattr(
        "gds_sysml.unified.subprocess.run",
        lambda *a, **kw: SimpleNamespace(returncode=1, stdout=json.dumps(report)),
    )
    with pytest.raises(ValueError, match="unresolved"):
        check_comfort(MODEL, [{"finalC": 17.0}])
