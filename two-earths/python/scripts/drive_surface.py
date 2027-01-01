"""Both planets' surfaces, built from the Drive terrain code (scripts/drive_terrain).

The Drive code works in metres with the camera at the origin. The shot works in km with the
camera at CAM0. Everything it creates is parented to one empty that scales by K and lifts to the
camera height, so the Drive geometry and its materials stay exactly as authored.
"""
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "drive_terrain"))
import layout as L  # noqa: E402
import terrain as T  # noqa: E402
import build as D  # noqa: E402

K = 0.001          # metres -> shot km
CAM_Z = 1.6        # camera height in the shot (config.CAM0[2])
GROUND_KM = 0.95   # the Drive floors: camera height minus 650 m
TIP_DEPTH_KM = 3.7  # hanging tip distance from the camera: ledge (2.3 km) + reach (1.4 km)


def ledge_point():
    """Performer's standing point: the crest of right_big at reference pixel column 1045."""
    spec = L.LAYERS["right_big"]
    pts = np.array(spec["pts"], float)
    v = float(np.interp(1045.0, pts[:, 0], pts[:, 1]))
    d = spec["depth"] * K
    x = (1045.0 - L.CX) / L.F * d
    z = CAM_Z + (L.HORIZON - v) / L.F * d
    return np.array([x, d, z])


def build(coll_a, coll_b, planet_b, g1, quality=0.8):
    """planet_b: the upper planet's mover (its Z is the camera's gap). g1: gap at frame 1."""
    scene = bpy.context.scene
    before = set(bpy.data.objects)
    rng = np.random.default_rng(2027)

    root = bpy.data.objects.new("drive_world", None)
    root.scale = (K, K, K)
    root.location = (0.0, 0.0, CAM_Z)
    coll_a.objects.link(root)

    veg = bpy.data.collections.new("drive_vegetation")
    coll_a.children.link(veg)
    tree_mat = D.flat_material("needles", (0, 0, 0, 1), rough=True)
    meshes = [D.conifer(i, tree_mat) for i in range(4)]

    layers, bvhs, crest = [], {}, {}
    for index, (name, spec) in enumerate(L.LAYERS.items()):
        ob, data = T.mountain(name, spec, index + 1, quality)
        c = (L.HORIZON - min(p[1] for p in spec["pts"])) / L.F * spec["depth"]
        ob.data.materials.append(D.terrain_material(spec["palette"], c, c - spec["floor"]))
        D.vegetate(name, spec, data, meshes, veg, rng, quality)
        if name in ("center", "left_green", "right_big", "fg_left", "fg_center", "fg_right"):
            bvhs[name] = D.bvh_of(data["P"])
        layers.append(ob)
        crest[name] = c
        del data
    D.hero_trees(bvhs, meshes, veg, rng)
    D.boulders(bvhs, veg, rng, D.flat_material("boulder", D.lin((168, 163, 150))))
    D.ribbons(bvhs)

    earth = T.ceiling(quality)

    def col_emit(g):
        return g.node("ShaderNodeEmission", [("Color", g.attr("col", "Color"))]).outputs[0]

    earth.data.materials.append(D.emission_material("inverted_earth", col_emit))
    D.camera_only(earth)

    # every object the Drive code created goes under the root, in the right collection
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        if o is earth:
            coll_b.objects.link(o)
            continue
        target = veg if o.name in {x.name for x in veg.objects} else coll_a
        target.objects.link(o)
        if o is not root:
            o.parent = root
    for o in layers:
        if o.name not in [x.name for x in coll_a.objects]:
            coll_a.objects.link(o)

    # hanging tip the hands meet: the lowest point on screen of the inverted range near column 718
    V = np.array([v.co for v in earth.data.vertices], float)
    u = L.CX + L.F * V[:, 0] / V[:, 1]
    v = L.HORIZON - L.F * V[:, 2] / V[:, 1]
    i = int(np.argmax(np.where(np.abs(u - 718) < 12, v, -1e9)))
    # Bring the range closer: a uniform scale about the camera keeps every screen position identical,
    # so the picture is unchanged while the hanging tip comes within the performer's reach.
    # The inverted range hangs from the upper planet's mover, so its metres map to km with K * tip_depth
    # and its origin sits at the camera when the gap is g1 (frame 1 = the reference).
    tip_depth = TIP_DEPTH_KM / (V[i, 1] * K)
    earth.parent = planet_b
    earth.scale = (K * tip_depth,) * 3
    earth.location = (0.0, 0.0, CAM_Z - g1)
    tip_hang = CAM_Z - g1 + K * tip_depth * V[i, 2]   # tip height above the mover's gap

    return dict(root=root, layers=layers, earth=earth, ledge=ledge_point(), tip_hang=float(tip_hang), crest=crest)
