import shutil
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np
import yaml

import _path  # noqa: F401
from make_click_wav import make_click_wav
from mviser.preview_controller import PreviewController
from mviser.timeline import Tempo
from mviser.waveform import beat_grid, waveform_peaks


class PeakTests(unittest.TestCase):
    def test_columns_and_bounds(self):
        pcm = np.sin(np.linspace(0, 40 * np.pi, 8000, dtype=np.float32)).reshape(-1, 1) * 2
        peaks = waveform_peaks(pcm, 100)
        self.assertEqual(peaks.shape, (100, 2))
        self.assertTrue((peaks[:, 0] <= peaks[:, 1]).all())
        self.assertLessEqual(peaks.max(), 1.0)
        self.assertGreaterEqual(peaks.min(), -1.0)

    def test_silence_and_edge_cases(self):
        self.assertFalse(waveform_peaks(np.zeros((500, 2), np.float32), 10).any())
        self.assertEqual(waveform_peaks(np.zeros((0, 1), np.float32), 5).shape, (5, 2))
        self.assertEqual(waveform_peaks(np.ones((3, 1), np.float32), 10).shape, (10, 2))  # more columns than samples
        self.assertEqual(waveform_peaks(np.ones((3, 1), np.float32), 0).shape, (0, 2))


    def test_virtual_silence_matches_materialized_pcm(self):
        # The historical controller cut or padded PCM before the existing peak calculation.
        def legacy(pcm, length, columns):
            clip = pcm[:length]
            if len(clip) < length:
                clip = np.concatenate([clip, np.zeros((length - len(clip), *clip.shape[1:]), dtype=clip.dtype)])
            if columns <= 0:
                return np.zeros((0, 2), dtype=np.float32)
            mono = clip.mean(axis=1) if clip.ndim == 2 else clip
            out = np.zeros((columns, 2), dtype=np.float32)
            if mono.size == 0:
                return out
            edges = np.linspace(0, mono.size, columns + 1).astype(int)
            for i in range(columns):
                chunk = mono[edges[i]:max(edges[i + 1], edges[i] + 1)]
                if chunk.size:
                    out[i] = (chunk.min(), chunk.max())
            return np.clip(out, -1.0, 1.0)

        rng = np.random.default_rng(76)
        sources = [
            np.array(values, dtype=np.float32).reshape(-1, 1)
            for values in ([], [0.5], [-0.5], [-0.0], [np.nan], [2.0, -2.0], [0.2, 0.8, 0.1],
                           [-0.2, -0.8, -0.1], [0.4, np.nan, -0.6], [-0.0, 0.0, -0.0])
        ]
        sources += [rng.uniform(-2, 2, size=(n, c)).astype(np.float32)
                    for n in (1, 3, 11, 31) for c in (1, 2)]
        sources += [x[:, 0] for x in sources if x.shape[1] == 1]
        for pcm in sources:
            for length in (0, 1, 2, 3, 4, 7, 11, 23, 40):
                for columns in (0, 1, 2, 3, 5, 17, 43):
                    with self.subTest(shape=pcm.shape, length=length, columns=columns):
                        expected = legacy(pcm, length, columns)
                        result = waveform_peaks(pcm, columns, logical_samples=length)
                        # Signed zero is numerically the same displayed peak; NaNs must propagate.
                        np.testing.assert_array_equal(result, expected)
                        self.assertEqual(result.dtype, expected.dtype)

    def test_silence_does_not_allocate_project_length_pcm(self):
        pcm = np.array([[0.5]], dtype=np.float32)
        # np.zeros is still used for the actual output (columns, 2), never for PCM.
        with patch("mviser.waveform.np.zeros", wraps=np.zeros) as zeros, \
             patch("mviser.waveform.np.concatenate", side_effect=AssertionError("PCM padding")):
            result = waveform_peaks(pcm, 3, logical_samples=10_000_000)
        np.testing.assert_array_equal(result, [[0, 0.5], [0, 0], [0, 0]])
        zeros.assert_called_once_with((3, 2), dtype=np.float32)


class GridTests(unittest.TestCase):
    def test_beats_and_measures(self):
        grid = beat_grid(Tempo(120, 10), 40, 400)  # 4 s, beat 0.5 s
        self.assertEqual(len(grid), 9)             # beats at 0..4 s inclusive
        self.assertEqual(grid[0], (0.0, True, 1))
        self.assertEqual(grid[1][:2], (50.0, False))
        self.assertEqual(grid[4], (200.0, True, 2))

    def test_offset_shifts_grid(self):
        grid = beat_grid(Tempo(120, 10, offset=0.25), 40, 400)
        self.assertEqual(grid[0], (25.0, True, 1))
        self.assertEqual(beat_grid(Tempo(120, 10), 0, 400), [])


class ControllerWaveformTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        make_click_wav(self.dir / "c.wav", 120, 2.0)
        raw = {"project": {"bpm": 120, "fps": 10, "resolution": [64, 36], "duration": 4},
               "audio": {"path": "c.wav"}, "chords": [{"at": 0, "chord": "C"}]}
        (self.dir / "p.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_waveform_aligned_to_project_length(self):
        c = PreviewController(self.dir / "p.yaml")
        with patch("mviser.waveform.np.concatenate", side_effect=AssertionError("PCM padding")):
            peaks = c.waveform(200)
        self.assertEqual(peaks.shape, (200, 2))
        self.assertGreater(np.abs(peaks[:100]).max(), 0.1)   # audio in the first 2 s
        self.assertFalse(peaks[110:].any())                   # padded silence afterwards
        self.assertIs(c.waveform(200), peaks)                 # cached
        self.assertEqual(len([g for g in c.grid(200) if g[1]]), 3)  # measures 1..3 (0 s, 2 s, 4 s)

    def test_no_audio(self):
        (self.dir / "c.wav").unlink()
        c = PreviewController(self.dir / "p.yaml")
        self.assertIsNone(c.waveform(200))


if __name__ == "__main__":
    unittest.main()
