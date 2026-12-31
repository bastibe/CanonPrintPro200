# SPDX-License-Identifier: GPL-2.0-or-later
"""Print and CHMP primitives adapted from canon-pro300-linux, src/canonpro300/ivec.py."""

from __future__ import annotations

import socket
import time
import uuid as uuidlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.sax.saxutils import escape

NS_IVEC = "http://www.canon.com/ns/cmd/2008/07/common/"
NS_VCN = "http://www.canon.com/ns/cmd/2008/07/canon/"
NS = {"ivec": NS_IVEC, "vcn": NS_VCN}

CHMP_PORT = 80
CHMP_CONTROL = "/canon/ij/command2/port1"
RAW_PORT = 9100

# Job ID Canon's driver uses for protocol-2 (IVEC) printers.
JOB_ID = "00000002"

XML_HEAD = '<?xml version="1.0" encoding="utf-8" ?>'


def _cmd(operation: str, servicetype: str, body: str, vcn: bool = True) -> bytes:
    ns = f' xmlns:ivec="{NS_IVEC}"'
    if vcn:
        ns += f' xmlns:vcn="{NS_VCN}"'
    return (
        f"{XML_HEAD}<cmd{ns}><ivec:contents><ivec:operation>{operation}</ivec:operation>"
        f'<ivec:param_set servicetype="{servicetype}">{body}</ivec:param_set>'
        f"</ivec:contents></cmd>"
    ).encode()


def _el(name: str, value) -> str:
    return f"<{name}>{escape(str(value))}</{name}>"


# ---------------------------------------------------------------------------
# Command builders (byte-for-byte the shapes Canon's library emits)
# ---------------------------------------------------------------------------


def start_job(
    job_description: str | None = None,
    servicetype: str = "print",
    job_id: str = JOB_ID,
    host_environment: str = "linux",
) -> bytes:
    """StartJob as CNCL_MakeCommand_StartJob3 builds it (variant with forcepmdetection)."""
    desc = job_description or str(uuidlib.uuid4())
    body = (
        _el("ivec:jobID", job_id)
        + _el("ivec:bidi", "0")
        + "<vcn:forcepmdetection>OFF</vcn:forcepmdetection>"
        + "<ivec:jobname/><ivec:username/><ivec:computername/>"
        + f"<ivec:job_description><![CDATA[{desc}]]></ivec:job_description>"
        + _el("vcn:host_environment", host_environment)
    )
    return _cmd("StartJob", servicetype, body)


def get_status(servicetype: str = "print") -> bytes:
    return _cmd("GetStatus", servicetype, "", vcn=False)


class ChmpError(RuntimeError):
    pass


class Chmp:
    """IVEC over HTTP: POST a command, then GET the response on the same connection."""

    def __init__(
        self,
        host: str,
        port: int = CHMP_PORT,
        path: str = CHMP_CONTROL,
        timeout: float = 15.0,
    ):
        self.host, self.port, self.path, self.timeout = host, port, path, timeout
        self.sock: socket.socket | None = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def connect(self):
        self.close()
        self.sock = socket.create_connection(
            (self.host, self.port), timeout=self.timeout
        )

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def _headers(self, method: str, length: int | None) -> bytes:
        h = [
            f"{method} {self.path} HTTP/1.1",
            f"Host: {self.host}",
            "X-CHMP-Version: 1.0.0",
            "Connection: Keep-Alive",
            f"X-CHMP-Timeout: {int(self.timeout)}",
        ]
        if length is not None:
            h += ["Content-Type: application/octet-stream", f"Content-Length: {length}"]
        return ("\r\n".join(h) + "\r\n\r\n").encode()

    def _read_response(self) -> tuple[int, bytes]:
        assert self.sock
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ChmpError("connection closed while reading headers")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        lines = head.decode("latin1").split("\r\n")
        code = int(lines[0].split()[1])
        hdrs = {
            k.strip().lower(): v.strip()
            for k, v in (l.split(":", 1) for l in lines[1:] if ":" in l)
        }
        if hdrs.get("transfer-encoding", "").lower() == "chunked":
            body = b""
            while True:
                while b"\r\n" not in rest:
                    rest += self._recv_more()
                size_line, rest = rest.split(b"\r\n", 1)
                size = int(size_line.split(b";")[0], 16)
                if size == 0:
                    break
                while len(rest) < size + 2:
                    rest += self._recv_more()
                body += rest[:size]
                rest = rest[size + 2 :]
            return code, body
        length = int(hdrs.get("content-length", "0") or 0)
        while len(rest) < length:
            rest += self._recv_more()
        return code, rest[:length]

    def _recv_more(self) -> bytes:
        assert self.sock
        d = self.sock.recv(65536)
        if not d:
            raise ChmpError("connection closed mid-body")
        return d

    def command(self, xml: bytes) -> Response:
        if not self.sock:
            self.connect()
        assert self.sock
        self.sock.sendall(self._headers("POST", len(xml)) + xml)
        code, _ = self._read_response()
        if code != 200:
            raise ChmpError(f"POST returned HTTP {code}")
        for _ in range(20):
            self.sock.sendall(self._headers("GET", None))
            code, body = self._read_response()
            if code == 200 and body:
                return Response.parse(body)
            time.sleep(0.25)
        raise ChmpError("no response from printer")


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@dataclass
class Response:
    operation: str
    servicetype: str
    response: str
    detail: str
    root: ET.Element
    raw: bytes

    @classmethod
    def parse(cls, raw: bytes) -> Response:
        text = raw[raw.find(b"<?xml") :] if b"<?xml" in raw else raw
        root = ET.fromstring(text)
        op = root.findtext("ivec:contents/ivec:operation", "", NS)
        ps = root.find("ivec:contents/ivec:param_set", NS)
        st = ps.get("servicetype", "") if ps is not None else ""
        return cls(
            op,
            st,
            root.findtext(".//ivec:response", "", NS),
            root.findtext(".//ivec:response_detail", "", NS) or "",
            root,
            raw,
        )

    @property
    def ok(self) -> bool:
        return self.response == "OK"

    def text(self, path: str, default: str = "") -> str:
        return self.root.findtext(".//" + path, default, NS)


@dataclass
class Ink:
    color: str
    model: str
    level: int
    icon: str


@dataclass
class Status:
    status: str
    detail: str
    support_code: str
    inks: list
    current_paper: dict
    jobs: list

    @classmethod
    def from_response(cls, r: Response) -> Status:
        inks = []
        for ink in r.root.iter(f"{{{NS_IVEC}}}ink"):
            inks.append(
                Ink(
                    ink.findtext("ivec:color", "", NS),
                    ink.findtext("ivec:model", "", NS),
                    int(ink.findtext("ivec:level", "-1", NS) or -1),
                    ink.findtext("ivec:icon", "", NS),
                )
            )
        paper = {}
        for tag in ("currentpapertype", "current_custom_papertype", "currentpapersize"):
            for el in r.root.iter(f"{{{NS_IVEC}}}{tag}"):
                paper.setdefault(el.get("physicalinputbin", "?"), {})[tag] = (
                    el.text or ""
                ).strip()
        jobs = []
        for ji in r.root.iter(f"{{{NS_IVEC}}}jobinfo"):
            jobs.append(
                {
                    _local(c.tag): (c.text or "").strip()
                    for c in ji.iter()
                    if c is not ji
                }
            )
        return cls(
            r.text("ivec:status"),
            r.text("ivec:status_detail"),
            r.text("ivec:current_support_code"),
            inks,
            paper,
            jobs,
        )
