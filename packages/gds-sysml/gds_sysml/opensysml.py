"""Small adapter for numeric evaluations from OpenSysML v0.13.0."""

import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def command(*args: str) -> str:
    result = subprocess.run(
        ["sysml", *args], capture_output=True, text=True, timeout=30, check=False
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip())
    return result.stdout


def evaluate(model: Path, *expressions: str, review: Path | None = None) -> list[float]:
    """Validate first. Accept only scalar numbers or singleton calc results."""
    args = [arg for expr in expressions for arg in ("-e", expr)]
    files = [str(model)] if review is None else [str(model), str(review)]
    report = json.loads(command("-validate", "-json", *args, *files))
    if report["status"] != "holds" or report.get("errors"):
        raise ValueError(f"OpenSysML failed: {report}")
    lines = report["output"] or []
    values = []
    for expr in expressions:
        label = f"✓ {expr}"
        if lines.count(label) != 1:
            raise ValueError(f"Missing or ambiguous result for {expr}")
        i = lines.index(label) + 1
        if i >= len(lines) or not lines[i].strip().startswith("= "):
            raise ValueError(f"No value for {expr}")
        value = json.loads(lines[i].strip()[2:])
        if isinstance(value, list) and len(value) == 1:
            value = value[0]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"Expected a finite number for {expr}")
        values.append(float(value))
    return values


def export_graph(model: Path) -> tuple[list[dict], list[dict]]:
    """Validate and export element identities and referenced library types."""
    with TemporaryDirectory() as tmp:
        references = Path(tmp) / "library.json"
        command("-validate", str(model.resolve()))
        raw = command(
            "-convert",
            "api-json",
            "-library-references",
            str(references),
            str(model.resolve()),
        )
        return json.loads(raw), json.loads(references.read_text())
