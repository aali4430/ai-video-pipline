import argparse
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
import sys
import time

from pipeline.step1_script import validate_and_prepare_workspace
from pipeline.step2_audio import generate_audio_and_timestamps
from pipeline.step3_visuals import generate_local_visuals
from pipeline.step4_render import render_documentary
from pipeline.step5_upgrade import upgrade_videos
#from pipeline.step6_music import add_background_music
from pipeline.step7_thumbnail import generate_thumbnails


def get_latest_workspace() -> str | None:
    workspace_root = "workspace"
    if not os.path.exists(workspace_root):
        return None

    projects = []
    for folder in os.listdir(workspace_root):
        folder_path = os.path.join(workspace_root, folder)
        script_path = os.path.join(folder_path, "script.json")
        if os.path.isdir(folder_path) and os.path.exists(script_path):
            projects.append((os.path.getmtime(script_path), folder))

    if not projects:
        return None

    projects.sort(reverse=True)
    return projects[0][1]

def run_pipeline(project_slug: str = None):
    start_time = time.time()
    print("🚀 Starting 6-Step AI Documentary Pipeline...")

    if not project_slug:
        project_slug = get_latest_workspace()
        if not project_slug:
            print("❌ No workspace with script.json found inside workspace/")
            sys.exit(1)

    # --- STEP 1: Validate Script & Create Subfolders ---
    print(f"\n[Step 1/6] Preparing workspace: workspace/{project_slug}")
    if not validate_and_prepare_workspace(project_slug):
        sys.exit(1)

    # --- STEP 2: Kokoro TTS + Faster-Whisper Timestamps ---
    print(f"\n[Step 2/6] Generating voiceovers & word timestamps...")
    generate_audio_and_timestamps(project_slug)

    # --- STEP 3: Local GPU Visual Generation ---
    print(f"\n[Step 3/6] Generating local visuals on Quadro T1000...")
    generate_local_visuals(project_slug)

    # --- STEP 4: Base FFmpeg Render ---
    print(f"\n[Step 4/6] Rendering base 16:9 YouTube & 9:16 TikTok videos...")
    render_documentary(project_slug)

    # --- STEP 5: Visual Grade + Karaoke Captions ---
    print(f"\n[Step 5/6] Applying color grade, vignette & yellow karaoke captions...")
    upgrade_videos(project_slug)

    # --- STEP 6: Background Music Mix ---
    # print(f"\n[Step 6/6] Mixing background music...")
    # add_background_music(project_slug)

    # --- STEP 7: Viral YouTube & TikTok Thumbnails ---
    print(f"\n[Step 7/7] Generating YouTube (16:9) & TikTok (9:16) thumbnails...")
    generate_thumbnails(project_slug)

    elapsed = round(time.time() - start_time, 1)
    output_dir = os.path.join("workspace", project_slug, "output")
    print(f"\n🎉 ALL 6 STEPS COMPLETE in {elapsed}s!")
    print(f"📂 Final videos ready in: {output_dir}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="6-Step AI Documentary Pipeline")
    parser.add_argument("--slug", type=str, help="Target a specific workspace folder (optional)")
    args = parser.parse_args()

    run_pipeline(project_slug=args.slug)
