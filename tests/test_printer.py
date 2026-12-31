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
