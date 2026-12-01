"""Render an episode folder into a finished video.

    python engine/render.py episodes/ep001-5-boring-automations
    python engine/render.py episodes/ep001-5-boring-automations --placeholder   # test without audio

Reads script.md (narration per section) and visuals.json (scenes per section), takes the
host's audio from audio/<section>.<ext>, and writes out/:
    video_1080p.mp4, captions.srt, captions.ass, chapters.txt, thumbnail.png, contact_sheet.png

Timing: scene and caption times come from each phrase's position in the section's text,
scaled to the section's real audio length. Good enough to land visuals on the right
sentence; word-level alignment can replace it later without changing anything else.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import music  # noqa: E402
import scenes  # noqa: E402

GAP = 0.45            # silence between sections, seconds
CHARS_PER_SEC = 15.0  # placeholder speaking rate (~150 wpm)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"command failed: {' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r.stdout


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=nw=1:nk=1", path]).strip())


# ---------------------------------------------------------------- script

def parse_script(path):
    """Return ordered [(section_id, narration_text)] from '## 01_hook' style headings."""
    sections, cur, buf = [], None, []
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^##\s+(\d\d_[A-Za-z0-9_]+)", line)
        if m:
            if cur:
                sections.append((cur, " ".join(buf)))
            cur, buf = m.group(1), []
            continue
        if line.startswith("## "):          # any other level-2 heading ends the section
            if cur:
                sections.append((cur, " ".join(buf)))
            cur, buf = None, []
            continue
        s = line.strip()
        if cur and s and not s.startswith("[VISUAL]") and not s.startswith("#"):
            buf.append(s)
    if cur:
        sections.append((cur, " ".join(buf)))
    return sections


def norm(s):
    s = s.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s)


def locate(text, phrase, start=0):
    """Char offset of phrase in text (case/quote-insensitive), searching from start."""
    i = norm(text).find(norm(phrase), start)
    if i < 0:
        raise ValueError(f'anchor not found: "{phrase}"')
    return i


# ---------------------------------------------------------------- audio

def section_audio(ep, sid, text, placeholder, work):
    out = f"{work}/{sid}.wav"
    found = [p for p in glob.glob(f"{ep}/audio/{sid}.*") if not p.endswith(".gitkeep")]
    if found:
        run(["ffmpeg", "-y", "-v", "error", "-i", found[0], "-af",
             "highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11",
             "-ar", "48000", "-ac", "1", out])
    elif placeholder:
        secs = max(2.0, len(text) / CHARS_PER_SEC)
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
             "-t", f"{secs:.3f}", out])
    else:
        sys.exit(f"missing audio for {sid}: put it at {ep}/audio/{sid}.wav (or use --placeholder)")
    return out, duration(out)


# ---------------------------------------------------------------- captions

def caption_chunks(text, max_chars=34):
    words, chunks, cur = text.split(), [], []
    for w in words:
        trial = " ".join(cur + [w])
        if cur and (len(trial) > max_chars):
            chunks.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
        if re.search(r"[.?!]$", w) and len(" ".join(cur)) > 12:
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))
    return chunks


def ts_srt(t):
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}".replace(".", ",")


def ts_ass(t):
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter,58,&H00FFFFFF,&H00FFFFFF,&H00140E0A,&HA0140E0A,-1,0,0,0,100,100,0,0,1,4,0,2,120,120,70,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


# ---------------------------------------------------------------- main

def resolve_times(text, spec, scene_start_char, speech, total_chars):
    """Element reveal times (seconds from scene start) from the scene's `at` phrases."""
    times = []
    for phrase in spec.get("at", []):
        c = locate(text, phrase, 0)
        times.append(max(0.0, (c - scene_start_char) / total_chars * speech))
    return times


def render_scene_job(args):
    spec, times, dur, frames_dir, prefix = args
    return scenes.render_scene(spec, times, dur, frames_dir, prefix)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--placeholder", action="store_true", help="silent audio where recordings are missing")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    a = ap.parse_args()

    ep = a.episode.rstrip("/")
    out = f"{ep}/out"
    work = f"{out}/work"
    frames = f"{work}/frames"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(frames, exist_ok=True)

    sections = parse_script(f"{ep}/script.md")
    visuals = json.load(open(f"{ep}/visuals.json", encoding="utf-8"))
    missing = [sid for sid, _ in sections if sid not in visuals["sections"]]
    if missing:
        sys.exit(f"visuals.json has no scenes for: {missing}")

    # 1. audio per section, then one voice track with gaps
    print("audio...")
    timeline, voice_parts, t0 = [], [], 0.0
    for sid, text in sections:
        wav, speech = section_audio(ep, sid, text, a.placeholder, work)
        timeline.append({"id": sid, "text": text, "start": t0, "speech": speech})
        voice_parts.append(wav)
        t0 += speech + GAP
    total = t0
    voice = f"{work}/voice.wav"
    pad = f"apad=pad_dur={GAP}"
    inputs, filt = [], []  # each section padded with GAP seconds of silence, then joined
    for i, p in enumerate(voice_parts):
        inputs += ["-i", p]
        filt.append(f"[{i}]{pad}[p{i}]")
    filt.append("".join(f"[p{i}]" for i in range(len(voice_parts))) + f"concat=n={len(voice_parts)}:v=0:a=1[v]")
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "[v]",
         "-ar", "48000", "-ac", "1", voice])

    # 2. scenes: start times from anchors, then frames (in parallel)
    print("scenes...")
    jobs = []
    for sec in timeline:
        text, speech = sec["text"], sec["speech"]
        n_chars = max(1, len(text))
        specs = visuals["sections"][sec["id"]]
        starts = []
        for k, spec in enumerate(specs):
            c = 0 if k == 0 or "start" not in spec else locate(text, spec["start"])
            starts.append(c)
        sec_len = speech + GAP
        for k, spec in enumerate(specs):
            s_t = starts[k] / n_chars * speech
            e_t = starts[k + 1] / n_chars * speech if k + 1 < len(specs) else sec_len
            dur = max(0.5, e_t - s_t)
            times = resolve_times(text, spec, starts[k], speech, n_chars)
            prefix = f"{sec['id']}_{k:02d}"
            jobs.append((spec, times, dur, frames, prefix))
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        results = list(pool.map(render_scene_job, jobs))
    frame_list = f"{work}/frames.txt"
    with open(frame_list, "w") as f:
        last = None
        for entries in results:
            for path, d in entries:
                f.write(f"file '{os.path.abspath(path)}'\nduration {d:.4f}\n")
                last = path
        f.write(f"file '{os.path.abspath(last)}'\n")

    # 3. captions (burned-in ASS + SRT for upload) and chapters
    print("captions...")
    srt, ass, n = [], [ASS_HEAD], 1
    for sec in timeline:
        chunks = caption_chunks(sec["text"])
        total_c = sum(len(c) + 1 for c in chunks)
        pos = 0
        for c in chunks:
            st = sec["start"] + pos / total_c * sec["speech"]
            pos += len(c) + 1
            en = sec["start"] + pos / total_c * sec["speech"]
            srt.append(f"{n}\n{ts_srt(st)} --> {ts_srt(en)}\n{c}\n")
            ass.append(f"Dialogue: 0,{ts_ass(st)},{ts_ass(en)},Cap,,0,0,0,,{c}\n")
            n += 1
    open(f"{out}/captions.srt", "w", encoding="utf-8").write("\n".join(srt))
    open(f"{out}/captions.ass", "w", encoding="utf-8").write("".join(ass))
    chap = visuals.get("chapters", {})
    with open(f"{out}/chapters.txt", "w", encoding="utf-8") as f:
        for sec in timeline:
            if sec["id"] in chap:
                m, s = divmod(int(sec["start"]), 60)
                f.write(f"{m}:{s:02d} {chap[sec['id']]}\n")

    # 4. music bed, ducked under the voice
    print("mix...")
    final_audio = f"{work}/final.m4a"
    if a.no_music:
        run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-c:a", "aac", "-b:a", "192k", final_audio])
    else:
        bed = f"{work}/music.wav"
        music.write_music(bed, total + 1)
        run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-i", bed, "-filter_complex",
             "[0]aformat=channel_layouts=stereo,asplit[vo][key];"
             "[1]volume=0.16[m];"
             "[m][key]sidechaincompress=threshold=0.015:ratio=8:attack=30:release=600[duck];"
             "[vo][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
             "-map", "[a]", "-c:a", "aac", "-b:a", "192k", final_audio])

    # 5. video
    print("encode...")
    video = f"{out}/video_1080p.mp4"
    ass_path = os.path.abspath(f"{out}/captions.ass").replace(":", r"\:")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", frame_list, "-i", final_audio,
         "-vf", f"fps=30,format=yuv420p,ass='{ass_path}':fontsdir={scenes.FONT_DIR}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy",
         "-movflags", "+faststart", "-shortest", video])

    # 6. thumbnail + QA contact sheet
    if visuals.get("thumbnail"):
        scenes.thumbnail(visuals["thumbnail"], f"{out}/thumbnail.png")
    step = max(5, int(total / 24))
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vf", f"fps=1/{step},scale=480:-1,tile=4x6",
         "-frames:v", "1", f"{out}/contact_sheet.png"])
    shutil.rmtree(frames, ignore_errors=True)
    m, s = divmod(int(duration(video)), 60)
    print(f"done: {video} ({m}:{s:02d})")


if __name__ == "__main__":
    main()
