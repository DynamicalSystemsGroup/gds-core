import json
import shutil
import tomllib
from pathlib import Path

import pytest
from gds_sysml.graph import Graph
from gds_sysml.study import bind, compare, study

ROOT = Path(__file__).parents[1]
STUDIES = ROOT / "examples" / "studies"
requires_cli = pytest.mark.skipif(
    not shutil.which("sysml"), reason="OpenSysML CLI required"
)


@requires_cli
@pytest.mark.parametrize("name", ["tank", "battery", "oscillator"])
def test_all_steps_against_cli_and_physical_invariants(name):
    result = study(STUDIES / f"{name}.sysml", check=True)
    rows = result["trace"]
    assert len(rows) == result["steps"] + 1
    assert result["maxAbsError"] < 1e-10
    for row in rows:
        t = row["timestep"]
        if name == "tank":
            assert row["volume"] == min(4 + 2 * t, 10)
            assert row["volume"] + row["spill"] == 4 + 2 * t
        elif name == "battery":
            assert row["charge"] == max(12 - 5 * t, 0)
            assert row["unmet"] == max(5 * t - 12, 0)
        else:
            x, v = row["position"], row["velocity"]
            # Modified energy invariant of the semi-implicit Euler update.
            assert x * x + v * v - 0.125 * x * v == pytest.approx(1)
            if t == 1:
                assert (x, v) == (0.984375, -0.125)


@requires_cli
def test_thermostat_matches_existing_psuu_study():
    report = study(ROOT / "examples" / "thermostat.sysml", check=True)
    evidence = json.loads((ROOT / "examples/results/evidence.json").read_text())
    assert report["modelSHA256"] == evidence["sourceSHA256"]
    assert report["maxAbsError"] < 1e-10
    finals = [r for r in report["trace"] if r["timestep"] == report["steps"]]
    assert len(finals) == 9
    for row, case in zip(finals, evidence["cases"], strict=True):
        assert row["temp"] == pytest.approx(case["finalC"])
        assert row["energy"] == pytest.approx(case["energyKWh"])


@requires_cli
@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("syntax", "syntax"),
        ("unresolved", "unresolved"),
        ("unsupported", "Unsupported operator: >="),
    ],
)
def test_rejection_modes(name, reason):
    with pytest.raises(ValueError, match=reason):
        Graph.load(ROOT / "tests" / "fixtures" / f"{name}.sysml")


@requires_cli
def test_bad_bindings():
    graph = Graph.load(STUDIES / "tank.sysml")
    config = tomllib.loads((STUDIES / "tank.toml").read_text())
    config["states"]["lost"] = config["states"].pop("spill")
    with pytest.raises(ValueError, match="bindings"):
        bind(graph, config)
    config["states"]["lost"]["next"] = "Missing"
    with pytest.raises(ValueError, match="Missing calculation"):
        bind(graph, config)


def test_bad_graph():
    with pytest.raises(ValueError, match="Unsupported element"):
        Graph([{"@type": "ActionUsage"}], [])
    with pytest.raises(ValueError, match="Duplicate"):
        Graph([{"@type": "Package", "@id": "p"}] * 2, [])


def test_comparison_catches_drift_and_truncation():
    row = dict(subset=0, run=0, timestep=1, substep=1, x=1)
    with pytest.raises(ValueError, match="tick 1 x"):
        compare([row], [row | {"x": 2}], ["x"])
    with pytest.raises(ValueError, match="shorter"):
        compare([row], [], ["x"])
