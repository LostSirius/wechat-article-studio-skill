"""Build a self-contained, two-column comparison using the real article renderer."""

if __package__:
    from . import render
else:
    import render


class _PreviewRenderer(render.Renderer):
    """Add reading positions only to comparison pages, never to pasted HTML."""

    def section_heading(self, section, index):
        heading = super().section_heading(section, index)
        return heading.replace("<section ", f'<section data-chapter="{index}" ', 1)

    def render_block(self, block):
        html = super().render_block(block)
        return html.replace("<section ", "<section data-block ", 1)


def comparison_document(data: dict, names: list[str], width: int) -> str:
    themes = []
    for name in names:
        renderer = _PreviewRenderer({**data, "theme": name})
        themes.append({
            "name": name,
            "label": renderer.s["label"],
            "brief": render.PRESETS[name]["brief"],
            "accent": renderer.s["palette"]["accent"],
            "body": renderer.render_without_images(),
        })
    # Insert the JSON last. Literal template tokens in the manuscript stay untouched.
    model = {"themes": themes, "chapters": [str(s["title"]) for s in data["sections"]]}
    return PAGE.replace("__WIDTH__", str(width)).replace("__MODEL__", render.js_json(model))


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>排版对照 · WeChat Article Studio</title>
<style>
*{box-sizing:border-box}
:root{--width:__WIDTH__px;--ink:#1e3530;--green:#14624f;--line:#cddad3}
body{margin:0;background:#f2f5f1;color:var(--ink);font:15px/1.55 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1080px;margin:auto;padding:28px 32px}
header,.bar,.control,.tools{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header,.bar,.tools{justify-content:space-between}
header{border-bottom:1px solid var(--line);padding-bottom:17px}
.brand{font-size:13px;font-weight:700;letter-spacing:.06em;color:var(--green)}
h1{font-family:Georgia,"Songti SC","SimSun",serif;font-size:30px;letter-spacing:.04em;margin:4px 0}
p{margin:0;color:#4f675f;font-size:14px}
button,select{font:inherit;color:inherit;background:white;border:1px solid #b5c9bf;
  border-radius:7px;padding:8px 12px;cursor:pointer;max-width:100%}
button:hover,select:hover{border-color:var(--green)}
button:focus-visible,select:focus-visible{outline:3px solid #448c76;outline-offset:3px}
button{background:var(--green);color:white;border-color:var(--green);font-size:14px}
.control{gap:8px;font-size:14px;min-width:0}
.tools{margin-top:16px}
.jump{flex:1}
#chapter{min-width:0;width:min(320px,100%);text-overflow:ellipsis}
#sync{accent-color:var(--green);width:17px;height:17px;margin:0}
#sync:focus-visible{outline:3px solid #448c76;outline-offset:3px}
[hidden]{display:none}
.grid:has(>article:only-child){grid-template-columns:minmax(0,1fr)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:32px;margin-top:20px}
article{width:min(100%,var(--width));justify-self:center;display:grid;grid-template-rows:auto 1fr auto;min-width:0}
.bar{padding-left:12px;border-left:4px solid var(--accent);gap:8px}
article select{font-weight:650;flex:1;min-width:130px}
article p{padding:10px 0 14px}
iframe{display:block;width:100%;height:clamp(510px,65vh,840px);border:none;background:white;
  border-radius:5px;box-shadow:0 3px 15px #1c423013,0 0 0 1px #1c42301c}
footer{padding:20px 0 0;color:#576d63;text-align:center;font-size:13px}
code{font-family:ui-monospace,monospace;color:var(--green)}
@media(max-width:760px){.jump{flex-basis:100%}#chapter{flex:1}main{padding:18px 14px}.grid{grid-template-columns:1fr;gap:28px}h1{font-size:26px}}
</style>
</head>
<body>
<main>
<header>
  <div><div class="brand">WECHAT ARTICLE STUDIO</div><h1>排版对照</h1>
  <p>为同一篇稿件挑选两种样式。选好后，把预设名填入稿件的 <code>theme</code> 字段。</p></div>
  <label class="control">预览宽度上限 <select id="width"></select></label>
</header>
<div class="tools">
  <label class="control jump">定位到
    <select id="chapter"><option value="">选择章节</option><option value="top">文章开头</option></select>
  </label>
  <label class="control"><input id="sync" type="checkbox" checked>同步滚动两栏</label>
</div>
<div class="grid"></div>
<template id="panel">
  <article>
    <div class="bar"><select></select><button type="button">复制预设名</button></div>
    <p></p>
    <iframe sandbox="allow-same-origin"></iframe>
  </article>
</template>
<footer role="status">图片以编号占位。离线预览仅供选版，发布前请在微信编辑器和手机上复核。</footer>
<noscript>请启用 JavaScript 或使用常规画廊查看排版。</noscript>
</main>
<script>
const {themes, chapters} = __MODEL__;
const width = document.querySelector('#width');
const statusLine = document.querySelector('footer');
const helpText = statusLine.textContent;
for (const size of [...new Set([375,390,414,__WIDTH__])].sort((a,b)=>a-b)) {
  width.add(new Option(size + ' px', size, false, size === __WIDTH__));
}
const jump = document.querySelector('#chapter');
const sync = document.querySelector('#sync');
const panes = [];
let active;
chapters.forEach((title,i)=>jump.add(new Option((i+1)+' · '+title, i+1)));
jump.add(new Option('文章末尾','end'));
sync.parentElement.hidden = themes.length < 2;

// Match paragraphs, not raw scrollTop values. Fonts and heading sizes vary by preset.
function measure(pane) {
  const doc = pane.frame.contentDocument;
  const root = doc.scrollingElement;
  pane.width = root.clientWidth;
  pane.height = root.clientHeight;
  pane.limit = Math.max(0, root.scrollHeight - root.clientHeight);
  const blocks = [...doc.querySelectorAll('[data-chapter],[data-block]')];
  pane.points = [0, ...blocks.map(el => el.getBoundingClientRect().top + root.scrollTop),
    root.scrollHeight];
  pane.sections = new Map();
  blocks.forEach((el,i) => {
    if (el.dataset.chapter) pane.sections.set(el.dataset.chapter, i+1);
  });
}
function position(pane) {
  const y = pane.frame.contentDocument.scrollingElement.scrollTop;
  if (y === 0) return 0;
  if (y >= pane.limit - 1) return Infinity;
  const points = pane.points;
  let i = 0;
  while (i+1 < points.length && points[i+1] <= y) i++;
  return i + (y - points[i]) / Math.max(1,points[i+1]-points[i]);
}
function restore(pane, place) {
  pane.place = place;
  if (!pane.ready) return;
  const i = Math.floor(place);
  const points = pane.points;
  const y = i >= points.length-1 ? pane.limit :
    points[i] + (place-i) * (points[i+1]-points[i]);
  const root = pane.frame.contentDocument.scrollingElement;
  root.scrollTop = Math.min(y,pane.limit);
  pane.expected = root.scrollTop;
}
function align(source) {
  for (const other of panes) if (source !== other) restore(other,source.place);
}
function connect(pane) {
  const doc = pane.frame.contentDocument;
  if (!doc || !doc.querySelector('[data-chapter]')) return;
  pane.ready = true;
  measure(pane);
  restore(pane,pane.place);
  doc.addEventListener('scroll', () => {
    if (!pane.ready || pane.frame.contentDocument !== doc) return;
    // ResizeObserver will remeasure after reflow. A scroll event can arrive first.
    const root = doc.scrollingElement;
    if (root.clientWidth !== pane.width || root.clientHeight !== pane.height) return;
    if (Math.abs(root.scrollTop - pane.expected) < 0.5) return;
    pane.expected = NaN;
    active = pane;
    pane.place = position(pane);
    if (sync.checked) align(pane);
  }, {passive:true});
}
const observer = new ResizeObserver(entries => {
  for (const pane of panes) {
    if (!pane.ready || !entries.some(entry => entry.target === pane.frame)) continue;
    measure(pane);
    restore(pane,pane.place);
  }
});
width.onchange = () => document.documentElement.style.setProperty('--width',width.value+'px');
sync.onchange = () => {
  if (sync.checked) align(active || panes[0]);
};
jump.onchange = () => {
  if (!jump.value) return;
  const label = jump.selectedOptions[0].textContent;
  const first = panes.find(pane=>pane.ready);
  if (first) {
    const place = jump.value === 'end' ? Infinity : first.sections.get(jump.value) || 0;
    panes.forEach(pane => restore(pane,place));
    statusLine.textContent = '已定位到'+label+'。';
  }
  jump.value = '';
};
for (const index of themes.slice(0,2).keys()) {
  const panel = document.querySelector('#panel').content.firstElementChild.cloneNode(true);
  const select = panel.querySelector('select');
  const button = panel.querySelector('button');
  const description = panel.querySelector('p');
  description.setAttribute('aria-live','polite');
  const preview = panel.querySelector('iframe');
  const pane = {frame:preview, place:0, ready:false};
  panes.push(pane);
  preview.onload = () => connect(pane);
  observer.observe(preview);
  select.setAttribute('aria-label','第'+(index+1)+'套排版');
  themes.forEach((item,i)=>select.add(new Option(item.label+' · '+item.name,i)));
  select.value = String(index);
  const update = () => {
    const item = themes[select.selectedIndex];
    panel.style.setProperty('--accent',item.accent);
    button.textContent = '复制预设名';
    description.textContent = item.brief;
    preview.title = item.label+'正文预览';
    pane.ready = false;
    preview.srcdoc = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'+
      '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;">'+
      '<style>html{overflow-anchor:none}body{margin:0;overflow-wrap:anywhere}</style></head><body>'+item.body+'</body></html>';
    statusLine.textContent = helpText;
  };
  select.onchange = update;
  button.onclick = async () => {
    const name = themes[select.selectedIndex].name;
    try {
      await navigator.clipboard.writeText(name);
      if (themes[select.selectedIndex].name !== name) return;
      button.textContent = '已复制';
      statusLine.textContent = '已复制预设名 '+name+'，可粘贴到 theme 字段。';
    } catch {
      if (themes[select.selectedIndex].name !== name) return;
      description.textContent = '浏览器无法写入剪贴板，请手动复制预设名 '+name;
    }
  };
  document.querySelector('.grid').append(panel);
  update();
}
</script>
</body>
</html>
"""
