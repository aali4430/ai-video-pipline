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

def build_karaoke_ass(timeline: list, ass_path: str, is_vertical: bool):
    play_res_x = 1080 if is_vertical else 1920
    play_res_y = 1920 if is_vertical else 1080
    font_size = 82 if is_vertical else 54
    alignment = 5 if is_vertical else 2
    margin_v = 0 if is_vertical else 75

    # PrimaryColour = Bright Yellow (&H0000FFFF) active word, SecondaryColour = White (&H00FFFFFF)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,{alignment},40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    time_offset = 0.0

    for scene in timeline:
        words = scene.get("words", [])
        chunk_size = 3 if is_vertical else 6

        for i in range(0, len(words), chunk_size):
            chunk = words[i:i + chunk_size]
            if not chunk:
                continue
            start_t = time_offset + chunk[0]["start"]
            end_t = time_offset + chunk[-1]["end"]

            karaoke_parts = []
            for w in chunk:
                w_text = w["word"].upper() if is_vertical else w["word"]
                w_dur_cs = max(int(round((w["end"] - w["start"]) * 100)), 5)
                karaoke_parts.append(f"{{\\kf{w_dur_cs}}}{w_text}")

            events.append(f"Dialogue: 0,{format_ass_time(start_t)},{format_ass_time(end_t)},Default,,0,0,0,,{' '.join(karaoke_parts)}")

        time_offset += scene["duration"]

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events))

def run_ffmpeg(cmd: list):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg Error:\n{result.stderr[-800:]}")

def upgrade_videos(project_slug: str):
    base_dir = os.path.join("workspace", project_slug)
    timestamps_path = os.path.join(base_dir, "audio", "timestamps.json")
    temp_dir = os.path.join(base_dir, "temp")
    output_dir = os.path.join(base_dir, "output")

    with open(timestamps_path, "r", encoding="utf-8") as f:
        timeline = json.load(f)

    formats = [
        {"name": "youtube_16x9", "vertical": False},
        {"name": "tiktok_9x16", "vertical": True},
    ]

    for fmt in formats:
        fmt_name = fmt["name"]
        is_vert = fmt["vertical"]

        # Read clean captionless merged video produced during Step 4
        merged_mp4 = os.path.join(temp_dir, f"{fmt_name}_merged.mp4")
        if not os.path.exists(merged_mp4):
            print(f"⚠️ Missing {merged_mp4}. Run step4_render.py first.")
            continue

        print(f"✨ Upgrading {fmt_name} -> {fmt_name}_upgraded_final.mp4...")

        ass_path = os.path.join(temp_dir, f"{fmt_name}_karaoke.ass")
        build_karaoke_ass(timeline, ass_path, is_vertical=is_vert)

        out_mp4 = os.path.join(output_dir, f"{fmt_name}_upgraded_final.mp4")
        escaped_ass = os.path.abspath(ass_path).replace("\\", "/").replace(":", "\\:")

        # Apply subtle contrast/saturation boost + cinematic vignette + yellow karaoke captions
        vf = f"eq=contrast=1.06:saturation=1.12,vignette=PI/5,subtitles='{escaped_ass}'"

        nvenc_cmd = [
            "ffmpeg", "-y", "-i", merged_mp4,
            "-vf", vf,
            "-c:v", "h264_nvenc", "-preset", "fast", "-cq", "20",
            "-c:a", "copy",
            out_mp4
        ]
        try:
            run_ffmpeg(nvenc_cmd)
        except RuntimeError:
            cpu_cmd = [
                "ffmpeg", "-y", "-i", merged_mp4,
                "-vf", vf,
                "-c:v", "libx264", "-preset", "fast", "-crf", "19",
                "-c:a", "copy",
                out_mp4
            ]
            run_ffmpeg(cpu_cmd)

        print(f"✅ Saved: {out_mp4}")

if __name__ == "__main__":
    upgrade_videos("moon_disappeared")
