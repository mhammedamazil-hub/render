"""Append CC0 Poly Haven models and normalise them for instancing."""
import os
import bpy, bmesh
from mathutils import Matrix, Vector
from planetary_materials import PH, add_haze

def lighten(m):
    """Drop normal/roughness/displacement maps: invisible at these sizes, costly in memory."""
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type == "TEX_IMAGE" and n.image and any(k in n.image.name for k in ("_nor", "_rough", "_disp", "_mask")):
            nt.nodes.remove(n)
    for n in list(nt.nodes):
        if n.type in ("NORMAL_MAP", "DISPLACEMENT"):
            nt.nodes.remove(n)

def meshes(asset, names, haze=44.0, tint=1.0, unit="height", decimate=1.0, dense=1):
    """Return meshes scaled to unit height (or unit width), base centred on the origin."""
    path = os.path.join(PH, "models", asset, asset + ".blend")
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = list(names)
    out, done = [], set()
    for ob in dst.objects:
        if decimate < 1.0:
            bpy.context.scene.collection.objects.link(ob)
            ob.modifiers.new("d", "DECIMATE").ratio = decimate
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            old, ob.data = ob.data, me
            bpy.data.meshes.remove(old)
        me = ob.data
        co = [v.co for v in me.vertices]
        lo = Vector([min(c[i] for c in co) for i in range(3)])
        hi = Vector([max(c[i] for c in co) for i in range(3)])
        size = hi.z - lo.z if unit == "height" else max(hi.x - lo.x, hi.y - lo.y)
        me.transform(Matrix.Scale(1 / size, 4) @ Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z)))
        if dense > 1:
            bm = bmesh.new()
            for i in range(dense):
                c = me.copy()
                c.transform(Matrix.Translation((0, 0, -0.035 * i)) @ Matrix.Rotation(2.1 * i, 4, "Z") @ Matrix.Diagonal((1.15, 1.15, 1.0 - 0.09 * i, 1)))
                bm.from_mesh(c)
                bpy.data.meshes.remove(c)
            bm.to_mesh(me)
            bm.free()
        for m in me.materials:
            if m.name not in done:
                lighten(m)
                add_haze(m, haze, tint)
                done.add(m.name)
        out.append(me)
        bpy.data.objects.remove(ob)
    return out


def scatter(coll, name, protos, pos, rot, scale):
    """One object that instances `protos` on points (Geometry Nodes): thousands of items, almost no memory."""
    import numpy as np
    src = bpy.data.collections.new(name + "_protos")
    for i, me in enumerate(protos):
        src.objects.link(bpy.data.objects.new(f"{name}_p{i:02d}", me))
    n = len(pos)
    pm = bpy.data.meshes.new(name + "_points")
    pm.vertices.add(n)
    pm.vertices.foreach_set("co", np.asarray(pos, np.float32).ravel())
    for attr, kind, key, data in (("rot", "FLOAT_VECTOR", "vector", np.asarray(rot, np.float32)),
                                  ("scl", "FLOAT_VECTOR", "vector", np.asarray(scale, np.float32)),
                                  ("pick", "INT", "value", (np.arange(n) % len(protos)).astype(np.int32))):
        pm.attributes.new(attr, kind, "POINT").data.foreach_set(key, data.ravel())
    ng = bpy.data.node_groups.new(name + "_scatter", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gin, gout = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = src
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = N.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True

    def named(attr, kind):
        node = N.new("GeometryNodeInputNamedAttribute")
        node.data_type = kind
        node.inputs["Name"].default_value = attr
        return node.outputs["Attribute"]

    e2r = N.new("FunctionNodeEulerToRotation")
    L.new(named("rot", "FLOAT_VECTOR"), e2r.inputs[0])
    L.new(gin.outputs[0], iop.inputs["Points"])
    L.new(ci.outputs[0], iop.inputs["Instance"])
    L.new(named("pick", "INT"), iop.inputs["Instance Index"])
    L.new(e2r.outputs[0], iop.inputs["Rotation"])
    L.new(named("scl", "FLOAT_VECTOR"), iop.inputs["Scale"])
    L.new(iop.outputs[0], gout.inputs[0])
    ob = bpy.data.objects.new(name, pm)
    ob.modifiers.new("scatter", "NODES").node_group = ng
    coll.objects.link(ob)
    return ob
