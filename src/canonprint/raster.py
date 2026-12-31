"""Encode interleaved RGB16 strips into planar 12-bit SGRaster."""

import ctypes as c
from pathlib import Path

import numpy as np

START = b"\x1b%-12345X\x1b%0A\x1bE"
SETUP = b"\x1b$v8W\x02\x03\x02\x0c\x03\x0c\x04\x0c\x1b*t600R"
ORIGIN = b"\x1b*p0x0Y\x1b*r1A\x1b*b4M"
END = b"\x1b*rC\x1b$E"
EXIT = b"\x1b%-12345X"


def planes(strips):
    for strip in strips:
        rgb = ((strip.astype(np.uint32) * 4095 + 32767) // 65535).transpose(0, 2, 1)
        rows = np.empty((len(strip), 6, strip.shape[1]), np.uint8)
        rows[:, ::2] = 240 | (rgb >> 8)
        rows[:, 1::2] = rgb & 255
        yield from rows


def encode(rows, width):
    lib = Path(__file__).with_name("_sg.so")
    if not lib.exists():
        raise RuntimeError("Build the SGRaster encoder with make first")
    compress = c.CDLL(str(lib)).encode
    compress.argtypes = [c.c_void_p, c.c_void_p, c.c_int, c.c_void_p, c.c_int]
    buf = c.create_string_buffer(width * 2 + 2)
    prev = None
    data = bytearray(ORIGIN)
    yield START
    yield SETUP
    for row in rows:
        row = np.require(row, dtype=np.uint8, requirements="C")
        if row.shape != (6, width):
            raise ValueError("Incorrect plane dimensions")
        for k in range(6):
            offset = k * width
            n = compress(
                row.ctypes.data + offset,
                prev.ctypes.data + offset if prev is not None else None,
                width,
                buf,
                len(buf),
            )
            if n < 0:
                raise ValueError("Unsupported raster width")
            data.extend(b"\x1b*b%d%s" % (n, b"W" if k == 5 else b"V"))
            data.extend(buf[:n])
            if len(data) >= 65536:
                yield bytes(data[:65536])
                del data[:65536]
        prev = row
    data.extend(END)
    for pos in range(0, len(data), 65536):
        yield bytes(data[pos : pos + 65536])
    yield EXIT
