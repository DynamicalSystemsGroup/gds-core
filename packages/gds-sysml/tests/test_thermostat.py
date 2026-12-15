import hashlib
import json
import shutil
from pathlib import Path

import pytest
from gds_sysml import opensysml
from gds_sysml.__main__ import run
from gds_sysml.thermostat import GAINS, WEATHER, select

MODEL = Path(__file__).parents[1] / "examples" / "thermostat.sysml"
requires_cli = pytest.mark.skipif(
    not shutil.which("sysml"), reason="OpenSysML CLI required"
)


def test_select_only_feasible_designs():
    inputs = dict(zip(GAINS, (0.5, 1.0, 2.0), strict=True), targetC=21, toleranceC=1)
    cases = [
        {"gain": g, "ambient": a, "finalC": 20, "energyKWh": inputs[g]}
        for g in GAINS
        for a in WEATHER
    ]
    assert select(inputs, cases)["recommendation"]["gain"] == "lowGain"
    cases[0]["finalC"] = 23
    assert select(inputs, cases)["recommendation"]["gain"] == "nominalGain"
    with pytest.raises(ValueError, match="grid"):
        select(inputs, cases[:-1])


@pytest.mark.parametrize("value", ["true", "NaN", "[1, 2]", "<undetermined>"])
def test_reject_invalid_results(monkeypatch, value):
    response = {"status": "holds", "output": ["✓ x", f"  = {value}"]}
    monkeypatch.setattr(opensysml, "command", lambda *args: json.dumps(response))
    with pytest.raises(ValueError):
        opensysml.evaluate(MODEL, "x")


@requires_cli
def test_round_trip(tmp_path):
    before = MODEL.read_bytes()
    out = tmp_path / "results"
    result = run(MODEL, out)
    assert MODEL.read_bytes() == before
    assert result["sourceSHA256"] == hashlib.sha256(before).hexdigest()
    assert result == json.loads((out / "evidence.json").read_text())
    assert len(result["cases"]) == 9
    assert result["recommendation"]["gain"] == "highGain"
    assert result["recommendation"]["meanKWh"] == pytest.approx(15.309844)
    assert result["designs"][1]["failedScenarios"] == ["coldC", "mildC"]
    assert opensysml.evaluate(
        MODEL, "GDSReview::marginC", review=out / "review.sysml"
    ) == pytest.approx([0.49960423])
    with pytest.raises(FileExistsError):
        run(MODEL, out)


@requires_cli
def test_sysml_behavior_change_can_make_all_designs_infeasible(tmp_path):
    model = tmp_path / "changed.sysml"
    model.write_text(MODEL.read_text().replace("gain * (targetC", "0.0 * (targetC"))
    out = tmp_path / "results"
    result = run(model, out)
    assert result["recommendation"] is None
    assert all(c["energyKWh"] == 0 for c in result["cases"])
    assert "proposedGain" not in (out / "review.sysml").read_text()


@requires_cli
def test_invalid_model_produces_no_review(tmp_path):
    model = tmp_path / "bad.sysml"
    model.write_text("package Thermostat {")
    with pytest.raises(ValueError):
        run(model, tmp_path / "results")
    assert not (tmp_path / "results").exists()


@requires_cli
def test_imported_psuu_matches_reference(tmp_path):
    baseline = json.loads((MODEL.parent / "results/evidence.json").read_text())
    result = run(MODEL, tmp_path / "native", native=True)
    assert result["execution"] == "imported"
    assert (
        result["mappingSHA256"]
        == hashlib.sha256(MODEL.with_suffix(".toml").read_bytes()).hexdigest()
    )
    for key in ("cases", "designs", "recommendation"):
        assert result[key] == baseline[key]
    assert (tmp_path / "native/review.sysml").read_bytes() == (
        MODEL.parent / "results/review.sysml"
    ).read_bytes()


@requires_cli
def test_imported_psuu_rejects_replacement_instead_of_accumulation(tmp_path):
    model = tmp_path / MODEL.name
    model.write_bytes(MODEL.read_bytes())
    model.with_suffix(".toml").write_text(
        MODEL.with_suffix(".toml").read_text().replace("add =", "next =")
    )
    with pytest.raises(ValueError, match="review contract"):
        run(model, tmp_path / "bad", native=True)
    assert not (tmp_path / "bad").exists()


@requires_cli
def test_imported_psuu_changed_tolerance(tmp_path):
    model = tmp_path / MODEL.name
    model.write_text(
        MODEL.read_text().replace("toleranceC : Real = 1.5", "toleranceC : Real = 2.0")
    )
    model.with_suffix(".toml").write_bytes(MODEL.with_suffix(".toml").read_bytes())
    assert (
        run(model, tmp_path / "changed", native=True)["recommendation"]["gain"]
        == "nominalGain"
    )
