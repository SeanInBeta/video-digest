# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Assemble the bilingual transcript as transcript.md and transcript.html (offline, searchable).

Usage:
  uv run build_transcript.py <out_dir>

Reads:
  <out_dir>/transcript.json         (written by fetch_transcript.py)
  <out_dir>/speakers.md             (optional - only for videos with 2+ speakers, written by Claude)
  <out_dir>/translation_zh*.md      (written by Claude, any number of parts, sorted by name; later parts win)

Writes:
  <out_dir>/source_blocks.txt       one block per line, e.g. "[P012b 00:07:31 李录] text" - translate from this
  <out_dir>/transcript.md, <out_dir>/transcript.html

speakers.md - one line per speaker change, in chronological order ("#" lines are comments):
  P001 | 主持人                                  -> speaker from the start of P001
  P001 | Uh it's a great question, Tano. | 李录   -> speaker from this exact text inside P001
A paragraph cut by speaker changes becomes blocks P001a, P001b, ...; other paragraphs keep their ID.
Consecutive blocks of the same speaker form one turn: 主持人, 李录, 主持人, 李录, ...

Translation files - one block per line, tag at line start (extra text inside the brackets is ignored):
  [P001a] 第一块的中文翻译……
  [P002] 第二段……

Prints a JSON summary. Exit 1 if translations are missing (files still written);
exit 2 if speakers.md has errors (nothing written).
"""

from __future__ import annotations

import html
import json
import re
import string
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep the skill folder free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_transcript import build_paragraphs, hms  # noqa: E402

TAG_RE = re.compile(r"^\[(P\d+[a-z]?)(?:\s[^\]]*)?\]\s*(.*)$")
NOISE_RE = re.compile(r">>|\[(?:clears throat|snorts|coughs?|sighs?)\]", re.I)
SOURCE_LABEL = {"native": "YouTube 原生字幕", "generated": "AI 转录（Supadata）"}
SPEAKER_COLORS = ["#2f6feb", "#d9480f", "#2f9e44", "#ae3ec9", "#0c8599", "#c2255c"]


def tidy(text: str) -> str:
    """Drop caption noise (speaker-change markers '>>', [clears throat] ...) for display."""
    return re.sub(r"\s+", " ", NOISE_RE.sub(" ", text)).strip()


def parse_translations(files: list[Path]) -> dict[str, str]:
    out: dict[str, list[str]] = {}
    for f in files:
        current = None
        for line in f.read_text(encoding="utf-8").splitlines():
            m = TAG_RE.match(line.strip())
            if m:
                current = m.group(1)
                out[current] = [m.group(2)] if m.group(2) else []
            elif current and line.strip():
                out[current].append(line.strip())
    return {k: " ".join(v).strip() for k, v in out.items() if " ".join(v).strip()}


def segment_offsets(doc: dict) -> dict[str, list]:
    """Per paragraph: [[char offset, start ms], ...]. Rebuilt for transcripts fetched before this was stored."""
    paras = doc["paragraphs"]
    if all("seg_offsets" in p for p in paras):
        return {p["id"]: p["seg_offsets"] for p in paras}
    try:
        rebuilt = build_paragraphs(doc["segments"], str(doc["transcript"]["lang"]))
        if [p["text"] for p in rebuilt] == [p["text"] for p in paras]:
            return {p["id"]: p["seg_offsets"] for p in rebuilt}
    except Exception:
        pass
    return {p["id"]: [[0, p["start_ms"]]] for p in paras}


def time_at(offsets: list, pos: int, default: int) -> int:
    t = default
    for off, ms in offsets or []:
        if off > pos:
            break
        t = ms
    return t


def parse_speakers(path: Path, paras: list[dict]):
    """Return ({para_id: [(char_pos, speaker), ...]}, errors). ({}, []) means: no speaker split."""
    by_id = {p["id"]: i for i, p in enumerate(paras)}
    cuts: dict[str, list] = {}
    errors: list[str] = []
    last = (-1, -1)
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [x.strip() for x in line.split("|")]
        if len(parts) not in (2, 3) or not all(parts):
            errors.append(f"line {n}: expected 'P012 | speaker' or 'P012 | exact text | speaker'")
            continue
        pid, speaker = parts[0], parts[-1]
        if pid not in by_id:
            errors.append(f"line {n}: unknown paragraph {pid}")
            continue
        idx, text = by_id[pid], paras[by_id[pid]]["text"]
        if len(parts) == 2:
            pos = 0
        else:
            anchor = parts[1].strip('"“”')
            after = last[1] + 1 if idx == last[0] else 0
            pos = text.find(anchor, after)
            if pos < 0:
                pos = text.lower().find(anchor.lower(), after)
            if pos < 0:
                errors.append(f"line {n}: text not found in {pid} (after any earlier cut): {anchor!r}")
                continue
        if (idx, pos) <= last:
            errors.append(f"line {n}: out of order - list speaker changes chronologically")
            continue
        cuts.setdefault(pid, []).append((pos, speaker))
        last = (idx, pos)
    first = paras[0]["id"]
    if cuts and not errors and (first not in cuts or cuts[first][0][0] != 0):
        errors.append(f"the first line must give the speaker at the start of {first}, e.g. '{first} | 主持人'")
    return cuts, errors


def build_blocks(paras: list[dict], cuts: dict, offsets: dict) -> list[dict]:
    blocks, speaker = [], None
    for p in paras:
        text, pc = p["text"], list(cuts.get(p["id"], []))
        if pc and pc[0][0] == 0:
            speaker = pc.pop(0)[1]
        bounds = [0] + [c[0] for c in pc] + [len(text)]
        speakers = [speaker] + [c[1] for c in pc]
        pieces = [(a, tidy(text[a:b]), s) for a, b, s in zip(bounds, bounds[1:], speakers)]
        pieces = [x for x in pieces if x[1]]
        for k, (a, t, s) in enumerate(pieces):
            start = time_at(offsets.get(p["id"]), a, p["start_ms"])
            blocks.append({"id": p["id"] if len(pieces) == 1 else p["id"] + string.ascii_lowercase[k],
                           "para": p["id"], "first_of_para": k == 0,
                           "start_ms": start, "start": hms(start), "speaker": s, "text": t})
        speaker = speakers[-1]
    return blocks


def group_turns(blocks: list[dict]) -> list[list[dict]]:
    turns: list[list[dict]] = []
    for b in blocks:
        if turns and turns[-1][0]["speaker"] == b["speaker"]:
            turns[-1].append(b)
        else:
            turns.append([b])
    return turns


def build_md(v, t, turns, tr, is_zh, speakers) -> str:
    source = SOURCE_LABEL.get(t.get("source"), t.get("source"))
    lang_line = f"{t['lang']}（中文原文，无需翻译）" if is_zh else f"{t['lang']} → 简体中文"
    lines = [f"# {v['title']}", "",
             f"- 频道：{v.get('channel') or '未知'}",
             f"- 时长：{v.get('duration_hms')}",
             f"- 链接：{v['url']}",
             f"- 字幕来源：{source}",
             f"- 语言：{lang_line}"]
    if speakers:
        lines.append(f"- 说话人：{'、'.join(speakers)}")
    lines += ["", "---", ""]
    link = lambda b: f"{v['url']}&t={b['start_ms'] // 1000}s"  # noqa: E731
    for turn in turns:
        if speakers:
            lines += [f"## {turn[0]['speaker']} · [{turn[0]['start']}]({link(turn[0])})", ""]
        for b in turn:
            lines += [f"**[{b['start']}]({link(b)})** · {b['id']}", "", b["text"], ""]
            if not is_zh:
                zh = tr.get(b["id"])
                lines += [f"> {zh}" if zh else f"> ⚠️ 缺少翻译（{b['id']}）", ""]
    return "\n".join(lines)


HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ · 文字稿</title>
<style>
  :root { --bg:#f6f6f3; --surface:#fff; --text:#1f2328; --muted:#646c75; --border:#e2e2dd; --accent:#2f6feb;
          --accent-soft:#e9f0fd; --zh-bg:#f3f7ff; --mark:#ffe08a; --warn:#b35900;
          --font:"Microsoft YaHei UI","Microsoft YaHei","PingFang SC","Noto Sans CJK SC","Segoe UI",system-ui,sans-serif;
          --mono:ui-monospace,"Cascadia Mono",Consolas,monospace; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#111317; --surface:#1a1d23; --text:#e5e7eb; --muted:#9aa3ad; --border:#2c3139; --accent:#79a8ff;
            --accent-soft:#1c2a42; --zh-bg:#18202e; --mark:#6b5300; --warn:#f0a050; }
  }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:16px/1.8 var(--font); }
  a { color:var(--accent); text-decoration:none; } a:hover { text-decoration:underline; }
  .shell { display: grid; grid-template-columns: 132px minmax(0, 1fr); gap: 28px; max-width: 1100px;
           margin: 0 auto; padding: 24px 20px 80px; align-items: start; }
  .rail { position: sticky; top: 16px; display: flex; flex-direction: column; gap: 10px; }
  .back { font-size: .9rem; }
  .page { max-width: none; margin: 0; padding: 0 0 50vh; }
  h1 { font-size: 1.6rem; line-height: 1.35; margin: 0 0 10px; }
  .chip { display:inline-block; padding:2px 10px; margin:0 6px 6px 0; border:1px solid var(--border); border-radius:999px;
          font-size:.85rem; color:var(--muted); background:var(--surface); }
  .chip .who { color: var(--c); font-weight: 700; }
  .seg { display: flex; flex-direction: column; }
  .seg button { font: inherit; font-size: .88rem; width: 100%; text-align: left; padding: 6px 10px;
                border: 1px solid var(--border); background: var(--surface); color: var(--text); cursor: pointer; }
  .seg button:first-child { border-radius: 8px 8px 0 0; }
  .seg button:last-child { border-radius: 0 0 8px 8px; }
  .seg button + button { border-top: 0; }
  .seg button[aria-pressed="true"] { background: var(--accent); color: #fff; border-color: var(--accent); }
  #q { width: 100%; font: inherit; font-size: .85rem; padding: 6px 8px; border: 1px solid var(--border);
       border-radius: 8px; background: var(--surface); color: var(--text); }
  #count { color: var(--muted); font-size: .8rem; }
  .turn { border-left: 4px solid var(--c); padding: 4px 0 4px 14px; margin: 26px 0; }
  .spk { display: flex; align-items: baseline; gap: 10px; margin-bottom: 2px; }
  .spk .who { font-weight: 700; color: var(--c); font-size: 1.02rem; }
  .p { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px;
       margin: 10px 0; scroll-margin-top: 16px; }
  .p.reading { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
  .anchor { display: block; scroll-margin-top: 16px; }
  .ts { font: 13px/1.4 var(--mono); }
  .pid { font: 12px/1.4 var(--mono); color: var(--muted); margin-left: 8px; }
  .orig, .zh { margin: 6px 0 0; }
  .zh { background: var(--zh-bg); border-radius: 6px; padding: 6px 10px; }
  .missing { color: var(--warn); }
  body.mode-orig .zh, body.mode-zh .orig { display: none; }
  body.mode-zh .zh { background: none; padding: 0; }
  ::highlight(q) { background-color: var(--mark); color: inherit; }
  @media (max-width: 800px) {
    .shell { grid-template-columns: 1fr; padding: 16px 16px 64px; }
    .rail { position: static; flex-direction: row; flex-wrap: wrap; align-items: center; }
    .seg { flex-direction: row; }
    .seg button { width: auto; }
    .seg button:first-child { border-radius: 8px 0 0 8px; }
    .seg button:last-child { border-radius: 0 8px 8px 0; }
    .seg button + button { border-top: 1px solid var(--border); border-left: 0; }
    #q { width: 180px; }
  }
  @media print { .rail { display: none; } .p { break-inside: avoid; border-color: #bbb; } }
</style>
</head>
<body class="mode-both">
<div class="shell">
<aside class="rail">
  __BACK__
  __SEG__
  <input id="q" type="search" placeholder="搜索…" autocomplete="off">
  <span id="count"></span>
</aside>
<div class="page">
  <h1>__TITLE__</h1>
  __CHIPS__
  <main id="list">
__BODY__
  </main>
</div>
</div>
<script>
  const back = document.getElementById('back');
  const body = document.body;
  const items = [...document.querySelectorAll('.p')];
  const cardStarts = __CARD_STARTS__;
  function cardFor(id) {
    const n = parseInt(String(id).replace(/\\D/g, ''), 10);
    let found = cardStarts.length ? cardStarts[0][1] : '';
    for (const [start, card] of cardStarts) if (n >= start) found = card;
    return found;
  }
  let lastY = window.scrollY, dir = 1;
  function markReading() {
    const line = window.innerHeight / 2;
    const visible = items.filter(p => !p.hidden);
    let current = null;
    if (window.scrollY <= 1) current = visible[0] || null;
    else if (dir >= 0) {
      for (const p of visible) {
        if (p.getBoundingClientRect().top <= line) current = p;
        else break;
      }
    } else {
      for (const p of visible) {
        if (p.getBoundingClientRect().bottom >= line) { current = p; break; }
      }
    }
    items.forEach(p => p.classList.toggle('reading', p === current));
    if (current && back && cardFor(current.id)) back.href = 'note.html#' + cardFor(current.id);
  }
  let readingTick = 0;
  window.addEventListener('scroll', () => {
    const y = window.scrollY;
    if (y !== lastY) dir = y > lastY ? 1 : -1;
    lastY = y;
    if (readingTick) return;
    readingTick = requestAnimationFrame(() => { readingTick = 0; markReading(); });
  }, { passive: true });
  document.querySelectorAll('.seg button').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.seg button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    body.className = 'mode-' + b.dataset.mode;
    markReading();
  }));
  const q = document.getElementById('q'), count = document.getElementById('count');
  function search() {
    const term = q.value.trim().toLowerCase();
    const ranges = [];
    let shown = 0;
    items.forEach(p => {
      const hit = !term || p.textContent.toLowerCase().includes(term);
      p.hidden = !hit;
      if (!hit) return;
      shown++;
      if (!term) return;
      p.querySelectorAll('.orig, .zh').forEach(el => {
        const node = el.firstChild;
        if (!node || node.nodeType !== 3) return;
        const text = node.textContent.toLowerCase();
        for (let i = text.indexOf(term); i >= 0; i = text.indexOf(term, i + term.length)) {
          const r = new Range(); r.setStart(node, i); r.setEnd(node, i + term.length); ranges.push(r);
        }
      });
    });
    // Hide speaker turns whose blocks are all filtered out.
    document.querySelectorAll('.turn').forEach(t => { t.hidden = !t.querySelector('.p:not([hidden])'); });
    if (window.CSS && CSS.highlights) {
      CSS.highlights.clear();
      if (ranges.length) CSS.highlights.set('q', new Highlight(...ranges));
    }
    count.textContent = term ? `匹配 ${shown} 段` : `共 ${items.length} 段`;
  }
  q.addEventListener('input', search);
  search();
  markReading();
  window.addEventListener('load', markReading);
  window.addEventListener('hashchange', markReading);
</script>
</body>
</html>
"""


def card_starts(note_html: Path) -> list[list]:
    """Paragraph number → card id, from note.html links like transcript.html?card=s2#P003."""
    if not note_html.exists():
        return []
    text = note_html.read_text(encoding="utf-8")
    found: dict[str, int] = {}
    for card, para in re.findall(r'transcript\.html\?card=(s\d+)#P(\d+)', text):
        n = int(para)
        if card not in found or n < found[card]:
            found[card] = n
    return [[n, card] for card, n in sorted(found.items(), key=lambda item: item[1])]


def build_html(v, t, turns, tr, is_zh, speakers, has_visual: bool, starts: list[list] | None = None) -> str:
    e = html.escape
    colors = {s: SPEAKER_COLORS[i % len(SPEAKER_COLORS)] for i, s in enumerate(speakers)}
    source = SOURCE_LABEL.get(t.get("source"), t.get("source"))
    chips = [v.get("channel") or "未知频道", f"时长 {v.get('duration_hms')}", source,
             f"{t['lang']}（中文原文）" if is_zh else f"{t['lang']} → 简体中文"]
    chips_html = "".join(f'<span class="chip">{e(str(c))}</span>' for c in chips)
    if speakers:
        chips_html += ('<span class="chip">说话人：' + " · ".join(
            f'<span class="who" style="--c:{colors[s]}">{e(s)}</span>' for s in speakers) + "</span>")
    chips_html += f'<span class="chip"><a href="{e(v["url"])}">在 YouTube 观看</a></span>'
    seg = "" if is_zh else (
        '<div class="seg" role="group" aria-label="显示">'
        '<button type="button" data-mode="both" aria-pressed="true">双语</button>'
        '<button type="button" data-mode="orig" aria-pressed="false">仅原文</button>'
        '<button type="button" data-mode="zh" aria-pressed="false">仅中文</button></div>'
    )

    def block_html(b) -> str:
        link = f'{v["url"]}&t={b["start_ms"] // 1000}s'
        # Keep "#P030" working for links from note.html when P030 was split into P030a/P030b.
        anchor = f'<span class="anchor" id="{b["para"]}"></span>' if b["id"] != b["para"] and b["first_of_para"] else ""
        parts = [anchor, f'<article class="p" id="{b["id"]}">',
                 f'<a class="ts" href="{e(link)}">{b["start"]}</a><span class="pid">{b["id"]}</span>',
                 f'<p class="orig">{e(b["text"])}</p>']
        if not is_zh:
            zh = tr.get(b["id"])
            parts.append(f'<p class="zh">{e(zh)}</p>' if zh else f'<p class="zh missing">⚠️ 缺少翻译（{b["id"]}）</p>')
        parts.append("</article>")
        return "    " + "".join(parts)

    out = []
    for turn in turns:
        if speakers:
            s, first = turn[0]["speaker"], turn[0]
            out.append(f'  <section class="turn" style="--c:{colors.get(s, "#888")}">'
                       f'<div class="spk"><span class="who">{e(s or "未知")}</span>'
                       f'<a class="ts" href="{e(v["url"])}&t={first["start_ms"] // 1000}s">{first["start"]}</a></div>')
        out += [block_html(b) for b in turn]
        if speakers:
            out.append("  </section>")
    back = '<a class="back" id="back" href="note.html">← 返回卡片</a>' if has_visual else ""
    return (HTML_TEMPLATE
            .replace("__TITLE__", e(v["title"]))
            .replace("__BACK__", back)
            .replace("__CHIPS__", chips_html)
            .replace("__SEG__", seg)
            .replace("__BODY__", "\n".join(out))
            .replace("__CARD_STARTS__", json.dumps(starts or [], ensure_ascii=False)))


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)

    out_dir = Path(sys.argv[1])
    doc = json.loads((out_dir / "transcript.json").read_text(encoding="utf-8"))
    v, t, paras = doc["video"], doc["transcript"], doc["paragraphs"]
    is_zh = str(t["lang"]).lower().startswith("zh")

    cuts, errors = {}, []
    spath = out_dir / "speakers.md"
    if spath.exists():
        cuts, errors = parse_speakers(spath, paras)
    if errors:
        print(json.dumps({"status": "speaker_errors", "speakers_file": str(spath), "errors": errors},
                         ensure_ascii=False, indent=2))
        sys.exit(2)

    blocks = build_blocks(paras, cuts, segment_offsets(doc))
    speakers = list(dict.fromkeys(b["speaker"] for b in blocks if b["speaker"])) if cuts else []
    turns = group_turns(blocks) if speakers else [blocks]

    files = sorted(out_dir.glob("translation_zh*.md"))
    tr = {} if is_zh else parse_translations(files)
    ids = {b["id"] for b in blocks}
    missing = [] if is_zh else [b["id"] for b in blocks if b["id"] not in tr]
    unused = sorted(k for k in tr if k not in ids)

    (out_dir / "source_blocks.txt").write_text(
        "\n".join(f"[{b['id']} {b['start']}{' ' + b['speaker'] if speakers else ''}] {b['text']}" for b in blocks) + "\n",
        encoding="utf-8")
    md_path, html_path = out_dir / "transcript.md", out_dir / "transcript.html"
    md_path.write_text(build_md(v, t, turns, tr, is_zh, speakers), encoding="utf-8")
    html_path.write_text(build_html(
        v, t, turns, tr, is_zh, speakers, (out_dir / "note.html").exists(),
        card_starts(out_dir / "note.html")), encoding="utf-8")

    print(json.dumps({
        "status": "ok" if not missing else "missing_translations",
        "transcript_md": str(md_path),
        "transcript_html": str(html_path),
        "source_blocks": str(out_dir / "source_blocks.txt"),
        "paragraphs": len(paras),
        "blocks": len(blocks),
        "speakers": speakers,
        "turns": len(turns) if speakers else 0,
        "translated": 0 if is_zh else len(blocks) - len(missing),
        "missing": missing,
        "unused_translations": unused,
        "translation_files": [f.name for f in files],
    }, ensure_ascii=False, indent=2))
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
