"""Local CLI: digitize a file straight to disk without the HTTP service.

Useful for one-off conversions, debugging the backend, and the validation
harness. The HTTP service is the production path; this shares the same pipeline.

    ecg-db-convert --input scan.png --out-dir /tmp/out --layout auto
    ecg-db-convert --input scan.pdf --out-dir /tmp/out
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import get_settings
from .digitize import digitize_file
from .output import write_preview, write_provenance, write_signal


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(prog="ecg-db-convert")
    parser.add_argument("--input", required=True, help="jpg/png/pdf ECG file")
    parser.add_argument("--out-dir", required=True, help="output directory")
    parser.add_argument("--layout", default=settings.default_layout)
    parser.add_argument("--sweep-mm-s", type=float, default=settings.default_sweep_mm_s)
    parser.add_argument("--gain-mm-mV", type=float, default=settings.default_gain_mm_mv)
    parser.add_argument("--target-fs", type=int, default=settings.target_sampling_rate_hz)
    parser.add_argument("--ocr", action="store_true")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    results = digitize_file(
        args.input,
        pages_dir=out_dir / "pages",
        layout_hint=args.layout,
        sweep_mm_s=args.sweep_mm_s,
        gain_mm_mV=args.gain_mm_mV,
        target_fs=args.target_fs,
        ocr=args.ocr,
    )

    summary_pages = []
    for i, result in enumerate(results):
        page_dir = out_dir / f"page-{i:02d}"
        page_dir.mkdir(parents=True, exist_ok=True)
        result.warnings.extend(write_signal(result, page_dir / "ecg.parquet"))
        write_preview(result, page_dir / "preview.json")
        prov = write_provenance(
            result,
            page_dir / "provenance.json",
            autoaccept_confidence=settings.autoaccept_confidence,
            original_filename=Path(args.input).name,
            page_index=i,
        )
        summary_pages.append(
            {
                "page_index": i,
                "backend": result.backend,
                "layout": result.layout,
                "mean_confidence": round(result.mean_confidence, 4),
                "auto_accepted": prov["auto_accepted"],
                "low_confidence_leads": prov["low_confidence_leads"],
                "out_dir": str(page_dir),
            }
        )

    json.dump({"input": args.input, "pages": summary_pages}, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
