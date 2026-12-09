import gc
import torch
from diffusers import AutoPipelineForText2Image, DPMSolverMultistepScheduler

model_id = "Lykon/dreamshaper-8"
prompt = "a cute cartoon girl, pixar style, cinematic lighting"

props = torch.cuda.get_device_properties(0)
print(f"GPU: {props.name} | VRAM: {props.total_memory / 1024**3:.1f} GB")
print(f"torch {torch.__version__} | CUDA {torch.version.cuda}")


def load(dtype):
    return AutoPipelineForText2Image.from_pretrained(
        model_id,
        torch_dtype=dtype,
        safety_checker=None,
        requires_safety_checker=False,
        local_files_only=True,
    ).to("cuda")


def test(pipe, label):
    gen = torch.Generator("cuda").manual_seed(42)
    latents = pipe(
        prompt=prompt,
        num_inference_steps=8,
        guidance_scale=7.0,
        width=512,
        height=512,
        output_type="latent",
        generator=gen,
    ).images
    bad = torch.isnan(latents).any().item() or torch.isinf(latents).any().item()
    print(f"[{'NaN!' if bad else ' OK '}] {label}")
    return not bad


def cleanup(pipe):
    del pipe
    gc.collect()
    torch.cuda.empty_cache()


# --- fp16 tests ---
pipe = load(torch.float16)
ok_default = test(pipe, "fp16 + default scheduler")

pipe.scheduler = DPMSolverMultistepScheduler.from_config(
    pipe.scheduler.config,
    algorithm_type="dpmsolver++",
    use_karras_sigmas=True,
    final_sigmas_type="sigma_min",
)
ok_karras = test(pipe, "fp16 + DPM++ Karras (your scheduler)")
cleanup(pipe)

# --- fp32 test ---
pipe = load(torch.float32)
pipe.enable_attention_slicing()
ok_fp32 = test(pipe, "fp32 + default scheduler")
cleanup(pipe)

print("\n--- Verdict ---")
if ok_default and not ok_karras:
    print("Scheduler override is the culprit. Remove final_sigmas_type or use the default scheduler.")
elif not ok_default and not ok_karras and ok_fp32:
    print("fp16 itself is broken on this GPU. Use torch.float32 for the whole pipeline.")
elif ok_default and ok_karras:
    print("Both fp16 configs are fine at 512x512. Try 768x512 again, or the issue is resolution/VRAM related.")
else:
    print("Even fp32 produced NaNs. Check your model files / reinstall diffusers, torch.")
