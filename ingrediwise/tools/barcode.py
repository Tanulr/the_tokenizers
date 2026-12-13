"""Decode a UPC/EAN barcode from a photo with pyzbar (needs the zbar library: brew install zbar)."""
from __future__ import annotations

import io

from PIL import Image, ImageOps

_HINT = "Barcode decoding needs the zbar library: brew install zbar (macOS) or apt install libzbar0 (Linux)."


def _help_find_homebrew_zbar() -> None:
    """ctypes on macOS does not search Homebrew's lib folder (/opt/homebrew/lib on Apple Silicon)."""
    import ctypes.util
    import sys
    from pathlib import Path
    if sys.platform != "darwin" or getattr(ctypes.util, "_iw_patched", False):
        return
    for lib in ("/opt/homebrew/lib/libzbar.dylib", "/usr/local/lib/libzbar.dylib"):
        if Path(lib).exists():
            orig = ctypes.util.find_library
            ctypes.util.find_library = lambda name, _o=orig, _l=lib: _l if name == "zbar" else _o(name)
            ctypes.util._iw_patched = True
            return


def decode_barcode(image: bytes | Image.Image) -> str | None:
    """Return the first retail barcode found (EAN-13, UPC-A, EAN-8, UPC-E), or None."""
    img = image if isinstance(image, Image.Image) else Image.open(io.BytesIO(image))
    img = ImageOps.exif_transpose(img).convert("L")
    try:
        import zxingcpp
    except ImportError:
        pass
    else:
        for code in zxingcpp.read_barcodes(img, try_rotate=True, try_invert=True):
            if code.valid and str(code.format) in {"EAN-13", "EAN-8", "UPC-A", "UPC-E"}:
                return code.text
        return None
    _help_find_homebrew_zbar()
    try:
        from pyzbar import pyzbar
    except (ImportError, OSError) as e:  # pyzbar missing, or shared library cannot load
        raise RuntimeError(_HINT) from e
    tries = [img]
    if max(img.size) > 2000:
        s = 2000 / max(img.size)
        tries.append(img.resize((int(img.width * s), int(img.height * s))))
    tries += [t.rotate(90, expand=True) for t in list(tries)]
    for t in tries:
        for sym in pyzbar.decode(t):
            if sym.type in {"EAN13", "UPCA", "EAN8", "UPCE"}:
                return sym.data.decode("ascii", "ignore")
    return None
