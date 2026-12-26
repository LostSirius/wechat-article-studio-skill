"""Image delivery rules shared by the fragment audit and the renderer."""

import os
import re
from pathlib import Path
from urllib.parse import quote, unquote


# Match the HTTPS host and path boundary used by the preview, never a substring
# in another host, path or query string.
WECHAT_CDN = re.compile(r"^https://mmbiz\.qpic\.cn/", re.IGNORECASE | re.ASCII)


def image_source(src: str) -> str:
    src = src.strip()
    if WECHAT_CDN.match(src):
        return "wechat"
    scheme = src.partition(":")[0].lower()
    if scheme in {"http", "https", "file"} and src.lower().startswith(scheme + "://"):
        return scheme
    if scheme in {"data", "blob"} and ":" in src:
        return "embedded"
    return "local"


def local_image_path(src: str, directory: Path) -> Path | None:
    """Resolve a local URL without fetching network paths or opening remote shares."""
    if not src or image_source(src) != "local":
        return None
    path = unquote(re.split(r"[?#]", src, maxsplit=1)[0]).replace("\\", "/")
    if not path or path.startswith("//") or "\x00" in path:
        return None
    return directory / path


def preview_source(src: str, source_dir: Path, output_dir: Path) -> str:
    """Prefer a manuscript-relative file. Legacy output-relative images still work."""
    original = local_image_path(src, source_dir)
    if original is None:
        return src
    # A raw filename may contain a literal # or %. Prefer it if it exists.
    literal = source_dir / src.replace("\\", "/")
    suffix = ""
    if literal.is_file():
        original = literal
    else:
        cleaned = re.split(r"[?#]", src, maxsplit=1)[0]
        suffix = src[len(cleaned):]
    if not original.is_file():
        return src
    try:
        relative = Path(os.path.relpath(original, output_dir)).as_posix()
    except ValueError:  # Different Windows drives cannot be made relative.
        return original.absolute().as_uri() + suffix
    return quote(relative, safe="/-._~") + suffix
