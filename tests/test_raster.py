import numpy as np

from canonprint.raster import encode, planes


def test_transfers():
    rgb = np.array([[[0, 32768, 65535]]] * 2, dtype=np.uint16)
    rows = list(planes([rgb]))
    assert rows[0].ravel().tolist() == [240, 0, 248, 0, 255, 255]
    stream = b"".join(encode(rows, 1))
    # Vertical one-sample runs are 011 followed by five zero bits.
    assert stream.count(b"\x1b*b1V\x60") == 5
    assert b"\x1b*b1W\x60" in stream
