import unittest

import _path  # noqa: F401
from mviser.chord_list import chord_rows, current_row
from mviser.project_data import compile_project, normalize


class ChordListTests(unittest.TestCase):
    def test_rows_and_current(self):
        project = compile_project(normalize({
            "project": {"bpm": 120, "fps": 10, "key": "C", "duration": "4:1"},
            "chords": [{"at": "1:1", "chord": "C"}, {"at": "2:1", "chord": "G7"}, {"at": "3:1", "chord": "Am"}]}))
        rows = chord_rows(project, "tempo")
        self.assertEqual([(r["frame"], r["time"], r["display"], r["roman"], r["function"]) for r in rows],
                         [(0, "1:1.00", "C", "I", "tonic"), (20, "2:1.00", "G7", "V", "dominant"),
                          (40, "3:1.00", "Am", "vi", "tonic")])
        self.assertEqual([current_row(rows, f) for f in (0, 19, 20, 59, 60)], [0, 0, 1, 2, None])
        self.assertEqual(chord_rows(project)[1]["time"], "00:02.00")


    def test_generated_rows_are_ordered_and_exclude_empty_ranges(self):
        from mviser.timeline import build_track

        project = compile_project(normalize({
            "project": {"bpm": 120, "fps": 10, "duration": "4:1"},
            "chords": [{"at": "1:1", "chord": "C"}, {"at": "2:1", "chord": "G7"}]}))
        payload = project.tracks["chord"].events[0].payload
        other = project.tracks["chord"].events[1].payload
        project.tracks["chord"] = build_track("chord", [
            (20, other), (5, payload), (20, payload),
            (10, {**other, "duration_frames": 3})], 30)
        rows = chord_rows(project)
        self.assertEqual([(r["frame"], r["end"], r["display"]) for r in rows],
                         [(5, 10, "C"), (10, 13, "G7"), (20, 30, "C")])
        for frame in range(-2, 33):
            expected = next((i for i, r in enumerate(rows)
                             if r["frame"] <= frame < r["end"]), None)
            self.assertEqual(current_row(rows, frame), expected)

    def test_lookup_without_linear_scan_or_new_index(self):
        class CountingRows(list):
            reads = 0

            def __getitem__(self, index):
                self.reads += 1
                return super().__getitem__(index)

            def __iter__(self):
                raise AssertionError("lookup must not iterate the row list")

        rows = CountingRows({"frame": i * 4, "end": i * 4 + 2}
                            for i in range(1024))
        for frame, expected in [(-1, None), (0, 0), (1, 0), (2, None),
                                (2048, 512), (4092, 1023), (4094, None)]:
            with self.subTest(frame=frame):
                rows.reads = 0
                self.assertEqual(current_row(rows, frame), expected)
                self.assertLessEqual(rows.reads, 12)
        self.assertIsNone(current_row([], 0))

    def test_lookup_matches_previous_linear_result_across_gaps(self):
        import random
        rng = random.Random(73)
        for count in (0, 1, 3, 31, 1024):
            rows = []
            end = 0
            for _ in range(count):
                start = end + rng.randrange(4)
                end = start + rng.randrange(1, 8)
                rows.append({"frame": start, "end": end})
            for frame in range(-1, end + 2):
                expected = next((i for i, r in enumerate(rows)
                                 if r["frame"] <= frame < r["end"]), None)
                self.assertEqual(current_row(rows, frame), expected)


if __name__ == "__main__":
    unittest.main()
