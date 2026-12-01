# Render engine (in progress)

Turns an episode folder into a finished video.

## Input

```
episodes/<ep>/
  script.md       sections 01..07 with [VISUAL] cues
  audio/          01_hook.wav ... 07_auto5_outro.wav (host voiceover)
```

## Output

```
episodes/<ep>/out/
  video_1080p.mp4     16:9, 1920x1080, captions burned in
  captions.srt        for upload to YouTube
  thumbnail.png       1280x720
  shorts/*.mp4        9:16 cut-downs
```

## Stages

1. **Clean audio.** Noise reduction from the room-tone sample, loudness normalized to -14 LUFS, retakes and dead air cut (`skills/yt-edit/deadair.py`).
2. **Transcribe and align.** Word-level timestamps, so every visual lands on the right word.
3. **Scenes.** Each `[VISUAL]` cue becomes an animated scene (flow diagram, timeline, checklist, text card) rendered to frames.
4. **Assemble.** Scenes plus audio plus background music plus captions, rendered with ffmpeg.
5. **Thumbnail.** Built from the episode's chosen title and thumbnail text.
6. **QA.** A contact sheet of frames is checked for broken or empty scenes before the final render.

## Usage

Needs Python 3.10+ with Pillow and numpy, plus ffmpeg (libass) and the Inter font.

```
python engine/render.py episodes/ep001-5-boring-automations                 # real audio
python engine/render.py episodes/ep001-5-boring-automations --placeholder   # test, silent audio
```

Per episode, `visuals.json` holds the scenes for each script section. Each scene has a
`type` (title, statement, cards, flow, timeline, chat, split, checklist), a `start`
phrase from the narration where it cuts in, and `at` phrases that time each element's
reveal. Times come from where each phrase sits in the text, scaled to the real audio.

Music is synthesized in `music.py` (original, royalty-free) and ducked under the voice.
A full 7-9 minute episode renders in about 2-3 minutes on 2 CPU cores.
