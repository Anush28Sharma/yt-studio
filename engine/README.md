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
