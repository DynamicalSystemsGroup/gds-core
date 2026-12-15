"""Run the two introductory pages as readers would, in fresh Python processes."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[3] / "docs"


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        ("framework/getting-started/quickstart.md", "18/18 checks passed"),
        ("guides/getting-started.md", "[G-006] PASS"),
    ],
)
def test_introductory_python(page, expected, tmp_path):
    markdown = (DOCS / page).read_text(encoding="utf-8")
    blocks = re.findall(r"^```python\n(.*?)^```", markdown, re.MULTILINE | re.DOTALL)
    assert blocks, f"No Python examples found in {page}"
    result = subprocess.run(
        [sys.executable, "-c", "\n".join(blocks)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert expected in result.stdout
    assert "] FAIL:" not in result.stdout
