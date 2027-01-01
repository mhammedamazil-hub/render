"""The two planets as globes for the space views. Their surfaces near the valley come from drive_surface."""
import bmesh
import bpy
import numpy as np

from config import R


def build(name, location, parent=None, upper=False, colour=(0.2, 0.3, 0.15)):
    """A radius-R globe centred at `location` (relative to parent if given)."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=192, v_segments=96, radius=R)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    n = len(me.vertices)
    co = np.array([v.co for v in me.vertices], np.float32)
    rgba = np.tile(np.array([*colour, 1.0], np.float32), (n, 1))
    me.attributes.new("col", "FLOAT_COLOR", "POINT").data.foreach_set("color", rgba.ravel())
    me.attributes.new("local", "FLOAT", "POINT").data.foreach_set("value", np.ones(n, np.float32))
    me.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", np.zeros(n, np.float32))
    me.attributes.new("pp", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", (co + np.array([0, 0, R], np.float32)).ravel())
    ob = bpy.data.objects.new(name, me)
    ob.location = location
    if parent is not None:
        ob.parent = parent
    return ob
