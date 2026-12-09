# Visual summary (`note.html`)

Purpose: a page the user stores locally and comes back to in order to recall the video's structure and lessons in a minute, without re-watching it.

## Requirements

1. **One self-contained file that works offline.** Use inline `<style>` and `<script>` only. No CDN scripts, web fonts, external stylesheets, or remote images: the user opens it from disk with no internet, and it must look the same in five years. Ordinary `<a href>` links to YouTube timestamps and to `transcript.html` are fine.
2. **Simplified Chinese**, with English terms in parentheses on first use.
3. **Content:**
   - **Header:** Chinese title (plus the original title if it isn't Chinese), channel, duration, video link, and a 1–2 sentence thesis.
   - **Key takeaways:** the 3–5 most important lessons overall, above the tabs.
   - **Tab "思维导图" (mind map):** thesis or title at the centre, sections as branches (clockwise in video order), takeaways as leaves. Clicking a branch folds or unfolds it; clicking a leaf opens its card.
   - **Tab "卡片与时间线":** a timeline listing every section with its start time, plus one card per section with a title, time range (linked to YouTube), a "文字稿 →" link to the section's first paragraph in `transcript.html?card=<card-id>#Pxxx`, and 2–5 takeaways. The `card` query lets the transcript's side rail return to that card.

## The mind map is built from the cards

You don't write the mind map separately. The starter's script draws it from the cards when the page opens:

| Map element | Taken from | Override |
|---|---|---|
| Centre | `.hero h1` | Put `data-mm-root` on another element, e.g. the thesis |
| Branch | the card's `<h2>` | `<article class="card" data-mm="短标题">` |
| Leaf | the `<b>` label at the start of each takeaway `<li>` | `<li data-mm="短标签">` |

So **start every takeaway with a short bold label**, e.g. `<li><b>护城河来源</b>：网络效应让……</li>`. Leaves are cut off after two lines, so labels of about 4–14 Chinese characters read best on the map, and the full sentence stays on the card.

If the video's real structure isn't the section order (e.g. a framework with three pillars that recur throughout), define `window.MINDMAP = {label, children: [{label, target: "card-id", children: [{label}]}]}` in a `<script>` placed before the starter's main script. The map then uses that tree instead.

## Shape the cards to the video

There's no fixed layout for the cards tab. Pick a structure that matches the content, the way a good editor would:

| Video type | Useful additions |
|---|---|
| Lecture / explainer | Definitions box, the core framework drawn with `.flow` boxes and arrows, worked example |
| Interview / podcast | Speaker labels, viewpoint cards per guest, where they agree vs disagree (`.grid-2`) |
| Tutorial / how-to | Numbered steps, prerequisites, common pitfalls |
| Finance / business | Key-numbers `.stats` or table, bull vs bear case, risks |
| Debate / comparison | Side-by-side columns, verdict |
| News / commentary | Facts separated from opinions, `.note` for unsupported claims |

**Sections** come from real topic shifts in the content, not from fixed time slices. A 20–60 minute video typically has 5–12 sections. Each section's time range and first paragraph ID come from `source_paragraphs.txt`.

## Starter

`assets/starter.html` already has the colour variables, header, tabs, the mind map, timeline, cards, editable thesis / takeaways / card lists, the per-card note pad (添加笔记, Markdown or plain text, 预览/编辑, thin scrollbar), and the top-right「更新笔记」button that writes `note.html` back into its own folder. Copy it to `<out_dir>/note.html`, replace every 【…】 placeholder and `VIDEO_ID`, and restructure the cards freely. Leave the main `<script>` alone unless something is broken: it mounts the note pads and the save button, and rewriting it drops those.

## Self-check before finishing

1. Search the file for `<script[^>]*\bsrc=`, `<link[^>]*https?:`, `@import`, and `url\(["']?https?:`. There should be no matches.
2. Search for `【` and `VIDEO_ID`. There should be no placeholders left.
3. Every timeline `href="#id"` must match a card `id`.
4. Every card takeaway `<li>` must start with a `<b>` label.
5. If there's no `transcript.html`, remove the "完整文字稿与翻译 →" tab link and the cards' "文字稿 →" links.
