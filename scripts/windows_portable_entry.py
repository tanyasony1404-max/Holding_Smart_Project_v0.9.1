"""Console entry point for the self-contained Windows SQLite package."""
from __future__ import annotations

import argparse
import os
import sys


def _provision_user(arguments: list[str]) -> int:
    from scripts.manage_users import main as provision_main
    sys.argv = [sys.argv[0], *arguments]
    return provision_main()


def _serve(application: object, host: str, port: int) -> None:
    """Bind once, report the actual address, and serve on that same socket.

    A port value of 0 delegates free-port selection to the operating system.
    Passing the bound socket to Uvicorn avoids a check-then-bind race.
    """
    import uvicorn

    config = uvicorn.Config(
        application,
        host=host,
        port=port,
        log_level="info",
        reload=False,
        workers=1,
    )
    server = uvicorn.Server(config)
    bound_sockets = config.bind_socket()
    # Uvicorn returns one socket on Windows and a list on some POSIX paths.
    # Normalize both forms before reading the actual port or calling Server.run.
    if hasattr(bound_sockets, "getsockname") and hasattr(bound_sockets, "close"):
        sockets = [bound_sockets]
    else:
        sockets = list(bound_sockets or [])
    try:
        if not sockets:
            raise RuntimeError("Uvicorn did not provide a listening socket.")
        actual_port = int(sockets[0].getsockname()[1])
        url_host = f"[{host}]" if ":" in host else ("127.0.0.1" if host == "localhost" else host)
        print(f"Dashboard: http://{url_host}:{actual_port}/", flush=True)
        print(f"API docs:  http://{url_host}:{actual_port}/docs", flush=True)
        server.run(sockets=sockets)
    finally:
        for sock in sockets:
            try:
                sock.close()
            except OSError:
                pass


def main() -> int:
    if sys.argv[1:2] == ["--provision-user"]:
        return _provision_user(sys.argv[2:])

    parser = argparse.ArgumentParser(
        description="Holding Smart local Windows application (SQLite development mode)."
    )
    parser.add_argument("--host", default=os.getenv("HOLDING_SMART_HOST", "127.0.0.1"))
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("HOLDING_SMART_PORT", "0")),
        help="TCP port; 0 asks the operating system to choose an available local port.",
    )
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("The portable SQLite package only permits loopback access.")
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535; use 0 for automatic selection.")

    from app.main import app as application
    _serve(application, args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
