"""Central configuration: paths, timeline, staging and tunables.

Every path is derived from this file's location (or an environment variable /
command line flag), so the project runs from any directory and on any machine.
"""
import os
from mathutils import Vector

PYTHON_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(PYTHON_DIR)

# Overridable through main.py flags.
PATHS = {
    "assets": os.environ.get("CGI_ASSETS", os.path.join(REPO_DIR, "assets")),
    "cache": os.environ.get("CGI_CACHE", os.path.join(REPO_DIR, ".cache")),
    "output": os.environ.get("CGI_OUTPUT", os.path.join(REPO_DIR, "output")),
}
ASSET_FILES = ("drive-file-1", "drive-file-2")

# Character textures above this size are downscaled into the cache.
# (The Iron Man maps are very large; 2048 keeps VRAM/RAM use reasonable.)
OPTIONS = {"texture_size": 2048}

# ---------------------------------------------------------------- timeline ---
FPS = 24
FRAME_START = 1
FRAME_END = 1080          # 45 s; the coda after the clash runs 721-1080

# (name, first frame, last frame)
SHOTS = [
    ("S1_establishing", 1, 120),
    ("S2a_breach", 121, 196),
    ("S2b_landing", 197, 264),
    ("S3a_doom_looks", 265, 312),
    ("S3b_two_shot", 313, 384),
    ("S4_doom_magic", 385, 480),
    ("S5_repulsors", 481, 552),
    ("S6a_beams", 553, 648),
    ("S6b_finale", 649, 720),
    ("S7_aftermath", 721, 1080),
]

# Story beats (frames)
IMPACT = 150          # Iron Man hits the wall
TOUCHDOWN = 204       # lands
IM_STOOD = 252
DOOM_LOOK = 272
DOOM_RISE = 392
DOOM_STOOD = 428
MAGIC_START = 420
REPULSOR_CHARGE = 505
FIRE = 560            # both attacks launch
CLASH = 576           # beams meet

# ----------------------------------------------------------------- staging ---
ROOM_HALF_W = 9.0
ROOM_BACK_Y = 14.0     # wall behind the throne
ROOM_FRONT_Y = -10.0   # wall Iron Man destroys
ROOM_H = 13.0

DAIS_H = 0.90                       # top of the throne platform
THRONE_Y = 8.6
SEAT_H = 0.60                       # seat height above dais
DOOM_HEIGHT = 2.20
IRONMAN_HEIGHT = 2.02

SEAT_HIPS = Vector((0.0, THRONE_Y - 0.12, DAIS_H + SEAT_H + 0.14))
DOOM_STAND = Vector((0.0, THRONE_Y - 1.15, DAIS_H))
IRONMAN_STAND = Vector((0.0, 0.2, 0.0))

BREACH_CENTER = Vector((0.0, ROOM_FRONT_Y, 3.0))
BREACH_RADIUS = 2.3

CLASH_POINT = Vector((0.0, 3.7, 2.15))

MAGIC_COLOR = (0.02, 1.0, 0.12)
MAGIC_CORE = (0.45, 1.0, 0.45)
REPULSOR_COLOR = (0.18, 0.55, 1.0)
REPULSOR_CORE = (0.75, 0.9, 1.0)
