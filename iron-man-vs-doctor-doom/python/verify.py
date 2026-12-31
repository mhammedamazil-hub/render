"""Automated QA run against the built scene (main.py --verify)."""
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

import camera
import config

RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"[verify] {'PASS' if ok else 'FAIL'}  {label}  {detail}")


def goto(frame):
    bpy.context.scene.frame_set(frame)
    return bpy.context.evaluated_depsgraph_get()


def bone_world(poser, name):
    arm = poser.arm
    return arm.matrix_world @ arm.pose.bones[poser.bones[name].name].head


def gn_visible_count(dg, obj):
    """Geometry with a non-zero size: particle instances and real mesh faces."""
    total = 0
    for inst in dg.object_instances:
        if inst.is_instance and inst.parent and inst.parent.original == obj:
            if inst.matrix_world.to_scale().length > 1e-4:
                total += 1
    ev = obj.evaluated_get(dg)
    try:
        me = ev.to_mesh()
        total += sum(1 for p in me.polygons if p.area > 1e-7)
        ev.to_mesh_clear()
    except RuntimeError:
        pass
    return total


def visible_from(dg, cam, point, ignore=("Characters", "VFX", "Atmosphere", "Anchors")):
    """True when `point` is inside the frame and no set geometry blocks it."""
    scene = bpy.context.scene
    ndc = world_to_camera_view(scene, cam, point)
    if not (0.0 < ndc.x < 1.0 and 0.0 < ndc.y < 1.0 and ndc.z > 0):
        return False, f"outside frame ({ndc.x:.2f},{ndc.y:.2f})"
    origin = cam.matrix_world.translation.copy()
    direction = point - origin
    dist = direction.length
    direction.normalize()
    travelled = 0.0
    while travelled < dist - 0.4:
        hit, loc, _, _, obj, _ = scene.ray_cast(dg, origin, direction, distance=dist - 0.4 - travelled)
        if not hit:
            break
        cols = {c.name for c in obj.original.users_collection}
        if not cols & set(ignore):
            return False, f"blocked by {obj.name}"
        travelled += (loc - origin).length + 0.02
        origin = loc + direction * 0.02
    return True, ""


def run(handles):
    RESULTS.clear()
    doom, iron = handles["doom"], handles["ironman"]
    dp, ip = handles["doom_poser"], handles["iron_poser"]
    scene = bpy.context.scene

    # ------------------------------------------------ rigs, keys, materials
    for ch, poser, bones in ((doom, dp, 130), (iron, ip, 65)):
        n = len(ch.armature.data.bones)
        check(f"{ch.name} armature", n == bones, f"{n} bones")
        skinned = [m for m in ch.meshes if any(x.type == "ARMATURE" and x.object == ch.armature for x in m.modifiers)]
        check(f"{ch.name} skinned meshes", skinned, f"{len(skinned)}/{len(ch.meshes)}")
        action = ch.armature.animation_data.action
        lo, hi = action.frame_range
        check(f"{ch.name} bone keyframes", len(action.fcurves) >= 4 * 50 and lo <= 1 and hi >= config.FRAME_END,
              f"{len(action.fcurves)} curves, frames {lo:.0f}-{hi:.0f}")
        goto(1)
        a = {b.name: b.rotation_quaternion.copy() for b in ch.armature.pose.bones}
        goto(config.FIRE + 10)
        moved = sum(1 for b in ch.armature.pose.bones if a[b.name].rotation_difference(b.rotation_quaternion).angle > 0.1)
        check(f"{ch.name} pose actually changes", moved > 8, f"{moved} bones differ")
        images = {n.image for m in ch.meshes for mat in m.data.materials if mat
                  for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
        good = [i for i in images if i.size[0] > 0]
        check(f"{ch.name} textures", len(good) == len(images) and len(images) >= 6, f"{len(good)} images")

    # ------------------------------------------------------------ positions
    goto(1)
    hips = bone_world(dp, "Hips")
    check("Doom starts seated on the throne", (hips - config.SEAT_HIPS).length < 0.1,
          f"hips {tuple(round(v, 2) for v in hips)}")
    thigh = bone_world(dp, "LeftLeg") - bone_world(dp, "LeftUpLeg")
    check("Doom thighs horizontal (sitting)", abs(thigh.normalized().z) < 0.2, f"z={thigh.normalized().z:.2f}")
    foot = bone_world(dp, "LeftFoot").z - config.DAIS_H
    check("Doom feet rest on the dais", -0.05 < foot < 0.35, f"ankle {foot:.2f} m above platform")
    check("Iron Man starts outside the wall", iron.root.matrix_world.translation.y < config.ROOM_FRONT_Y - 3)
    for f in (config.TOUCHDOWN + 5, config.IM_STOOD + 10, config.FIRE, config.FRAME_END):
        goto(f)
        low = min(bone_world(ip, n).z for n in ("LeftToeBase", "RightToeBase", "LeftFoot", "RightFoot", "RightLeg", "RightHandMiddle1"))
        check(f"Iron Man grounded @{f}", -0.03 < low < 0.2, f"lowest joint {low:.2f}")
    goto(config.FIRE)
    head = bone_world(dp, "Head")
    check("Doom stands to fight", head.z > config.DAIS_H + 1.5, f"head z {head.z:.2f}")
    goto(480)
    for side in ("Left", "Right"):
        h = bone_world(dp, f"{side}Hand")
        check(f"Doom raises {side} hand", h.z > bone_world(dp, "Neck").z, f"hand z {h.z:.2f}")
    goto(config.FIRE)
    for side in ("Left", "Right"):
        d = (bone_world(ip, f"{side}Hand") - bone_world(ip, f"{side}Arm"))
        check(f"Iron Man {side} arm aimed at Doom", d.normalized().y > 0.85, f"y={d.normalized().y:.2f}")

    # ----------------------------------------------------------- destruction
    chunks = [o for o in bpy.data.collections["BreachWall"].objects if o.name.startswith("Chunk")]
    goto(config.IMPACT - 5)
    before = [o.location.copy() for o in chunks]
    check("wall intact before impact", all(abs(p.y - config.ROOM_FRONT_Y) < 1e-4 for p in before), f"{len(chunks)} chunks")
    goto(config.IMPACT + 60)
    moved = sum(1 for o, p in zip(chunks, before) if (o.location - p).length > 0.5)
    check("wall blown apart", moved > 0.9 * len(chunks), f"{moved}/{len(chunks)} displaced")
    check("debris stays above floor", min(o.location.z for o in chunks) > 0.0)

    # ------------------------------------------------------------------ VFX
    def geo(name, frame):
        dg = goto(frame)
        return gn_visible_count(dg, bpy.data.objects[name])

    for name, off, on in (("BreachRubble", 140, 165), ("LandGrit", 195, 212), ("DoomSwirl_Left", 300, 500),
                          ("DoomArcs_Right", 300, 500), ("RepulsorCharge_Left", 470, 540),
                          ("DoomBeamCore_0", 540, 600), ("RepulsorBeamCore_1", 540, 600),
                          ("ClashSparksHot", 560, 600)):
        a, b = geo(name, off), geo(name, on)
        check(f"VFX {name}", b > 0 and b > a, f"@{off}: {a}  @{on}: {b}")
    dg = goto(config.CLASH + 20)
    clash = bpy.data.objects["ClashPoint"].matrix_world.translation
    for name in ("DoomBeamCore_0", "DoomBeamCore_1", "RepulsorBeamCore_0", "RepulsorBeamCore_1"):
        ev = bpy.data.objects[name].evaluated_get(dg)
        me = ev.to_mesh()
        gap = min((v.co - clash).length for v in me.vertices) if me.vertices else 99
        ev.to_mesh_clear()
        check(f"{name} reaches the collision", gap < 0.25, f"gap {gap:.2f} m")

    # --------------------------------------------------------------- cameras
    subjects = {
        "S1_establishing": [(90, dp, "Head")], "S2a_breach": [(185, ip, "Spine2")],
        "S2b_landing": [(215, ip, "Head"), (255, ip, "Head")], "S3a_doom_looks": [(296, dp, "Head")],
        "S3b_two_shot": [(320, dp, "Head"), (320, ip, "Head"), (346, dp, "Head"), (346, ip, "Head"),
                         (380, dp, "Head"), (380, ip, "Head")],
        "S4_doom_magic": [(400, dp, "Head"), (476, dp, "Head"), (476, dp, "LeftHand"), (476, dp, "RightHand")],
        "S5_repulsors": [(540, ip, "Head"), (540, ip, "LeftHand")],
        "S6a_beams": [(600, dp, "Head"), (600, ip, "Head")],
        "S6b_finale": [(660, dp, "Head"), (660, ip, "Head"), (715, dp, "Head"), (715, ip, "Head")],
    }
    for shot, items in subjects.items():
        for frame, poser, bone in items:
            dg = goto(frame)
            cam = camera.camera_for_frame(frame)
            ok, why = visible_from(dg, cam, bone_world(poser, bone))
            check(f"camera {shot} sees {poser.ch.name} {bone} @{frame}", ok and cam.name == f"CAM_{shot}", why)
    check("camera cuts cover the timeline", len(scene.timeline_markers) == len(config.SHOTS))
    lights = [o for o in scene.objects if o.type == "LIGHT"]
    check("lighting rig present", len(lights) > 20, f"{len(lights)} lights")

    goto(1)
    print(f"[verify] {sum(RESULTS)}/{len(RESULTS)} checks passed")
    return all(RESULTS)
