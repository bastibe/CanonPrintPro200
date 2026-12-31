import socket
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest

from canonprint.ivec import _cmd, _el
from canonprint.model import Layout, Paper
from canonprint.printer import check, ready, send


def test_local_printer():
    with socket.create_server(("127.0.0.1", 0)) as server, ThreadPoolExecutor() as pool:
        server.settimeout(5)
        addr = server.getsockname()

        def fake():
            conn, _ = server.accept()
            with conn, conn.makefile("rb") as f:
                for method in (b"POST", b"GET"):
                    assert f.readline().startswith(method)
                    headers = dict(
                        line.strip().split(b": ", 1)
                        for line in iter(f.readline, b"\r\n")
                    )
                    body = f.read(int(headers.get(b"Content-Length", 0)))
                    if method == b"POST":
                        assert b"GetStatus" in body
                    data = (
                        b""
                        if body
                        else _cmd(
                            "GetStatusResponse",
                            "print",
                            _el("ivec:response", "OK") + _el("ivec:status", "idle"),
                        )
                    )
                    conn.sendall(
                        b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(data)
                        + data
                    )
            conn, _ = server.accept()
            with conn:
                return conn.makefile("rb").read()

        task = pool.submit(fake)
        st = check(*addr)
        ready(st, Paper(), Layout())
        data = b"test" * 40000
        send(addr[0], BytesIO(data), addr[1])
        assert task.result() == data
        st.current_paper = {"inputbin_p1": {"currentpapersize": "A4"}}
        with pytest.raises(RuntimeError):
            ready(st, Paper(), Layout())
        st.status = "processing"
        with pytest.raises(RuntimeError):
            ready(st, Paper(), Layout())


def test_complete_offline_submission(tmp_path, monkeypatch):
    """Route both control exchanges and the whole rendered page to loopback."""
    import pyvips as v

    from canonprint import printer
    from canonprint.ivec import Chmp

    path = tmp_path / "photo.png"
    v.Image.black(90, 60, bands=3).copy(interpretation="srgb").write_to_file(str(path))
    with socket.create_server(("127.0.0.1", 0)) as server, ThreadPoolExecutor() as pool:
        server.settimeout(4)
        host, port = server.getsockname()

        def fake():
            for op, name, value in [
                ("GetStatus", "status", "idle"),
                ("GetCapability", "support_data_format", "SGRaster"),
            ]:
                conn, _ = server.accept()
                with conn, conn.makefile("rb") as f:
                    conn.settimeout(4)
                    assert f.readline().startswith(b"POST")
                    headers = dict(
                        line.strip().split(b": ", 1)
                        for line in iter(f.readline, b"\r\n")
                    )
                    body = f.read(int(headers[b"Content-Length"]))
                    assert op.encode() in body
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
                    assert f.readline().startswith(b"GET")
                    while f.readline() not in (b"", b"\r\n"):
                        pass
                    reply = _cmd(
                        op + "Response",
                        "print",
                        _el("ivec:response", "OK") + _el("ivec:" + name, value),
                    )
                    conn.sendall(
                        b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(reply)
                        + reply
                    )
            conn, _ = server.accept()
            with conn:
                conn.settimeout(4)
                return conn.makefile("rb").read()

        monkeypatch.setattr(
            printer, "Chmp", lambda addr, *args, **kw: Chmp(host, port, **kw)
        )
        monkeypatch.setattr(printer, "send", lambda addr, file: send(host, file, port))
        task = pool.submit(fake)
        progress = []
        printer.print_one(host, path, Paper(mode="Printer"), Layout(), progress.append)
        data = task.result()
        assert progress[-1] == 101
        assert data.count(b"<ivec:operation>StartJob") == 1
        assert data.count(b"<ivec:operation>EndJob") == 1
        assert b"<ivec:borderlessprint>OFF" in data
        assert data.endswith(b"</cmd>\0")
