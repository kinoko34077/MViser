"""Rows for the docked chord list (MViser#33), Tk-free."""

from __future__ import annotations

from bisect import bisect_right
from operator import itemgetter

from .project_data import CompiledProject
from .time_format import format_time


def chord_rows(project: CompiledProject, time_mode: str = "absolute") -> list[dict]:
    rows = []
    for e in project.tracks["chord"].events:
        if e.end_frame <= e.start_frame:
            continue
        a = e.payload["chord"].analysis
        rows.append({"frame": e.start_frame, "end": e.end_frame,
                     "time": format_time(e.start_frame, project.tempo, time_mode),
                     "display": e.payload["display"], "roman": a.get("roman", ""), "function": a.get("function", "")})
    return rows


def current_row(rows: list[dict], frame: int) -> int | None:
    """Find the active row in the ordered, non-overlapping chord_rows output."""
    i = bisect_right(rows, frame, key=itemgetter("frame")) - 1
    return i if i >= 0 and frame < rows[i]["end"] else None
