"""TWO EARTHS - central configuration.

No bpy import here: this module is shared by Blender-side scripts and by the
system-Python tools (footage_analysis.py, download_textures.py).
Every creative / technical tunable of the project lives in this file.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
from types import SimpleNamespace

# --------------------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parent.parent          # .../Things/python
REPO = ROOT.parent                                     # .../Things
ASSETS = ROOT / "assets"
TEXTURES = ASSETS / "textures"
GENERATED = ASSETS / "generated_assets"
RENDERS = ROOT / "renders"
BLEND_PATH = ROOT / "two_earths_cinematic.blend"

FOOTAGE_META = GENERATED / "footage_meta.json"
HAND_TRACKS = GENERATED / "hand_tracks.json"
MANUAL_LAYOUT = GENERATED / "manual_layout.json"       # exported by index.html layout tool
MATTE_DIR = GENERATED / "mattes"
GRAIN_DIR = GENERATED / "grain"
PLATE_SEQ_DIR = GENERATED / "plate"
PLATE_UPSCALED_DIR = GENERATED / "plate_upscaled"
PLATE_STILL = GENERATED / "plate_reference.png"
PLATE_ENV = GENERATED / "plate_env_blur.png"

# Footage is searched in this order. Override with env var TWO_EARTHS_FOOTAGE
# or `main.py -- --footage /path/to/file.mp4`.
FOOTAGE_CANDIDATES = [
    os.environ.get("TWO_EARTHS_FOOTAGE", ""),
    "/mnt/data/1000010751.mp4",
    str(ASSETS / "footage" / "1000010751.mp4"),
    str(REPO / "assets" / "20261230_181547.mp4"),
    str(REPO / "ef2ccc18-ceda-49f1-8046-b1ed31d76e2d.mp4"),
]


def find_footage(explicit: str | None = None) -> str | None:
    for cand in [explicit or ""] + FOOTAGE_CANDIDATES:
        if cand and os.path.isfile(cand):
            return cand
    return None


def load_json(path: Path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def load_meta() -> dict:
    """Footage analysis results ({} if footage_analysis.py has not been run)."""
    return load_json(FOOTAGE_META)


# ------------------------------------------------------------------------ textures
# Solar System Scope maps (CC BY 4.0, based on NASA Blue Marble data).
_SSS = "https://www.solarsystemscope.com/textures/download/"
TEXTURE_SOURCES = {
    "day":    ("earth_day_8k.jpg",       _SSS + "8k_earth_daymap.jpg"),
    "night":  ("earth_night_8k.jpg",     _SSS + "8k_earth_nightmap.jpg"),
    "clouds": ("earth_clouds_8k.jpg",    _SSS + "8k_earth_clouds.jpg"),
    "normal": ("earth_normal_8k.tif",    _SSS + "8k_earth_normal_map.tif"),
    "spec":   ("earth_specular_8k.tif",  _SSS + "8k_earth_specular_map.tif"),
    "stars":  ("stars_milky_way_8k.jpg", _SSS + "8k_stars_milky_way.jpg"),
}


def texture_paths() -> dict:
    """key -> absolute path, or None when the file is not on disk."""
    out = {}
    for key, (fname, _url) in TEXTURE_SOURCES.items():
        p = TEXTURES / fname
        out[key] = str(p) if p.is_file() else None
    return out


# --------------------------------------------------------------- astronomical scale
UNIT_KM = 1000.0                       # 1 Blender unit = 1000 km in the space set
EARTH_RADIUS = 6371.0 / UNIT_KM        # 6.371 BU
CLOUD_ALT = 0.02                       # 20 km shell (real ~10 km; lifted to avoid precision issues)
AXIAL_TILT_DEG = 23.44
SPIN_DEG_PER_SEC = 2.4                 # time-lapse spin (screen seconds)
CLOUD_DRIFT_DEG_PER_SEC = 0.45         # clouds drift relative to the surface

# Atmosphere. Physically based Rayleigh / Mie coefficients (per km at sea level)
# with ONE artistic control: the scale height is multiplied by ATMO_EXAGGERATION
# and density divided by the same factor, so optical depth (colour) stays real
# while the limb becomes thick enough to read on screen.
ATMO_MODE = "VOLUME"                   # "VOLUME" (Cycles volume) or "SHELL" (fast fresnel rim)
ATMO_EXAGGERATION = 3.0
RAYLEIGH_PER_KM = (5.8e-3, 13.5e-3, 33.1e-3)
RAYLEIGH_SCALE_HEIGHT_KM = 8.5
MIE_PER_KM = 4.0e-3
MIE_SCALE_HEIGHT_KM = 1.2
MIE_ANISOTROPY = 0.76

# Unit vector pointing FROM the scene TOWARD the sun (Blender axes, camera sits on -Y).
SUN_TO = (0.62, -0.55, 0.42)
SUN_STRENGTH = 3.2                     # exposed so sunlit cloud tops sit just under white in Standard view
SUN_ANGLE_DEG = 0.53
NIGHT_LIGHTS_STRENGTH = 0.35           # deliberately low: city lights barely read next to daylight

# --------------------------------------------------------------------- choreography
SC1_SECONDS = 8.0                      # two Earths approaching
SC2_SECONDS = 2.0                      # dive into Earth A
SC3_DEFAULT_SECONDS = 8.0              # used only when no footage metadata exists
SC4_ZOOMOUT_SECONDS = 2.0              # pull back out of Earth A
SC4_APPROACH_SECONDS = 3.0             # the two giants close the gap
SC4_COLLISION_SECONDS = 7.0            # impact and aftermath
MAX_PLATE_SECONDS = 30.0

# Centre-to-centre separation (BU) at the story beats. Contact = 2 * EARTH_RADIUS.
SEP_SC1_START = 64.0
SEP_SC1_END = 30.0
SEP_SC2_END = 27.0
SEP_SC4_START = 24.0
SEP_ZOOMOUT_END = 21.0
SEP_FINAL = 2.0 * EARTH_RADIUS * 0.58  # bodies end ~42 % interpenetrated

# Space camera (Blender axes: planets travel on X, camera on -Y, Z up).
SPACE_LENS_MM = 50.0
CAM_SC1_START = (-10.0, -150.0, 22.0)
CAM_SC1_END = (4.0, -78.0, 8.0)
CAM_SC4_REVEAL = (-6.0, -60.0, 10.0)
CAM_SC4_CONTACT = (2.0, -46.0, 6.0)
CAM_SC4_END = (10.0, -58.0, 14.0)
DIVE_SURFACE_DIR = (0.30, -0.92, 0.25)  # point on Earth A the camera dives into (from its centre)
DIVE_END_ALT = 0.06                     # 60 km above the surface at the cut
SHAKE_MAX_DEG = 0.9

# Transition (frames at 24 fps, rescaled with fps). Not a crossfade: the camera
# dives to just above the cloud tops, a short cloud-coloured veil covers the cut,
# and the plate arrives with a matching push-in + defocus.
VEIL_IN_FRAMES = 9
VEIL_OUT_FRAMES = 12
PLATE_PUSH_SCALE = 1.45                 # plate scale at the cut (arrives pushed-in and moving)
PLATE_HOLD_SCALE = 1.16                 # settles here, then zooms out gradually to 1.0 over scene 3
PLATE_PUSH_FRAMES = 20
VEIL_COLOR = (0.84, 0.89, 0.95)

# ------------------------------------------------------------------ live-action set
LIVE_ORIGIN = (0.0, -500.0, 0.0)        # plate camera position; set is in metres
PLATE_FOCAL_MM = 26.0                   # 35 mm-equivalent of a phone main camera. EDIT if known.
PLATE_SENSOR_MM = 36.0
PALM_REAL_M = 0.095                     # wrist -> middle knuckle of an adult hand
EARTH_RADIUS_M = 0.065                  # miniature Earth radius in metres
EARTH_SCREEN_OFFSET_PALMS = (0.0, 0.0)  # extra offset from the grasp centre (x right, y up)
EARTH_DEPTH_BIAS_M = -0.02              # negative = towards camera (Earth sits in front of the palm)
TRACK_SMOOTH = 0.35                     # 0..1, lower = smoother position
DEPTH_SMOOTH = 0.12                     # depth is noisier, smooth harder
MINI_REVEAL = (0.0, 0.0)                # fraction of scene 3 at which Earth A / B appear
MINI_REVEAL_FRAMES = 10
OCCLUSION_MATTE = "front_fingers"       # which matte holds out the CG: front_fingers|fingers|hands|person|none
MINI_SPIN_DEG_PER_SEC = 14.0
PLATE_DOF_FSTOP = 2.2
DUST_MOTE_COUNT = 420

# -------------------------------------------------------------------------- render
FALLBACK_RES = (1920, 1080)
FALLBACK_FPS = 24.0
FINAL_RES_MULT = 1.0                    # >1 renders the whole comp supersampled
QUALITY = {
    "preview": dict(samples=48, res_pct=50, segments=160, debris=1500, embers=6000,
                    volume_bounces=1, max_bounces=6),
    "final":   dict(samples=384, res_pct=100, segments=384, debris=5000, embers=30000,
                    volume_bounces=2, max_bounces=10),
    # SheepIt render-farm preset: full resolution, farm-sane sample count and mesh
    # density (the author 'final' preset at 384 samples / 384 segments is too heavy
    # for volunteer machines; per-frame cost is dominated by the atmosphere volume).
    "farm":    dict(samples=128, res_pct=100, segments=256, debris=3000, embers=15000,
                    volume_bounces=2, max_bounces=8),
}
VIEW_TRANSFORM = "Standard"             # keeps the plate numerically intact through the comp
MOTION_BLUR_SHUTTER = 0.5               # 180 degree shutter


# ------------------------------------------------------------------------ timeline
def build_timeline(fps: float, plate_frames: int | None = None) -> SimpleNamespace:
    fps = float(fps or FALLBACK_FPS)

    def s(sec: float) -> int:
        return max(1, int(round(sec * fps)))

    if not plate_frames:
        plate_frames = s(SC3_DEFAULT_SECONDS)
    plate_frames = int(min(plate_frames, s(MAX_PLATE_SECONDS)))

    tl = SimpleNamespace()
    tl.fps = fps
    tl.k = fps / 24.0                                   # scale for frame-count constants
    tl.sc1_start = 1
    tl.sc1_end = s(SC1_SECONDS)
    tl.sc2_start = tl.sc1_end + 1
    tl.sc2_end = tl.sc1_end + s(SC2_SECONDS)
    tl.sc3_start = tl.sc2_end + 1
    tl.sc3_end = tl.sc2_end + plate_frames
    tl.plate_frames = plate_frames
    tl.sc4_start = tl.sc3_end + 1
    tl.zoomout_end = tl.sc3_end + s(SC4_ZOOMOUT_SECONDS)
    tl.contact = tl.zoomout_end + s(SC4_APPROACH_SECONDS)
    tl.sc4_end = tl.contact + s(SC4_COLLISION_SECONDS)
    tl.end = tl.sc4_end
    tl.sec = s
    return tl


def timeline_from_meta(meta: dict | None = None) -> SimpleNamespace:
    meta = meta if meta is not None else load_meta()
    return build_timeline(meta.get("fps") or FALLBACK_FPS, meta.get("frame_count"))


def qc_frames(tl: SimpleNamespace) -> list:
    """The ten mandatory inspection frames (plus one late-collision extra)."""
    lerp = lambda a, b, t: int(round(a + (b - a) * t))
    return [
        dict(id=1, name="first_earth_approaching", dir="scene_01", frame=lerp(tl.sc1_start, tl.sc1_end, 0.15)),
        dict(id=2, name="both_earths_close", dir="scene_01", frame=tl.sc1_end - 2),
        dict(id=3, name="zoom_into_earth", dir="scene_02", frame=lerp(tl.sc2_start, tl.sc2_end, 0.6)),
        dict(id=4, name="transition_into_footage", dir="scene_02", frame=tl.sc3_start + int(4 * tl.k)),
        dict(id=5, name="holding_first_earth", dir="scene_03", frame=lerp(tl.sc3_start, tl.sc3_end, 0.25), crop="A"),
        dict(id=6, name="holding_both_earths", dir="scene_03", frame=lerp(tl.sc3_start, tl.sc3_end, 0.55)),
        dict(id=7, name="hand_planet_integration", dir="scene_03", frame=lerp(tl.sc3_start, tl.sc3_end, 0.7), crop="B"),
        dict(id=8, name="zoom_out_transition", dir="scene_04", frame=lerp(tl.sc4_start, tl.zoomout_end, 0.45)),
        dict(id=9, name="earths_approaching_again", dir="scene_04", frame=tl.contact - tl.sec(1.0)),
        dict(id=10, name="final_collision", dir="scene_04", frame=tl.contact + tl.sec(1.5)),
        dict(id=11, name="collision_aftermath", dir="scene_04", frame=tl.contact + tl.sec(4.5)),
    ]


def unit(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)
