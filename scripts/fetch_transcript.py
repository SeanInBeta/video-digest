# /// script
# requires-python = ">=3.10"
# dependencies = ["keyring>=24"]
# ///
"""Fetch a YouTube transcript via Supadata with a credit guard, then split it into paragraphs.

Usage (uv installs the dependencies above into a cached environment automatically):
  uv run fetch_transcript.py <youtube-url> [--out-root DIR] [--lang xx]
                             [--allow-generate] [--max-credits N] [--refresh]

Flow:
  1. oEmbed (free) for title/channel.
  2. Native captions (1 credit).
  3. No captions -> /metadata (1 credit) for duration -> print the AI-transcription estimate and
     exit with status "needs_confirmation" unless --allow-generate is passed.
  4. Save transcript.json + source_paragraphs.txt in ./video-notes/<date>_<id>_<slug>/.

Results are cached in the output folder, so re-running never pays twice for the same step.
The last line of stdout is always a single JSON object describing the outcome.

Exit codes: 0 ok, 2 usage/input error, 3 needs confirmation, 4 API key missing, 5 API error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True  # keep the skill folder free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent))
from supadata_client import KeyMissingError, SupadataClient, SupadataError, get_api_key  # noqa: E402

LONG_VIDEO_SEC = 20 * 60
GENERATE_CREDITS_PER_MIN = 2
ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CJK_LANGS = {"zh", "ja", "ko"}
SENTENCE_END = tuple('.?!。？！…"\'”’)）')


def emit(payload: dict, code: int) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(code)


def parse_video_id(raw: str) -> str | None:
    raw = raw.strip()
    if ID_RE.match(raw):
        return raw
    if "://" not in raw:
        raw = "https://" + raw
    u = urllib.parse.urlparse(raw)
    host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.").removeprefix("music.")
    parts = [p for p in u.path.split("/") if p]
    candidate = None
    if host == "youtu.be" and parts:
        candidate = parts[0]
    elif host in ("youtube.com", "youtube-nocookie.com"):
        if u.path == "/watch":
            candidate = urllib.parse.parse_qs(u.query).get("v", [None])[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "live", "embed", "v"):
            candidate = parts[1]
    return candidate if candidate and ID_RE.match(candidate) else None


def fetch_oembed(url: str) -> dict:
    endpoint = "https://www.youtube.com/oembed?" + urllib.parse.urlencode({"url": url, "format": "json"})
    try:
        with urllib.request.urlopen(endpoint, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return {}


def slugify(title: str, max_len: int = 50) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)
    s = re.sub(r"\s+", "-", s.strip())
    s = re.sub(r"-{2,}", "-", s)[:max_len].strip(" .-")
    return s or "video"


def find_out_dir(root: Path, video_id: str, title: str) -> Path:
    """Reuse an existing folder for this video, else return a new path (created only once data is fetched)."""
    base = root / "video-notes"
    if base.is_dir():
        # Folder format: YYYY-MM-DD_<11-char id>_<slug>
        matches = sorted(p for p in base.iterdir() if p.is_dir() and p.name[11:22] == video_id)
        if matches:
            return matches[-1]
    return base / f"{dt.date.today().isoformat()}_{video_id}_{slugify(title)}"


def hms(ms: float) -> str:
    s = int(ms // 1000)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def normalize_segments(content) -> list[dict]:
    segs, prev = [], None
    for c in content or []:
        text = clean(c.get("text", ""))
        if not text or text == prev:
            continue
        segs.append({"start_ms": int(c.get("offset", 0)), "dur_ms": int(c.get("duration", 0)), "text": text})
        prev = text
    return segs


def build_paragraphs(segs: list[dict], lang: str) -> list[dict]:
    cjk = lang[:2].lower() in CJK_LANGS
    joiner = "" if cjk else " "
    soft_s, hard_s = 45, 90
    soft_c, hard_c = (250, 500) if cjk else (600, 1200)

    paras, buf, offs, start, chars = [], [], [], None, 0

    def flush():
        nonlocal buf, offs, start, chars
        if buf:
            # seg_offsets: [char offset in text, segment start ms] - lets build_transcript.py
            # timestamp a speaker change that falls in the middle of a paragraph.
            paras.append({"id": f"P{len(paras) + 1:03d}", "start_ms": start,
                          "start": hms(start), "text": joiner.join(buf), "seg_offsets": offs})
        buf, offs, start, chars = [], [], None, 0

    for s in segs:
        if start is None:
            start = s["start_ms"]
        offs.append([len(joiner.join(buf)) + (len(joiner) if buf else 0), s["start_ms"]])
        buf.append(s["text"])
        chars += len(s["text"])
        elapsed = (s["start_ms"] + s["dur_ms"] - start) / 1000
        soft_hit = elapsed >= soft_s or chars >= soft_c
        hard_hit = elapsed >= hard_s or chars >= hard_c
        if (soft_hit and s["text"].endswith(SENTENCE_END)) or hard_hit:
            flush()
    flush()
    return paras


def lang_matches(code: str, pref: str) -> bool:
    code, pref = (code or "").lower(), (pref or "").lower()
    return bool(pref) and (code == pref or code.startswith(pref + "-"))


def lang_preferences(explicit: str | None, title: str) -> list[str]:
    """Order of caption languages to try. Supadata exposes no 'original language' flag, so guess the
    original from the title's script, then fall back to Chinese (the output language) and English."""
    if re.search(r"[぀-ヿ]", title):      # hiragana / katakana
        guess = ["ja"]
    elif re.search(r"[가-힯]", title):    # hangul
        guess = ["ko"]
    elif re.search(r"[一-鿿]", title):    # CJK ideographs
        guess = ["zh"]
    else:
        guess = ["en"]
    out = []
    for p in ([explicit.lower()] if explicit else []) + guess + ["zh", "en"]:
        if p not in out:
            out.append(p)
    return out


def pick_lang(available: list[str], prefs: list[str]) -> str | None:
    for p in prefs:
        for code in available:
            if lang_matches(code, p):
                return code
    return None


def load_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_json(p: Path, data: dict) -> None:
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--out-root", default=".", help="Folder that will contain video-notes/ (default: cwd)")
    ap.add_argument("--lang", default=None, help="Preferred transcript language (ISO 639-1)")
    ap.add_argument("--allow-generate", action="store_true", help="User approved paid AI transcription")
    ap.add_argument("--max-credits", type=int, default=None, help="Refuse AI transcription above this estimate")
    ap.add_argument("--refresh", action="store_true", help="Ignore cached results and call the API again")
    args = ap.parse_args()

    video_id = parse_video_id(args.url)
    if not video_id:
        emit({"status": "error", "error": "not_youtube",
              "message": "Not a recognizable YouTube video URL. Only YouTube is supported."}, 2)

    url = f"https://www.youtube.com/watch?v={video_id}"
    oembed = fetch_oembed(url)
    title = oembed.get("title") or video_id
    out_dir = find_out_dir(Path(args.out_root).resolve(), video_id, title)
    tpath, ppath, spath = out_dir / "transcript.json", out_dir / "source_paragraphs.txt", out_dir / "fetch_state.json"
    state = load_json(spath)

    cached = tpath.exists() and not args.refresh
    if cached and args.lang:
        # An explicit --lang that differs from the cached transcript means "fetch that language".
        cached = lang_matches(load_json(tpath).get("transcript", {}).get("lang", ""), args.lang)
    prefs = lang_preferences(args.lang, title)
    lang_note = None
    credits_this_run = 0

    if cached:
        doc = load_json(tpath)
    else:
        try:
            client = SupadataClient(get_api_key())
        except KeyMissingError:
            emit({"status": "key_missing",
                  "message": "No API key found. The user must run setup_key.py in their own terminal.",
                  "setup_command": f'uv run "{Path(__file__).resolve().parent / "setup_key.py"}"'}, 4)

        out_dir.mkdir(parents=True, exist_ok=True)
        data, source = None, None
        try:
            if args.refresh or not state.get("native_unavailable"):
                try:
                    data = client.transcript(url, "native", prefs[0])
                    source = "native"
                    first = data.get("lang") or ""
                    # Supadata silently falls back to the FIRST available language, which is often a
                    # YouTube auto-translation (e.g. Arabic for an English talk). Re-ask for the best match.
                    if not lang_matches(first, prefs[0]):
                        best = pick_lang(data.get("availableLangs") or [], prefs)
                        if best and not lang_matches(first, best):
                            data = client.transcript(url, "native", best)
                        lang_note = {"requested": prefs[0], "first_returned": first,
                                     "refetched": bool(best and not lang_matches(first, best)),
                                     "chosen": data.get("lang")}
                except SupadataError as e:
                    if e.code != "transcript-unavailable":
                        raise
                    state["native_unavailable"] = True
                    save_json(spath, state)

            if data is None:
                if not state.get("duration_sec"):
                    meta = client.metadata(url)
                    state["duration_sec"] = (meta.get("media") or {}).get("duration")
                    state["metadata_title"] = meta.get("title")
                    state["metadata_author"] = (meta.get("author") or {}).get("displayName")
                    save_json(spath, state)
                dur = state.get("duration_sec") or 0
                estimate = GENERATE_CREDITS_PER_MIN * max(1, math.ceil(dur / 60))
                info = {"video_id": video_id, "url": url, "title": title,
                        "duration_sec": dur, "duration_hms": hms(dur * 1000),
                        "estimated_credits": estimate,
                        "credits_used_this_run": client.credits_used,
                        "out_dir": str(out_dir)}
                if not args.allow_generate:
                    emit({"status": "needs_confirmation",
                          "message": "No captions available. AI transcription needs user approval.", **info}, 3)
                if args.max_credits is not None and estimate > args.max_credits:
                    emit({"status": "error", "error": "over_budget",
                          "message": f"Estimate {estimate} exceeds --max-credits {args.max_credits}.", **info}, 2)
                data = client.transcript(url, "generate", args.lang)
                source = "generated"
        except SupadataError as e:
            emit({"status": "error", "error": e.code, "http_status": e.status,
                  "message": e.message, "details": e.details,
                  "credits_used_this_run": client.credits_used}, 5)

        credits_this_run = client.credits_used
        lang = data.get("lang") or args.lang or "unknown"
        segs = normalize_segments(data.get("content"))
        if not segs:
            emit({"status": "error", "error": "empty_transcript",
                  "message": "Transcript is empty (no speech detected).",
                  "credits_used_this_run": credits_this_run}, 5)

        last_end = max(s["start_ms"] + s["dur_ms"] for s in segs) / 1000
        duration = state.get("duration_sec") or round(last_end)
        doc = {
            "video": {"id": video_id, "url": url,
                      "title": oembed.get("title") or state.get("metadata_title") or video_id,
                      "channel": oembed.get("author_name") or state.get("metadata_author"),
                      "duration_sec": duration, "duration_hms": hms(duration * 1000)},
            "transcript": {"lang": lang, "available_langs": data.get("availableLangs", []),
                           "source": source, "lang_note": lang_note,
                           "fetched_at": dt.datetime.now().isoformat(timespec="seconds")},
            "segments": segs,
            "paragraphs": build_paragraphs(segs, lang),
        }
        save_json(tpath, doc)
        ppath.write_text("\n".join(f"[{p['id']} {p['start']}] {p['text']}" for p in doc["paragraphs"]) + "\n",
                         encoding="utf-8")

    v, t, paras = doc["video"], doc["transcript"], doc["paragraphs"]
    emit({
        "status": "ok",
        "cached": cached,
        "credits_used_this_run": credits_this_run,
        "out_dir": str(out_dir),
        "files": {"transcript_json": str(tpath), "source_paragraphs": str(ppath)},
        "video": v,
        "is_long": (v.get("duration_sec") or 0) > LONG_VIDEO_SEC,
        "lang": t["lang"],
        "available_langs": t["available_langs"],
        "lang_note": t.get("lang_note"),
        "source": t["source"],
        "needs_translation": not str(t["lang"]).lower().startswith("zh"),
        "paragraph_count": len(paras),
        "char_count": sum(len(p["text"]) for p in paras),
    }, 0)


if __name__ == "__main__":
    main()
