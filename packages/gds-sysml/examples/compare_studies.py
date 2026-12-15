"""Run the four checked studies three times and print compact JSON evidence."""

import json
from pathlib import Path

from gds_sysml.study import study

HERE = Path(__file__).resolve().parent


def measure(source):
    trials = [study(source, check=True) for _ in range(3)]
    result = trials[0]
    if any(t["trace"] != result["trace"] for t in trials):
        raise ValueError(f"Unstable trace for {source}")
    timings = ("importSeconds", "nativeSeconds", "cliSeconds")
    return {
        **{k: v for k, v in result.items() if k not in (*timings, "trace")},
        "maxAbsError": max(t["maxAbsError"] for t in trials),
        "timings": [{key: round(t[key], 6) for key in timings} for t in trials],
        "finals": [r for r in result["trace"] if r["timestep"] == result["steps"]],
    }


if __name__ == "__main__":
    sources = [*sorted((HERE / "studies").glob("*.sysml")), HERE / "thermostat.sysml"]
    print(json.dumps([measure(s) for s in sources], indent=2, allow_nan=False))
