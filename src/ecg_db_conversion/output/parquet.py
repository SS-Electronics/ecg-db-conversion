"""Write per-lead signals as columnar Parquet (portal ingest contract).

One column per lead, float32 millivolts, ragged leads NaN-padded to a common
length. Schema metadata carries sampling rate, source tag and digitizer backend
so the portal's loader can read it without a side-car. Falls back to CSV when
pyarrow is unavailable.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ..digitize.result import DigitizationResult


def write_signal(result: DigitizationResult, parquet_out: str | Path) -> list[str]:
    """Write the per-lead signal file. Returns any warnings (e.g. CSV fallback)."""
    parquet_out = Path(parquet_out)
    parquet_out.parent.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []

    max_len = max((ls.samples_mV.shape[0] for ls in result.leads), default=0)
    columns: dict[str, np.ndarray] = {}
    for ls in result.leads:
        arr = ls.samples_mV.astype(np.float32)
        if arr.shape[0] < max_len:
            arr = np.pad(arr, (0, max_len - arr.shape[0]), constant_values=np.nan)
        columns[ls.lead] = arr

    try:
        import pyarrow as pa
        import pyarrow.parquet as pq

        table = pa.table({k: pa.array(v) for k, v in columns.items()})
        table = table.replace_schema_metadata(
            {
                "sampling_rate_hz": str(result.calibration.sampling_rate_hz),
                "source": "paper-ecg",
                "digitizer_backend": result.backend,
                "digitizer_version": result.backend_version,
                "layout": result.layout,
            }
        )
        pq.write_table(table, str(parquet_out))
    except Exception as exc:  # pyarrow missing or write failed -> CSV fallback
        csv_out = parquet_out.with_suffix(".csv")
        header = ",".join(columns.keys())
        rows = (
            np.column_stack([columns[k] for k in columns])
            if columns
            else np.empty((0, 0))
        )
        np.savetxt(csv_out, rows, delimiter=",", header=header, comments="", fmt="%.6f")
        warnings.append(f"parquet unavailable ({exc}); wrote CSV fallback {csv_out.name}")
    return warnings
