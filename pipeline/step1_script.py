import json
import os

VALID_MOTIONS = {"zoom_in", "zoom_out", "pan_left", "pan_right"}

def validate_and_prepare_workspace(project_slug: str) -> bool:
    base_dir = os.path.join("workspace", project_slug)
    script_path = os.path.join(base_dir, "script.json")

    if not os.path.exists(script_path):
        print(f"❌ Error: Could not find {script_path}")
        return False

    try:
        with open(script_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON formatting in {script_path}: {e}")
        return False

    scenes = data.get("scenes", [])
    if not scenes:
        print(f"❌ Error: No 'scenes' found inside {script_path}")
        return False

    # Validate each scene and apply safe fallbacks so later steps never crash
    updated = False
    for idx, scene in enumerate(scenes, start=1):
        if "scene_id" not in scene:
            scene["scene_id"] = idx
            updated = True
        if scene.get("motion") not in VALID_MOTIONS:
            scene["motion"] = "zoom_in"
            updated = True

    if updated:
        with open(script_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    # Create required subfolders automatically
    for sub in ["audio", "visuals", "temp", "output"]:
        os.makedirs(os.path.join(base_dir, sub), exist_ok=True)

    print(f"✅ Validated {len(scenes)} scenes and prepared folders in: {base_dir}")
    return True

if __name__ == "__main__":
    validate_and_prepare_workspace("moon_disappeared")
