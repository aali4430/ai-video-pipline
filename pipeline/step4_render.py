import json
import os
import subprocess

def format_ass_time(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs == 100:
        secs += 1
        cs = 0
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"

def build_ass_subtitles(timeline: list, ass_path: str, is_vertical: bool):
    play_res_x = 1080 if is_vertical else 1920
    play_res_y = 1920 if is_vertical else 1080
    font_size = 78 if is_vertical else 54
    alignment = 5 if is_vertical else 2
    margin_v = 0 if is_vertical else 75

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,{alignment},40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    time_offset = 0.0

    for scene in timeline:
        words = scene.get("words", [])
        chunk_size = 2 if is_vertical else 6

        for i in range(0, len(words), chunk_size):
            chunk = words[i:i + chunk_size]
            if not chunk:
                continue
            start_t = time_offset + chunk[0]["start"]
            end_t = time_offset + chunk[-1]["end"]
            text = " ".join(w["word"] for w in chunk)
            if is_vertical:
                text = text.upper()
            events.append(f"Dialogue: 0,{format_ass_time(start_t)},{format_ass_time(end_t)},Default,,0,0,0,,{text}")

        time_offset += scene["duration"]

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events))

def run_ffmpeg(cmd: list):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg Error:\n{result.stderr[-800:]}")

def encode_with_fallback(base_prefix: list, vf: str, audio_args: list, extra_args: list, out_path: str):
    # Try Quadro T1000 NVENC first (using 'fast' preset compatible with Turing GPUs)
    nvenc_cmd = base_prefix + ["-vf", vf, "-c:v", "h264_nvenc", "-preset", "fast", "-cq", "21"] + audio_args + extra_args + [out_path]
    try:
        run_ffmpeg(nvenc_cmd)
    except RuntimeError:
        # Clean CPU fallback using your 12-thread Core i7-9750H
        cpu_cmd = base_prefix + ["-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "20"] + audio_args + extra_args + [out_path]
        run_ffmpeg(cpu_cmd)

def render_documentary(project_slug: str):
    base_dir = os.path.join("workspace", project_slug)
    script_path = os.path.join(base_dir, "script.json")
    timestamps_path = os.path.join(base_dir, "audio", "timestamps.json")
    visuals_dir = os.path.join(base_dir, "visuals")
    audio_dir = os.path.join(base_dir, "audio")
    temp_dir = os.path.join(base_dir, "temp")
    output_dir = os.path.join(base_dir, "output")

    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    with open(script_path, "r", encoding="utf-8") as f:
        script_data = json.load(f)
    with open(timestamps_path, "r", encoding="utf-8") as f:
        timeline = json.load(f)

    motion_map = {s["scene_id"]: s.get("motion", "zoom_in") for s in script_data["scenes"]}
    fps = 30

    formats = [
        {"name": "youtube_16x9", "w": 1920, "h": 1080, "vertical": False},
        {"name": "tiktok_9x16", "w": 1080, "h": 1920, "vertical": True},
    ]

    for fmt in formats:
        fmt_name = fmt["name"]
        w, h = fmt["w"], fmt["h"]
        is_vert = fmt["vertical"]
        print(f"\n🎬 Rendering {fmt_name} ({w}x{h})...")

        clip_paths = []
        for scene in timeline:
            sid = scene["scene_id"]
            dur = scene["duration"]
            frames = max(int(dur * fps), 1)
            img_path = os.path.join(visuals_dir, f"scene_{sid}.png")
            wav_path = os.path.join(audio_dir, scene["audio_file"])
            clip_path = os.path.join(temp_dir, f"{fmt_name}_scene_{sid}.mp4")
            clip_paths.append(clip_path)

            motion = motion_map.get(sid, "zoom_in")

            if motion == "zoom_out":
                z_expr = "max(1.15-0.0012*on,1.0)"
                x_expr = "iw/2-(iw/zoom/2)"
                y_expr = "ih/2-(ih/zoom/2)"
            elif motion == "pan_left":
                z_expr = "1.12"
                x_expr = f"(iw-iw/zoom)*(1-on/{frames})"
                y_expr = "ih/2-(ih/zoom/2)"
            elif motion == "pan_right":
                z_expr = "1.12"
                x_expr = f"(iw-iw/zoom)*(on/{frames})"
                y_expr = "ih/2-(ih/zoom/2)"
            else:
                z_expr = "min(zoom+0.0012,1.15)"
                x_expr = "iw/2-(iw/zoom/2)"
                y_expr = "ih/2-(ih/zoom/2)"

            vf = (
                f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,"
                f"crop={w*2}:{h*2},"
                f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={w}x{h}:fps={fps},"
                f"format=yuv420p"
            )

            encode_with_fallback(
                base_prefix=["ffmpeg", "-y", "-loop", "1", "-i", img_path, "-i", wav_path],
                vf=vf,
                audio_args=["-c:a", "aac", "-b:a", "192k"],
                extra_args=["-t", str(dur)],
                out_path=clip_path
            )

        concat_txt = os.path.join(temp_dir, f"{fmt_name}_concat.txt")
        with open(concat_txt, "w", encoding="utf-8") as f:
            for cp in clip_paths:
                f.write(f"file '{os.path.abspath(cp).replace(chr(92), '/')}'\n")

        merged_mp4 = os.path.join(temp_dir, f"{fmt_name}_merged.mp4")
        run_ffmpeg([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", concat_txt, "-c", "copy", merged_mp4
        ])

        ass_path = os.path.join(temp_dir, f"{fmt_name}.ass")
        build_ass_subtitles(timeline, ass_path, is_vertical=is_vert)

        final_mp4 = os.path.join(output_dir, f"{fmt_name}.mp4")
        escaped_ass = os.path.abspath(ass_path).replace("\\", "/").replace(":", "\\:")

        encode_with_fallback(
            base_prefix=["ffmpeg", "-y", "-i", merged_mp4],
            vf=f"subtitles='{escaped_ass}'",
            audio_args=["-c:a", "copy"],
            extra_args=[],
            out_path=final_mp4
        )

        print(f"✅ Saved: {final_mp4}")

if __name__ == "__main__":
    render_documentary("moon_disappeared")
