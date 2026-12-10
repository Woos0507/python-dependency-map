"""Build the offline demo from the CSVs produced by simulate.py."""

import csv
import json
from pathlib import Path
from statistics import median

from simulate import DT, ROOM, SEEDS, ZONES

ROOT = Path(__file__).resolve().parent


def rows(stem):
    with (ROOT / "results" / f"{stem}.csv").open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def main():
    runs = rows("runs")
    agents = rows("agents")
    traces = {}
    for row in rows("trajectories"):
        traces.setdefault(row["condition"], {}).setdefault(row["agent"], []).append(
            [float(row["x_m"]), float(row["y_m"])]
        )
    data = {"room": ROOM, "zones": ZONES, "frameSeconds": DT * 4,
            "traces": traces, "sample": {}, "events": {}, "summary": {}}
    for condition in traces:
        data["sample"][condition] = {
            row["agent"]: row["exit_s"] for row in agents
            if row["condition"] == condition and int(row["seed"]) == SEEDS[0] and row["speed_scale"] == "1.0"
        }
        data["events"][condition] = {
            row["agent"]: {
                "person": int(row["person"]), "target": row["initial_exit"],
                **{key: float(row[key]) if row[key] else None
                   for key in ("release_s", "notice_s", "reroute_s", "exit_s")},
            }
            for row in agents if row["condition"] == condition
            and int(row["seed"]) == SEEDS[0] and row["speed_scale"] == "1.0"
        }
        group = [r for r in runs if r["condition"] == condition and r["speed_scale"] == "1.0"]
        data["summary"][condition] = []
        for key in ("total_s", "u_turn_a", "peak_junction", "peak_near_a", "peak_near_b"):
            values = [float(row[key]) for row in group if row[key]]
            if not values:
                value = "—"
            else:
                value = f"{median(values):.2f}" if key == "total_s" else f"{median(values):g}"
            data["summary"][condition].append(value)
    data["sensitivity"] = rows("sensitivity_summary")
    template = (ROOT / "demo.template").read_text(encoding="utf-8")
    (ROOT / "demo.html").write_text(
        template.replace("/* RESULTS_JSON */", json.dumps(data, separators=(",", ":"))),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
