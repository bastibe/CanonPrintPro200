"""Explicit network actions only. Never retry a partially sent job."""

import re
import socket
import subprocess
from tempfile import TemporaryFile
from urllib.parse import urlsplit

from .ivec import CHMP_PORT, RAW_PORT, Chmp, Status, _cmd, get_status
from .job import write
from .model import MEDIA, SIZES


def discover():
    result = subprocess.run(
        ["ippfind", "-T", "3", "--name", "PRO-200", "--print"],
        capture_output=True,
        timeout=8,
        text=True,
        check=False,
    )
    return sorted(
        {
            urlsplit(uri).hostname
            for uri in result.stdout.split()
            if urlsplit(uri).hostname
        }
    )


def check(host, port=CHMP_PORT):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", host):
        raise ValueError("Enter an IPv4 address or host name")
    with Chmp(host, port, timeout=6) as connection:
        reply = connection.command(get_status())
        if not reply.ok:
            raise RuntimeError("Printer status unavailable")
        return Status.from_response(reply)


def ready(st):
    if st.status != "idle" or any(st.jobs):
        raise RuntimeError(f"Printer is {st.status} {st.detail} {st.support_code}")


def registration_note(st, p, l):
    if not st:
        return ""
    tray = st.current_paper.get(
        "inputbin_p1" if p.feed == "AUTO" else "inputbin_p2", {}
    )
    size = tray.get("currentpapersize")
    medium = tray.get("current_custom_papertype")
    notes = []
    if size and size != SIZES[l.size]["tag"]:
        label = next((k for k, m in SIZES.items() if m["tag"] == size), size)
        notes.append(f"Size • registered {label}, selected {l.size}")
    if medium and medium != MEDIA[p.media]["uuid"]:
        label = next(
            (k for k, m in MEDIA.items() if m["uuid"] == medium), "other paper"
        )
        notes.append(f"Paper • registered {label}, selected {p.media}")
    return "\n".join(notes)


def send(host, file, port=RAW_PORT):
    file.seek(0)
    with socket.create_connection((host, port), timeout=10) as sock:
        sock.settimeout(60)
        try:
            while chunk := file.read(65536):
                sock.sendall(chunk)
        except OSError as e:
            raise RuntimeError(
                "Transmission interrupted. Some data may have reached the printer. Check it before retrying."
            ) from e


def print_one(host, path, paper, layout, progress):
    with TemporaryFile() as f:
        write(f, path, paper, layout, progress)
        ready(check(host))
        with Chmp(host, timeout=6) as connection:
            cap = connection.command(_cmd("GetCapability", "print", "", False))
            if not cap.ok or "SGRaster" not in cap.text(
                "ivec:support_data_format"
            ).split(","):
                raise RuntimeError("Printer did not advertise SGRaster")
        progress(101)
        send(host, f)
    return "Sent one sheet. Check the printer for completion."
