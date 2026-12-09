# Speaker turns (`speakers.md`)

Interviews, podcasts, panels, and lectures followed by Q&A read much better as turns: 主持人 → 李录 → 主持人 → 李录 → … Each turn is a coloured block in `transcript.html` and a `##` heading in `transcript.md`, in chronological order. Videos with a single speaker don't need this file.

## Format

Write one line per speaker change, in order. Lines starting with `#` are comments.

```text
# 主持人 = Tano Santos（哥大教授）; 李录 = Li Lu
P001 | 主持人
P001 | Uh it's a great question, Tano. | 李录
P006 | Sorry, I'm not putting you | 主持人
P006 | Common. So, | 李录
P014 | 主持人
P014 | Yeah. Okay. So uh let me answer | 李录
```

| Line | Meaning |
|---|---|
| `P014 \| 主持人` | 主持人 speaks from the start of P014 |
| `P001 \| Uh it's a great question, Tano. \| 李录` | 李录 speaks from these exact words inside P001 |

- **The first line must set the speaker at the start of the first paragraph.** The speaker then carries on until the next line.
- **Copy the quoted text exactly from `source_paragraphs.txt`**: 3–8 words, unique enough to locate the point, at the first word of the new speaker. Matching ignores case; any other difference is reported as an error.
- **Paragraphs a change falls inside are split** into `P001a`, `P001b`, …. Their timestamps come from the caption timings. Paragraphs with no change keep their ID and any existing translation.

## Working out who is speaking

YouTube captions carry no speaker labels, so use these clues:
- **`>>`** in auto-captions usually marks a speaker change. It isn't always there, and not every `>>` is a full turn.
- **Questions and their framing**: "I want to ask you…", "Do I understand this correctly?", "next question".
- **Being addressed by name** ("great question, Tano"), thank-yous, applause, and handovers ("I'm going to take questions").
- **Restated audience questions**: speakers often repeat a question before answering it ("So the question is…"). That repetition belongs to the person answering.

## Labels

- Use short, consistent labels in Simplified Chinese. Name a guest in Chinese when they're known by a Chinese name (李录). Otherwise use a role with the name: 主持人、观众提问、嘉宾 Jane Doe.
- Put full names and roles in a `#` comment at the top, and mention them in the TL;DR.

## Granularity

- **Give a real turn its own block**: a question, an answer, a comment of a sentence or more.
- **Leave 1–3 word interjections in the current block** ("Taiwan", "You can do it"). Mark them inline in the translation, e.g. （台下：台湾。）. A turn several words long reads worse than a short note.
- **When you're unsure who is speaking**, keep the text with the current speaker and mention it in the final report rather than guessing.
