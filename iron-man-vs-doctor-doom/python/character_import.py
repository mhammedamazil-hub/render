"""Unpack, identify, import and normalise the two character assets.

assets/drive-file-1 and drive-file-2 are ZIP containers (stored in Git LFS).
They are identified by CONTENT, not by name:
  * Doctor Doom : glTF, skinned "mixamorig" skeleton + cloak bones
  * Iron Man    : binary FBX, "mixamorig" skeleton + separate PBR texture set
The originals are only read, never modified.
"""
import glob
import os
import shutil
import zipfile

import bpy
from mathutils import Matrix, Vector

import config
import materials
import utils


class Character:
    """Handle to an imported, normalised character.

    root  : object to animate (world placement). Character space is
            +X = character's left, -Y = forward, +Z = up, feet at the origin.
    """

    def __init__(self, name, root, fit, armature, meshes, height):
        self.name = name
        self.root = root
        self.fit = fit
        self.armature = armature
        self.meshes = meshes
        self.height = height


# ------------------------------------------------------------------ assets ---
def _check_archive(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Missing asset: {path} (use --assets to point at it)")
    with open(path, "rb") as fh:
        head = fh.read(64)
    if head.startswith(b"version https://git-lfs"):
        raise RuntimeError(f"{path} is only a Git LFS pointer. Run: git lfs install && git lfs pull")
    if not zipfile.is_zipfile(path):
        raise RuntimeError(f"{path} is not a ZIP archive; the download is probably corrupt")


def unpack_assets():
    """Extract both archives into the cache and return {'doom': .., 'ironman': ..}."""
    found = {}
    for fname in config.ASSET_FILES:
        src = os.path.join(config.PATHS["assets"], fname)
        _check_archive(src)
        dst = os.path.join(config.PATHS["cache"], fname)
        marker = os.path.join(dst, ".complete")
        if not os.path.exists(marker):
            shutil.rmtree(dst, ignore_errors=True)
            with zipfile.ZipFile(src) as zf:
                zf.extractall(dst)
            open(marker, "w").close()
        gltf = glob.glob(os.path.join(dst, "**", "*.gltf"), recursive=True)
        fbx = glob.glob(os.path.join(dst, "**", "*.fbx"), recursive=True)
        if gltf:
            found["doom"] = {"model": gltf[0], "root": dst}
        elif fbx:
            found["ironman"] = {"model": fbx[0], "root": dst}
    if set(found) != {"doom", "ironman"}:
        raise RuntimeError(f"Could not identify both characters, found: {sorted(found)}")
    return found


def _import(path):
    before = set(bpy.data.objects)
    if path.lower().endswith((".gltf", ".glb")):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path, use_anim=True)
    return [o for o in bpy.data.objects if o not in before]


def world_bounds(objects):
    """Bounds of the evaluated (skinned) meshes."""
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for obj in objects:
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        for v in me.vertices:
            p = mw @ v.co
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
        ev.to_mesh_clear()
    return lo, hi


def _move_to_collection(objects, name):
    col = utils.collection(name)
    for obj in objects:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        col.objects.link(obj)


def clean_name(bone_name):
    """'mixamorig:LeftArm_011' -> 'LeftArm'."""
    n = bone_name.replace("mixamorig:", "")
    head, _, tail = n.rpartition("_")
    if head and tail.isdigit():
        n = head
    return n


def _reparent_bones(armature, children, new_parent):
    view = bpy.context.view_layer
    view.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = armature.data.edit_bones
    for name in children:
        if name in eb and new_parent in eb:
            eb[name].use_connect = False
            eb[name].parent = eb[new_parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    armature.select_set(False)


def _normalise(label, objects, target_height, head_attach=True):
    armature = next(o for o in objects if o.type == "ARMATURE")
    # Importer helpers (bone-shape icosphere, cameras, lamps) are not part of
    # the character.
    shapes = {pb.custom_shape for pb in armature.pose.bones if pb.custom_shape}
    for pb in armature.pose.bones:
        pb.custom_shape = None
    junk = [o for o in objects
            if o in shapes or o.type in {"CAMERA", "LIGHT"} or o.name.startswith("Icosphere")]
    for o in junk:
        objects.remove(o)
        bpy.data.objects.remove(o, do_unlink=True)

    # Neither file ships animation; make sure nothing stale drives the rig.
    armature.animation_data_clear()
    meshes = [o for o in objects if o.type == "MESH"]
    bpy.context.view_layer.update()

    bone_by_clean = {clean_name(b.name): b.name for b in armature.data.bones}
    head_bone = bone_by_clean["Head"]

    if head_attach:
        # Doom's eye bones hang off the neck and two eyeballs are unskinned:
        # attach all of them to the head so they follow head turns.
        _reparent_bones(armature, ["Bone", "Bone 52"], head_bone)
        bpy.context.view_layer.update()
        for obj in meshes:
            if not any(m.type == "ARMATURE" for m in obj.modifiers):
                world = obj.matrix_world.copy()
                obj.parent = armature
                obj.parent_type = "BONE"
                obj.parent_bone = head_bone
                bpy.context.view_layer.update()
                obj.matrix_world = world

    bpy.context.view_layer.update()
    lo, hi = world_bounds(meshes)
    scale = target_height / (hi.z - lo.z)
    hips = armature.matrix_world @ armature.data.bones[bone_by_clean["Hips"]].head_local
    anchor = Vector((hips.x, hips.y, lo.z))

    root = utils.empty(f"{label}_ROOT", "Characters")
    fit = utils.empty(f"{label}_FIT", "Characters")
    fit.parent = root
    fit.matrix_basis = Matrix.Scale(scale, 4) @ Matrix.Translation(-anchor)

    tops = [o for o in objects if o.parent is None or o.parent not in objects]
    for obj in tops:
        world = obj.matrix_world.copy()
        obj.parent = fit
        obj.matrix_parent_inverse = Matrix()
        obj.matrix_basis = world
    _move_to_collection(objects, "Characters")
    for obj in meshes:
        obj.visible_camera = True
    bpy.context.view_layer.update()
    return Character(label, root, fit, armature, meshes, target_height)


# ------------------------------------------------------------------ public ---
def import_characters():
    sources = unpack_assets()

    doom_objs = _import(sources["doom"]["model"])
    doom = _normalise("DOOM", doom_objs, config.DOOM_HEIGHT, head_attach=True)
    materials.tune_doom(doom.meshes)

    iron_objs = _import(sources["ironman"]["model"])
    iron = _normalise("IRONMAN", iron_objs, config.IRONMAN_HEIGHT, head_attach=False)
    tex_dir = os.path.join(sources["ironman"]["root"], "textures")
    materials.wire_ironman(iron.meshes, tex_dir)

    for ch in (doom, iron):
        print(f"[import] {ch.name}: armature='{ch.armature.name}' bones={len(ch.armature.data.bones)} "
              f"meshes={len(ch.meshes)} verts={sum(len(m.data.vertices) for m in ch.meshes)}")
    return doom, iron
