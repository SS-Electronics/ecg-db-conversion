"""Standard 12-lead paper ECG layouts.

A paper ECG arranges the 12 leads in a grid of cells, often with a full-width
rhythm strip underneath. A layout records the grid shape (rows x cols) and which
leads are printed as full-width rhythm strips.
"""

from __future__ import annotations

STANDARD_12_LEADS = [
    "I", "II", "III",
    "aVR", "aVL", "aVF",
    "V1", "V2", "V3",
    "V4", "V5", "V6",
]

# name -> {nrows, ncols, rhythm: [lead names printed full width]}
LAYOUTS: dict[str, dict] = {
    "4x3+rhythm": {"nrows": 3, "ncols": 4, "rhythm": ["II"]},
    "4x3": {"nrows": 3, "ncols": 4, "rhythm": []},
    "6x2": {"nrows": 6, "ncols": 2, "rhythm": []},
    "3x4": {"nrows": 3, "ncols": 4, "rhythm": []},
    "rhythm": {"nrows": 1, "ncols": 1, "rhythm": []},
}

LAYOUT_HINTS = ["auto", *LAYOUTS.keys()]
