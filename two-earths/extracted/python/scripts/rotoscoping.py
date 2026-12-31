"""Plate, mattes and holdout geometry for the live-action shot.

- loads the plate as a Movie Clip (movie file or upright PNG sequence)
- loads the auto mattes written by footage_analysis.py as image sequences
- creates an empty Mask data-block (ROTO_Manual_Holdout) wired into the
  compositor: draw splines there to fix any frame where the auto matte is wrong
- builds shadow-catcher proxies so the miniatures cast contact shadows on you
"""
from __future__ import annotations

import math
import os

import bmesh
import bpy
from mathutils import Vector

from . import config, materials, utils

BODY_SHADOW_CARD = True          # large catcher behind the hands (your torso / background)
BODY_CARD_DEPTH_M = 3.0   # behind the hands (~2.1 m from the plate camera in this footage);
                          # at the authored 1.15 m the card sits between lens and subject and
                          # occludes the miniatures (shadow-catcher surfaces block rays behind them)


def load_plate(scene, meta, footage_path, tl):
    path = (meta or {}).get("plate_path") or footage_path
    if not path or not os.path.isfile(path):
        utils.warn("no plate found - scene 3 will composite the miniatures over black")
        return None
    clip = bpy.data.movieclips.load(path)
    clip.name = "PLATE"
    clip.frame_start = tl.sc3_start
    scene.active_clip = clip
    utils.log(f"plate: {path}  ({clip.size[0]}x{clip.size[1]}, {clip.frame_duration} frames)")
    return clip


def _sequence(directory, name, colorspace="Non-Color"):
    if not os.path.isdir(directory):
        return None, 0
    files = sorted(f for f in os.listdir(directory) if f.lower().endswith(".png"))
    if not files:
        return None, 0
    img = bpy.data.images.load(os.path.join(directory, files[0]), check_existing=True)
    img.name = name
    img.source = "SEQUENCE"
    try:
        img.colorspace_settings.name = colorspace
    except Exception:  # noqa: BLE001
        pass
    return img, len(files)


def load_matte(kind=None):
    kind = kind or config.OCCLUSION_MATTE
    if kind == "none":
        return None, 0
    img, count = _sequence(str(config.MATTE_DIR / kind), f"MATTE_{kind}")
    if img is None:
        utils.warn(f"matte sequence '{kind}' missing - fingers will NOT occlude the Earths")
    return img, count


def load_grain():
    return _sequence(str(config.GRAIN_DIR), "GRAIN_plate_matched")


def create_manual_mask(tl):
    """Empty roto mask for hand-drawn fix-ups (Movie Clip Editor > Mask mode)."""
    try:
        mask = bpy.data.masks.new("ROTO_Manual_Holdout")
        mask.frame_start = tl.sc3_start
        mask.frame_end = tl.sc3_end
        mask.layers.new(name="fingers_in_front")
        mask.use_fake_user = True
        return mask
    except Exception as exc:  # noqa: BLE001
        utils.warn(f"manual roto mask not created ({exc})")
        return None


def _disc(name, radius):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=radius)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def build_shadow_proxies(coll, anchors, cam):
    """Shadow catchers: one soft disc behind each Earth (palm contact) + optional body card."""
    mat = materials.build_shadow_catcher()
    proxies = []
    for anchor in anchors:
        ob = bpy.data.objects.new(anchor.name.replace("ANCHOR", "CATCH"), _disc("CatchDisc", config.EARTH_RADIUS_M * 1.9))
        utils.link_obj(ob, coll)
        ob.parent = anchor
        ob.location = (0.0, config.EARTH_RADIUS_M * 1.08, -config.EARTH_RADIUS_M * 0.25)
        ob.rotation_euler = (math.radians(90.0), 0.0, 0.0)       # face the plate camera (-Y)
        ob.data.materials.append(mat)
        ob.is_shadow_catcher = True
        utils.ray_visibility(ob, glossy=False)
        proxies.append(ob)
    if BODY_SHADOW_CARD:
        mesh = bpy.data.meshes.new("CatchBodyCard")
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1.6)
        bm.to_mesh(mesh)
        bm.free()
        card = bpy.data.objects.new("CATCH_BodyCard", mesh)
        utils.link_obj(card, coll)
        card.location = Vector(cam.location) + Vector((0.0, BODY_CARD_DEPTH_M, 0.0))
        card.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        card.data.materials.append(mat)
        card.is_shadow_catcher = True
        utils.ray_visibility(card, glossy=False)
        proxies.append(card)
    return proxies
