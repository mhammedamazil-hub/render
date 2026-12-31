"""Shared Blender helpers. Written against the Blender 5.x Python API
(layered Actions, compositor node groups, options-as-sockets) with fallbacks
for 4.x so the same code keeps working if you step back a version.
"""
from __future__ import annotations

import contextlib
import os
import traceback

import bpy
from mathutils import Matrix, Vector

REPORT: list = []


# ----------------------------------------------------------------------- logging
def log(msg: str) -> None:
    print(f"[two_earths] {msg}", flush=True)


def warn(msg: str) -> None:
    print(f"[two_earths][WARN] {msg}", flush=True)
    REPORT.append(("warning", "warn", msg))


@contextlib.contextmanager
def stage(name: str, critical: bool = False):
    """Run a build stage; a failure is logged and reported, the build continues."""
    log(f"--- stage: {name}")
    try:
        yield
        REPORT.append((name, "ok", ""))
    except Exception as exc:  # noqa: BLE001 - we want every failure in the report
        traceback.print_exc()
        REPORT.append((name, "FAILED", f"{type(exc).__name__}: {exc}"))
        if critical:
            raise


def print_report() -> bool:
    ok = True
    print("\n================ TWO EARTHS BUILD REPORT ================", flush=True)
    for name, status, detail in REPORT:
        if status == "FAILED":
            ok = False
        print(f"  [{status:^6}] {name} {('- ' + detail) if detail else ''}", flush=True)
    print("=========================================================\n", flush=True)
    return ok


# -------------------------------------------------------------------------- math
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def remap(x, a, b):
    """0..1 position of x between a and b (clamped)."""
    if b == a:
        return 1.0 if x >= b else 0.0
    return clamp((x - a) / (b - a))


def look_at_euler(pos, target, up=(0.0, 0.0, 1.0), prev=None):
    """Euler rotation for a camera at `pos` looking at `target` with a chosen up vector."""
    f = (Vector(target) - Vector(pos)).normalized()
    r = f.cross(Vector(up))
    if r.length < 1e-6:
        r = f.cross(Vector((0.0, 1.0, 0.0)))
    r.normalize()
    u = r.cross(f)
    m = Matrix((r, u, -f)).transposed()       # columns: camera X (right), Y (up), Z (back)
    return m.to_euler("XYZ", prev) if prev is not None else m.to_euler("XYZ")


# ------------------------------------------------------------------------- scene
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "TWO_EARTHS"
    return scene


def ensure_collection(scene, name, parent=None):
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    parent = parent or scene.collection
    if coll.name not in {c.name for c in parent.children}:
        parent.children.link(coll)
    return coll


def link_obj(obj, coll):
    if obj.name not in coll.objects:
        coll.objects.link(obj)
    return obj


def new_empty(name, coll, location=(0, 0, 0), size=1.0, display="PLAIN_AXES"):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = display
    ob.empty_display_size = size
    ob.location = location
    return link_obj(ob, coll)


def find_layer_collection(layer_coll, name):
    if layer_coll.collection.name == name:
        return layer_coll
    for child in layer_coll.children:
        hit = find_layer_collection(child, name)
        if hit:
            return hit
    return None


def exclude_collections(view_layer, names):
    for n in names:
        lc = find_layer_collection(view_layer.layer_collection, n)
        if lc:
            lc.exclude = True
        else:
            warn(f"view layer {view_layer.name}: collection {n} not found")


def ray_visibility(obj, camera=True, diffuse=True, glossy=True, shadow=True, volume=True):
    for attr, val in (("visible_camera", camera), ("visible_diffuse", diffuse),
                      ("visible_glossy", glossy), ("visible_shadow", shadow),
                      ("visible_volume_scatter", volume)):
        if hasattr(obj, attr):
            setattr(obj, attr, val)


def load_image(path, colorspace="sRGB"):
    if not path or not os.path.isfile(str(path)):
        return None
    img = bpy.data.images.load(str(path), check_existing=True)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:  # noqa: BLE001
        warn(f"colour space '{colorspace}' not available for {path}")
    return img


def set_png_output(scene):
    ims = scene.render.image_settings
    if hasattr(ims, "media_type"):            # Blender 5.0+: must be set before file_format
        try:
            ims.media_type = "IMAGE"
        except Exception:  # noqa: BLE001
            pass
    ims.file_format = "PNG"
    ims.color_mode = "RGB"
    ims.color_depth = "16"


# --------------------------------------------------------------------- animation
def iter_fcurves(id_block):
    """All F-Curves of an ID, for both layered (4.4+/5.x) and legacy Actions."""
    ad = getattr(id_block, "animation_data", None)
    act = getattr(ad, "action", None) if ad else None
    if act is None:
        return
    legacy = getattr(act, "fcurves", None)
    if legacy is not None:
        yield from legacy
        return
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                yield from bag.fcurves


def set_interpolation(id_block, mode="LINEAR", path_contains=None):
    for fc in iter_fcurves(id_block):
        if path_contains and path_contains not in fc.data_path:
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = mode


def key(target, path, frame, value=None, index=-1):
    """Set (optionally) and keyframe a property. Works for objects, data and node sockets."""
    if value is not None:
        if index >= 0:
            getattr(target, path)[index] = value
        else:
            setattr(target, path, value)
    target.keyframe_insert(data_path=path, frame=frame, index=index)


def key_visibility(objs, ranges):
    """Key hide_render so `objs` only render inside the given (start, end) frame ranges."""
    for ob in objs:
        if ranges[0][0] > 1:
            key(ob, "hide_render", 1, True)
        for a, b in ranges:
            if a > 1:
                key(ob, "hide_render", a - 1, True)
            key(ob, "hide_render", a, False)
            key(ob, "hide_render", b, False)
            key(ob, "hide_render", b + 1, True)
        set_interpolation(ob, "CONSTANT", "hide_render")


# ------------------------------------------------------------------------- nodes
def sock(sockets, *names, index=None):
    """First socket whose name or identifier matches; optional index fallback."""
    for n in names:
        for s in sockets:
            if s.name == n or s.identifier == n:
                return s
    if index is not None and index < len(sockets):
        return sockets[index]
    return None


def set_in(node, names, value, index=None):
    """Set an input's default value, tolerant of float/vector socket differences."""
    if node is None:
        return False
    names = (names,) if isinstance(names, str) else tuple(names)
    s = sock(node.inputs, *names, index=index)
    if s is None:
        return False
    try:
        s.default_value = value
        return True
    except Exception:  # noqa: BLE001
        pass
    try:
        cur = s.default_value
        if hasattr(cur, "__len__") and not hasattr(value, "__len__"):
            s.default_value = tuple(value for _ in range(len(cur)))
        elif hasattr(value, "__len__"):
            s.default_value = value[0]
        return True
    except Exception:  # noqa: BLE001
        return False


def set_opt(node, prop, prop_value, socket_names=None, socket_value=None):
    """Node option that is a property in Blender 4.x and an input socket in 5.x."""
    if node is None:
        return False
    if socket_names is not None:
        names = (socket_names,) if isinstance(socket_names, str) else tuple(socket_names)
        s = sock(node.inputs, *names)
        if s is not None:
            # Menu sockets take the item identifier; the 5.x docs show both "Gaussian"-style and
            # "CLASSIC"-style spellings, so try the label, the legacy enum and an upper-cased form.
            candidates = [socket_value, prop_value]
            if isinstance(socket_value, str):
                candidates.append(socket_value.upper().replace(" ", "_"))
            for cand in candidates:
                try:
                    s.default_value = cand
                    return True
                except Exception:  # noqa: BLE001
                    continue
    if prop and hasattr(node, prop):
        try:
            setattr(node, prop, prop_value)
            return True
        except Exception:  # noqa: BLE001
            pass
    return False


def new_node(tree, *types, loc=None, name=None, label=None):
    """Create the first node type that exists in this Blender version (None if none do)."""
    for t in types:
        try:
            node = tree.nodes.new(t)
        except Exception:  # noqa: BLE001
            continue
        if loc:
            node.location = loc
        if name:
            node.name = name
        if label:
            node.label = label
        return node
    warn(f"node types unavailable: {types}")
    return None


def lk(tree, out_socket, in_socket):
    if out_socket is None or in_socket is None:
        return None
    return tree.links.new(out_socket, in_socket)


def key_node_value(mat_or_tree, node_name, frame, value):
    """Keyframe a Value node (by node name) inside a material or node tree."""
    tree = getattr(mat_or_tree, "node_tree", mat_or_tree)
    node = tree.nodes.get(node_name) if tree else None
    if node is None:
        return False
    node.outputs[0].default_value = value
    node.outputs[0].keyframe_insert("default_value", frame=frame)
    return True
