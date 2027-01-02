"""Procedural stand-ins for the Poly Haven model libraries that fetch.py downloads
(fir_sapling, rock_moss_set_01, grass_bermuda_01).  Same .blend filenames and
object names the build scripts append (see library.meshes callers in
particles.py / compositing.py), with simple Principled materials.
Drop the real Poly Haven .blend files over these at any time.

Run inside Blender's Python:
    python scripts/make_model_standins.py
"""
import os, sys
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)
PH = os.path.join(ROOT, "assets/polyhaven")

import particles as particles_mod  # noqa: E402  (conifer + boulder_mesh helpers)


def lin(c):
    return tuple((v / 255.0) ** 2.2 for v in c) + (1.0,)


def simple_mat(name, colour, rough=0.9, noise_mix=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    pr = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    pr.inputs["Roughness"].default_value = rough
    if noise_mix is None:
        pr.inputs["Base Color"].default_value = lin(colour)
    else:
        texco = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 6.0
        noise.inputs["Detail"].default_value = 6.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.35
        ramp.color_ramp.elements[0].color = lin(noise_mix[0])
        ramp.color_ramp.elements[1].position = 0.65
        ramp.color_ramp.elements[1].color = lin(noise_mix[1])
        nt.links.new(texco.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], pr.inputs["Base Color"])
    return m


def save_asset(asset, objects):
    sc = bpy.context.scene
    for ob in objects:
        sc.collection.objects.link(ob)
    d = os.path.join(PH, "models", asset)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, asset + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("saved", path, [o.name for o in objects])


def make_firs():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs = []
    mats = [simple_mat("fir_needles", (52, 84, 38)), simple_mat("fir_needles_b", (66, 98, 44))]
    for i, name in enumerate(("fir_sapling_a", "fir_sapling_b", "fir_sapling_c")):
        me = particles_mod.conifer(name + "_mesh", mats[i % 2], seed=41 + i * 7)
        objs.append(bpy.data.objects.new(name, me))
    save_asset("fir_sapling", objs)


def make_rocks():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs = []
    mat = simple_mat("rock_moss", None, rough=0.95,
                     noise_mix=((112, 108, 96), (82, 104, 58)))
    for i in range(1, 7):
        name = f"rock_moss_set_01_rock0{i}"
        me = particles_mod.boulder_mesh(name + "_mesh", mat, seed=100 + i * 13)
        # flatten base: sink lower hemisphere
        for v in me.vertices:
            if v.co.z < 0:
                v.co.z *= 0.45
        objs.append(bpy.data.objects.new(name, me))
    save_asset("rock_moss_set_01", objs)


def grass_tuft(name, mat, seed):
    rng = np.random.default_rng(seed)
    verts, faces = [], []
    for _ in range(26):
        a = rng.uniform(0, 2 * np.pi)
        tilt = rng.uniform(0.08, 0.42)
        hgt = rng.uniform(0.45, 1.0)
        wdt = rng.uniform(0.012, 0.03)
        bx, by = rng.uniform(-0.06, 0.06, 2)
        dx, dy = np.cos(a), np.sin(a)
        px, py = -dy * wdt, dx * wdt
        base = len(verts)
        verts += [(bx - px, by - py, 0.0), (bx + px, by + py, 0.0),
                  (bx + dx * tilt * hgt, by + dy * tilt * hgt, hgt * 0.55),
                  (bx + dx * tilt * hgt * 1.5, by + dy * tilt * hgt * 1.5, hgt)]
        faces += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
    me = bpy.data.meshes.new(name + "_mesh")
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    return me


def make_grass():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs = []
    mats = [simple_mat("bermuda_blade", (76, 118, 52), rough=0.85),
            simple_mat("bermuda_blade_dry", (128, 142, 66), rough=0.9)]
    names = [f"grass_bermuda_01_{n}" for n in
             ("medium_a", "medium_b", "medium_c", "medium_d", "medium_e",
              "seedling_a", "seedling_b", "seedling_c",
              "small_a", "small_b", "small_c", "small_f")]
    for i, name in enumerate(names):
        me = grass_tuft(name, mats[i % 2], seed=300 + i * 17)
        objs.append(bpy.data.objects.new(name, me))
    save_asset("grass_bermuda_01", objs)


if __name__ == "__main__":
    make_firs()
    make_rocks()
    make_grass()
