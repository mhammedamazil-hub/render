"""Cameras and their animation.

CAM_Space  one continuous analytic path: wide approach -> exponential dive into
           Earth A -> (plate) -> exponential pull-back from the same spot ->
           re-approach -> collision with decaying shake. Baked to dense keys so
           no interpolation artefacts can creep in.
CAM_Plate  static camera matching the plate lens; the miniature Earths live in
           its space. Timeline markers switch the active camera.
"""
from __future__ import annotations

import math

import bpy
from mathutils import Vector, noise

from . import config, simulations, utils
from .utils import remap, smooth


def _dive_pose(far_pos, a_far, a_now, s):
    """Camera pose on the dive curve. s = 0 at `far_pos`, s = 1 just above Earth A's surface."""
    r = config.EARTH_RADIUS
    n = Vector(config.unit(config.DIVE_SURFACE_DIR))
    rel = Vector(far_pos) - a_far
    dir0 = rel.normalized()
    h0 = max(rel.length - r, 0.2)
    h1 = config.DIVE_END_ALT
    direction = dir0.slerp(n, smooth(s))
    # altitude interpolated in log space: constant perceived zoom speed, then it rushes
    alt = math.exp(utils.lerp(math.log(h0), math.log(h1), s ** 1.35))
    pos = a_now + direction * (r + alt)
    target = Vector((0.0, 0.0, 0.0)).lerp(a_now, smooth(min(1.0, s * 2.2)))
    return pos, target


def space_cam_state(frame, tl):
    """(position, look-at target) of the space camera at a frame."""
    c = config
    a_now = Vector((-simulations.separation(frame, tl) * 0.5, 0.0, 0.0))
    origin = Vector((0.0, 0.0, 0.0))
    if frame <= tl.sc1_end:
        t = smooth(remap(frame, tl.sc1_start, tl.sc1_end))
        return Vector(c.CAM_SC1_START).lerp(Vector(c.CAM_SC1_END), t), origin
    if frame <= tl.sc3_end:                                  # dive (held during the plate)
        a_far = Vector((-simulations.separation(tl.sc1_end, tl) * 0.5, 0.0, 0.0))
        return _dive_pose(c.CAM_SC1_END, a_far, a_now, remap(frame, tl.sc1_end, tl.sc2_end))
    if frame <= tl.zoomout_end:                              # mirrored pull-back
        a_far = Vector((-simulations.separation(tl.zoomout_end, tl) * 0.5, 0.0, 0.0))
        return _dive_pose(c.CAM_SC4_REVEAL, a_far, a_now, 1.0 - remap(frame, tl.sc3_end, tl.zoomout_end))
    if frame <= tl.contact:
        t = smooth(remap(frame, tl.zoomout_end, tl.contact))
        return Vector(c.CAM_SC4_REVEAL).lerp(Vector(c.CAM_SC4_CONTACT), t), origin
    t = smooth(remap(frame, tl.contact, tl.end))
    return Vector(c.CAM_SC4_CONTACT).lerp(Vector(c.CAM_SC4_END), t), origin


def _shake(frame, tl):
    """Impact shake: (rx, ry, rz) radians. Small pre-rumble, hard hit, exponential decay."""
    c0 = tl.contact
    if frame < c0 - tl.sec(0.5):
        return (0.0, 0.0, 0.0)
    if frame < c0:
        amp = 0.08 * remap(frame, c0 - tl.sec(0.5), c0)
    else:
        amp = math.exp(-(frame - c0) / tl.sec(1.8)) + 0.06
    amp *= math.radians(config.SHAKE_MAX_DEG)
    t = frame / tl.k
    return (amp * noise.noise(Vector((t * 0.33, 3.1, 0.0))),
            amp * noise.noise(Vector((t * 0.29, 17.7, 0.0))),
            amp * 0.6 * noise.noise(Vector((t * 0.41, 41.3, 0.0))))


def build_space_camera(coll, tl, portrait):
    data = bpy.data.cameras.new("CAM_Space")
    data.lens = config.SPACE_LENS_MM
    data.sensor_width = 36.0
    data.sensor_fit = "AUTO"
    data.clip_start = 0.004
    data.clip_end = 120000.0
    cam = bpy.data.objects.new("CAM_Space", data)
    utils.link_obj(cam, coll)

    # portrait plates: roll the camera so the collision axis runs along the long side of frame
    up = (1.0, 0.0, 0.0) if portrait else (0.0, 0.0, 1.0)
    dense = (range(tl.sc1_end - 2, tl.sc2_end + 1), range(tl.sc4_start, tl.zoomout_end + 3),
             range(tl.contact - tl.sec(0.5), min(tl.contact + tl.sec(5.0), tl.end) + 1))
    frames = set(range(1, tl.sc2_end + 1, 2)) | set(range(tl.sc4_start, tl.end + 1, 2)) | {tl.sc2_end, tl.end}
    for rng in dense:
        frames |= set(rng)
    prev = None
    for f in sorted(fr for fr in frames if 1 <= fr <= tl.end):
        pos, target = space_cam_state(f, tl)
        eul = utils.look_at_euler(pos, target, up, prev)
        prev = eul.copy()
        sx, sy, sz = _shake(f, tl)
        cam.location = pos
        cam.rotation_euler = (eul.x + sx, eul.y + sy, eul.z + sz)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
    utils.set_interpolation(cam, "LINEAR")
    return cam


def build_plate_camera(coll, clip=None):
    data = bpy.data.cameras.new("CAM_Plate")
    data.lens = config.PLATE_FOCAL_MM
    data.sensor_width = config.PLATE_SENSOR_MM
    data.sensor_fit = "AUTO"
    data.clip_start = 0.01
    data.clip_end = 200.0
    data.dof.use_dof = True
    data.dof.aperture_fstop = config.PLATE_DOF_FSTOP
    cam = bpy.data.objects.new("CAM_Plate", data)
    utils.link_obj(cam, coll)
    cam.location = config.LIVE_ORIGIN
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)      # looks along +Y: right = +X, up = +Z
    if clip is not None:
        try:                                                  # plate as viewport reference
            data.show_background_images = True
            bg = data.background_images.new()
            bg.source = "MOVIE_CLIP"
            bg.clip = clip
            bg.alpha = 1.0
        except Exception as exc:  # noqa: BLE001
            utils.warn(f"camera background clip not set ({exc})")
    return cam


def bind_cameras(scene, cam_space, cam_plate, tl):
    """Timeline markers switch the active camera at the two cuts."""
    for name, frame, cam in (("SC01_space", tl.sc1_start, cam_space), ("SC03_plate", tl.sc3_start, cam_plate),
                             ("SC04_space", tl.sc4_start, cam_space)):
        marker = scene.timeline_markers.new(name, frame=frame)
        marker.camera = cam
    for name, frame in (("SC02_dive", tl.sc2_start), ("SC04_contact", tl.contact)):
        scene.timeline_markers.new(name, frame=frame)
    scene.camera = cam_space


def camera_for_frame(frame, cam_space, cam_plate, tl):
    return cam_plate if tl.sc3_start <= frame <= tl.sc3_end else cam_space
