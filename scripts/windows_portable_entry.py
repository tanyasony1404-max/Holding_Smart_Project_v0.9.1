"""Console entry point for the self-contained Windows SQLite package."""
from __future__ import annotations

import argparse
import os
import sys


def _provision_user(arguments: list[str]) -> int:
    from scripts.manage_users import main as provision_main
    sys.argv = [sys.argv[0], *arguments]
    return provision_main()


def main() -> int:
    if sys.argv[1:2] == ["--provision-user"]:
        return _provision_user(sys.argv[2:])

    parser = argparse.ArgumentParser(
        description="Holding Smart local Windows application (SQLite development mode)."
    )
    parser.add_argument("--host", default=os.getenv("HOLDING_SMART_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("HOLDING_SMART_PORT", "8000")))
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("The portable SQLite package only permits loopback access.")

    from app.main import app as application
    import uvicorn
    uvicorn.run(
        application,
        host=args.host,
        port=args.port,
        log_level="info",
        reload=False,
        workers=1,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
