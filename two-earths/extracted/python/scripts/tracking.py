"""Hand tracking -> 3D anchors for the miniature Earths.

Three sources, best available wins:
  1. manual_layout.json  keyframes you place with the layout tool in index.html
  2. hand_tracks.json    MediaPipe landmarks from footage_analysis.py (auto)
  3. defaults            static placement so the scene still builds

Auto mode reconstructs depth per frame from the apparent palm size
(pinhole model: depth = focal_px * real_palm / palm_px), so the Earths keep a
constant physical size and scale naturally as your hands move towards or away
from the lens. The 2D tracks are also written into Blender's Movie Clip Editor
as real tracking markers so you can inspect and correct them by hand.
"""
from __future__ import annotations

import bpy
from mathutils import Euler, Matrix, Vector

from . import config, utils


def cam_matrix(cam):
    return Matrix.Translation(Vector(cam.location)) @ Euler(cam.rotation_euler).to_matrix().to_4x4()


def plate_params(scene, cam):
    w, h = scene.render.resolution_x, scene.render.resolution_y
    f_px = cam.data.lens / cam.data.sensor_width * max(w, h)
    return w, h, f_px


def screen_to_world(mat, w, h, f_px, nx, ny, depth):
    """Normalised image coords (x right, y down, 0..1) + depth in metres -> world position."""
    x = (nx - 0.5) * w / f_px * depth
    y = (0.5 - ny) * h / f_px * depth
    return mat @ Vector((x, y, -depth))


def smooth_series(vals, alpha):
    """Fill gaps linearly, then zero-phase exponential smoothing."""
    n = len(vals)
    known = [i for i, v in enumerate(vals) if v is not None]
    if not known:
        return None
    out = list(vals)
    for i in range(n):
        if out[i] is None:
            prev = max((k for k in known if k < i), default=None)
            nxt = min((k for k in known if k > i), default=None)
            if prev is None:
                out[i] = vals[nxt]
            elif nxt is None:
                out[i] = vals[prev]
            else:
                out[i] = utils.lerp(vals[prev], vals[nxt], (i - prev) / (nxt - prev))
    fwd, acc = [], out[0]
    for v in out:
        acc = acc + alpha * (v - acc)
        fwd.append(acc)
    bwd, acc = [0.0] * n, out[-1]
    for i in range(n - 1, -1, -1):
        acc = acc + alpha * (out[i] - acc)
        bwd[i] = acc
    return [(a + b) * 0.5 for a, b in zip(fwd, bwd)]


def create_anchors(coll, cam):
    mat = cam_matrix(cam)
    anchors = []
    for name, nx in (("ANCHOR_EarthA", 0.32), ("ANCHOR_EarthB", 0.68)):
        ob = utils.new_empty(name, coll, size=0.08, display="SPHERE")
        ob.location = mat @ Vector(((nx - 0.5) * 0.9, 0.05, -0.9))
        anchors.append(ob)
    return anchors


def apply_auto_tracks(tracks, anchors, cam, scene, tl):
    frames = tracks.get("frames") or []
    if not frames:
        return 0
    w, h, f_px = plate_params(scene, cam)
    src_w, src_h = tracks.get("width") or w, tracks.get("height") or h
    px_scale = max(w, h) / float(max(src_w, src_h))
    mat = cam_matrix(cam)
    n = min(len(frames), tl.plate_frames)
    off_x, off_y = config.EARTH_SCREEN_OFFSET_PALMS
    applied = 0
    for slot, anchor in zip("AB", anchors):
        xs = [frames[i][slot]["cx"] if frames[i].get(slot) else None for i in range(n)]
        ys = [frames[i][slot]["cy"] if frames[i].get(slot) else None for i in range(n)]
        ps = [frames[i][slot]["palm_px"] if frames[i].get(slot) else None for i in range(n)]
        found = sum(v is not None for v in xs) / float(n)
        if found < 0.2:
            utils.warn(f"hand {slot}: detected in only {found * 100:.0f}% of frames - default placement kept")
            continue
        xs, ys = smooth_series(xs, config.TRACK_SMOOTH), smooth_series(ys, config.TRACK_SMOOTH)
        ps = smooth_series(ps, config.DEPTH_SMOOTH)
        for i in range(n):
            palm = max(ps[i], 4.0)
            depth = f_px * config.PALM_REAL_M / (palm * px_scale) + config.EARTH_DEPTH_BIAS_M
            nx = xs[i] + off_x * palm / src_w
            ny = ys[i] - off_y * palm / src_h
            anchor.location = screen_to_world(mat, w, h, f_px, nx, ny, max(depth, 0.15))
            anchor.keyframe_insert("location", frame=tl.sc3_start + i)
        utils.set_interpolation(anchor, "LINEAR")
        applied += 1
        utils.log(f"hand {slot}: tracked in {found * 100:.0f}% of frames, {n} keys written")
    return applied


def apply_manual_layout(layout, anchors, cam, scene, tl):
    keys = layout.get("keys") or []
    if not keys:
        return 0
    w, h, f_px = plate_params(scene, cam)
    mat = cam_matrix(cam)
    for k in keys:
        frame = tl.sc3_start + int(round(float(k.get("t", 0.0)) * tl.fps))
        for anchor, e in zip(anchors, k.get("earths", [])):
            radius_px = max(float(e["r"]) * h, 2.0)             # r = radius as a fraction of frame height
            depth = f_px * config.EARTH_RADIUS_M / radius_px
            anchor.location = screen_to_world(mat, w, h, f_px, float(e["x"]), float(e["y"]), depth)
            anchor.keyframe_insert("location", frame=frame)
    return len(keys)


def write_clip_markers(clip, tracks):
    """Store the 2D hand tracks as real Movie Clip Editor tracks (editable)."""
    if clip is None or not tracks.get("frames"):
        return
    try:
        for slot in "AB":
            track = clip.tracking.tracks.new(name=f"Hand{slot}_grasp", frame=1)
            for fr in tracks["frames"]:
                hand = fr.get(slot)
                if hand:
                    track.markers.insert_frame(fr["f"] + 1, co=(hand["cx"], 1.0 - hand["cy"]))
    except Exception as exc:  # noqa: BLE001
        utils.warn(f"could not write Movie Clip tracks ({exc})")


def apply_reveal(minis, tl):
    """Optional staggered appearance of each miniature (config.MINI_REVEAL)."""
    for mini, frac in zip(minis, config.MINI_REVEAL):
        if frac <= 0.0:
            continue
        f0 = tl.sc3_start + int(frac * tl.plate_frames)
        f1 = f0 + int(config.MINI_REVEAL_FRAMES * tl.k)
        utils.key(mini.root, "scale", tl.sc3_start, (0.0001, 0.0001, 0.0001))
        utils.key(mini.root, "scale", f0, (0.0001, 0.0001, 0.0001))
        utils.key(mini.root, "scale", f1, (1.0, 1.0, 1.0))


def setup(scene, coll, cam, minis, clip, tl):
    anchors = create_anchors(coll, cam)
    for mini, anchor in zip(minis, anchors):
        mini.root.parent = anchor
    mode = "default (static) - run footage_analysis.py or export manual_layout.json"
    layout = config.load_json(config.MANUAL_LAYOUT)
    tracks = config.load_json(config.HAND_TRACKS)
    if layout.get("keys") and apply_manual_layout(layout, anchors, cam, scene, tl):
        mode = f"manual layout ({len(layout['keys'])} keys)"
    elif tracks and apply_auto_tracks(tracks, anchors, cam, scene, tl):
        mode = "auto (MediaPipe hand tracks)"
    else:
        utils.warn("no tracking data: miniature Earths are at default positions and will NOT follow your hands")
    write_clip_markers(clip, tracks)
    apply_reveal(minis, tl)
    cam.data.dof.focus_object = anchors[0]
    utils.log(f"tracking mode: {mode}")
    return anchors, mode
