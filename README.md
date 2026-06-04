# ecg-db-conversion

Convert paper / PDF / image ECGs (jpg, png, pdf) into per-lead signal datasets,
served as an async HTTP microservice. Built for the Praanyx ECG portal but
standalone and publishable: any consumer POSTs a scan and gets back
millivolt-calibrated, per-lead Parquet + a review preview + an audit trail.

The service is a clean scaffold — CLI + HTTP API + job queue + output contract —
around a **pluggable digitization backend**. It ships with a self-contained
`builtin` backend so the whole system runs out of the box; drop in a real
backend (CV or ML model) without touching the API.

> ⚠ **The builtin backend is a synthetic placeholder.** It produces a plausible
> per-lead trace seeded from the image, tagged `backend="builtin"` with a warning
> everywhere, so the pipeline, jobs, preview and ingest are runnable and testable.
> It does **not** read the real signal off the page. Wire in a real backend and
> validate it (see [`validation/`](validation/README.md)) before any clinical or
> dataset use.

---

## How it works

```
POST /digitize  (multipart: jpg|png|pdf + params, optional webhook_url)
   │  validate + size-cap, store original, create job in SQLite (queued)
   ▼  202 { job_id, poll_url }
background worker (ECG_WORKER_CONCURRENCY loops, backend runs off the event loop)
   │  PDF -> per-page PNG (poppler)
   │  per page: layout auto-detect -> backend digitize -> per-lead confidence
   │            -> grid calibration -> optional OCR metadata
   │  write  ecg.parquet + preview.json + provenance.json  per page
   │  mark job done
   ▼  POST webhook_url { job_id, status, pages:[{urls...}], summary }
GET /jobs/{id}                      -> status + per-page results
GET /jobs/{id}/pages/{n}/signal     -> Parquet (or CSV fallback)
GET /jobs/{id}/pages/{n}/preview    -> downsampled per-lead JSON
GET /jobs/{id}/pages/{n}/provenance -> audit record
GET /jobs/{id}/original             -> the uploaded file
```

## Output contract

Matches the Praanyx portal's paper-ECG ingest, so it is drop-in:

- **`ecg.parquet`** — one column per lead (`I`,`II`,…,`V6`), `float32` mV, ragged
  leads NaN-padded. Schema metadata: `sampling_rate_hz`, `source=paper-ecg`,
  `digitizer_backend`, `digitizer_version`, `layout`. CSV fallback if pyarrow is
  missing.
- **`preview.json`** — per-lead downsampled mV + confidence + bbox for the
  reviewer overlay.
- **`provenance.json`** — backend/version, calibration, per-lead confidence,
  `auto_accepted`, `low_confidence_leads`, OCR metadata, warnings.

The rhythm lead (II in `4x3+rhythm`) is full 10 s; grid leads span their cell
duration (2.5 s for a 4-column layout), resampled to `target_fs` (default 500 Hz).

## The backend interface

`pipeline.digitize_image()` calls a backend that takes a decoded BGR page and
returns a `DigitizationResult` (per-lead `LeadSignal` arrays + `GridCalibration`).
The shipped `builtin_backend.digitize_builtin` is the reference signature. To add
a real backend:

1. Implement `digitize_<name>(image_bgr, *, layout_name, target_fs, sweep_mm_s,
   gain_mm_mV, px_per_mm, px_detected, image_path) -> DigitizationResult`.
2. Tag results with your `backend`/`backend_version`.
3. Swap the call in `src/ecg_db_conversion/digitize/pipeline.py`.

Everything downstream (confidence gate, calibration, Parquet/preview/provenance,
jobs, API) stays unchanged.

## Run locally

```bash
python -m virtualenv .venv && . .venv/bin/activate   # or python -m venv .venv
pip install -e ".[dev,ocr]"

# Service:
uvicorn ecg_db_conversion.api.app:app --reload --port 8800
curl -F file=@scan.png -F layout=auto http://localhost:8800/digitize

# One-off CLI (same pipeline, no server):
ecg-db-convert --input scan.png --out-dir /tmp/out --layout auto
ecg-db-convert --input scan.pdf --out-dir /tmp/out
```

## Run with Docker

```bash
docker compose up --build           # exposes :8800, persists to a named volume
```

The image installs `poppler-utils` (PDF) and `tesseract-ocr` (optional OCR).

## Configuration

All via `ECG_*` env vars (see [`.env.example`](.env.example)). Key ones:

| Var | Default | Purpose |
|---|---|---|
| `ECG_WORKER_CONCURRENCY` | `1` | Parallel jobs. Keep at 1 on a shared 1-vCPU box. |
| `ECG_DEFAULT_LAYOUT` | `auto` | `auto`,`4x3+rhythm`,`4x3`,`6x2`,`3x4`,`rhythm` |
| `ECG_TARGET_SAMPLING_RATE_HZ` | `500` | Output sample rate. |
| `ECG_AUTOACCEPT_CONFIDENCE` | `0.85` | Leads below this are flagged, never auto-approved. |
| `ECG_OCR_ENABLED` | `false` | Run Tesseract metadata extraction. |
| `ECG_API_KEYS` | _(empty)_ | If set, callers must send `X-API-Key`. Empty = no auth (private network). |
| `ECG_MAX_UPLOAD_MB` | `25` | Upload size cap. |

## Tests

```bash
pip install -e ".[dev]"
pytest        # offline; uses the builtin synthetic backend
```

> Dev note: if a ROS install leaks onto `PYTHONPATH` and breaks pytest plugin
> autoload, run `PYTHONPATH= pytest`.

## Layout reference

| Layout | Grid | Rhythm strip |
|---|---|---|
| `4x3+rhythm` | 3 rows × 4 cols | II (full width) — most common clinical printout |
| `4x3` | 3 rows × 4 cols | none |
| `6x2` | 6 rows × 2 cols | none |
| `3x4` | 3 rows × 4 cols | none |
| `rhythm` | single strip | — |
| `auto` | detected from the page | reported back in the result |

## License

BSD 3-Clause — SS Electronics. See [`LICENSE`](LICENSE).
