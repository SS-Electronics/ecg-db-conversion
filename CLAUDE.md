# CLAUDE.md — ecg-db-conversion

Standalone FastAPI microservice: paper / PDF / image ECG → per-lead signal
dataset. CLI + HTTP API + SQLite job queue + Parquet/preview/provenance output,
around a **pluggable digitization backend**. BSD-3 (SS Electronics), publishable
on its own. Consumed by the Praanyx ECG portal.

## Architecture

| Path | Role |
|---|---|
| `src/ecg_db_conversion/api/` | FastAPI app, routes, schemas. `app.py` lifespan starts the workers. |
| `src/ecg_db_conversion/jobs/` | SQLite store (atomic claim), async worker, webhook, models. |
| `src/ecg_db_conversion/digitize/pipeline.py` | Orchestrator: image/PDF → `DigitizationResult`(s). Backend swap point. |
| `src/ecg_db_conversion/digitize/builtin_backend.py` | Default backend — **synthetic placeholder**. |
| `src/ecg_db_conversion/digitize/{layout_detect,calibration,confidence,ocr,pdf}.py` | Layout auto-detect, grid scale, per-lead confidence, OCR, PDF split. |
| `src/ecg_db_conversion/digitize/result.py` | `LeadSignal` / `GridCalibration` / `DigitizationResult`. |
| `src/ecg_db_conversion/output/` | Parquet + preview + provenance writers (portal contract). |
| `src/ecg_db_conversion/cli.py` | `ecg-db-convert` — same pipeline, no server. |
| `validation/accuracy_harness.py` | Per-lead Pearson r / RMSE vs ground truth; gates backend trust. |

## Invariants

- **Builtin backend is synthetic.** Tag `backend="builtin"`; never present its
  output as a real digitization. Validate any real backend before clinical/dataset use.
- **Output contract is fixed.** Per-lead Parquet (float32 mV, one col/lead, schema
  meta `sampling_rate_hz`/`source=paper-ecg`/`digitizer_backend`) + preview JSON +
  provenance. Changing it breaks the portal's ingest.
- **Confidence gate:** leads below `ECG_AUTOACCEPT_CONFIDENCE` (0.85) are flagged,
  never auto-approved. Originals are never modified.
- **No third-party CV vendored.** All digitization code is original SS Electronics.

## Add a real backend

Implement `digitize_<name>(image_bgr, *, layout_name, target_fs, sweep_mm_s,
gain_mm_mV, px_per_mm, px_detected, image_path) -> DigitizationResult` (see
`digitize_builtin`), tag the result, and swap the call in `pipeline.digitize_image`.
Everything downstream is unchanged.

## Run / test

```bash
python -m virtualenv .venv && . .venv/bin/activate
pip install -e ".[dev,ocr]"
PYTHONPATH= pytest          # clear PYTHONPATH if a ROS install leaks pytest plugins
PYTHONPATH= ruff check src/ tests/ validation/
uvicorn ecg_db_conversion.api.app:app --reload --port 8800
```

`python3.12-venv` is not installed on this host — use `python -m virtualenv`.

## Conventions

- Python 3.10+; ruff (line length 100); type hints; module docstrings explain the
  *why*. Match the surrounding style.
- Config via `ECG_*` env vars in `config.py` (pydantic-settings). Add new knobs there.
- After code changes: run `/build-and-fix` then `/update-context` (see global CLAUDE.md).
