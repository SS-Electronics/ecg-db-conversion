"""Pipeline + output tests (offline, stub backend)."""

from __future__ import annotations

import cv2 as cv
import numpy as np

from ecg_db_conversion.digitize import digitize_file, digitize_image
from ecg_db_conversion.digitize.layout_detect import detect_layout
from ecg_db_conversion.output import build_preview, build_provenance, write_signal


def test_digitize_image_returns_12_leads(clean_scan):
    img = cv.imread(str(clean_scan))
    result = digitize_image(img, image_path=str(clean_scan), layout_hint="4x3+rhythm", target_fs=200)

    assert len(result.leads) == 12
    assert {ls.lead for ls in result.leads} >= {"I", "II", "V1", "V6"}
    assert result.backend == "builtin"
    assert result.calibration.sampling_rate_hz == 200.0
    for ls in result.leads:
        assert 0.0 <= ls.confidence <= 1.0
        assert ls.samples_mV.ndim == 1


def test_rhythm_lead_is_full_length(clean_scan):
    img = cv.imread(str(clean_scan))
    result = digitize_image(img, image_path=str(clean_scan), layout_hint="4x3+rhythm", target_fs=200)
    by_lead = {ls.lead: ls for ls in result.leads}
    # II is the full 10 s rhythm strip; a grid lead spans 2.5 s -> 4x more samples on II
    assert by_lead["II"].samples_mV.shape[0] > by_lead["V1"].samples_mV.shape[0]


def test_layout_autodetect_runs(clean_scan):
    img = cv.imread(str(clean_scan))
    name, conf = detect_layout(img)
    assert name in {"4x3+rhythm", "4x3", "6x2", "3x4", "rhythm"}
    assert 0.0 <= conf <= 1.0


def test_digitize_file_single_image(clean_scan):
    results = digitize_file(str(clean_scan), layout_hint="auto", target_fs=200)
    assert len(results) == 1
    assert results[0].layout in {"4x3+rhythm", "4x3", "6x2", "3x4", "rhythm"}


def test_write_parquet_roundtrip(clean_scan, tmp_path):
    img = cv.imread(str(clean_scan))
    result = digitize_image(img, image_path=str(clean_scan), layout_hint="4x3", target_fs=200)
    out = tmp_path / "ecg.parquet"
    warnings = write_signal(result, out)

    if out.exists():
        import pyarrow.parquet as pq

        table = pq.read_table(out)
        assert set(table.column_names) >= {"I", "II", "V6"}
        meta = {k.decode(): v.decode() for k, v in table.schema.metadata.items()}
        assert meta["source"] == "paper-ecg"
        assert meta["digitizer_backend"] == "builtin"
        assert float(meta["sampling_rate_hz"]) == 200.0
    else:
        assert any("CSV fallback" in w for w in warnings)


def test_preview_and_provenance(clean_scan):
    img = cv.imread(str(clean_scan))
    result = digitize_image(img, image_path=str(clean_scan), layout_hint="4x3+rhythm", target_fs=200)

    preview = build_preview(result, max_samples=100)
    assert len(preview["leads"]) == 12
    assert all(lead["n_samples"] >= 0 for lead in preview["leads"])

    prov = build_provenance(result, autoaccept_confidence=0.85, original_filename="x.png", page_index=0)
    assert prov["source"] == "paper-ecg"
    assert prov["backend"] == "builtin"
    assert isinstance(prov["low_confidence_leads"], list)
    assert "auto_accepted" in prov


def test_confidence_gate_flags_low_leads():
    from ecg_db_conversion.digitize.confidence import lead_confidence

    flat = np.zeros(500, dtype=np.float32)
    assert lead_confidence(flat, expected_len=500) < 0.85
    empty = np.full(10, np.nan, dtype=np.float32)
    assert lead_confidence(empty, expected_len=500) == 0.0
