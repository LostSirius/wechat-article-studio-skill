#!/usr/bin/env python3
"""Render one manuscript across several style presets so a user can pick a direction.

The gallery exists because visual direction belongs to the user. Instead of
arguing about adjectives, render the same copy in every candidate preset, open
``index.html``, and let the user point at the column they want. The chosen preset
name (plus any ``style`` overrides) then goes back into the manuscript.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from . import render as render_module
else:
    import render as render_module

PRESETS = render_module.PRESETS


def index_document(title: str, entries: list[dict[str, str]], width: int) -> str:
    cards = []
    for entry in entries:
        cards.append(
            '<div class="card">'
            f'<div class="head"><b>{render_module.esc(entry["name"])}</b>'
            f'<span>{render_module.esc(entry["label"])}</span></div>'
            f'<p class="brief">{render_module.esc(entry["brief"])}</p>'
            f'<iframe title="{render_module.esc(entry["label"])}预览" '
            f'src="{render_module.esc(entry["preview"])}" loading="lazy"></iframe>'
            "</div>"
        )
    return (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\" />\n"
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{render_module.esc(title)} · 风格对比</title>\n"
        "<style>\n"
        "body{margin:0;padding:18px;background:#e5e7eb;font-family:Arial,sans-serif;color:#111827}\n"
        "h1{font-size:18px;margin:0 0 6px 0;overflow-wrap:anywhere}\n"
        ".tip{font-size:13px;color:#4b5563;margin:0 0 16px 0;line-height:1.6}\n"
        ".grid{display:flex;gap:16px;overflow-x:auto;padding-bottom:12px;scroll-snap-type:x proximity}\n"
        ".card{max-width:calc(100% - 2px);scroll-snap-align:start}\n"
        f".card{{flex:0 0 {width + 2}px;background:#fff;border:1px solid #d1d5db;border-radius:8px;overflow:hidden}}\n"
        ".head{display:flex;justify-content:space-between;align-items:baseline;padding:10px 12px 4px 12px;font-size:14px}\n"
        ".head span{font-size:12px;color:#6b7280}\n"
        ".brief{margin:0;padding:0 12px 10px 12px;font-size:12px;line-height:1.6;color:#4b5563;min-height:56px}\n"
        "iframe{display:block;width:100%;height:820px;border:0;border-top:1px solid #e5e7eb}\n"
        "</style>\n</head>\n<body>\n"
        f"<h1>{render_module.esc(title)} · 风格对比</h1>\n"
        "<p class=\"tip\">同一份稿件、不同视觉方向。横向滚动比较，把想要的预设名写回稿件 <code>theme</code>；"
        "细节（配色、章节样式、图注、引语、段落缩进、密度）可再用 <code>style</code> 覆盖。</p>\n"
        '<div class="grid" role="region" aria-label="排版预览" tabindex="0">' + "".join(cards) + "</div>\n</body>\n</html>\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("manuscript", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("gallery"))
    parser.add_argument(
        "--presets",
        default=",".join(PRESETS),
        help="comma-separated preset names (default: all)",
    )
    parser.add_argument("--cdn-map", type=Path)
    parser.add_argument(
        "--single-file", action="store_true",
        help="write an offline index.html with switchable presets and numbered image slots",
    )
    parser.add_argument(
        "--keep-style",
        action="store_true",
        help="keep the manuscript style overrides instead of showing pure presets",
    )
    parser.add_argument("--width", type=int, default=390, help="iframe width in CSS pixels")
    args = parser.parse_args()
    if args.single_file and args.cdn_map:
        parser.error("--single-file uses image slots and cannot apply --cdn-map")
    if args.width < 1:
        parser.error("--width must be positive")

    names = list(dict.fromkeys(name.strip() for name in args.presets.split(",") if name.strip()))
    unknown = [name for name in names if name not in PRESETS]
    if unknown:
        raise SystemExit(f"Unknown presets: {', '.join(unknown)}. Available: {', '.join(PRESETS)}")
    if not names:
        raise SystemExit("No presets selected")

    try:
        data = render_module.load_manuscript(args.manuscript)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.cdn_map and not args.cdn_map.is_file():
        parser.error("CDN map not found: " + str(args.cdn_map))
    if not args.keep_style:
        data.pop("style", None)
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    index_path = output / "index.html"
    source = args.manuscript.resolve()
    generated = [index_path]
    if not args.single_file:
        generated.extend(output / name / "manuscript.json" for name in names)
    if source in (path.resolve() for path in generated):
        parser.error("Choose a different output directory to preserve the input manuscript")
    if args.single_file:
        if __package__:
            from .comparison import comparison_document
        else:
            from comparison import comparison_document
        try:
            page = comparison_document(data, names, args.width)
            index_path.write_text(page, encoding="utf-8")
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps({"index": str(index_path), "presets": names}, ensure_ascii=False, indent=2))
        return 0

    entries: list[dict[str, str]] = []
    for name in names:
        variant = dict(data)
        variant["theme"] = name
        target = output / name
        try:
            render_module.render_outputs(
                variant, target, source.parent, args.cdn_map, save_manuscript=True
            )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        entries.append(
            {
                "name": name,
                "label": PRESETS[name]["label"],
                "brief": PRESETS[name]["brief"],
                "preview": f"{name}/article.preview.html",
            }
        )

    index_path.write_text(
        index_document(str(data.get("title", "公众号文章")), entries, args.width), encoding="utf-8"
    )
    summary = {
        "index": str(index_path),
        "presets": [entry["name"] for entry in entries],
        "previews": {entry["name"]: str(output / entry["preview"]) for entry in entries},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
