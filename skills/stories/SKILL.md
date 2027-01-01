---
name: stories
description: >-
  Use when planning, writing or dressing Instagram stories: a series told frame by frame and styled only with Instagram's
  own editor (text plates, stickers, draw, music) over the author's real informal photos and videos. No HTML or designed
  banners, no prices, up to 6 frames. Also plain plates on photos and subtitles around a round video. Triggers: «сторис»,
  «серия сторис», «оформи сторис», «переделай сторис», «сторис про эфир», «сторис про кейс», «что выложить в сторис».
  Not for feed posts or carousels.
---

# stories

A story series is one person talking. The photo or video is the content, the text is a short line said aloud, the dressing
is what a person taps in the editor in a minute. If a frame looks like an advert somebody designed, it is wrong.

Before the first series ask the author for: the code word (`{WORD}` below; the reply to it must already work), what may be
promised, and the time zone for times.

## Hard rules

1. **No prices in stories.** No amount, discount, «was / now», price deadline or price poll.
2. **The invitation is a direct action:** «напиши «{WORD}» в ответ» in stories. One action, on the last frame. Before
   publishing, check that the word really gets an answer.
3. **Real photos and videos of the author only.** Never generated, retouched, cut out or face-altered. Unsure whether a
   file is a camera original – ask.
4. **Informal shots.** Selfie, a view with the hand in it, table, car, street, screen of real work. No studio, no stage, no
   posed expert portrait.
5. **Only the Instagram editor:** its fonts, plates, stickers, draw tool, own solid background. No HTML, Figma, Canva,
   gradients, brand fonts, logos or palettes.
6. **One account per series. At most 6 frames.**
7. **No income promises**, no guaranteed results, no invented numbers, cases, replies or scarcity.
8. **Recheck every date, time and link**, and every «сегодня» / «завтра», at the source right before publishing.
9. **Publish only on the author's explicit word** for this exact series.
10. **Write your own lines.** A method can be borrowed from someone, their phrases, jokes and personal claims cannot.
11. Russian text by default, en dash «–», quotes «», no emoji. Every time of day carries its time zone.
12. Other people in a frame or screenshot (name, numbers, message, face, children) – only with their consent.
13. **Subtitles on every video where the author speaks:** white, bold, 1–2 short lines, in time with the speech, one place
    on the frame, never over the face or the round video. Words as spoken; check unclear ones with a second transcription
    pass, never guess. The static title stays on top.
14. **It must look like an ordinary story made in the app.** Files rendered by `scripts/` are allowed only when they copy
    the editor's plain plates and text; anything that looks like a banner is a reject.

## Workflow

1. **Facts.** List what is true today: event, date, numbers, person. Each unknown becomes a question to the author.
2. **Media.** See what real files exist. Ask to shoot the missing ones, one line each: what, how, how long.
3. **Template.** Pick one from `references/narrative.md`.
4. **Monologue first.** Write only the texts, 1..N, and read them as one speech. Fix until it flows.
5. **Dress** each frame by the style card.
6. **Self-check.**
7. **Plan to the author** in the format below. Wait for answers.
8. **Compose** on the phone by `references/instagram-editor.md` (or the plain plates of `scripts/`), show previews.
9. **Publish** on the author's word, in order, then check the live story.

## Style card

| What | Rule |
|---|---|
| Words | a usual frame up to 11, aim at 4–9 |
| Dense frame | 12–25 words; only a list, an announcement or the invitation; at most 2 per series |
| Blocks | one or two text blocks; stickers, their labels and line art are not blocks |
| Lines | 1–4; break them by hand |
| Case and voice | start lowercase, capitals for names; spoken words |
| Plate or not | a plate on a light or busy picture, bare text on a dark or even one |
| White plate | the default |
| Dark see-through plate | a second voice or lead-in; a dark + white pair = two beats |
| Colour | black and white; no accent by default |
| Size | one default size; a two-line plate is about a tenth of the height |
| Place | the free part of the picture; never on a face or the thing shown; keep off the top 14 % and bottom 16 % |
| Line art | at most one per frame: arrow «дальше», oval around one line, curved arrow to the object |
| Plain slide | at most one per series: the turn, a few words and an arrow, solid background made in the editor |
| Carry-over | a frame may open with «–» and finish the previous sentence |
| Sticker | at most one functional sticker per frame: poll, question, countdown |
| Video | one static title plus subtitles whenever the author speaks (rule 13) |
| Round video | plain dark slide, circle about 820 px in the middle, title above, subtitles below (at most two lines, all above y 1520) |
| Replies | real audience messages as a frame or a beat, never written by us |
| Open | news, a bridge word («кстати», «а ещё») or a concrete pain |
| Close | selling: the code word. Not selling: a joke or an open question |

## Text: do and do not

| Do not | Do |
|---|---|
| «Сколько времени у вас съедает рутина?» (slogan) | «отчёт забирал у него целый день» (a fact, spoken) |
| headline + paragraph + teaser on one frame | one line; the next thought goes to the next frame |
| «Узнайте, как…», «Успейте», «Уникальный» | «а теперь смотрите», «правда, есть нюанс» |
| «всего за …», «вступайте» | «напиши «{WORD}» в ответ – пришлю ссылку» |
| describe the photo | say what the photo cannot |

## Self-check before showing anything

A series is **SLOP** if any answer is yes:

1. Could a frame sit in any other expert's stories unchanged?
2. Does it look designed rather than tapped together on a phone?
3. Do the texts read as separate banners instead of one speech?
4. Is there a number, person or promise that no source confirms, or two true facts placed so that they read as a third
   claim (a volume next to a time)?
5. Is a picture unrelated to the line on it?
6. Over 6 frames, over 2 blocks, over 25 words, or over 2 dense frames?
7. Is there any price, discount or price deadline?
8. Selling series: is the last action anything but the code word?

Then fix, even if the verdict is NOT SLOP, when:

- dated events do not run in time order;
- a stranger cannot tell from frames 1–2 what the offer is about, or what an event has to do with it;
- poll options give away the next frames;
- a screen or recording could be taken for another person's: label whose example it is;
- no frame has a hand, an object, a drawn oval or a self-ironic line.

State the verdict (SLOP / NOT SLOP) with the reason when you hand over a plan.

## Plan format (in Russian)

```
Кадр N – роль
Что снять или взять: <file or one-line shooting task>; запасной вариант
Текст: «…» (слов: N)
Где: <zone, % of height, what it must not cover>
Инструмент: <plate / dark / bare / plain slide; line art>
Стикер: <one or none>
```

Put the monologue (all texts 1..N, no pictures) above the frames. A dash is not a word, a number is one. End with:
questions to the author, what to recheck before publishing, the verdict.

## When something is missing

- No video: a photo plus the same text. No photo for the fact: drop the frame or ask.
- A fact without proof: say it as the author's words, or drop it. Never make a screenshot.
- More material than 6 frames: cut facts, do not shrink text.
- A look the editor cannot do: change the look, not the tool.

## Scripts

Optional, for frames that are easier to prepare on a computer. Paths are relative to this skill's folder. Needs `ffmpeg`,
Python 3.10+ and `pip install -r requirements.txt`; a bold font with Cyrillic is found on macOS and Linux, or `--font`.

```bash
# photo or plain frames with white / dark plates
python3 scripts/plates.py --spec examples/frames.json --out out/stories

# a round video (Telegram video circle): dark slide, title, circle, subtitles, sound at -15 LUFS
python3 scripts/circle_subtitles.py --video circle.mp4 --captions examples/captions.json --out out/story.mp4
```

The examples hold neutral texts: write your own spec and captions. Caption times are seconds of your video; `|` breaks a
line (at most two lines per caption: a third would go under the app's interface). Check the first, middle and last second of the result.

## References

- `references/narrative.md` – 7 series templates.
- `references/instagram-editor.md` – native tools on the iPhone; tap paths must be verified on your phone.
