"""Small shared helpers (data API only, no bpy.ops context requirements)."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector


def collection(name):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def link(obj, col_name):
    collection(col_name).objects.link(obj)
    return obj


def empty(name, col="Rig", location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.2
    obj.location = location
    return link(obj, col)


def mesh_object(name, bm, mat=None, col="Set", location=(0, 0, 0), smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, me)
    obj.location = location
    if mat:
        me.materials.append(mat)
    return link(obj, col)


def box(name, size, location, mat=None, col="Set", bevel=0.0, rotation=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1,
                        affect="EDGES", clamp_overlap=True)
    obj = mesh_object(name, bm, mat, col, location)
    obj.rotation_euler = rotation
    return obj


def cylinder(name, radius, depth, location, mat=None, col="Set", segments=16,
             radius_top=None, smooth=True, rotation=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius,
                          radius2=radius if radius_top is None else radius_top,
                          depth=depth)
    obj = mesh_object(name, bm, mat, col, location, smooth=False)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = abs(p.normal.z) < 0.9
    obj.rotation_euler = rotation
    return obj


def icosphere(name, radius, location, mat=None, col="Set", subdiv=2):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    return mesh_object(name, bm, mat, col, location, smooth=True)


def curve_object(name, points, radius, mat, col="Set", resolution=3):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = resolution
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for i, p in enumerate(points):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    cu.materials.append(mat)
    return link(bpy.data.objects.new(name, cu), col)


def light(name, kind, location, energy, color=(1, 1, 1), col="Lights", size=0.25,
          target=None, spot_deg=45.0, blend=0.5):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = color
    if kind == "AREA":
        data.size = size
    elif kind in ("POINT", "SPOT"):
        data.shadow_soft_size = size
    if kind == "SPOT":
        data.spot_size = math.radians(spot_deg)
        data.spot_blend = blend
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    if target is not None:
        direction = Vector(target) - Vector(location)
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return link(obj, col)


def key(obj, path, frame, value=None, index=-1):
    """Set (optionally) and keyframe a property."""
    if value is not None:
        if index >= 0:
            getattr(obj, path)[index] = value
        else:
            setattr(obj, path, value)
    obj.keyframe_insert(data_path=path, frame=frame, index=index)


def keys(obj, path, pairs):
    for frame, value in pairs:
        key(obj, path, frame, value)


def show_between(obj, start, end):
    """Animate viewport/render visibility so obj exists only in [start, end]."""
    for frame, hidden in ((1, start > 1), (start, False), (end + 1, True)):
        obj.hide_render = hidden
        obj.hide_viewport = hidden
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)


def smooth01(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def ramp(frame, start, end):
    """0 -> 1 smoothstep between two frames."""
    if end <= start:
        return 1.0 if frame >= end else 0.0
    return smooth01((frame - start) / (end - start))


def lerp(a, b, t):
    return a + (b - a) * t


def basis(primary, secondary):
    """Orthonormal 3x3 matrix with X along primary and Y towards secondary."""
    x = Vector(primary).normalized()
    y = Vector(secondary) - x * x.dot(Vector(secondary))
    if y.length < 1e-6:
        y = x.orthogonal()
    y.normalize()
    z = x.cross(y)
    return Matrix((x, y, z)).transposed()
