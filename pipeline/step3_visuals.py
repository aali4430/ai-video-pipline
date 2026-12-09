import gc
import json
import os

os.environ["HF_HUB_DISABLE_XET"] = "1"

import torch
from diffusers import StableDiffusionPipeline, DPMSolverMultistepScheduler

def generate_local_visuals(project_slug: str):
    base_dir = os.path.join("workspace", project_slug)
    script_path = os.path.join(base_dir, "script.json")
    visuals_dir = os.path.join(base_dir, "visuals")
    os.makedirs(visuals_dir, exist_ok=True)

    with open(script_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    missing_scenes = [
        s for s in data["scenes"]
        if not os.path.exists(os.path.join(visuals_dir, f"scene_{s['scene_id']}.png"))
    ]
    if not missing_scenes:
        print("✅ All visuals already exist. Skipping generation.")
        return

    model_id = "Lykon/dreamshaper-8"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Loading DreamShaper-8 in FP32 (Quadro T1000 NaN-Safe Mode) on {device.upper()}...")

    # Use float32 to prevent TU117 (Quadro T1000 / GTX 1650) FP16 NaN black images
    pipe = StableDiffusionPipeline.from_pretrained(
        model_id,
        torch_dtype=torch.float32,
        safety_checker=None
    )

    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config,
        algorithm_type="dpmsolver++",
        use_karras_sigmas=True
    )

    pipe.enable_attention_slicing()
    pipe.vae.enable_slicing()

    negative_prompt = (
        "text, watermark, signature, blurry, low quality, distorted, deformed, "
        "cartoon, anime, ugly, bad anatomy, oversaturated, frame, border, black screen"
    )

    for scene in missing_scenes:
        scene_id = scene["scene_id"]
        prompt = scene["image_prompt"]
        out_path = os.path.join(visuals_dir, f"scene_{scene_id}.png")

        print(f"Generating 768x432 widescreen visual for Scene {scene_id}...")

        with torch.no_grad():
            # Stage 1: Text Encoder on GPU -> offload to RAM
            pipe.text_encoder.to(device)
            prompt_embeds, neg_embeds = pipe.encode_prompt(
                prompt=prompt,
                device=device,
                num_images_per_prompt=1,
                do_classifier_free_guidance=True,
                negative_prompt=negative_prompt
            )
            pipe.text_encoder.to("cpu")
            torch.cuda.empty_cache()

            # Stage 2: UNet Denoising on GPU (~1.7GB VRAM in FP32) -> offload to RAM
            pipe.unet.to(device)
            latents = pipe(
                prompt_embeds=prompt_embeds,
                negative_prompt_embeds=neg_embeds,
                num_inference_steps=16,
                guidance_scale=7.0,
                width=768,
                height=432,
                output_type="latent"
            ).images
            pipe.unet.to("cpu")
            torch.cuda.empty_cache()

            # Stage 3: VAE Decode on GPU (~300MB VRAM in FP32) -> offload to RAM
            pipe.vae.to(device)
            latents = latents / pipe.vae.config.scaling_factor
            image_tensor = pipe.vae.decode(latents, return_dict=False)[0]
            image = pipe.image_processor.postprocess(image_tensor, output_type="pil")[0]
            pipe.vae.to("cpu")
            torch.cuda.empty_cache()

        image.save(out_path)
        gc.collect()

    del pipe
    torch.cuda.empty_cache()
    gc.collect()

    print(f"✅ All 768x432 visuals saved to {visuals_dir}")

if __name__ == "__main__":
    generate_local_visuals("moon_disappeared")
