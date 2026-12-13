# This file is part of pyrasite.
#
# pyrasite is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# pyrasite is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with pyrasite.  If not, see <http://www.gnu.org/licenses/>.
#
# Copyright (C) 2011-2013 Red Hat, Inc.

import os

import pytest

import pyrasite
from pyrasite.tests.utils import generate_program, run_program, stop_program


@pytest.fixture
def target(gdb_available):
    program = generate_program()
    p = run_program(program)
    try:
        yield p
    finally:
        stop_program(p)
        os.unlink(program)


@pytest.fixture
def ipc(target):
    ipc = pyrasite.PyrasiteIPC(target.pid)
    try:
        yield ipc
    finally:
        ipc.close()


def test_listen(ipc):
    ipc.listen()
    assert ipc.server_sock
    assert ipc.hostname
    assert ipc.port
    assert ipc.server_sock.getsockname()[1] == ipc.port


def test_create_payload(ipc):
    ipc.listen()
    ipc.hostname = "example.test"
    payload = ipc.create_payload()
    try:
        assert os.path.exists(payload)
        with open(payload) as code:
            source = code.read()
        compile(source, payload, "exec")
        assert "host = %r" % ipc.hostname in source
        assert "port = %d" % ipc.port in source
    finally:
        os.unlink(payload)


def test_create_payload_uses_connect_host(ipc):
    ipc.listen()
    ipc.connect_host = "target.example"
    payload = ipc.create_payload()
    try:
        with open(payload) as code:
            source = code.read()
        assert "host = 'target.example'" in source
    finally:
        os.unlink(payload)


def test_listen_uses_bind_host_and_port():
    ipc = pyrasite.PyrasiteIPC(12345, bind_host="127.0.0.1", port=0)
    try:
        ipc.listen()
        assert ipc.hostname == "127.0.0.1"
        assert ipc.port > 0
        assert ipc.server_sock.getsockname()[:2] == ("127.0.0.1", ipc.port)
    finally:
        ipc.close()


def test_connect(ipc):
    ipc.connect()
    assert ipc.sock
    assert ipc.address


def test_cmd(ipc):
    ipc.connect()
    assert ipc.cmd('print("mu")') == "mu\n"


def test_cmd_keeps_namespace(ipc):
    ipc.connect()
    ipc.cmd("pyrasite_test_value = 41")
    assert ipc.cmd("print(pyrasite_test_value + 1)") == "42\n"


def test_recv_returns_none_after_target_closes(ipc):
    ipc.connect()
    ipc.send("quit\n")
    assert ipc.recv() is None


def test_unreliable(ipc):
    ipc.reliable = False
    ipc.connect()
    out = ipc.cmd('print("mu")')
    assert out == "mu\n", out


def test_repr(ipc):
    assert repr(ipc)


def test_title(ipc):
    assert ipc.title


def test_inject_passes_gdb_options(ipc, monkeypatch):
    ipc.listen()
    calls = {}

    def fake_inject(pid, filename, **kwargs):
        calls["pid"] = pid
        calls["filename"] = filename
        calls.update(kwargs)

    monkeypatch.setattr(pyrasite, "inject", fake_inject)
    ipc.gdb_prefix = "cross-gdb-"
    ipc.verbose = True
    ipc.inject()

    assert calls["pid"] == ipc.pid
    assert calls["gdb_prefix"] == "cross-gdb-"
    assert calls["verbose"] is True
    assert calls["timeout"] == ipc.inject_timeout


def test_context_manager(target):
    with pyrasite.PyrasiteIPC(target.pid) as ipc:
        assert ipc.cmd('print("mu")') == "mu\n"

    # The context manager must close the connection.
    with pytest.raises(OSError):
        ipc.cmd('print("mu")')


def test_wait_timeout(target):
    ipc = pyrasite.PyrasiteIPC(target.pid, timeout=0.1)
    ipc.listen()
    try:
        with pytest.raises(RuntimeError, match=r"Timed out after 0\.1 seconds"):
            ipc.wait()
    finally:
        ipc.close()


def test_connect_closes_listener_on_failure(monkeypatch):
    ipc = pyrasite.PyrasiteIPC(12345)

    def fail():
        raise RuntimeError("injection failed")

    monkeypatch.setattr(ipc, "inject", fail)
    with pytest.raises(RuntimeError, match="injection failed"):
        ipc.connect()
    assert ipc.server_sock is None
    assert ipc.sock is None


def test_close_is_idempotent(ipc):
    ipc.listen()
    ipc.close()
    ipc.close()
    assert ipc.server_sock is None
    assert ipc.sock is None
