import numpy as np
import torch
from diffusers import AutoPipelineForText2Image, DPMSolverMultistepScheduler

model_id = "Lykon/dreamshaper-8"

# Set to True if you get CUDA out-of-memory errors (slower, but uses far less VRAM).
LOW_VRAM = False

# Full float32: fp16 is broken on this GPU.
pipe = AutoPipelineForText2Image.from_pretrained(
    model_id,
    dtype=torch.float32,
    safety_checker=None,
    requires_safety_checker=False,
    local_files_only=True,
)

if LOW_VRAM:
    pipe.enable_model_cpu_offload()
else:
    pipe.to("cuda")

# Reduce VRAM use, since fp32 needs about twice the memory of fp16.
pipe.enable_attention_slicing()
pipe.vae.enable_slicing()

pipe.scheduler = DPMSolverMultistepScheduler.from_config(
    pipe.scheduler.config,
    algorithm_type="dpmsolver++",
    use_karras_sigmas=True,
    final_sigmas_type="sigma_min",
)

prompt = (
    "3d animation style, Pixar style, cute 7-year-old Pakistani little girl, "
    "big expressive dark brown eyes, warm olive skin, two braided black pigtails, "
    "wearing a vibrant emerald green embroidered shalwar kameez and a matching sheer "
    "dupatta draped over her shoulder, standing in a futuristic observatory, "
    "cinematic lighting, masterpiece, highly detailed"
)

negative_prompt = (
    "photorealistic, real life, ugly, deformed, bad anatomy, extra fingers, "
    "missing fingers, western clothes, jeans, blurry, low quality, watermark, text"
)

image = pipe(
    prompt=prompt,
    negative_prompt=negative_prompt,
    num_inference_steps=25,
    guidance_scale=7.0,
    width=768,
    height=512,
).images[0]

arr = np.array(image)
print(f"Pixel stats -> min: {arr.min()}, max: {arr.max()}, mean: {arr.mean():.2f}")

image.save("dreamshaper8_pakistani_girl.png")
print("Saved dreamshaper8_pakistani_girl.png!")
