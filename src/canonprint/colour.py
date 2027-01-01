"""Little CMS transforms. No implicit profile substitution on invalid input."""

import ctypes as c
from contextlib import ExitStack, contextmanager
from pathlib import Path

import numpy as np

cms = c.CDLL("liblcms2.so.2")
ptr, u = c.c_void_p, c.c_uint
RGB16 = (4 << 16) | (3 << 3) | 2
cms.cmsCreate_sRGBProfile.restype = ptr
cms.cmsOpenProfileFromMem.argtypes = [ptr, u]
cms.cmsOpenProfileFromMem.restype = ptr
cms.cmsCreateTransform.argtypes = [ptr, u, ptr, u, u, u]
cms.cmsCreateTransform.restype = ptr
cms.cmsDoTransform.argtypes = [ptr, ptr, ptr, u]
cms.cmsCloseProfile.argtypes = cms.cmsDeleteTransform.argtypes = [ptr]


@contextmanager
def transform(source, target, intent="relative", bpc=True):
    with ExitStack() as stack:

        def open_profile(profile):
            if isinstance(profile, str):
                profile = Path(profile).expanduser().read_bytes()
            p = (
                cms.cmsCreate_sRGBProfile()
                if profile is None
                else cms.cmsOpenProfileFromMem(profile, len(profile))
            )
            if not p:
                raise ValueError("Unable to open ICC profile")
            stack.callback(cms.cmsCloseProfile, p)
            return p

        idx = ["perceptual", "relative", "saturation", "absolute"].index(intent)
        t = cms.cmsCreateTransform(
            open_profile(source),
            RGB16,
            open_profile(target),
            RGB16,
            idx,
            0x2000 if bpc else 0,
        )
        if not t:
            raise ValueError("ICC conversion requires compatible RGB profiles")
        stack.callback(cms.cmsDeleteTransform, t)

        def apply(rgb):
            buf = np.ascontiguousarray(rgb, dtype=np.uint16)
            if buf.ndim != 3 or buf.shape[2] != 3:
                raise ValueError("Expected RGB pixels")
            out = np.empty_like(buf)
            cms.cmsDoTransform(t, buf.ctypes.data, out.ctypes.data, buf.size // 3)
            return out

        yield apply


cms.cmsGetProfileInfoASCII.argtypes = [ptr, u, c.c_char_p, c.c_char_p, ptr, u]
cms.cmsGetProfileInfoASCII.restype = u


def is_srgb(profile):
    """Recognise explicitly named sRGB inputs and the untagged default."""
    if profile is None:
        return True
    p = cms.cmsOpenProfileFromMem(profile, len(profile))
    if not p:
        raise ValueError("Unable to open ICC profile")
    try:
        name = c.create_string_buffer(256)
        cms.cmsGetProfileInfoASCII(p, 0, b"en", b"US", name, len(name))
        return name.value.lower() in (b"srgb", b"srgb built-in", b"srgb iec61966-2.1")
    finally:
        cms.cmsCloseProfile(p)
