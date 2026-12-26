#!/usr/bin/env python3
"""Run renderer/auditor regression fixtures and an optional slideshow smoke test."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, JpegImagePlugin


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
EVALS = ROOT / "evals"


def run(command: list[str], expected: set[int] = {0}) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["PYTHONUTF8"] = "1"
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
    )
    if result.returncode not in expected:
        print(result.stdout)
        print(result.stderr)
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(command)}")
    return result


def render_fixtures(temp: Path) -> list[dict]:
    reports = []
    for fixture in sorted(EVALS.glob("*.json")):
        output = temp / fixture.stem
        run(
            [
                sys.executable,
                str(SCRIPTS / "build.py"),
                str(fixture),
                "--output-dir",
                str(output),
                "--no-screenshots",
            ]
        )
        report = json.loads((output / "audit.json").read_text(encoding="utf-8"))
        if report["fatal"]:
            raise AssertionError(f"{fixture.name} has fatal audit issues: {report['fatal']}")
        fragment = (output / "article.fragment.html").read_text(encoding="utf-8")
        preview = (output / "article.preview.html").read_text(encoding="utf-8")
        if "<script" in fragment or "<style" in fragment:
            raise AssertionError(f"{fixture.name} leaked preview code into fragment")
        if "复制排版（含图片链接）" not in preview or "复制无图版本" not in preview:
            raise AssertionError(f"{fixture.name} preview lacks the two copy actions")
        if "下载 HTML" not in preview or "135编辑器" not in preview:
            raise AssertionError(f"{fixture.name} preview lacks the HTML import route")
        if "复制 HTML 不会复制图片文件" not in preview:
            raise AssertionError(f"{fixture.name} preview has no local-image warning")
        if "COPY_BUTTON.disabled=true" not in preview:
            raise AssertionError(f"{fixture.name} preview has no unresolved-image guard")
        for name in ("article.noimage.html", "article.import.html"):
            if not (output / name).exists():
                raise AssertionError(f"{fixture.name} did not produce {name}")
        build_report = json.loads((output / "build-report.json").read_text(encoding="utf-8"))
        if build_report["screenshot_status"] != "disabled":
            raise AssertionError(f"{fixture.name} build report has wrong screenshot status")
        reports.append(
            {
                "fixture": fixture.name,
                "readiness": report["readiness"],
                "scores": report["scores"],
                "warnings": len(report["warnings"]),
            }
        )
    return reports


def invalid_fragment_test(temp: Path) -> None:
    invalid = temp / "invalid.html"
    invalid.write_text('<section class="bad"><script>alert(1)</script><p>测试</p></section>', encoding="utf-8")
    result = run(
        [sys.executable, str(SCRIPTS / "audit.py"), str(invalid), "--json"],
        expected={1},
    )
    report = json.loads(result.stdout)
    if not report["fatal"]:
        raise AssertionError("invalid HTML was not rejected")
    missing_alt = temp / "missing-alt.html"
    missing_alt.write_text(
        '<section style="width:100%;"><img src="https://example.invalid/x.jpg" style="width:100%;" /></section>',
        encoding="utf-8",
    )
    result = run(
        [sys.executable, str(SCRIPTS / "audit.py"), str(missing_alt), "--json"],
        expected={1},
    )
    alt_report = json.loads(result.stdout)
    if not any(item["code"] == "missing-alt" for item in alt_report["fatal"]):
        raise AssertionError("missing image alt was not fatal")


def cdn_map_test(temp: Path) -> dict:
    manuscript = json.loads((EVALS / "academic-news.json").read_text(encoding="utf-8"))
    local_src = "file:" + "///C:/article/web-images/photo.jpg"
    mapped_src = "https://example.invalid/photo.jpg"
    manuscript["hero"] = {"src": local_src, "alt": "Synthetic local image"}
    manuscript_path = temp / "cdn-manuscript.json"
    manuscript_path.write_text(
        json.dumps(manuscript, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    cdn_map_path = temp / "cdn_map.json"
    cdn_map_path.write_text(
        json.dumps({local_src: mapped_src}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    output = temp / "cdn-output"
    run(
        [
            sys.executable,
            str(SCRIPTS / "render.py"),
            str(manuscript_path),
            "--output-dir",
            str(output),
            "--cdn-map",
            str(cdn_map_path),
        ]
    )
    fragment = (output / "article.fragment.html").read_text(encoding="utf-8")
    preview = (output / "article.preview.html").read_text(encoding="utf-8")
    if local_src not in fragment:
        raise AssertionError("fragment should preserve the manuscript image source")
    if mapped_src not in preview:
        raise AssertionError("preview did not embed the approved CDN mapping")
    if "classifyAssets" not in preview or "COPY_BUTTON.disabled=true" not in preview:
        raise AssertionError("preview did not embed image-source safeguards")
    return {"mapping_embedded": True, "local_source_preserved": True}


def audit_fragment(path: Path) -> dict:
    result = run([sys.executable, str(SCRIPTS / "audit.py"), str(path), "--json"], expected={0, 1})
    return json.loads(result.stdout)


def image_sources_test(temp: Path) -> dict:
    """Use the same synthetic images for the build report and HTML audit."""
    cdn = "https://" + "mmbiz.qpic.cn/"
    cases = [
        (cdn + "a.jpg", None),
        (cdn.upper() + "b.jpg", None),
        ("https://example.invalid/mmbiz.qpic.cn/c.jpg", "external-image"),
        ("https://mmbiz.qpic.cn.example.invalid/d.jpg", "external-image"),
        ("HTTP://" + "mmbiz.qpic.cn/e.jpg", "insecure-image"),
        ("data:image/png;base64,AA==", "local-image"),
        ("blob:https://example.invalid/f", "local-image"),
    ]
    base = json.loads((EVALS / "academic-news.json").read_text(encoding="utf-8"))
    base["sections"][0]["blocks"] = [
        {"type": "image", "src": src, "alt": "Synthetic image"} for src, _ in cases
    ]
    manuscript = temp / "image-sources.json"
    manuscript.write_text(json.dumps(base), encoding="utf-8")
    output = temp / "image-sources"
    run([sys.executable, str(SCRIPTS / "build.py"), str(manuscript),
         "--output-dir", str(output), "--no-screenshots"])
    audit = json.loads((output / "audit.json").read_text(encoding="utf-8"))
    report = json.loads((output / "article.render-report.json").read_text(encoding="utf-8"))
    if [w["code"] for w in audit["warnings"]] != [code for _, code in cases if code]:
        raise AssertionError(f"Unexpected image warnings: {audit['warnings']}")
    if report["assets_requiring_wechat_upload"] != [src for src, code in cases if code]:
        raise AssertionError("Renderer and audit disagree on pending uploads")
    if report["external_images_need_wechat_transfer"] != [
        src for src, code in cases if code in {"external-image", "insecure-image"}
    ]:
        raise AssertionError("Incorrect external image list")
    return {"cases": len(cases)}


def style_matrix_test(temp: Path) -> dict:
    """Every preset and every component variant must stay inside the strict WeChat profile."""
    sys.path.insert(0, str(SCRIPTS))
    import render  # noqa: E402  (local import keeps the CLI scripts import-free)

    base = json.loads((EVALS / "academic-news.json").read_text(encoding="utf-8"))
    wechat_src = "https://" + "mmbiz.qpic.cn/synthetic/photo.jpg"
    base["hero"] = {"src": wechat_src, "alt": "Synthetic hero", "caption": "Synthetic caption", "full": True}
    base["sections"][0]["blocks"].append(
        {"type": "image", "src": wechat_src, "alt": "Synthetic inset", "caption": "Inset caption"}
    )
    base["sections"][0]["blocks"].append({"type": "callout", "label": "提示", "text": "变体测试"})
    base["sections"][0]["blocks"].append({"type": "quote", "text": "变体测试引语。", "author": "虚构受访者"})

    cases: list[tuple[str, dict]] = [(f"preset-{name}", {"theme": name}) for name in render.PRESETS]
    for key, options in render.VARIANT_OPTIONS.items():
        for option in options:
            cases.append((f"{key}-{option}", {"theme": "academy", "style": {key: option}}))
    cases.append(
        (
            "overrides",
            {
                "theme": "minimal",
                "style": {
                    "palette": {"accent": "#2f6fed", "ink": "#10233f"},
                    "font": "Georgia, PingFang SC, serif",
                    "density": "airy",
                    "image_inset": 24,
                    "paragraph": {"indent": False, "size": 16, "line_height": 1.8, "align": "left"},
                },
            },
        )
    )
    checked = 0
    for name, patch in cases:
        manuscript = {**base, **patch}
        manuscript_path = temp / f"style-{name}.json"
        manuscript_path.write_text(json.dumps(manuscript, ensure_ascii=False), encoding="utf-8")
        output = temp / f"style-{name}"
        run([sys.executable, str(SCRIPTS / "render.py"), str(manuscript_path), "--output-dir", str(output)])
        for artifact in ("article.fragment.html", "article.noimage.html"):
            report = audit_fragment(output / artifact)
            if report["fatal"]:
                raise AssertionError(f"{name}/{artifact} has fatal audit issues: {report['fatal']}")
        noimage = (output / "article.noimage.html").read_text(encoding="utf-8")
        if "<img" in noimage or "此处插入图片" not in noimage:
            raise AssertionError(f"{name} no-image version still contains images or lacks slots")
        checked += 1

    for bad in (
        {"theme": "nope"},
        {"style": {"heading": "neon"}},
        {"style": {"palette": {"accent": "rgba(0,0,0,.5)"}}},
        {"style": {"unknown": 1}},
    ):
        manuscript_path = temp / "style-bad.json"
        manuscript_path.write_text(json.dumps({**base, **bad}, ensure_ascii=False), encoding="utf-8")
        run(
            [sys.executable, str(SCRIPTS / "render.py"), str(manuscript_path), "--output-dir", str(temp / "style-bad")],
            expected={1},
        )
    return {"cases": checked, "presets": len(render.PRESETS), "invalid_styles_rejected": True}


def gallery_test(temp: Path) -> dict:
    import render

    output = temp / "gallery"
    run(
        [
            sys.executable,
            str(SCRIPTS / "gallery.py"),
            str(EVALS / "profile-interview.json"),
            "--output-dir",
            str(output),
            "--presets",
            "academy,campus,ink",
        ]
    )
    index = (output / "index.html").read_text(encoding="utf-8")
    if index.count("<iframe") != 3:
        raise AssertionError("gallery index does not embed one preview per preset")
    for name in ("academy", "campus", "ink"):
        if not (output / name / "article.preview.html").exists():
            raise AssertionError(f"gallery did not render preset {name}")
    single = temp / "comparison"
    manuscript = json.loads((ROOT / "examples" / "sound-map.json").read_text(encoding="utf-8"))
    manuscript["title"] = "Synthetic __WIDTH__ </script> & __THEMES__ __MODEL__"
    manuscript["hero"] = {"src": "https://example.invalid/a/photo.jpg", "alt": "Synthetic"}
    source = temp / "comparison.json"
    source.write_text(json.dumps(manuscript), encoding="utf-8")
    command = [sys.executable, str(SCRIPTS / "gallery.py"), str(source),
               "--single-file", "--output-dir", str(single)]
    result = run(command)
    if len(json.loads(result.stdout)["presets"]) != 8 or list(single.iterdir()) != [single / "index.html"]:
        raise AssertionError("Single-file comparison did not include all themes in one file")
    page = (single / "index.html").read_text(encoding="utf-8")
    if page.count("</script>") != 1 or "example.invalid" in page or "此处插入图片" not in page:
        raise AssertionError("Expected escaped titles and local placeholders")
    if "Synthetic __WIDTH__" not in page or "__THEMES__ __MODEL__" not in page:
        raise AssertionError("Template substitution modified manuscript text")
    if 'data-chapter=' not in page or 'data-block ' not in page or 'id="sync"' not in page:
        raise AssertionError("Missing paragraph navigation in the offline comparison")
    if 'sandbox="allow-same-origin"' not in page or "allow-scripts" in page:
        raise AssertionError("Preview frames should remain script-free")
    plain = render.Renderer(manuscript).render_without_images()
    if "data-chapter" in plain or "data-block" in plain:
        raise AssertionError("Comparison markers must stay out of normal article HTML")
    run(command + ["--cdn-map", "unused.json"], expected={2})
    source.write_text(json.dumps({**manuscript, "sections": []}), encoding="utf-8")
    run(command, expected={2})
    if (single / "index.html").read_text(encoding="utf-8") != page:
        raise AssertionError("Invalid input replaced the previous comparison")
    return {"presets": 3, "single_file_presets": 8}


def portable_article_test(temp: Path) -> dict:
    """Local articles can live outside their output and include non-ASCII paths."""
    draft = temp / "稿件 目录"
    draft.mkdir()
    images = ["A/同名 图.png", "B/同名 图.png"]
    for path in images:
        file = draft / path
        file.parent.mkdir()
        Image.new("RGB", (8, 6), (18, 45, 71)).save(file)
    data = json.loads((EVALS / "academic-news.json").read_text(encoding="utf-8"))
    data["title"] = "Literal __CDN__ __NOIMAGE__ __FRAGMENT__"
    data["hero"] = {"src": images[0], "alt": "First"}
    data["footer_image"] = {"src": images[1], "alt": "Second"}
    manuscript = draft / "稿件.json"
    manuscript.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")
    mapping = draft / "cdn.json"
    mapped = "https://example.invalid/first.png"
    mapping.write_text(json.dumps({
        images[0]: mapped, "同名 图.png": "https://example.invalid/ambiguous.png",
        "unused.png": "https://example.invalid/unused.png",
    }), encoding="utf-8-sig")
    out = temp / "分离输出"
    run([sys.executable, str(SCRIPTS / "build.py"), str(manuscript),
         "--output-dir", str(out), "--cdn-map", str(mapping), "--no-screenshots"])
    preview = (out / "article.preview.html").read_text(encoding="utf-8")
    if mapped not in preview or "ambiguous.png" in preview or "unused.png" in preview:
        raise AssertionError("Only approved, unambiguous mappings for this article should be embedded")
    if data["title"] not in preview or preview.count("</script>") != 1:
        raise AssertionError("Template substitution affected manuscript text")
    gallery = temp / "分离画廊"
    run([sys.executable, str(SCRIPTS / "gallery.py"), str(manuscript),
         "--output-dir", str(gallery), "--presets", "campus,ink"])
    for name in ("campus", "ink"):
        result = audit_fragment(gallery / name / "article.fragment.html")
        if result["fatal"]:
            raise AssertionError("A gallery image no longer resolves from its preset directory")
    data["hero"]["src"] = "data:image/png;base64,cHJpdmF0ZQ=="
    data["footer_image"]["src"] = "blob:https://example.invalid/temporary-id"
    manuscript.write_text(json.dumps(data), encoding="utf-8-sig")
    run([sys.executable, str(SCRIPTS / "gallery.py"), str(manuscript),
         "--output-dir", str(gallery), "--single-file"])
    comparison = (gallery / "index.html").read_text(encoding="utf-8")
    if "cHJpdmF0ZQ" in comparison or "temporary-id" in comparison:
        raise AssertionError("Image data leaked into a numbered image slot")
    return {"bom": True, "relative_images": len(images), "ambiguous_names_rejected": True}


def slideshow_test(temp: Path) -> dict:
    images = temp / "images"
    images.mkdir()
    portrait = Image.new("RGB", (600, 900), "#6c8db3")
    draw = ImageDraw.Draw(portrait)
    draw.rectangle((190, 100, 410, 850), fill="#d7c39a")
    landscape = Image.new("RGB", (1000, 600), "#91b77d")
    draw = ImageDraw.Draw(landscape)
    draw.rectangle((330, 80, 670, 570), fill="#e4d9c5")
    portrait.save(images / "portrait.jpg", quality=95)
    landscape.save(images / "landscape.jpg", quality=95)
    manifest = {
        "output": "result.gif",
        "width": 540,
        "height": 720,
        "duration_ms": 600,
        "mode": "cover",
        "preview_dir": "previews",
        "frames": [
            {"src": "images/portrait.jpg", "focus": [0.5, 0.5]},
            {"src": "images/landscape.jpg", "focus": [0.5, 0.5]},
        ],
    }
    manifest_path = temp / "slideshow.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    run([sys.executable, str(SCRIPTS / "slideshow.py"), str(manifest_path)])
    with Image.open(temp / "result.gif") as gif:
        if gif.size != (540, 720) or gif.n_frames != 2:
            raise AssertionError("slideshow output mismatch")
        return {"size": list(gif.size), "frames": gif.n_frames}


def image_prepare_test(temp: Path) -> dict:
    source = temp / "image-source"
    output = temp / "image-output"
    source.mkdir()
    image = Image.new("RGB", (2400, 1200), "#7f9db8")
    image.save(source / "large.jpg", quality=95)
    run(
        [
            sys.executable,
            str(SCRIPTS / "prepare_images.py"),
            str(source),
            str(output),
            "--max-long-edge",
            "1200",
        ]
    )
    prepared = output / "large.jpg"
    if not prepared.exists():
        raise AssertionError("prepared image was not created")
    with Image.open(prepared) as result:
        if result.size != (1200, 600):
            raise AssertionError(f"prepared image has unexpected size: {result.size}")
        if not result.info.get("icc_profile"):
            raise AssertionError("prepared image has no embedded ICC profile")
        if JpegImagePlugin.get_sampling(result) != 0:
            raise AssertionError("prepared JPEG is not 4:4:4")
        summary = {
            "size": list(result.size),
            "icc": True,
            "subsampling": "4:4:4",
            "report": (output / "image-report.json").exists(),
        }

    nested = source / "web"
    command = [sys.executable, str(SCRIPTS / "prepare_images.py"), str(source), str(nested)]
    image.save(source / "large.png")
    conflict = run(command, expected={2})
    if "Output collision" not in conflict.stderr or nested.exists():
        raise AssertionError("Duplicate output names must be rejected before export")

    palette = Image.new("P", (2, 1))
    palette.putpalette([255, 0, 0, 0, 255, 0])
    palette.putdata([0, 1])
    palette.save(source / "large.png", transparency=0)
    run(command)
    run(command)
    report = json.loads((nested / "image-report.json").read_text(encoding="utf-8"))
    if len(report["processed"]) != 2 or report["skipped"] or (nested / "web").exists():
        raise AssertionError("Previous exports were processed as new sources")
    with Image.open(nested / "large.png") as saved:
        if saved.getchannel("A").tobytes() != bytes([0, 255]):
            raise AssertionError("Indexed PNG transparency was lost")
    run([sys.executable, str(SCRIPTS / "prepare_images.py"), str(nested), str(source)],
        expected={2})
    summary.update(collision_rejected=True, nested_rerun=True, palette_alpha=True)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-slideshow", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="wechat_skill_test_") as directory:
        temp = Path(directory)
        fixture_reports = render_fixtures(temp)
        invalid_fragment_test(temp)
        hygiene_script = SCRIPTS / "hygiene.py"
        if hygiene_script.exists():
            hygiene_result = run([sys.executable, str(hygiene_script), str(ROOT), "--json"])
            hygiene: object = json.loads(hygiene_result.stdout)["files_clean"]
        else:  # installed skill copies ship without the repository-only hygiene scanner
            hygiene = "skipped"
        result = {"fixtures": fixture_reports, "invalid_html_rejected": True, "repository_hygiene": hygiene}
        result["cdn_map"] = cdn_map_test(temp)
        result["image_sources"] = image_sources_test(temp)
        result["style_matrix"] = style_matrix_test(temp)
        result["gallery"] = gallery_test(temp)
        result["portable_article"] = portable_article_test(temp)
        result["image_prepare"] = image_prepare_test(temp)
        if args.with_slideshow:
            result["slideshow"] = slideshow_test(temp)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

