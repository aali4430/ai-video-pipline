import json
import os
import soundfile as sf
from kokoro import KPipeline
from faster_whisper import WhisperModel

def generate_audio_and_timestamps(project_slug: str):
    base_dir = os.path.join("workspace", project_slug)
    script_path = os.path.join(base_dir, "script.json")
    audio_dir = os.path.join(base_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)

    with open(script_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. Initialize Kokoro TTS (American English, deep documentary narrator voice 'am_adam' or 'af_heart')
    print("Loading Kokoro TTS model...")
    tts_pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    voice_choice = "am_michael"  # Great authoritative male documentary voice

    # 2. Initialize Faster-Whisper (int8 uses minimal VRAM/RAM and runs very fast)
    print("Loading Faster-Whisper model...")
    whisper_model = WhisperModel("small", device="cpu", compute_type="int8")

    timeline_data = []

    for scene in data["scenes"]:
        scene_id = scene["scene_id"]
        text = scene["narration"]
        wav_path = os.path.join(audio_dir, f"scene_{scene_id}.wav")

        print(f"Generating audio for Scene {scene_id}...")

        # Generate TTS audio
        generator = tts_pipeline(text, voice=voice_choice, speed=1.0)
        for _, _, audio in generator:
            sf.write(wav_path, audio, 24000)

        # Get exact audio duration and word-level timestamps
        segments, info = whisper_model.transcribe(wav_path, word_timestamps=True)
        words = []
        for segment in segments:
            for w in segment.words:
                words.append({
                    "word": w.word.strip(),
                    "start": round(w.start, 3),
                    "end": round(w.end, 3)
                })

        timeline_data.append({
            "scene_id": scene_id,
            "audio_file": f"scene_{scene_id}.wav",
            "duration": round(info.duration, 3),
            "words": words
        })

    # Save master timing map for Step 4 video assembly
    timestamps_path = os.path.join(audio_dir, "timestamps.json")
    with open(timestamps_path, "w", encoding="utf-8") as f:
        json.dump(timeline_data, f, indent=2)

    print(f"✅ All audio and timestamps saved to {audio_dir}")

if __name__ == "__main__":
    generate_audio_and_timestamps("moon_disappeared")
