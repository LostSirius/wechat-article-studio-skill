"""Image delivery rules shared by the fragment audit and the renderer."""

import re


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
