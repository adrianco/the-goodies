"""
The macOS sips fallback in the room-walk image compressor (#102).

When Pillow is missing (or can't decode, e.g. HEIC without pillow-heif) the
compressor shells out to sips. These pin the two ways that path diverged from
the Pillow one: it must never upscale (sips -Z enlarges small images), and it
must return the same info keys, which the CLI reads.
"""

import importlib.util
import shutil
import struct
import sys
import zlib
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "darwin" or shutil.which("sips") is None,
    reason="sips fallback is macOS-only",
)

SCRIPT = Path(__file__).resolve().parents[1] / "domains/house/skills/scripts/image_compress.py"


def _load():
    spec = importlib.util.spec_from_file_location("image_compress", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _png(width: int, height: int) -> bytes:
    """A plain grey RGB PNG, built without Pillow."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    rows = b"".join(b"\x00" + b"\x80" * (width * 3) for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows))
            + chunk(b"IEND", b""))


def test_small_image_is_not_upscaled():
    ic = _load()
    _, info = ic._compress_with_sips(_png(300, 200))
    assert info["orig_dims"] == (300, 200)
    assert info["final_dims"] == (300, 200)


def test_large_image_is_bounded_and_fits_target():
    ic = _load()
    out, info = ic._compress_with_sips(_png(3000, 2000))
    assert max(info["final_dims"]) <= ic.MAX_DIMENSION
    assert len(out) <= ic.TARGET_MAX_BYTES


def test_info_has_the_keys_the_cli_reads():
    ic = _load()
    _, info = ic._compress_with_sips(_png(100, 100))
    for key in ("orig_size", "final_size", "orig_dims", "final_dims",
                "format_in", "format_out", "quality"):
        assert key in info
