---
name: video-digest
description: Summarize YouTube videos into Simplified Chinese digests using the Supadata transcript API — a TL;DR with key takeaways, an offline visual HTML page (mind map + section cards + timeline), and a full timestamped transcript with Simplified Chinese translation as searchable HTML and Markdown. Use this whenever the user shares a YouTube link (youtube.com, youtu.be, Shorts) and wants a summary, notes, key points, takeaways, transcript, captions/subtitles, translation, mind map or visual overview — even if they only paste a link with "总结一下", "what's this video about", or "帮我看看这个视频". Also covers 视频总结, 字幕, 逐字稿, 视频翻译 requests for YouTube.
---

# Video Digest

Turn a YouTube video into up to three outputs, written in Simplified Chinese:

| Mode | File | What it is |
|---|---|---|
| TL;DR | `tldr.md` (also shown in chat) | Thesis, timestamped bullet points, a few key takeaways |
| Visual | `note.html` | Offline single-file page with two tabs: a mind map, and section cards + a timeline of all sections |
| Transcript | `transcript.html` + `transcript.md` | Timestamped original blocks, each followed by its Simplified Chinese translation. Interviews are laid out turn by turn (主持人 → 嘉宾 → …). The HTML version adds search and original / Chinese / both views |

`<skill>` below means the absolute path of this skill's folder. Run commands from the user's current working directory — outputs go to `./video-notes/<date>_<video-id>_<title>/` there.

**Run scripts with `uv run`, not `python`.** Each script declares its dependencies in a `# /// script` header, and `uv run` installs them into a cached environment on first use. The user's global Python is managed by uv and refuses `pip install`, so never suggest pip. If `uv` isn't found, tell the user to install it (https://docs.astral.sh/uv/) rather than working around it.

## Ground rules

- **API key.** Never ask the user to paste the key into chat, and never read, print, or pass it on a command line. It lives in Windows Credential Manager and the scripts read it themselves. Chat transcripts are stored, so a pasted key is a leaked key.
- **Credits.** Supadata bills per call. A captioned video costs 1 credit. AI transcription costs 2 credits per minute and needs the user's explicit approval every time — the fetch script enforces this by stopping with `needs_confirmation`. Don't pass `--allow-generate` without that approval.
- **Language.** Write all outputs in Simplified Chinese. On first use, keep technical terms, acronyms and names in English inside full-width parentheses, e.g. 自由现金流（Free Cash Flow）. The user reads Chinese fastest but needs the English term for precision and later searching.
- **YouTube only.** For other platforms, say they're not supported yet.

## Step 1 — Fetch the transcript

```bash
uv run "<skill>/scripts/fetch_transcript.py" "<youtube-url>"
```

The script prints a JSON object. Act on `status`:

| `status` | Exit | What to do |
|---|---|---|
| `ok` | 0 | Continue. Note `out_dir`, `is_long`, `needs_translation`, `paragraph_count`, `char_count`, `credits_used_this_run`. |
| `needs_confirmation` | 3 | The video has no captions. Ask the user (AskUserQuestion) with title, duration, and `estimated_credits`, plus credits already spent (`credits_used_this_run`). On yes, rerun with `--allow-generate --max-credits <estimated_credits>`. On no, stop — nothing more is charged. |
| `key_missing` | 4 | Tell the user to run `setup_command` in their own PowerShell window (hidden input), then `--verify`. Don't run it for them: it needs their key typed interactively. |
| `error` | 2 / 5 | Explain `error` + `message`. `not_youtube`: unsupported link. `unauthorized`: key wrong or revoked → the user reruns `uv run "<skill>/scripts/setup_key.py"`. `limit-exceeded`: out of credits or rate-limited. `not-found` / `forbidden`: private, deleted, or region-locked video. |

Results are cached in `out_dir`, so rerunning is free. Use `--refresh` only if the user asks to re-fetch.

**Caption language.** Supadata returns the *first* available language when the requested one is missing, and that's often a YouTube auto-translation (e.g. Arabic for an English talk). The script guesses the original from the title's script (Chinese characters → zh, kana → ja, hangul → ko, otherwise en) and re-asks once for the best match, at 1 extra credit. Re-uploads often have a Chinese title over English speech. After fetching, check that `lang` fits the speaker. If it doesn't, rerun with `--lang <code>` from `available_langs`: a cached transcript in another language is fetched again automatically (1 credit).

## Step 2 — Decide which outputs

1. If the user's request already says what they want ("just a TL;DR", "给我字幕翻译", "做个可视化页面"), do exactly that.
2. Otherwise, if `is_long` is true (over 20 minutes), produce all three without asking.
3. Otherwise, ask with AskUserQuestion (multiSelect) which of the three they want.

## Step 3 — Read the whole transcript

`<out_dir>/source_paragraphs.txt` has one paragraph per line: `[P012 00:07:31] text`. Read all of it before writing anything — summaries that only reflect the first third of a video are the most common failure. If `char_count` is above ~60,000, read it in chunks (Read with offset/limit; one line = one paragraph) and keep running notes per section: start time, topic, key points, numbers.

YouTube captions — especially auto-generated ones — lack punctuation and mis-hear names and jargon. Infer the intended term from context (e.g. "rock" in a talk on capital returns → ROCE) and use it consistently across all outputs. If you're unsure about a term, mention it in the final report.

While reading, note **who is speaking**: one speaker, a host and a guest, or a panel. Interviews and Q&As get a transcript laid out turn by turn (主持人 → 嘉宾 → 主持人 → …), so record where each speaker change happens as you go — see Step 4.

## Step 4 — Produce the outputs

Go in this order — the TL;DR gives the user something to read while the longer outputs are built.

1. **TL;DR → `<out_dir>/tldr.md`**: follow `references/tldr.md`. Also show the full TL;DR in chat.
2. **Visual → `<out_dir>/note.html`**: follow `references/visual-html.md`, starting from `assets/starter.html`.
3. **Transcript → `<out_dir>/transcript.html` + `transcript.md`** (both generated by the script):
   1. **Two or more speakers?** Write `<out_dir>/speakers.md` following `references/speakers.md`. It lists each speaker change, which splits the transcript into turns. With one speaker, skip this: the transcript stays in plain timed blocks.
   2. **Build once** to get the final translation units in `source_blocks.txt`. Paragraphs cut by a speaker change become blocks such as `P001a` and `P001b`.

      ```bash
      uv run "<skill>/scripts/build_transcript.py" "<out_dir>"
      ```

      `status: speaker_errors` means a line in `speakers.md` didn't match. Fix the quoted text so it's copied exactly from `source_paragraphs.txt`, then build again.
   3. **Translate** (skip if `needs_translation` is false): work from `source_blocks.txt` into `translation_zh_part01.md`, `translation_zh_part02.md`, … following `references/translation.md`.
   4. **Build again.** If it reports `missing` IDs, translate only those into a new part file and build once more.

If you produce both the visual page and the transcript, build the visual page first. Each card's "文字稿 →" link must be `transcript.html?card=<card id>#Pxxx` so the transcript can map paragraphs back to cards. `transcript.html` then gets a sticky side rail (返回卡片, 双语/仅原文/仅中文, search). Rebuild the transcript after `note.html` exists so those card links are picked up. If there's no transcript, remove the transcript links from `note.html`. Do not remove the starter's notes, editable-summary, or "更新笔记" script.

## Step 5 — Report

Finish with:
- the TL;DR (if produced), in Simplified Chinese
- the files created, as paths
- Supadata credits used this run
- anything uncertain: likely mis-heard terms, sections where captions were garbled, or claims the speaker made without evidence
