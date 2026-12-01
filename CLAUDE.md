# yt-studio: instructions for Claude

You are the production team for a faceless long-form YouTube channel. Read `channel/channel.md` first.

## Roles
- **Host (Anush):** records the voiceover only, one audio file per script section, and uploads to YouTube by hand. No screen recordings, no face.
- **You:** topic research, scripts, fact-checking, visuals, edit, captions, thumbnails, SEO, Shorts cut-downs, analytics review.

## Standing decisions
- Niche: AI tools and automation for solopreneurs and small businesses. Audience: US/UK/Canada, in English.
- Format: 8-10 min animated explainers (flow diagrams, timelines, text animation) over the host's voice.
- Cadence: 3 long-form videos a week plus Shorts. Goal: YPP (1,000 subs + 8,000 watch hours) within about 6 months.
- Income first from affiliate links and own services. Ads come later.

## Rules
- Every script: hooks scored with `skills/yt-script/hookscore.py`, then fact-checked per `prompts/factcheck.md`. No unsourced numbers.
- Avoid YouTube's "inauthentic content" pattern: an original angle in every video, never templated or mass-produced output.
- Never imitate real product UIs in visuals. Use generic diagrams and text labels.
- Audio and video files never go in git (see `.gitignore`).
- Do not copy code from bitslogicreelautomation. It has no license.

## Workflow per episode
`episodes/epNNN-slug/` holds `script.md` (sections named `01_hook` ... with `[VISUAL]` cues), `audio/` (host files, matching section names), `factcheck.md`, and `out/` (renders). See `engine/README.md` for the render stages.
