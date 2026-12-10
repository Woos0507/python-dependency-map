"""Small behavioral checks independent of the aggregate CSV verification."""

import unittest
from math import dist

from simulate import DT, Person, run


class EvacuationBehavior(unittest.TestCase):
    person = Person((0, -4), "A", 1.2, False, 1.0, 1.0)

    def simulate(self, condition, **options):
        totals, records, paths = run([self.person], condition, trace=True, **options)
        return totals, next(iter(records.values())), next(iter(paths.values()))

    def test_waits_before_departure_and_while_turning(self):
        totals, record, path = self.simulate("late")
        self.assertEqual(totals["evacuated"], 1)
        self.assertEqual(totals["u_turn_a"], 1)
        self.assertEqual(record["final_exit"], "B")
        self.assertEqual(record["release_s"], 1)
        self.assertAlmostEqual(record["reroute_s"] - record["notice_s"], 1)

        frame_seconds = 4 * DT
        before_start = [p for i, p in enumerate(path)
                        if round(i * frame_seconds, 2) <= record["release_s"]]
        during_turn = [p for i, p in enumerate(path)
                       if record["notice_s"] <= round(i * frame_seconds, 2) <= record["reroute_s"]]
        for positions in (before_start, during_turn):
            self.assertGreater(len(positions), 1)
            self.assertLess(max(dist(positions[0], p) for p in positions), .002)

    def test_early_guidance_and_open_exit(self):
        early, rerouted, _ = self.simulate("early")
        normal, unchanged, _ = self.simulate("normal")
        self.assertEqual((early["evacuated"], normal["evacuated"]), (1, 1))
        self.assertEqual(early["u_turn_a"], 0)
        self.assertEqual(rerouted["notice_s"], rerouted["reroute_s"])
        self.assertEqual(rerouted["final_exit"], "B")
        self.assertIsNone(unchanged["notice_s"])
        self.assertEqual(unchanged["final_exit"], "A")

    def test_disabling_delays_does_not_disable_reroute(self):
        totals, record, _ = self.simulate(
            "late", reaction_enabled=False, turnaround_enabled=False,
        )
        self.assertEqual(record["release_s"], 0)
        self.assertEqual(record["notice_s"], record["reroute_s"])
        self.assertEqual((totals["evacuated"], totals["u_turn_a"]), (1, 1))
        self.assertEqual(record["final_exit"], "B")


if __name__ == "__main__":
    unittest.main()
