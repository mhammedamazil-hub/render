"""Imports the supplied armor FBX (keeps its mesh + skin weights), rebuilds its PBR
materials and adds an IK control layer to its skeleton."""
import os
import math
import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
HEIGHT_SCALE = 1.93 / 0.0666      # FBX is in odd units; bring the armor to 1.93 m
M = "mixamorig:"


def _tex(nt, name, non_color=False):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(os.path.join(ASSETS, "textures", name + ".jpg"), check_existing=True)
    if non_color:
        n.image.colorspace_settings.name = "Non-Color"
    return n


def build_materials():
    sets = {"Red Part": "Red_Part", "Gold Part": "Gold_Part", "Silver Part": "Silver_Part",
            "Arc Reactor": "Arc_Reactor"}
    for mat in list(bpy.data.materials):
        if mat.name not in sets and mat.name not in ("Lights", "Glass"):
            continue
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        b = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(b.outputs[0], out.inputs["Surface"])
        if mat.name in sets:
            p = sets[mat.name]
            nt.links.new(_tex(nt, p + "_BaseColor").outputs[0], b.inputs["Base Color"])
            nt.links.new(_tex(nt, p + "_Metallic", True).outputs[0], b.inputs["Metallic"])
            rough = nt.nodes.new("ShaderNodeMapRange")      # keep a believable painted-metal range
            rough.inputs["To Min"].default_value = 0.06
            rough.inputs["To Max"].default_value = 1.06
            nt.links.new(_tex(nt, p + "_Roughness", True).outputs[0], rough.inputs["Value"])
            nt.links.new(rough.outputs[0], b.inputs["Roughness"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = 0.8
            nt.links.new(_tex(nt, p + "_Normal", True).outputs[0], nm.inputs["Color"])
            nt.links.new(nm.outputs[0], b.inputs["Normal"])
            if p in ("Red_Part", "Gold_Part"):
                b.inputs["Coat Weight"].default_value = 0.35
                b.inputs["Coat Roughness"].default_value = 0.08
        elif mat.name == "Lights":
            t = _tex(nt, "Lights_BaseColor")
            nt.links.new(t.outputs[0], b.inputs["Base Color"])
            nt.links.new(t.outputs[0], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 3.0
        else:
            b.inputs["Base Color"].default_value = (0.6, 0.8, 0.9, 1)
            b.inputs["Roughness"].default_value = 0.05
            b.inputs["Alpha"].default_value = 0.35


def signed_angle(u, v, normal):
    a = u.angle(v)
    return -a if u.cross(v).angle(normal) < 1 else a


def pole_angle(base, ik, pole):
    n = (ik.tail_local - base.head_local).cross(pole - base.head_local)
    axis = n.cross(base.tail_local - base.head_local)
    return signed_angle(base.matrix_local.to_3x3() @ Vector((1, 0, 0)), axis,
                        base.tail_local - base.head_local)


CONTROLS = {  # name: (bone it copies rest orientation from, or pole position)
    "CTRL_foot.L": "LeftFoot", "CTRL_foot.R": "RightFoot",
    "CTRL_hand.L": "LeftHand", "CTRL_hand.R": "RightHand",
    "CTRL_knee.L": (0.14, -1.0, 0.55), "CTRL_knee.R": (-0.14, -1.0, 0.55),
    "CTRL_elbow.L": (0.6, 0.8, 1.25), "CTRL_elbow.R": (-0.6, 0.8, 1.25),
}


def pole_error(arm, side, sd, upper, lower, end, pole):
    bpy.context.view_layer.update()
    P = arm.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
    h, k, a = (P[M + side + n].head.copy() for n in (upper, lower, end))
    p = P[f"CTRL_{pole}.{sd}"].head.copy()
    ax = (a - h).normalized()
    u = (k - h) - ax * (k - h).dot(ax)
    v = (p - h) - ax * (p - h).dot(ax)
    return math.atan2(u.cross(v).dot(ax), u.dot(v))


def calibrate_poles(arm):
    """Bend every limb and tune each IK pole angle until knee/elbow lie in the pole plane."""
    for side, sd in (("Left", "L"), ("Right", "R")):
        for upper, lower, end, ctrl, pole in (("UpLeg", "Leg", "Foot", "foot", "knee"),
                                              ("Arm", "ForeArm", "Hand", "hand", "elbow")):
            c = arm.pose.bones[M + side + lower].constraints["IK"]
            t = arm.pose.bones[f"CTRL_{ctrl}.{sd}"]
            r = arm.data.bones[t.name].matrix_local
            start = arm.data.bones[M + side + upper].head_local
            t.location = r.to_3x3().inverted() @ ((start - r.translation) * 0.3)
            for _ in range(6):
                base, err = c.pole_angle, pole_error(arm, side, sd, upper, lower, end, pole)
                if abs(err) < 0.01:
                    break
                best = (abs(err), base)
                for cand in (base + err, base - err):
                    c.pole_angle = cand
                    e = abs(pole_error(arm, side, sd, upper, lower, end, pole))
                    if e < best[0]:
                        best = (e, cand)
                c.pole_angle = best[1]
            print(f"pole {side} {lower}: {math.degrees(c.pole_angle):.1f} deg, "
                  f"residual {math.degrees(pole_error(arm, side, sd, upper, lower, end, pole)):.2f} deg")
            t.location = (0, 0, 0)


def build_character():
    bpy.ops.wm.fbx_import(filepath=os.path.join(ASSETS, "model", "armor_mk_supplied.fbx"))
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    S = Matrix.Scale(HEIGHT_SCALE, 4)
    mats = {o: o.matrix_world.copy() for o in meshes + [arm]}
    arm.data.transform(S @ mats[arm])
    for o in meshes:
        o.data.transform(S @ mats[o])
    for o in [arm] + meshes:
        o.parent = None if o is arm else arm
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_basis = Matrix.Identity(4)
    arm.name = "Armor_Rig"
    arm.animation_data_clear()
    build_materials()

    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    # IK chains need each bone's tail on the next joint (skinning is unaffected)
    for a, b in [("LeftArm", "LeftForeArm"), ("LeftForeArm", "LeftHand"), ("LeftUpLeg", "LeftLeg"),
                 ("LeftLeg", "LeftFoot"), ("RightArm", "RightForeArm"), ("RightForeArm", "RightHand"),
                 ("RightUpLeg", "RightLeg"), ("RightLeg", "RightFoot")]:
        eb[M + a].tail = eb[M + b].head
    root = eb.new("CTRL_root")
    root.head, root.tail = (0, 0, 0), (0, 0.4, 0)
    root.use_deform = False
    eb[M + "Hips"].parent = root
    for name, src in CONTROLS.items():
        c = eb.new(name)
        if isinstance(src, str):
            s = eb[M + src]
            c.head, c.tail, c.roll = s.head.copy(), s.tail.copy(), s.roll
        else:
            c.head = src
            c.tail = (src[0], src[1], src[2] + 0.1)
        c.parent = root
        c.use_deform = False
    bpy.ops.object.mode_set(mode="OBJECT")

    bones = arm.data.bones
    for side, sd in (("Left", "L"), ("Right", "R")):
        for lower, upper, end, ctrl, pole in (("Leg", "UpLeg", "Foot", "foot", "knee"),
                                              ("ForeArm", "Arm", "Hand", "hand", "elbow")):
            pb = arm.pose.bones[M + side + lower]
            ik = pb.constraints.new("IK")
            ik.name = "IK"
            ik.target = arm
            ik.subtarget = f"CTRL_{ctrl}.{sd}"
            ik.pole_target = arm
            ik.pole_subtarget = f"CTRL_{pole}.{sd}"
            ik.chain_count = 2
            ik.use_stretch = False
            ik.iterations = 500
            ik.pole_angle = pole_angle(bones[M + side + upper], bones[M + side + lower],
                                       bones[f"CTRL_{pole}.{sd}"].head_local)
            cr = arm.pose.bones[M + side + end].constraints.new("COPY_ROTATION")
            cr.name = "Follow control"
            cr.target = arm
            cr.subtarget = f"CTRL_{ctrl}.{sd}"

    calibrate_poles(arm)

    col = {n: arm.data.collections.new(n) for n in ("Controls", "Deform")}
    for b in arm.data.bones:
        col["Controls" if b.name.startswith("CTRL") else "Deform"].assign(b)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    arm.show_in_front = True
    arm.data.display_type = "STICK"
    for o in meshes:
        o.name = "Armor_" + o.name.replace(" ", "_")
    return arm, meshes
