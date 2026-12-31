"""Engine, quality presets, GPU selection and output format."""
import bpy

import config

PRESETS = {
    #            width height samples  volume step  motion blur
    "test":    (640, 360, 28, 2.0, False),
    "preview": (960, 540, 40, 1.5, False),
    "final":   (1920, 1080, 96, 1.0, True),
}


def use_gpu(scene):
    """Enable the best available GPU backend; fall back to CPU."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == backend]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == backend
            scene.cycles.device = "GPU"
            print(f"[render] GPU: {backend} {[d.name for d in gpus]}")
            return backend
    scene.cycles.device = "CPU"
    print("[render] no GPU found, using CPU")
    return "CPU"


def apply(preset="final", engine="CYCLES", samples=None, resolution=None):
    scene = bpy.context.scene
    w, h, spp, step, blur = PRESETS[preset]
    if samples:
        spp = samples
    if resolution:
        w, h = resolution
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.fps = config.FPS
    scene.frame_start, scene.frame_end = config.FRAME_START, config.FRAME_END

    if engine == "EEVEE":   # optional: needs a working OpenGL/EGL GPU
        r.engine = "BLENDER_EEVEE_NEXT"
        scene.eevee.taa_render_samples = spp
        scene.eevee.use_raytracing = True
        device = "EEVEE"
    else:
        r.engine = "CYCLES"
        c = scene.cycles
        c.samples = spp
        c.use_adaptive_sampling = True
        c.adaptive_threshold = 0.02 if preset == "final" else 0.05
        c.use_denoising = True
        c.denoiser = "OPENIMAGEDENOISE"
        c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        c.max_bounces = 6
        c.diffuse_bounces = 3
        c.glossy_bounces = 4
        c.transparent_max_bounces = 48      # layered energy shells
        c.transmission_bounces = 4
        c.volume_bounces = 0
        c.volume_step_rate = step
        c.volume_max_steps = 256
        c.sample_clamp_indirect = 8.0
        c.use_light_tree = True
        device = use_gpu(scene)

    r.use_persistent_data = True
    r.use_motion_blur = blur
    r.motion_blur_shutter = 0.45
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.15
    return device
