"""Run paired T-corridor evacuation experiments with JuPedSim 1.4.2."""

import csv
from dataclasses import dataclass
from pathlib import Path
import random
import statistics

import jupedsim as jps
from shapely.geometry import Point, Polygon

DT = 0.05
MAX_STEPS = 2400
SEEDS = range(101, 111)
ROOM = [(-9, -1), (-1, -1), (-1, -10), (1, -10), (1, -1), (9, -1),
        (9, 1), (-9, 1)]
EXITS = {
    "A": [(-8.8, -.75), (-7.8, -.75), (-7.8, .75), (-8.8, .75)],
    "B": [(7.8, -.75), (8.8, -.75), (8.8, .75), (7.8, .75)],
}
ZONES = {"junction": (-1, -2, 1, 1), "near_a": (-7.8, -1, -5, 1),
         "near_b": (5, -1, 7.8, 1)}
CONDITIONS = ("normal", "late", "early", "mixed")
SPEED_SCALES = (.85, 1.0, 1.15)


@dataclass(frozen=True)
class Person:
    position: tuple[float, float]
    initial_exit: str
    speed: float
    notices_early: bool
    reaction_delay_s: float
    turnaround_delay_s: float


def roster(seed):
    rng = random.Random(seed)
    delays = random.Random(seed + 10_000)
    order = rng.sample(range(25), 25)
    return [
        Person(
            ((col - 1) * .51 + rng.uniform(-.035, .035),
             -2.15 - row * .78 + rng.uniform(-.05, .05)),
            "B" if order[index] < 5 else "A",
            rng.uniform(1.05, 1.45),
            order[index] % 2 == 0,
            round(delays.randrange(81) * DT, 2),
            round(delays.randrange(10, 41) * DT, 2),
        )
        for index, (row, col) in enumerate(
            (divmod(index, 3) for index in range(25))
        )
    ]


def run(people, condition, speed_scale=1.0, trace=False, *,
        reaction_enabled=True, turnaround_enabled=True):
    sim = jps.Simulation(model=jps.CollisionFreeSpeedModel(), geometry=ROOM, dt=DT)
    b = sim.add_exit_stage(EXITS["B"])
    # A remains a believable destination until a pedestrian learns it is closed.
    a = sim.add_exit_stage(EXITS["A"]) if condition == "normal" else sim.add_waypoint_stage((-7.5, 0), .2)
    destinations = {
        name: (sim.add_journey(jps.JourneyDescription([stage])), stage)
        for name, stage in (("A", a), ("B", b))
    }
    active = {}
    records = {}
    paths = {}
    peaks = dict.fromkeys(ZONES, 0)
    crowded_steps = dict.fromkeys(ZONES, 0)
    for person_index, person in enumerate(people, start=1):
        journey, stage = destinations[person.initial_exit]
        agent_id = sim.add_agent(jps.CollisionFreeSpeedModelAgentParameters(
            position=person.position, journey_id=journey, stage_id=stage,
            desired_speed=0.0, radius=.19,
        ))
        active[agent_id] = person
        reaction = person.reaction_delay_s if reaction_enabled else 0.0
        records[agent_id] = {
            "person": person_index, "start_x_m": person.position[0], "start_y_m": person.position[1],
            "base_speed_mps": person.speed, "early_notice_group": person.notices_early,
            "initial_exit": person.initial_exit, "final_exit": person.initial_exit,
            "reaction_delay_s": reaction, "turnaround_delay_s": 0.0,
            "release_s": None, "notice_s": None, "reroute_s": None,
            "exit_s": None, "visited_a": False,
        }
        paths[agent_id] = []

    room = Polygon(ROOM)
    for step in range(MAX_STEPS + 1):
        now = round(step * DT, 2)
        agents = {agent.id: agent for agent in sim.agents()}
        occupancy = dict.fromkeys(ZONES, 0)
        for agent_id in tuple(active):
            record = records[agent_id]
            if agent_id not in agents:
                record["exit_s"] = now
                del active[agent_id]
                continue
            agent = agents[agent_id]
            person = active[agent_id]
            speed = person.speed * speed_scale
            x, y = agent.position
            if record["release_s"] is None and now >= record["reaction_delay_s"]:
                agent.model.desired_speed = speed
                record["release_s"] = now
            if trace and step % 4 == 0:
                if not room.covers(Point(x, y)):
                    raise RuntimeError(f"Agent left walkable geometry at {(x, y)}")
                paths[agent_id].append((round(x, 3), round(y, 3)))
            for zone, (left, bottom, right, top) in ZONES.items():
                occupancy[zone] += left <= x <= right and bottom <= y <= top
            record["visited_a"] |= x <= -5 and y >= -1
            if condition == "normal" or person.initial_exit == "B" or record["reroute_s"] is not None:
                continue
            early = condition == "early" or condition == "mixed" and person.notices_early
            reached_notice = y >= -.85 if early else x <= -5
            if record["notice_s"] is None and reached_notice:
                delay = person.turnaround_delay_s if not early and turnaround_enabled else 0.0
                record.update(notice_s=now, turnaround_delay_s=delay)
                if delay:
                    agent.model.desired_speed = 0.0
            if record["notice_s"] is not None and now >= round(record["notice_s"] + record["turnaround_delay_s"], 2):
                sim.switch_agent_journey(agent_id, *destinations["B"])
                agent.model.desired_speed = speed
                record.update(reroute_s=now, final_exit="B")
        for zone, count in occupancy.items():
            peaks[zone] = max(peaks[zone], count)
            if step < MAX_STEPS and count >= 4:
                crowded_steps[zone] += 1
        if not active or step == MAX_STEPS:
            break
        sim.iterate()

    exited = [r["exit_s"] for r in records.values() if r["exit_s"] is not None]
    summary = {
        "evacuated": len(exited),
        "total_s": max(exited) if len(exited) == len(people) else None,
        "median_exit_s": statistics.median(exited) if exited else None,
        "visited_a": sum(r["visited_a"] for r in records.values()),
        "u_turn_a": sum(r["visited_a"] and r["reroute_s"] is not None for r in records.values()),
        **{f"occupied4_s_{zone}": round(steps * DT, 2) for zone, steps in crowded_steps.items()},
        **{f"peak_{zone}": value for zone, value in peaks.items()},
    }
    return summary, records, paths


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    output = Path(__file__).resolve().parent / "results"
    output.mkdir(exist_ok=True)
    runs, agents, sample, delay_runs = [], [], {}, []
    for speed_scale in SPEED_SCALES:
        for seed in SEEDS:
            people = roster(seed)
            for condition in CONDITIONS:
                label = dict(speed_scale=speed_scale, seed=seed, condition=condition)
                trace = speed_scale == 1 and seed == SEEDS[0]
                summary, records, paths = run(people, condition, speed_scale, trace)
                if condition != "normal" and any(r["final_exit"] == "A" and r["exit_s"] is not None for r in records.values()):
                    raise RuntimeError("An agent evacuated through blocked exit A")
                runs.append(label | summary)
                agents.extend(label | {"agent": key} | row for key, row in records.items())
                if trace:
                    sample[condition] = paths
                if speed_scale == 1:
                    baseline, _, _ = run(people, condition, reaction_enabled=False)
                    delay_runs.append(label | {"profile": "no_reaction"} | baseline)
                    if condition in ("late", "mixed"):
                        baseline, _, _ = run(people, condition, turnaround_enabled=False)
                        delay_runs.append(label | {"profile": "no_turnaround"} | baseline)
    write_csv(output / "runs.csv", runs)
    write_csv(output / "agents.csv", agents)
    write_csv(output / "delay_comparison.csv", delay_runs)
    write_csv(output / "trajectories.csv", [
        {"seed": SEEDS[0], "speed_scale": 1.0, "condition": condition,
         "agent": agent, "time_s": round(index * DT * 4, 2), "x_m": x, "y_m": y}
        for condition, paths in sample.items() for agent, path in paths.items()
        for index, (x, y) in enumerate(path)
    ])
    for condition in CONDITIONS:
        group = [row for row in runs if row["condition"] == condition and row["speed_scale"] == 1]
        complete = [row["total_s"] for row in group if row["total_s"] is not None]
        median_total = f"{statistics.median(complete):.2f} s" if complete else "N/A"
        print(f"{condition:>6}: {len(complete)}/{len(group)} complete, median total {median_total}")
    print(f"{len(runs)} primary runs, {len(agents)} pedestrian records, {len(delay_runs)} delay comparisons")


if __name__ == "__main__":
    main()
