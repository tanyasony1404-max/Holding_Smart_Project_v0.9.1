from __future__ import annotations

import pytest
from app.malware_scan import MalwareDetected, MalwareScannerUnavailable, ScanResult
from scripts import smoke_clamav_live

def test_live_smoke_requires_mandatory_scanning(monkeypatch):
    monkeypatch.setattr(smoke_clamav_live, "scan_mode", lambda: "disabled")
    with pytest.raises(RuntimeError, match="required"):
        smoke_clamav_live.run_live_smoke()

def test_live_smoke_confirms_benign_verdict_and_eicar_detection(monkeypatch):
    monkeypatch.setattr(smoke_clamav_live, "scan_mode", lambda: "required")
    calls = []
    def fake_scan(data: bytes, *, filename: str):
        calls.append((data, filename))
        if data == smoke_clamav_live.EICAR_TEST_SIGNATURE:
            raise MalwareDetected("Eicar-Test-Signature")
        return ScanResult(status="clean")
    monkeypatch.setattr(smoke_clamav_live, "scan_bytes", fake_scan)
    assert smoke_clamav_live.run_live_smoke() == {
        "clean_sample": "OK",
        "eicar_test_signature": "DETECTED",
    }
    assert [name for _, name in calls] == ["holding-smart-clean-smoke", "holding-smart-eicar-smoke"]

def test_live_smoke_fails_when_eicar_is_not_detected(monkeypatch):
    monkeypatch.setattr(smoke_clamav_live, "scan_mode", lambda: "required")
    monkeypatch.setattr(smoke_clamav_live, "scan_bytes", lambda *args, **kwargs: ScanResult(status="clean"))
    with pytest.raises(RuntimeError, match="did not detect"):
        smoke_clamav_live.run_live_smoke()

def test_live_smoke_propagates_scanner_unavailable(monkeypatch):
    monkeypatch.setattr(smoke_clamav_live, "scan_mode", lambda: "required")
    def unavailable(*args, **kwargs):
        raise MalwareScannerUnavailable("test daemon unavailable")
    monkeypatch.setattr(smoke_clamav_live, "scan_bytes", unavailable)
    with pytest.raises(MalwareScannerUnavailable):
        smoke_clamav_live.run_live_smoke()
