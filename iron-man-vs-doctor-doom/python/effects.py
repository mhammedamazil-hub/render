"""Geometry Nodes VFX library.

Everything is a pure function of Scene Time (no simulation caches), so any frame
can be rendered on its own, in any order, on any machine.
"""
import bpy
from mathutils import Vector

import config
import utils


class Tree:
    """Tiny builder around a Geometry Nodes tree."""

    def __init__(self, name):
        self.t = bpy.data.node_groups.new(name, "GeometryNodeTree")
        self.t.is_modifier = True
        self.t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        self.t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.gin = self.t.nodes.new("NodeGroupInput")
        self.gout = self.t.nodes.new("NodeGroupOutput")
        self.ids = {}

    def param(self, name, default=1.0):
        s = self.t.interface.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value = default
        self.ids[name] = (s.identifier, default)
        return self.gin.outputs[name]

    def node(self, kind, inputs=None, **attrs):
        n = self.t.nodes.new(kind)
        for k, v in attrs.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            self.set(n.inputs[k], v)
        return n

    def set(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.t.links.new(value, socket)
        else:
            socket.default_value = value

    # -- math helpers
    def m(self, op, a, b=None, c=None):
        n = self.node("ShaderNodeMath", operation=op)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.set(n.inputs[i], v)
        return n.outputs[0]

    def v(self, op, a, b=None, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        if scale is not None:
            self.set(n.inputs["Scale"], scale)
        return n.outputs["Value"] if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else n.outputs["Vector"]

    def add(self, a, b):
        return self.v("ADD", a, b)

    def scale(self, vec, s):
        return self.v("SCALE", vec, scale=s)

    def xyz(self, x=0.0, y=0.0, z=0.0):
        n = self.node("ShaderNodeCombineXYZ")
        for i, val in enumerate((x, y, z)):
            self.set(n.inputs[i], val)
        return n.outputs[0]

    def rand(self, lo, hi, seed, vector=False):
        n = self.node("FunctionNodeRandomValue", data_type="FLOAT_VECTOR" if vector else "FLOAT")
        ins = [s for s in n.inputs if s.enabled]
        idx = self.node("GeometryNodeInputIndex").outputs[0]
        self.set(ins[0], lo)
        self.set(ins[1], hi)
        named = {s.name: s for s in ins}
        self.set(named["ID"], idx)
        self.set(named["Seed"], seed)
        return [s for s in n.outputs if s.enabled][0]

    def seconds(self):
        return self.node("GeometryNodeInputSceneTime").outputs["Seconds"]

    def obj_location(self, obj):
        n = self.node("GeometryNodeObjectInfo", transform_space="ORIGINAL")
        n.inputs["Object"].default_value = obj
        return n.outputs["Location"]

    def material(self, geo, mat):
        return self.node("GeometryNodeSetMaterial", {"Geometry": geo, "Material": mat}).outputs[0]

    def object(self, name, col="VFX"):
        me = bpy.data.meshes.new(name)
        obj = bpy.data.objects.new(name, me)
        utils.link(obj, col)
        mod = obj.modifiers.new("VFX", "NODES")
        mod.node_group = self.t
        return Effect(obj, mod, self.ids)

    def out(self, geo):
        self.set(self.gout.inputs[0], geo)


class Effect:
    def __init__(self, obj, mod, ids):
        self.obj, self.mod, self.ids = obj, mod, ids
        for ident, default in ids.values():
            mod[ident] = float(default)
        obj.visible_shadow = False

    def keys(self, name, pairs):
        ident = self.ids[name][0]
        for frame, value in pairs:
            self.mod[ident] = float(value)
            self.mod.keyframe_insert(f'["{ident}"]', frame=frame)
        return self


def _instances(t, count, position, scale, mat, rotation=None, subdiv=1, stretch=1.0):
    pts = t.node("GeometryNodePoints", {"Count": count, "Position": position})
    ico = t.node("GeometryNodeMeshIcoSphere", {"Radius": 1.0, "Subdivisions": subdiv}).outputs["Mesh"]
    ico = t.material(ico, mat)
    size = t.xyz(scale, scale, t.m("MULTIPLY", scale, stretch))
    inst = t.node("GeometryNodeInstanceOnPoints", {"Points": pts.outputs[0], "Instance": ico, "Scale": size})
    if rotation is not None:
        al = t.node("FunctionNodeAlignEulerToVector", axis="Z")
        t.set(al.inputs["Vector"], rotation)
        t.set(inst.inputs["Rotation"], al.outputs["Rotation"])
    return inst.outputs[0]


def _unit_random(t, seed):
    return t.v("NORMALIZE", t.rand((-1.0, -1.0, -1.0), (1.0, 1.0, 1.0), seed, vector=True))


def burst(name, origin, mat, count, frame, life, speed, size, bias=(0, 0, 0), spread=1.0,
          gravity=9.81, drag=1.2, stretch=1.0, jitter=(0.1, 0.1, 0.1), delay=0.1, seed=0, floor=0.03):
    """One-shot explosion of particles (debris, sparks, grit)."""
    t = Tree(name)
    tau = t.m("SUBTRACT", t.m("SUBTRACT", t.seconds(), (frame - 0) / config.FPS),
              t.rand(0.0, delay, seed + 1))
    alive = t.m("MULTIPLY", t.m("GREATER_THAN", tau, 0.0), t.m("LESS_THAN", tau, life))
    tau_c = t.m("MAXIMUM", tau, 0.0)
    # distance travelled under linear drag
    travel = t.m("DIVIDE", t.m("SUBTRACT", 1.0, t.m("EXPONENT", t.m("MULTIPLY", tau_c, -drag))), drag)
    direction = t.v("NORMALIZE", t.add(t.scale(_unit_random(t, seed + 2), spread), bias))
    velocity = t.scale(direction, t.rand(speed[0], speed[1], seed + 3))
    start = t.add(t.v("MULTIPLY", t.rand((-1, -1, -1), (1, 1, 1), seed + 4, vector=True), jitter), origin)
    pos = t.add(t.add(start, t.scale(velocity, travel)),
                t.xyz(0.0, 0.0, t.m("MULTIPLY", t.m("POWER", tau_c, 2.0), -0.5 * gravity)))
    sep = t.node("ShaderNodeSeparateXYZ", {0: pos})
    pos = t.xyz(sep.outputs[0], sep.outputs[1], t.m("MAXIMUM", sep.outputs[2], floor))
    fade = t.m("SUBTRACT", 1.0, t.m("POWER", t.m("DIVIDE", tau_c, life), 2.0))
    s = t.m("MULTIPLY", t.m("MULTIPLY", t.rand(size[0], size[1], seed + 5), fade), alive)
    t.out(_instances(t, count, pos, s, mat, velocity if stretch != 1.0 else None, stretch=stretch))
    return t.object(name)


def fountain(name, emitter, mat, count, life, speed, size, gravity=6.0, drag=1.0, stretch=5.0,
             seed=0, bias=(0, 0, 0), spread=1.0):
    """Looping spark spray from an animated emitter. Input 'Strength' 0..1."""
    t = Tree(name)
    strength = t.param("Strength", 0.0)
    phase = t.m("FRACT", t.m("ADD", t.m("DIVIDE", t.seconds(), life), t.rand(0.0, 1.0, seed + 1)))
    tau = t.m("MULTIPLY", phase, life)
    direction = t.v("NORMALIZE", t.add(t.scale(_unit_random(t, seed + 2), spread), bias))
    velocity = t.scale(direction, t.rand(speed[0], speed[1], seed + 3))
    travel = t.m("DIVIDE", t.m("SUBTRACT", 1.0, t.m("EXPONENT", t.m("MULTIPLY", tau, -drag))), drag)
    fall = t.xyz(0.0, 0.0, t.m("MULTIPLY", t.m("POWER", tau, 2.0), -0.5 * gravity))
    pos = t.add(t.add(t.obj_location(emitter), t.scale(velocity, travel)), fall)
    s = t.m("MULTIPLY", t.m("MULTIPLY", t.rand(size[0], size[1], seed + 4), t.m("SUBTRACT", 1.0, phase)), strength)
    on = t.m("LESS_THAN", t.rand(0.0, 1.0, seed + 5), strength)
    s = t.m("MULTIPLY", s, on)
    t.out(_instances(t, count, pos, s, mat, velocity, stretch=stretch))
    return t.object(name)


def swirl(name, center, mat, count, radius, size, turn_speed=5.0, pull_speed=1.1, seed=0, stretch=4.0):
    """Particles spiralling into a centre along randomly tilted orbits.
    Inputs: 'Strength' 0..1, 'Radius'."""
    t = Tree(name)
    strength = t.param("Strength", 0.0)
    rad = t.param("Radius", radius)
    sec = t.seconds()
    phase = t.m("FRACT", t.m("ADD", t.m("MULTIPLY", sec, pull_speed), t.rand(0.0, 1.0, seed + 1)))
    r = t.m("MULTIPLY", t.m("MULTIPLY", rad, t.rand(0.45, 1.0, seed + 2)),
            t.m("SUBTRACT", 1.0, t.m("MULTIPLY", phase, 0.85)))
    ang = t.m("ADD", t.m("MULTIPLY", t.m("ADD", sec, t.m("MULTIPLY", phase, 0.7)), turn_speed),
              t.rand(0.0, 6.283, seed + 3))
    local = t.xyz(t.m("MULTIPLY", r, t.m("COSINE", ang)), t.m("MULTIPLY", r, t.m("SINE", ang)), 0.0)
    tangent = t.xyz(t.m("MULTIPLY", t.m("SINE", ang), -1.0), t.m("COSINE", ang), 0.0)

    def tilt(vec):
        rot = t.node("FunctionNodeRotateVector")
        e2r = t.node("FunctionNodeEulerToRotation")
        t.set(e2r.inputs[0], t.rand((-1.4, -1.4, -3.14), (1.4, 1.4, 3.14), seed + 4, vector=True))
        t.set(rot.inputs["Rotation"], e2r.outputs[0])
        t.set(rot.inputs["Vector"], vec)
        return rot.outputs[0]

    pos = t.add(t.obj_location(center), tilt(local))
    s = t.m("MULTIPLY", t.m("MULTIPLY", t.rand(size * 0.5, size * 1.5, seed + 5),
                            t.m("SINE", t.m("MULTIPLY", phase, 3.14159))),
            t.m("LESS_THAN", t.rand(0.0, 1.0, seed + 6), strength))
    t.out(_instances(t, count, pos, s, mat, tilt(tangent), stretch=stretch))
    return t.object(name)


def _tube(t, position_fn, radius, mat, resolution):
    """Curve parameterised by u in [0,1] -> swept tube with tapered ends."""
    line = t.node("GeometryNodeMeshLine", {"Count": resolution, "Offset": (0.0, 0.0, 1.0)}).outputs[0]
    curve = t.node("GeometryNodeMeshToCurve", {"Mesh": line}).outputs[0]
    u = t.m("DIVIDE", t.node("GeometryNodeInputIndex").outputs[0], float(resolution - 1))
    moved = t.node("GeometryNodeSetPosition", {"Geometry": curve})
    t.set(moved.inputs["Position"], position_fn(u))
    taper = t.m("ADD", 0.45, t.m("MULTIPLY", 0.55, t.m("POWER", t.m("SINE", t.m("MULTIPLY", u, 3.14159)), 0.35)))
    rad = t.node("GeometryNodeSetCurveRadius", {"Curve": moved.outputs[0]})
    t.set(rad.inputs["Radius"], t.m("MULTIPLY", radius, taper))
    circle = t.node("GeometryNodeCurvePrimitiveCircle", {"Resolution": 12, "Radius": 1.0}).outputs[0]
    mesh = t.node("GeometryNodeCurveToMesh", {"Curve": rad.outputs[0], "Profile Curve": circle})
    mesh.inputs["Fill Caps"].default_value = True
    return t.material(mesh.outputs[0], mat)


def beam(name, src, dst, mat, radius, noise=0.0, noise_scale=3.0, helix=0.0, twist=2.5, speed=9.0,
         phase=0.0, resolution=90, seed=0):
    """Energy stream from object src to object dst.
    Inputs: 'Progress' 0..1 (how far it has travelled), 'Radius'."""
    t = Tree(name)
    progress = t.param("Progress", 0.0)
    rad = t.param("Radius", radius)
    a, b = t.obj_location(src), t.obj_location(dst)
    full = t.v("SUBTRACT", b, a)
    length = t.v("LENGTH", full)
    axis = t.v("NORMALIZE", full)
    side = t.v("NORMALIZE", t.v("CROSS_PRODUCT", axis, (0.0, 0.0, 1.0)))
    up = t.v("CROSS_PRODUCT", side, axis)
    sec = t.seconds()

    def pos(u):
        w = t.m("MULTIPLY", u, progress)
        p = t.add(a, t.scale(full, w))
        # envelope pins both ends
        env = t.m("POWER", t.m("MAXIMUM", t.m("SINE", t.m("MULTIPLY", u, 3.14159)), 0.0), 0.5)
        if helix:
            ang = t.m("ADD", t.m("MULTIPLY", t.m("MULTIPLY", w, length), twist),
                      t.m("SUBTRACT", phase, t.m("MULTIPLY", sec, speed)))
            off = t.add(t.scale(side, t.m("COSINE", ang)), t.scale(up, t.m("SINE", ang)))
            p = t.add(p, t.scale(off, t.m("MULTIPLY", env, helix)))
        if noise:
            tex = t.node("ShaderNodeTexNoise", noise_dimensions="4D")
            t.set(tex.inputs["Vector"], t.xyz(t.m("MULTIPLY", t.m("MULTIPLY", w, length), noise_scale), seed * 3.1, 0.0))
            t.set(tex.inputs["W"], t.m("MULTIPLY", sec, 7.0))
            tex.inputs["Scale"].default_value = 1.0
            tex.inputs["Detail"].default_value = 3.0
            jit = t.v("SUBTRACT", tex.outputs["Color"], (0.5, 0.5, 0.5))
            p = t.add(p, t.scale(jit, t.m("MULTIPLY", env, noise * 3.0)))
        return p

    visible = t.m("MULTIPLY", rad, t.m("GREATER_THAN", progress, 0.001))
    t.out(_tube(t, pos, visible, mat, resolution))
    return t.object(name)


def arcs(name, center, mat, count, reach, radius=0.008, seed=0, target=None):
    """Flickering lightning arcs from `center` (to random points, or to target).
    Input 'Strength' 0..1."""
    t = Tree(name)
    strength = t.param("Strength", 0.0)
    pieces = t.node("GeometryNodeJoinGeometry")
    sec = t.seconds()
    step = t.m("FLOOR", t.m("MULTIPLY", sec, 12.0))  # re-strike 12x a second
    a = t.obj_location(center)
    for k in range(count):
        tex_end = t.node("ShaderNodeTexWhiteNoise", noise_dimensions="4D")
        t.set(tex_end.inputs["Vector"], (k * 1.7 + seed, k * 0.3, 2.0))
        t.set(tex_end.inputs["W"], step)
        if target is None:
            d = t.v("NORMALIZE", t.v("SUBTRACT", tex_end.outputs["Color"], (0.5, 0.5, 0.5)))
            b = t.add(a, t.scale(d, reach))
        else:
            b = t.obj_location(target)

        def pos(u, k=k, b=b):
            p = t.add(a, t.scale(t.v("SUBTRACT", b, a), u))
            tex = t.node("ShaderNodeTexNoise", noise_dimensions="4D")
            t.set(tex.inputs["Vector"], t.xyz(t.m("MULTIPLY", u, 11.0), k * 11.0 + seed, 0.0))
            t.set(tex.inputs["W"], t.m("MULTIPLY", step, 1.37))
            tex.inputs["Scale"].default_value = 1.0
            tex.inputs["Detail"].default_value = 4.0
            tex.inputs["Roughness"].default_value = 0.78
            env = t.m("SINE", t.m("MULTIPLY", u, 3.14159))
            jit = t.v("SUBTRACT", tex.outputs["Color"], (0.5, 0.5, 0.5))
            return t.add(p, t.scale(jit, t.m("MULTIPLY", env, reach * 2.3)))

        rad = t.m("MULTIPLY", radius, t.m("LESS_THAN", (k + 0.5) / count, strength))
        tube = _tube(t, pos, rad, mat, 56)
        t.set(pieces.inputs[0], tube)
    t.out(pieces.outputs[0])
    return t.object(name)


def anchor(name, positions):
    """Empty baked to a world position on every frame: {frame: Vector}."""
    e = utils.empty(name, "Anchors")
    for frame, p in positions.items():
        e.location = p
        e.keyframe_insert("location", frame=frame)
    return e


def palm_anchors(poser, label, side, offset=0.10, forward=0.0):
    """Follow the centre of a posed palm, pushed out along the palm normal."""
    scene = bpy.context.scene
    arm = poser.arm
    hand = poser.bones[f"{side}Hand"].name
    mid = poser.bones[f"{side}HandMiddle1"].name
    _, normal_local = poser.local_axes[f"{side}Hand"]
    pos, nrm = {}, {}
    # skip re-skinning half a million vertices while we only need bone matrices
    muted = [m for o in bpy.data.objects if o.type == "MESH" for m in o.modifiers
             if m.type == "ARMATURE" and m.show_viewport]
    for m in muted:
        m.show_viewport = False
    for frame in range(config.FRAME_START, config.FRAME_END + 1):
        scene.frame_set(frame)
        mw = arm.matrix_world
        h = arm.pose.bones[hand]
        wrist = mw @ h.head
        knuckle = mw @ arm.pose.bones[mid].head
        n = ((mw @ h.matrix).to_3x3() @ normal_local).normalized()
        p = wrist.lerp(knuckle, 0.65) + n * offset + (knuckle - wrist).normalized() * forward
        pos[frame] = p
        nrm[frame] = n
    for m in muted:
        m.show_viewport = True
    scene.frame_set(config.FRAME_START)
    return anchor(f"{label}_{side}_palm", pos), pos, nrm
