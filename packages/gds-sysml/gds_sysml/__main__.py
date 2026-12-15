"""Run an experiment against a snapshot and emit separate review artifacts."""

import argparse
import hashlib
import json
import subprocess
import tomllib
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from .opensysml import command, evaluate
from .thermostat import read_inputs, select, simulate, simulate_native


def render_review(report: dict) -> str:
    best = report["recommendation"]
    lines = [
        "// Proposal only. Load with the source matching this SHA-256.",
        f"// {report['sourceSHA256']}",
        "package GDSReview {",
        "    private import ScalarValues::*;",
        f"    attribute feasible : Boolean = {str(best is not None).lower()};",
    ]
    if best:
        gain_value = report["inputs"][best["gain"]]
        lines.extend(
            [
                f"    // Selected Thermostat::{best['gain']}",
                f"    attribute proposedGain : Real = {gain_value};",
                f"    attribute meanKWh : Real = {best['meanKWh']};",
                f"    attribute worstErrorC : Real = {best['worstErrorC']};",
                "    attribute marginC : Real = Thermostat::toleranceC - worstErrorC;",
            ]
        )
    return "\n".join([*lines, "}", ""])


def run(source: Path, output: Path, *, native: bool = False) -> dict:
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    data = source.read_bytes()
    with TemporaryDirectory() as tmp:
        model = Path(tmp) / "model.sysml"
        model.write_bytes(data)
        inputs = read_inputs(model)
        if native:
            mapping = source.with_suffix(".toml").read_bytes()
            cases = simulate_native(model, inputs, tomllib.loads(mapping.decode()))
        else:
            cases = simulate(model, inputs)
        report = {
            "source": source.name,
            "sourceSHA256": hashlib.sha256(data).hexdigest(),
            "versions": {
                "opensysml": command("-version").splitlines()[0],
                **{p: version(p) for p in ("gds-sysml", "gds-analysis", "gds-sim")},
            },
            "decision": "proposal only",
            "criterion": (
                "Final temperature within tolerance in every scenario, then lowest "
                "equally weighted mean heat input, then lowest gain."
            ),
            "inputs": inputs,
            "cases": cases,
            **select(inputs, cases),
        }
        report["execution"] = "imported" if native else "opensysml-cli"
        if native:
            report["mappingSHA256"] = hashlib.sha256(mapping).hexdigest()
        review = Path(tmp) / "review.sysml"
        text = render_review(report)
        review.write_text(text, encoding="utf-8")
        best = report["recommendation"]
        if best:
            values = evaluate(
                model,
                "GDSReview::proposedGain",
                f"Thermostat::{best['gain']}",
                review=review,
            )
            if values != [inputs[best["gain"]]] * 2:
                raise ValueError("Review differs from the selected gain")
        else:
            evaluate(model, review=review)
        evidence = json.dumps(report, indent=2, allow_nan=False)
        output.mkdir(parents=True)
        (output / "evidence.json").write_text(evidence + "\n", encoding="utf-8")
        (output / "review.sysml").write_text(text, encoding="utf-8")
        return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Thermostat SysML source")
    parser.add_argument("output", type=Path, help="New directory for review files")
    parser.add_argument(
        "--native",
        action="store_true",
        help="Import the matching TOML study and run PSUU locally",
    )
    args = parser.parse_args()
    try:
        report = run(args.model, args.output, native=args.native)
    except (
        ValueError,
        KeyError,
        ArithmeticError,
        OSError,
        subprocess.TimeoutExpired,
    ) as exc:
        parser.exit(1, f"Experiment failed: {exc}\n")
    best = report["recommendation"]
    if best:
        print(f"Proposed Thermostat::{best['gain']} = {report['inputs'][best['gain']]}")
    else:
        print("No gain met the tolerance in every scenario.")
    print(f"Review files in {args.output}")


if __name__ == "__main__":
    main()
