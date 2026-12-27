"""Least-privilege polling worker for durable document-write reconciliation.

Provision a dedicated company membership with the document_reconciler role.
The worker only calls the tenant-scoped reconciliation API; it never deletes
encrypted document objects or accesses the database directly.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


class ReconcilerAPIError(RuntimeError):
    """Sanitized API/transport failure; never includes request secrets."""


class ReconcilerUnauthorized(ReconcilerAPIError):
    pass


def _validate_api_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("HOLDING_SMART_API_URL must be an absolute HTTP(S) URL.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("HOLDING_SMART_API_URL must not contain credentials, query, or fragment.")
    if parsed.scheme == "http" and parsed.hostname not in {
        "localhost", "127.0.0.1", "::1", "holding-smart"
    }:
        raise ValueError("Non-local reconciler API URLs must use HTTPS.")
    return value.strip().rstrip("/")


class DocumentReconcilerClient:
    def __init__(self, *, api_url: str, email: str, password: str,
                 company_id: str, limit: int = 20, timeout_seconds: int = 15) -> None:
        self.api_url = _validate_api_url(api_url)
        self.email = email.strip().lower()
        self.password = password
        self.company_id = company_id.strip()
        self.limit = int(limit)
        self.timeout_seconds = int(timeout_seconds)
        self._access_token: str | None = None
        if not self.email or not self.password or not self.company_id:
            raise ValueError("Reconciler email, password and company ID are required.")
        if not 1 <= self.limit <= 100:
            raise ValueError("Reconciler batch limit must be between 1 and 100.")
        if not 1 <= self.timeout_seconds <= 120:
            raise ValueError("HTTP timeout must be between 1 and 120 seconds.")

    def _post(self, path: str, payload: dict, token: str | None = None) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(self.api_url + path,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read()
        except HTTPError as exc:
            if exc.code == 401:
                raise ReconcilerUnauthorized("API authorization expired or was rejected.") from None
            raise ReconcilerAPIError(f"API request failed with HTTP {exc.code}.") from None
        except (URLError, TimeoutError, OSError):
            raise ReconcilerAPIError("API connection failed or timed out.") from None
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ReconcilerAPIError("API returned an invalid JSON response.") from None
        if not isinstance(decoded, dict):
            raise ReconcilerAPIError("API returned an unexpected response shape.")
        return decoded

    def _login(self) -> str:
        result = self._post("/api/auth/login",
            {"email": self.email, "password": self.password})
        token = result.get("access_token")
        if not isinstance(token, str) or not token:
            raise ReconcilerAPIError("API login response did not contain an access token.")
        self._access_token = token
        return token

    def reconcile_once(self) -> dict:
        token = self._access_token or self._login()
        company = quote(self.company_id, safe="")
        path = f"/api/companies/{company}/document-write-intents/reconcile?limit={self.limit}"
        try:
            return self._post(path, {}, token=token)
        except ReconcilerUnauthorized:
            token = self._login()
            return self._post(path, {}, token=token)


def _environment_client(limit: int) -> DocumentReconcilerClient:
    return DocumentReconcilerClient(
        api_url=os.getenv("HOLDING_SMART_API_URL", "http://holding-smart:8000"),
        email=os.getenv("HOLDING_SMART_RECONCILER_EMAIL", ""),
        password=os.getenv("HOLDING_SMART_RECONCILER_PASSWORD", ""),
        company_id=os.getenv("HOLDING_SMART_RECONCILER_COMPANY_ID", ""),
        limit=limit,
    )


def run_worker(client: DocumentReconcilerClient, *, once: bool, interval_seconds: int) -> int:
    while True:
        try:
            result = client.reconcile_once()
            summary = {
                "checked": int(result.get("checked", 0)),
                "counts": result.get("counts", {}),
                "automatic_deletion": result.get("automatic_deletion", False),
                "utc": datetime.now(timezone.utc).isoformat(),
            }
            logging.info("Document reconciliation cycle: %s", json.dumps(summary, sort_keys=True))
        except ReconcilerAPIError as exc:
            logging.error("Document reconciliation cycle failed: %s", exc)
            if once:
                return 1
        if once:
            return 0
        time.sleep(interval_seconds)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="run one batch and exit")
    parser.add_argument("--limit", type=int, default=int(os.getenv("HOLDING_SMART_RECONCILER_BATCH_LIMIT", "20")))
    parser.add_argument("--interval-seconds", type=int, default=int(os.getenv("HOLDING_SMART_RECONCILER_INTERVAL_SECONDS", "300")))
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=os.getenv("HOLDING_SMART_RECONCILER_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    if not 60 <= args.interval_seconds <= 3600:
        parser.error("--interval-seconds must be between 60 and 3600")
    try:
        client = _environment_client(args.limit)
        return run_worker(client, once=args.once, interval_seconds=args.interval_seconds)
    except (ValueError, TypeError):
        logging.error("Document reconciler configuration is invalid or incomplete.")
        return 2
    except KeyboardInterrupt:
        logging.info("Document reconciler stopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
