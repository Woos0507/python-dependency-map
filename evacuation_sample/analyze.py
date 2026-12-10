"""Verify and summarize the experiment, then generate two print-ready figures."""

from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from build_demo import rows
from simulate import CONDITIONS, SEEDS, SPEED_SCALES

RESULTS = Path(__file__).resolve().parent / "results"
KO = {"normal": "정상 운영", "late": "A 앞 인지", "early": "갈림길 안내", "mixed": "혼합 안내"}
EN = {"normal": "Both exits open", "late": "Late notice", "early": "Early guidance", "mixed": "Mixed guidance"}
COLORS = {"normal": "#49637a", "late": "#b44c2e", "early": "#087389", "mixed": "#6e5598"}
STYLES = {"normal": ":", "late": "--", "early": "-", "mixed": "-."}
METRICS = ("u_turn_a", "peak_junction", "peak_near_a", "peak_near_b")


def key(row):
    return float(row["speed_scale"]), int(row["seed"]), row["condition"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(runs, agents, delays):
    expected = {(speed, seed, condition) for speed in SPEED_SCALES
                for seed in SEEDS for condition in CONDITIONS}
    require(set(map(key, runs)) == expected and len(runs) == len(expected), "Invalid primary experiment grid")
    require(Counter(map(key, agents)) == dict.fromkeys(expected, 25), "Expected 25 agent records per run")
    expected_delays = {
        (1.0, seed, condition, profile)
        for seed in SEEDS for condition in CONDITIONS
        for profile in ("no_reaction", "no_turnaround")
        if profile == "no_reaction" or condition in ("late", "mixed")
    }
    require(len(delays) == len(expected_delays) and
            {(*key(r), r["profile"]) for r in delays} == expected_delays, "Invalid delay experiment grid")
    by_run = defaultdict(list)
    for agent in agents:
        by_run[key(agent)].append(agent)
        require(float(agent["release_s"]) == float(agent["reaction_delay_s"]), "Incorrect release time")
        if agent["notice_s"]:
            spent = float(agent["reroute_s"]) - float(agent["notice_s"])
            require(abs(spent - float(agent["turnaround_delay_s"])) < 1e-8, "Incorrect turnaround time")
            require(agent["final_exit"] == "B", "Incorrect reroute destination")
        if agent["condition"] != "normal" and agent["exit_s"]:
            require(agent["final_exit"] == "B", "Blocked exit received an evacuee")
    for row in runs:
        people = by_run[key(row)]
        exits = [float(a["exit_s"]) for a in people if a["exit_s"]]
        require(len({a["agent"] for a in people}) == 25 and len(exits) == int(row["evacuated"]),
                "Agent counts do not reconcile")
        require((float(row["total_s"]) if row["total_s"] else None) ==
                (max(exits) if len(exits) == 25 else None), "Incorrect completion time")
        turns = sum(a["visited_a"] == "True" and bool(a["reroute_s"]) for a in people)
        require(turns == int(row["u_turn_a"]), "Incorrect U-turn count")
    for seed in SEEDS:
        roster_fields = ("start_x_m", "start_y_m", "base_speed_mps",
                         "initial_exit", "reaction_delay_s", "early_notice_group")
        paired_people = [
            {int(a["person"]): tuple(a[field] for field in roster_fields)
             for a in by_run[speed, seed, condition]}
            for speed in SPEED_SCALES for condition in CONDITIONS
        ]
        require(all(p == paired_people[0] for p in paired_people), "Paired starting conditions changed")
    return by_run


def as_total(row):
    return float(row["total_s"]) if row["total_s"] else None


def paired(left, right):
    pairs = [(as_total(left[seed]), as_total(right[seed])) for seed in sorted(left.keys() & right.keys())]
    return [a - b for a, b in pairs if a is not None and b is not None]


def fmt(value):
    return "—" if value is None else f"{value:.2f}".rstrip("0").rstrip(".")


def summarize(groups, delay_groups):
    lines = [
        "# 군중 대피 실험 결과", "",
        "본 실험은 안내 조건 4개 × 속도 배율 3개 × 시드 10개로 총 120회다. 각 실행은 25명과 120초 관측 한도를 사용했다.",
        "완료 시간은 전원이 출구를 통과한 실행만 집계한다. 구역 지표는 한 시점의 체류 인원 최댓값을 실행별로 구한 뒤 중앙값을 취한다.", "",
        "| 속도 배율 | 조건 | 완료 실행 | 전원 대피 중앙값 (초) | 전원 대피 최대 (초) | A 앞 유턴 (명) | 갈림길 최대 (명) | A 앞 최대 (명) | B 앞 최대 (명) |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for speed in SPEED_SCALES:
        for condition in CONDITIONS:
            g = groups[speed, condition].values()
            totals = [as_total(r) for r in g if r["total_s"]]
            cells = [str(speed), KO[condition], f"{len(totals)}/{len(g)}",
                     fmt(median(totals) if totals else None), fmt(max(totals, default=None))]
            cells += [fmt(median(float(r[k]) for r in g)) for k in METRICS]
            lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## 같은 배치에서 A 앞 인지와 갈림길 안내의 차이", "",
              "차이는 각 시드의 늦은 안내 시간에서 갈림길 안내 시간을 뺀 값이다. 양수면 갈림길 안내가 빨랐다.", "",
              "| 속도 배율 | 완료 쌍 | 양수 쌍 | 단축 시간 중앙값 (초) | 최소–최대 (초) |",
              "|---:|---:|---:|---:|---:|"]
    for speed in SPEED_SCALES:
        values = paired(groups[speed, "late"], groups[speed, "early"])
        limits = f"{fmt(min(values))}–{fmt(max(values))}" if values else "—"
        lines.append(f"| {speed} | {len(values)} | {sum(v > 0 for v in values)} | {fmt(median(values) if values else None)} | {limits} |")
    lines += ["", "## 지연 가정의 영향", "",
              "본 실험과 별개로 기준 속도에서 출발 지연 제거 40회, 늦은 인지 후 회전 지연 제거 20회를 수행했다. 한 번에 한 변수만 끄고 동일 시드끼리 비교했다.",
              "양수는 해당 지연을 제거했을 때 전원 대피 시간이 줄었음을 뜻한다.", "",
              "| 제거한 지연 | 조건 | 완료 쌍 | 시간 단축 중앙값 (초) | 최소–최대 (초) |",
              "|---|---|---:|---:|---:|"]
    for (profile, condition), group in delay_groups.items():
        values = paired(groups[1.0, condition], group)
        limits = f"{fmt(min(values))}–{fmt(max(values))}" if values else "—"
        label = "출발 지연" if profile == "no_reaction" else "회전 지연"
        lines.append(f"| {label} | {KO[condition]} | {len(values)} | {fmt(median(values) if values else None)} | {limits} |")
    lines += ["", "![누적 대피 인원](cumulative_evacuation.png)", "",
              "![구역별 최대 체류 인원](zone_congestion.png)", ""]
    (RESULTS / "summary_report.md").write_text("\n".join(lines), encoding="utf-8")


def make_figures(groups, people):
    plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.labelcolor": "#18334a", "text.color": "#18334a"})
    times_by_condition = {c: [
        sorted(float(a["exit_s"]) for a in people[1.0, seed, c] if a["exit_s"])
        for seed in SEEDS] for c in CONDITIONS}
    latest = max((t for groups_ in times_by_condition.values() for run in groups_ for t in run), default=0)
    all_complete = all(len(run) == 25 for groups_ in times_by_condition.values() for run in groups_)
    end = max(10, np.ceil(latest / 5) * 5) if all_complete else 120
    times = sorted({0, end, *(t for groups_ in times_by_condition.values() for run in groups_ for t in run)})
    fig, ax = plt.subplots(figsize=(10, 5.5), layout="constrained")
    for condition in CONDITIONS:
        counts = [
            median(bisect_right(run, time) for run in times_by_condition[condition])
            for time in times
        ]
        ax.step(times, counts, where="post", label=EN[condition], color=COLORS[condition],
                linestyle=STYLES[condition], linewidth=2.4)
    ax.set(title="How quickly did people leave?", xlabel="Seconds since alarm", ylabel="Median cumulative evacuees",
           xlim=(0, end), ylim=(0, 26), yticks=range(0, 26, 5))
    ax.legend(loc="lower right", title="10 paired layouts per condition · speed ×1.0")
    ax.grid(axis="y", alpha=.22)
    fig.savefig(RESULTS / "cumulative_evacuation.png", dpi=300)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5.5), layout="constrained")
    x = np.arange(3)
    for i, condition in enumerate(CONDITIONS):
        values = [median(float(r[metric]) for r in groups[1.0, condition].values()) for metric in METRICS[1:]]
        bars = ax.bar(x + (i - 1.5) * .19, values, width=.17, color=COLORS[condition], label=EN[condition])
        ax.bar_label(bars, fmt="%g", padding=3, fontsize=10)
    ax.set(title="Where did people accumulate?", ylabel="Median peak occupancy (people)",
           xticks=x, xticklabels=["Junction", "Near exit A", "Near exit B"])
    ax.set_ylim(0, ax.get_ylim()[1] * 1.22)
    ax.legend(ncols=2, title="10 paired layouts per condition · speed ×1.0")
    ax.grid(axis="y", alpha=.22)
    ax.set_axisbelow(True)
    fig.savefig(RESULTS / "zone_congestion.png", dpi=300)
    plt.close(fig)


def main():
    runs, agents, delays = rows("runs"), rows("agents"), rows("delay_comparison")
    people = verify(runs, agents, delays)
    groups, delay_groups = defaultdict(dict), defaultdict(dict)
    for row in runs:
        speed, seed, condition = key(row)
        groups[speed, condition][seed] = row
    for row in delays:
        delay_groups[row["profile"], row["condition"]][int(row["seed"])] = row
    summarize(groups, delay_groups)
    make_figures(groups, people)
    print("Verified the experiment grid and agent logs. Wrote report and two PNG charts.")


if __name__ == "__main__":
    main()
