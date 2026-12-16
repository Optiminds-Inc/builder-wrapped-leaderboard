"""Explicit, optional profile fields for offline cards and named public scores."""

import base64
import io
import os
from pathlib import Path
import re
import stat
import warnings


MAX_FILE = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
SIDE = 160
MAX_ENCODED = 16384
HANDLES = {"x": r"[A-Za-z0-9_]{1,15}", "tiktok": r"[A-Za-z0-9._]{2,24}"}


def _read_image(path):
    # A local user-selected image only. Never dereference a URL or a final symlink.
    if str(path).startswith(("//", "\\\\")) or "://" in str(path):
        raise ValueError
    path = path.expanduser()
    if path.is_symlink() or not path.is_file():
        raise ValueError
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as fp:
        info = os.fstat(fp.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_FILE:
            raise ValueError
        raw = fp.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ValueError
    return raw


def avatar_image(path: Path) -> str:
    """Produce a small base64 JPEG without copying file names, EXIF or other metadata."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise ValueError("For --avatar install Pillow in your Python environment with "
                         "'python3 -m pip install --upgrade Pillow', or omit the avatar.") from None

    try:
        raw = _read_image(path)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
                if image.width * image.height > MAX_PIXELS or getattr(image, "is_animated", False):
                    raise ValueError
                oriented = ImageOps.exif_transpose(image)
                tile = ImageOps.fit(oriented.convert("RGBA"), (SIDE, SIDE), method=Image.Resampling.LANCZOS)
        # Flatten transparency on a new image to discard metadata and invisible pixels.
        canvas = Image.new("RGB", tile.size, "#191a18")
        canvas.paste(tile, mask=tile.getchannel("A"))
        for quality in (88, 78, 65, 50, 35):
            buf = io.BytesIO()
            canvas.save(buf, "JPEG", quality=quality, optimize=True)
            encoded = base64.b64encode(buf.getvalue()).decode("ascii")
            if len(encoded) <= MAX_ENCODED:
                return encoded
    except (OSError, ValueError, SyntaxError, OverflowError, RuntimeError,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        pass
    raise ValueError("Choose a local, still JPEG, PNG or WebP avatar up to 8 MiB and 16 megapixels.")


def validate_profile(fields):
    if not isinstance(fields, dict) or not fields.keys() <= {"avatar", "x", "tiktok"}:
        raise ValueError("Unexpected profile fields.")
    for key, value in fields.items():
        if key == "avatar":
            if (not isinstance(value, str) or len(value) > MAX_ENCODED or not value.startswith("/9j/")
                    or len(value) % 4 or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", value)
                    or not base64.b64decode(value).endswith(b"\xff\xd9")):
                raise ValueError("Choose a valid avatar.")
            continue
        if not isinstance(value, str) or not re.fullmatch(HANDLES[key], value):
            raise ValueError("Use an X or TikTok handle, with an optional @ and no profile URL.")
        if key == "tiktok" and (value.startswith(".") or value.endswith(".") or ".." in value):
            raise ValueError("Check the dots in your TikTok handle.")


def profile_fields(args):
    """Explicit selections only. No history, account inference or remote lookups."""
    fields = {}
    for key in HANDLES:
        handle = getattr(args, key, None)
        if handle is not None:
            fields[key] = handle.removeprefix("@")
    validate_profile(fields)
    if getattr(args, "avatar", None) is not None:
        fields["avatar"] = avatar_image(args.avatar)
    return fields
