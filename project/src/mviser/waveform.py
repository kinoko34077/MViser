"""Waveform peaks and beat grid for the timeline (MViser#18). Pure numpy / math."""

from __future__ import annotations

import numpy as np

from .timeline import BEATS_PER_MEASURE, Tempo


def waveform_peaks(pcm: np.ndarray, columns: int, *, logical_samples: int | None = None) -> np.ndarray:
    """(columns, 2) min/max peaks in -1..1, optionally cut or silently extended to logical_samples."""
    if columns <= 0:
        return np.zeros((0, 2), dtype=np.float32)
    if logical_samples is not None:
        if logical_samples < 0:
            raise ValueError("logical_samples must be nonnegative")
        pcm = pcm[:logical_samples]
    mono = pcm.mean(axis=1) if pcm.ndim == 2 else pcm
    out = np.zeros((columns, 2), dtype=np.float32)
    if mono.size == 0:
        return out
    length = mono.size if logical_samples is None else logical_samples
    edges = np.linspace(0, length, columns + 1).astype(int)
    for i in range(columns):
        end = max(edges[i + 1], edges[i] + 1)
        chunk = mono[edges[i]:end]
        if chunk.size:
            low, high = chunk.min(), chunk.max()
            if end > mono.size:
                # A partial column also contains silence, without allocating PCM for it.
                low, high = np.minimum(low, 0), np.maximum(high, 0)
            out[i] = (low, high)
    return np.clip(out, -1.0, 1.0)


def beat_grid(tempo: Tempo, total_frames: int, width: int) -> list[tuple[float, bool, int]]:
    """[(x, is_measure_start, measure_number)] for beats inside the timeline."""
    total_seconds = total_frames / tempo.fps
    if total_seconds <= 0 or width <= 0:
        return []
    lines = []
    beat = 0
    while True:
        t = tempo.offset + beat * tempo.beat_sec
        if t > total_seconds:
            break
        if t >= 0:
            measure = beat // BEATS_PER_MEASURE + 1
            lines.append((t / total_seconds * width, beat % BEATS_PER_MEASURE == 0, measure))
        beat += 1
    return lines
