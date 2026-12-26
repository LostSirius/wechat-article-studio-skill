<p align="center">
  <img src="../assets/wechat-article-studio-banner.png" alt="WeChat Article Studio banner" width="100%">
</p>

# WeChat Article Studio

A local editorial pipeline for WeChat Official Account articles: evidence control,
Chinese editorial revision, content-shaped layouts, image preparation, conservative
inline HTML, deterministic audits, and explicit publishing handoff.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License MIT](https://img.shields.io/badge/License-MIT-2f855a)](../LICENSE)
[![CI](https://github.com/LostSirius/wechat-article-studio-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/LostSirius/wechat-article-studio-skill/actions/workflows/ci.yml)

[GitHub](https://github.com/LostSirius/wechat-article-studio-skill) · [中文](../README.md) · [Architecture](ARCHITECTURE.md) · [Compatibility](WECHAT-COMPATIBILITY.md) · [Benchmark](BENCHMARK.md)

## Try the layout comparison

With Python 3.10+ in the repository root, run the following command. This preview
only uses the standard library.

```bash
python scripts/gallery.py examples/sound-map.json --single-file
```

Open `gallery/index.html` to compare two of eight layouts at a time. Jump to a section
or scroll either preview to follow the same paragraph in both layouts. Uncheck
the sync box to scroll independently. Switching presets or changing the preview
width keeps your reading position where possible. Copy a preset name and set
the manuscript's `theme`. The file uses
numbered slots for pictures. Check the text, captions and filenames before sharing.
For the image-bearing export and clipboard preview, follow the setup below.

## Editorial workflow

This is not a color-swap template. It starts with a source ledger and voice fingerprint,
uses components only when the content needs them, keeps prose separate from presentation,
and treats WeChat paste/CDN/phone preview as required manual delivery steps.

Core capabilities:

- eight style presets (`academy`, `editorial`, `minimal`, `campus`, `festival`, `tech`,
  `ink`, `magazine`) plus per-knob `style` overrides—palette tokens, font, masthead, heading,
  caption, quote, callout, paragraph metrics, image inset, density—so the user's brief, not
  the tool, decides the look;
- `gallery.py` renders one manuscript in every preset for side-by-side selection;
- structured JSON manuscript to conservative inline-style HTML;
- three delivery routes: copy with image links, copy without images (numbered slots for
  material-library insertion), and HTML download for 135editor code mode or a Xiumi import
  via a WeChat draft;
- strict tag, attribute, and CSS auditing;
- EXIF correction, embedded sRGB ICC, and JPEG 4:4:4 export;
- subject-aware cover/contain slideshow GIF generation;
- synthetic regressions on Windows, Ubuntu, and macOS plus repository hygiene scanning;
- eight Python CLIs, version metadata and shared image source checks under `scripts/`.

## Install and test

Clone the repository; no GitHub Release is required:

```bash
git clone https://github.com/LostSirius/wechat-article-studio-skill.git
```

Windows PowerShell:

```powershell
cd wechat-article-studio-skill
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe scripts/self_test.py --with-slideshow
```

macOS / Linux:

```bash
cd wechat-article-studio-skill
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python scripts/self_test.py --with-slideshow
```

For a project-level Cursor installation, copy the repository to
`.cursor/skills/wechat-article-studio`. For a personal installation, copy it to
`$HOME/.cursor/skills/wechat-article-studio`. The root-level `SKILL.md` is directly usable.

Other agents may read the Markdown guidance and call the Python CLIs, but automatic skill
discovery, triggers, permissions, and context loading vary. Only the Cursor layout and local
Python workflow are tested here.

## Quick start

Activate the virtual environment first with `source .venv/bin/activate` on macOS or
Linux, or `./.venv/Scripts/Activate.ps1` in PowerShell. Use `python` in PowerShell.

```bash
python3 scripts/build.py examples/manuscript.json --output-dir output --no-screenshots
python3 scripts/audit.py output/article.fragment.html --manuscript examples/manuscript.json
```

The build writes a clean fragment, a no-image fragment with numbered slots, an importable
HTML document, a browser preview, a render report, an audit report, and a build report.
Screenshots are optional when Chrome or Edge is available.

Undecided about the look? Render every preset side by side and pick one:

```bash
python3 scripts/gallery.py examples/manuscript.json --output-dir gallery
```

Then set `theme` (and optional `style` overrides) in the manuscript:

```json
{"theme": "campus", "style": {"heading": "pill", "density": "airy", "palette": {"accent": "#2f8f6b"}}}
```

See [guides/layout.md](../guides/layout.md) for every knob and for the brief-to-knob table.

## Important limits

A static score of 100 means only that the encoded audit rules passed. It is not WeChat
certification. Copy actions copy HTML layout and image URLs, not local JPG, PNG, or GIF
files. When unresolved local images remain, the preview disables the image-bearing copy and
offers “copy without images” (each image becomes a numbered slot for material-library
insertion) and HTML downloads for 135editor's 【HTML】 code mode; Xiumi has no whole-article
HTML import, so route through a WeChat draft and “导入公众号图文”. An optional
Manuscripts and URL maps accept UTF-8 JSON with or without a BOM. Relative
images are resolved from the manuscript folder and rebased for each preview.
Keep the original image folders alongside the source when moving the project.
When a file is only present in the output directory, the original relative
URL still works. Map photos with matching filenames by their full source paths.
Only mappings used by the article are embedded in the preview.

`--cdn-map cdn_map.json` can substitute approved HTTPS URLs, but non-WeChat URLs still require
transfer/re-upload in the editor. Before publishing, confirm final `mmbiz.qpic.cn` delivery
and run a phone preview.
The project does not claim SOTA; public tests are synthetic engineering regressions, not a
blinded editorial benchmark.

## Maintainer

The current maintainer and code owner is [LostSirius](https://github.com/LostSirius).

## Attribution and license

The implementation is independent and MIT-licensed. Public projects that informed ideas
are linked in [NOTICE.md](legal/NOTICE.md) and [guides/research.md](../guides/research.md); runtime
dependencies are listed in
[docs/legal/THIRD_PARTY_NOTICES.md](legal/THIRD_PARTY_NOTICES.md), and artwork terms
are in [docs/legal/ASSETS-LICENSE.md](legal/ASSETS-LICENSE.md). No third-party code or
theme template is included. This project is not affiliated with or endorsed by Tencent or
WeChat, and its generated brand artwork contains no official WeChat logo.
