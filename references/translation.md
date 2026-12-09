# Translating the transcript

## Output files

Translate from `<out_dir>/source_blocks.txt`, which the first build writes (SKILL.md Step 4). Each line is one block — `[P001a 00:00:00 主持人] text` — already split at speaker changes and cleaned of caption noise like `>>`.

Write translations to `<out_dir>/translation_zh_part01.md`, `translation_zh_part02.md`, … One line per block, using the block ID as the tag:

```text
[P001a] 第一块的完整中文译文……
[P001b] ……
[P002] ……
```

- **Don't copy the original text into these files.** `build_transcript.py` pairs each translation with its original by ID, so writing only the Chinese halves the output.
- **Don't write speaker labels** such as "主持人：" in the translation. The layout already shows who is speaking.
- **Later part files win** when the same ID appears twice. To fix or redo a block, write it into a new part file instead of editing earlier ones.

## Batching

- Translate about 25 blocks per part file (roughly 15,000 source characters).
- For each batch: read those lines from `source_blocks.txt` (Read with offset/limit), write the part file, then move on.
- Before starting, check which part files already exist. An interrupted run can then resume where it stopped instead of starting over.

## Style

- **Translate everything.** This is a complete translation, not a summary; the TL;DR already covers summarizing. The user opens this file to check exact wording, so every substantive sentence needs to be there.
- **Natural Simplified Chinese.** Drop verbal filler (um, uh, you know, like, sort of) and false starts, but keep the speaker's meaning, hedges, and tone.
- **Terms.** The first time a technical term appears in each part, write it as 中文（English）. After that, use the Chinese alone. Terms usually left in English (API, GPU, ETF, CEO) stay in English.
- **Names.** Keep people's and company names in English unless a standard Chinese name is widely used (e.g. 巴菲特, 微软).
- **Caption errors.** Fix obviously mis-heard words in the translation, using the term the speaker clearly meant. Keep the same choice in every part.
- **Numbers.** Use Arabic numerals. Keep the speaker's units and currencies.
- **Interjections and stage noise.** Keep short interjections inside the block, marked inline, e.g. （台下：台湾。）. Render [laughter] and [applause] as （笑声）（掌声）.
