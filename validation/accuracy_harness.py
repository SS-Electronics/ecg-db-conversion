"""Measure digitization accuracy against ground-truth per-lead signals.

For each (image, csv) pair under --samples, digitize the image and compare each
recovered lead to the ground-truth column via Pearson correlation and RMSE (after
length-aligning by resampling ground truth to the recovered length). Prints a
table and exits non-zero if mean correlation is below the threshold.

Run after wiring in a real digitization backend to validate its accuracy. With
the default builtin (synthetic) backend the scores are meaningless by design.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ecg_db_conversion.digitize import digitize_image  # noqa: E402

LEADS = ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"]


def _load_truth(csv_path: Path) -> dict[str, np.ndarray]:
    import pandas as pd

    df = pd.read_csv(csv_path)
    return {lead: df[lead].to_numpy(dtype=float) for lead in LEADS if lead in df.columns}


def _resample(arr: np.ndarray, n: int) -> np.ndarray:
    arr = arr[np.isfinite(arr)]
    if arr.size < 2:
        return np.full(n, np.nan)
    return np.interp(np.linspace(0, 1, n), np.linspace(0, 1, arr.size), arr)


def _score(rec: np.ndarray, truth: np.ndarray) -> tuple[float, float]:
    n = min(rec.size, 400)
    a = _resample(rec, n)
    b = _resample(truth, n)
    mask = np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 3:
        return float("nan"), float("nan")
    a, b = a[mask], b[mask]
    if a.std() == 0 or b.std() == 0:
        return float("nan"), float(np.sqrt(np.mean((a - b) ** 2)))
    r = float(np.corrcoef(a, b)[0, 1])
    rmse = float(np.sqrt(np.mean((a - b) ** 2)))
    return r, rmse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="accuracy_harness")
    parser.add_argument("--samples", required=True, type=Path)
    parser.add_argument("--layout", default="auto")
    parser.add_argument("--target-fs", type=int, default=500)
    parser.add_argument("--min-correlation", type=float, default=0.90)
    args = parser.parse_args(argv)

    images = sorted(p for p in args.samples.glob("*") if p.suffix.lower() in {".png", ".jpg", ".jpeg"})
    if not images:
        print(f"no images found under {args.samples}", file=sys.stderr)
        return 2

    all_r: list[float] = []
    for img_path in images:
        csv_path = img_path.with_suffix(".csv")
        if not csv_path.exists():
            print(f"skip {img_path.name}: no ground-truth csv")
            continue
        result = digitize_image(
            cv.imread(str(img_path)),
            image_path=str(img_path),
            layout_hint=args.layout,
            target_fs=args.target_fs,
        )
        truth = _load_truth(csv_path)
        by_lead = {ls.lead: ls.samples_mV for ls in result.leads}
        print(f"\n== {img_path.name}  (backend={result.backend}, layout={result.layout}) ==")
        print(f"{'lead':>5} {'r':>8} {'rmse':>8}")
        for lead in LEADS:
            if lead not in truth or lead not in by_lead:
                continue
            r, rmse = _score(by_lead[lead], truth[lead])
            if not np.isnan(r):
                all_r.append(r)
            print(f"{lead:>5} {r:8.3f} {rmse:8.3f}")

    if not all_r:
        print("\nno comparable leads scored", file=sys.stderr)
        return 2
    mean_r = float(np.mean(all_r))
    print(f"\nMEAN correlation across {len(all_r)} leads: {mean_r:.3f} "
          f"(threshold {args.min_correlation})")
    if mean_r < args.min_correlation:
        print("FAIL: below threshold — do not trust this backend's output yet.")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
