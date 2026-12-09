import argparse
import os
import shutil
import time
import traceback

from main import run_pipeline

def is_project_completed(project_dir: str) -> bool:
    output_dir = os.path.join(project_dir, "output")
    yt_final = os.path.join(output_dir, "youtube_16x9_upgraded_final.mp4")
    tt_final = os.path.join(output_dir, "tiktok_9x16_upgraded_final.mp4")
    return os.path.exists(yt_final) and os.path.exists(tt_final)

def clean_temp_folder(project_dir: str):
    temp_dir = os.path.join(project_dir, "temp")
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)
        print(f"🧹 Cleaned up temp/ folder to save SSD space.")

def run_batch_queue(clean_temp: bool = False, force_rerun: bool = False):
    workspace_root = "workspace"
    if not os.path.exists(workspace_root):
        print("❌ No 'workspace/' directory found.")
        return

    # Discover all valid project folders sorted oldest-first (FIFO queue)
    candidates = []
    for folder in os.listdir(workspace_root):
        project_dir = os.path.join(workspace_root, folder)
        script_path = os.path.join(project_dir, "script.json")
        if os.path.isdir(project_dir) and os.path.exists(script_path):
            candidates.append((os.path.getmtime(script_path), folder, project_dir))

    candidates.sort()  # Process in the order you created them

    pending = []
    skipped = []
    for _, slug, project_dir in candidates:
        if not force_rerun and is_project_completed(project_dir):
            skipped.append(slug)
        else:
            pending.append((slug, project_dir))

    print("=" * 60)
    print(f"📦 BATCH QUEUE SUMMARY")
    print(f"   • Total projects found : {len(candidates)}")
    print(f"   • Already completed    : {len(skipped)} {skipped if skipped else ''}")
    print(f"   • Queued to process    : {len(pending)} {[p[0] for p in pending]}")
    print("=" * 60)

    if not pending:
        print("\n✅ All workspace projects are already finished! Nothing to do.")
        return

    batch_start = time.time()
    succeeded = []
    failed = []

    for idx, (slug, project_dir) in enumerate(pending, start=1):
        print(f"\n▶️  [{idx}/{len(pending)}] Processing project: '{slug}'")
        print("-" * 60)
        try:
            run_pipeline(project_slug=slug)
            if clean_temp:
                clean_temp_folder(project_dir)
            succeeded.append(slug)
        except Exception as e:
            print(f"\n❌ Project '{slug}' failed with error: {e}")
            traceback.print_exc()
            failed.append(slug)
            print("⏭️  Moving to next project in queue...")

    total_mins = round((time.time() - batch_start) / 60, 1)
    print("\n" + "=" * 60)
    print(f"🏁 BATCH COMPLETE in {total_mins} minutes")
    print(f"   ✅ Succeeded ({len(succeeded)}): {succeeded}")
    if failed:
        print(f"   ❌ Failed    ({len(failed)}): {failed}")
    print("=" * 60)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Batch Queue Runner for AI Documentaries")
    parser.add_argument("--clean-temp", action="store_true", help="Delete temp/ clips after each successful render to save SSD space")
    parser.add_argument("--force", action="store_true", help="Re-render projects even if *_final.mp4 already exists")
    args = parser.parse_args()

    run_batch_queue(clean_temp=args.clean_temp, force_rerun=args.force)
