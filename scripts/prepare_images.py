#!/usr/bin/env python3
"""Create EXIF-corrected, color-normalized web copies without touching originals."""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path

from PIL import Image, ImageCms, ImageOps


STILL_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
ANIMATED_EXTENSIONS = {".gif"}
SRGB_ICC = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def to_srgb(im: Image.Image) -> Image.Image:
    icc = im.info.get("icc_profile")
    if icc:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            target = ImageCms.createProfile("sRGB")
            return ImageCms.profileToProfile(im, source, target, outputMode="RGB")
        except Exception:
            pass
    return im.convert("RGB")


def resize(im: Image.Image, max_long_edge: int) -> Image.Image:
    width, height = im.size
    long_edge = max(width, height)
    if long_edge <= max_long_edge:
        return im
    scale = max_long_edge / long_edge
    return im.resize(
        (max(1, round(width * scale)), max(1, round(height * scale))),
        Image.Resampling.LANCZOS,
    )


def export_path(source: Path, destination: Path) -> Path:
    # Read the PNG header before writing anything so name collisions fail up front.
    if source.suffix.lower() == ".png":
        with Image.open(source) as image:
            if image.has_transparency_data:
                return destination.with_suffix(".png")
    return destination.with_suffix(".jpg")


def process(source: Path, destination: Path, max_long_edge: int, quality: int) -> dict:
    with Image.open(source) as opened:
        original_size = list(opened.size)
        corrected = ImageOps.exif_transpose(opened)
        corrected_size = list(corrected.size)
        output = resize(to_srgb(corrected), max_long_edge)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.suffix == ".png":
            # Indexed PNGs can encode transparency in a palette instead of an A band.
            alpha = corrected.convert("RGBA").getchannel("A")
            output.putalpha(alpha.resize(output.size, Image.Resampling.LANCZOS))
            output.save(destination, "PNG", optimize=True, icc_profile=SRGB_ICC)
        else:
            output.save(
                destination,
                "JPEG",
                quality=quality,
                subsampling=0,
                optimize=True,
                progressive=True,
                icc_profile=SRGB_ICC,
            )
        with Image.open(destination) as saved:
            output_size = list(saved.size)
        return {
            "source": str(source),
            "output": str(destination),
            "original_size": original_size,
            "exif_corrected_size": corrected_size,
            "output_size": output_size,
            "output_bytes": destination.stat().st_size,
            "low_resolution_warning": max(corrected_size) < 1080,
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--max-long-edge", type=int, default=1600)
    parser.add_argument("--quality", type=int, default=88)
    args = parser.parse_args()
    source_dir = args.input_dir.resolve()
    output_dir = args.output_dir.resolve()
    if not source_dir.is_dir():
        parser.error(f"Input directory not found: {source_dir}")
    if source_dir.is_relative_to(output_dir):
        parser.error("output_dir must not be the input directory or its parent")
    if not 1 <= args.quality <= 95:
        raise ValueError("quality must be between 1 and 95")
    if args.max_long_edge < 640:
        raise ValueError("max-long-edge below 640 px is unsuitable for article images")

    # Exclude previous exports even when the output directory is inside the input.
    sources = []
    for root, dirs, files in os.walk(source_dir):
        directory = Path(root)
        dirs[:] = [name for name in dirs if directory / name != output_dir]
        sources.extend(directory / name for name in files)

    planned: dict[Path, Path] = {}
    skipped = []
    for source in sorted(sources):
        suffix = source.suffix.lower()
        relative = source.relative_to(source_dir)
        if suffix in STILL_EXTENSIONS:
            destination = export_path(source, output_dir / relative)
            if destination in planned:
                parser.error(
                    f"Output collision: {planned[destination]} and {source} both map to "
                    f"{destination}. Rename one source and retry."
                )
            planned[destination] = source
        elif suffix in ANIMATED_EXTENSIONS:
            skipped.append({"source": str(source), "reason": "animated GIF requires slideshow or explicit copy decision"})
        else:
            skipped.append({"source": str(source), "reason": "unsupported extension"})

    records = [
        process(source, destination, args.max_long_edge, args.quality)
        for destination, source in planned.items()
    ]
    report = {
        "input_dir": str(source_dir),
        "output_dir": str(output_dir),
        "max_long_edge": args.max_long_edge,
        "quality": args.quality,
        "processed": records,
        "skipped": skipped,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "image-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"processed={len(records)} skipped={len(skipped)}")
    print(report_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

