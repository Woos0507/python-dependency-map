"""Paired guidance-coverage and reaction-time sensitivity experiment."""
from dataclasses import replace
from pathlib import Path
from random import Random
from statistics import median
from simulate import SEEDS, roster, run, write_csv


def main():
    output = Path(__file__).resolve().parent / "results"
    output.mkdir(exist_ok=True)
    runs, summaries = [], []
    for scale in (0, 1, 2):
        for percent in (0, 25, 50, 75, 100):
            group = []
            for seed in SEEDS:
                people = roster(seed)
                eligible = [i for i, p in enumerate(people) if p.initial_exit == "A"]
                Random(seed + 20000).shuffle(eligible)
                early = set(eligible[:len(eligible) * percent // 100])
                adjusted = [replace(p, notices_early=i in early, reaction_delay_s=round(p.reaction_delay_s * scale, 2))
                            for i, p in enumerate(people)]
                result, _, _ = run(adjusted, "mixed")
                if result["evacuated"] != 25 or result["u_turn_a"] != 20 - len(early):
                    raise RuntimeError(f"Check incomplete or incorrect rerouting: {seed}, {scale}, {percent}")
                group.append(result)
                runs.append(dict(seed=seed, delay_scale=scale, coverage=percent) | result)
            metrics = ("total_s", "u_turn_a", "occupied4_s_junction", "occupied4_s_near_a", "occupied4_s_near_b")
            summaries.append(dict(delay_scale=scale, coverage=percent) |
                             {key: round(median(r[key] for r in group), 3) for key in metrics})
    write_csv(output / "sensitivity_runs.csv", runs)
    write_csv(output / "sensitivity_summary.csv", summaries)


if __name__ == "__main__":
    main()
