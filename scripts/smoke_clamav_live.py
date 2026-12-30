"""Run a real ClamD clean/EICAR smoke test without writing files."""
from __future__ import annotations
import json
import sys
from app.malware_scan import MalwareDetected, MalwareScannerUnavailable, scan_bytes, scan_mode

CLEAN_SAMPLE = b"holding-smart clamd live verification sample"
EICAR_TEST_SIGNATURE = (
    b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-"
    b"ANTIVIRUS-TEST-FILE!$H+H*"
)

def run_live_smoke() -> dict[str, str]:
    if scan_mode() != "required":
        raise RuntimeError("ClamAV smoke requires HOLDING_SMART_MALWARE_SCAN_MODE=required")
    clean = scan_bytes(CLEAN_SAMPLE, filename="holding-smart-clean-smoke")
    if clean.status != "clean":
        raise RuntimeError("ClamAV did not return a clean verdict for the benign sample")
    try:
        scan_bytes(EICAR_TEST_SIGNATURE, filename="holding-smart-eicar-smoke")
    except MalwareDetected:
        return {"clean_sample": "OK", "eicar_test_signature": "DETECTED"}
    raise RuntimeError("ClamAV did not detect the EICAR test signature")

def main() -> int:
    try:
        result = run_live_smoke()
    except (MalwareScannerUnavailable, RuntimeError) as exc:
        print("ClamAV live smoke FAILED: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
