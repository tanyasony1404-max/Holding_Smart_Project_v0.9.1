from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

import pytest

from scripts import windows_portable_entry


class _FakeSocket:
    def __init__(self, port: int) -> None:
        self._port = port
        self.closed = False

    def getsockname(self):
        return ("127.0.0.1", self._port)

    def close(self) -> None:
        self.closed = True


def _install_fake_runtime(monkeypatch, *, assigned_port: int = 49173, single_socket: bool = False):
    observed = {}
    fake_socket = _FakeSocket(assigned_port)

    class FakeConfig:
        def __init__(self, app, **kwargs) -> None:
            observed["app"] = app
            observed["config"] = kwargs

        def bind_socket(self):
            observed["bound"] = True
            return fake_socket if single_socket else [fake_socket]

    class FakeServer:
        def __init__(self, config) -> None:
            observed["server_config"] = config

        def run(self, *, sockets) -> None:
            observed["run_sockets"] = sockets

    fake_uvicorn = SimpleNamespace(Config=FakeConfig, Server=FakeServer)
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
    app_module = ModuleType("app.main")
    app_module.app = object()
    monkeypatch.setitem(sys.modules, "app.main", app_module)
    return observed, fake_socket


def test_main_uses_os_assigned_port_and_reports_real_local_urls(monkeypatch, capsys):
    observed, fake_socket = _install_fake_runtime(monkeypatch, assigned_port=49173)
    monkeypatch.setattr(sys, "argv", ["holding-smart", "--host", "127.0.0.1", "--port", "0"])

    assert windows_portable_entry.main() == 0

    assert observed["config"]["port"] == 0
    assert observed["bound"] is True
    assert observed["run_sockets"] == [fake_socket]
    output = capsys.readouterr().out
    assert "Dashboard: http://127.0.0.1:49173/" in output
    assert "API docs:  http://127.0.0.1:49173/docs" in output
    assert fake_socket.closed is True


def test_main_defaults_to_automatic_port_when_environment_is_unset(monkeypatch):
    observed, _ = _install_fake_runtime(monkeypatch)
    monkeypatch.delenv("HOLDING_SMART_PORT", raising=False)
    monkeypatch.setattr(sys, "argv", ["holding-smart"])

    assert windows_portable_entry.main() == 0
    assert observed["config"]["port"] == 0


def test_main_rejects_non_loopback_host_before_starting(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["holding-smart", "--host", "0.0.0.0"])
    with pytest.raises(SystemExit) as exc:
        windows_portable_entry.main()
    assert exc.value.code == 2


def test_main_rejects_port_outside_tcp_range(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["holding-smart", "--port", "65536"])
    with pytest.raises(SystemExit) as exc:
        windows_portable_entry.main()
    assert exc.value.code == 2


def test_main_accepts_uvicorn_single_socket_return_on_windows(monkeypatch, capsys):
    observed, fake_socket = _install_fake_runtime(
        monkeypatch, assigned_port=52153, single_socket=True
    )
    monkeypatch.setattr(sys, "argv", ["holding-smart", "--host", "127.0.0.1", "--port", "0"])

    assert windows_portable_entry.main() == 0

    assert observed["config"]["port"] == 0
    assert observed["bound"] is True
    assert observed["run_sockets"] == [fake_socket]
    output = capsys.readouterr().out
    assert "Dashboard: http://127.0.0.1:52153/" in output
    assert "API docs:  http://127.0.0.1:52153/docs" in output
    assert fake_socket.closed is True
