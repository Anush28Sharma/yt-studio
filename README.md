# yt-studio

Production system for a faceless, long-form YouTube channel on **AI tools and automation for solopreneurs and small businesses**, aimed at a US/UK/Canada audience.

The host records the voiceover. Everything else (research, scripts, visuals, edit, captions, thumbnails, SEO, Shorts cut-downs) is produced in this repo.

## Goal

| Target | Value |
|---|---|
| Ad revenue threshold (YPP, from Feb 1, 2027) | 1,000 subscribers + 8,000 public watch hours in 12 months |
| Timeline | 6 months (realistic range 6-12) |
| Cadence | 3 long-form videos a week, plus Shorts cut from each |
| Income before ads | Affiliate links and own services from video 1 |

## Pipeline

1. **Research.** Find topics that beat their channel's median (`skills/yt-viral`, `swipe.py`) and check search demand.
2. **Script.** Hooks scored with `skills/yt-script/hookscore.py`, full script with `[VISUAL]` cues.
3. **Fact-check.** Every factual claim is checked against a source (`prompts/factcheck.md`).
4. **Voiceover.** The host records one audio file per script section into `episodes/<ep>/audio/`.
5. **Render.** `engine/` turns the audio and visual cues into a 1080p video with captions and music.
6. **Package.** Title, thumbnail and description (`skills/yt-package`, `skills/yt-seo`, `skills/yt-chapters`).
7. **Shorts.** 3-5 cut-downs per video (`skills/yt-shorts`).
8. **Review and upload.** Done by hand by the host.
9. **Learn.** Retention review after 7 days (`skills/yt-retention`), with lessons fed into the next scripts.

## Layout

```
channel/     Channel brief and voice profile
skills/      YouTube skill pack (MIT, vendored from jakeschincariol/youtube-agent-skill)
prompts/     Research and fact-check prompts
engine/      Video render engine (in progress)
episodes/    One folder per video: script, audio, assets, renders
```

## Policy guardrails

YouTube does not monetize generic, repetitive or template-based content. Every video needs an original angle, a real human voice, and a fact-checked script. Nothing is uploaded without the host's review.

## Credits

`skills/` is from [youtube-agent-skill](https://github.com/jakeschincariol/youtube-agent-skill) by Jake Schincariol, MIT License (see `skills/LICENSE-youtube-agent-skill`).
