"""Earth rigs: the two giants (real scale, 1 BU = 1000 km), the two miniatures
(metres) and the star dome.

Rig per Earth:
    <name>_ROOT  (empty, animated position)
      <name>_Atmosphere      (volume sphere, does not spin)
      <name>_TILT  (23.44 deg axial tilt)
        <name>_SPIN  (animated daily rotation)
          <name>_Surface
          <name>_Clouds      (extra slow drift relative to the surface)
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import bmesh
import bpy

from . import config, materials, utils


def sphere_mesh(name, radius, segments):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=int(segments), v_segments=max(8, int(segments) // 2),
                              radius=radius, calc_uvs=True)
    # Blender 5.0's create_uvsphere no longer creates a UV layer from calc_uvs,
    # which left every image texture sampling a single texel. Build equirect UVs.
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        face.smooth = True
        for loop in face.loops:
            v = loop.vert.co.normalized()
            loop[uv_layer].uv = (0.5 + math.atan2(v.y, v.x) / (2.0 * math.pi),
                                 0.5 + math.asin(max(-1.0, min(1.0, v.z))) / math.pi)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _mesh_obj(name, mesh, coll, parent, mat):
    ob = bpy.data.objects.new(name, mesh)
    utils.link_obj(ob, coll)
    ob.parent = parent
    ob.data.materials.append(mat)
    return ob


def build_earth(coll, name, radius, tex, segments, clip_sign=0, impact_sign=0, yaw_deg=0.0, night=None):
    root = utils.new_empty(f"{name}_ROOT", coll, size=radius * 1.4, display="SPHERE")
    tilt = utils.new_empty(f"{name}_TILT", coll, size=radius * 0.2)
    tilt.parent = root
    tilt.rotation_euler = (math.radians(config.AXIAL_TILT_DEG), 0.0, math.radians(yaw_deg))
    spin = utils.new_empty(f"{name}_SPIN", coll, size=radius * 0.2)
    spin.parent = tilt

    surf_mat = materials.build_earth_surface(f"{name}_SurfaceMat", tex, radius, clip_sign, impact_sign, night)
    surface = _mesh_obj(f"{name}_Surface", sphere_mesh(f"{name}_SurfaceMesh", radius, segments), coll, spin, surf_mat)

    cloud_r = radius + config.CLOUD_ALT * radius / config.EARTH_RADIUS
    cloud_mat = materials.build_clouds(f"{name}_CloudMat", tex, cloud_r, clip_sign, impact_sign)
    clouds = _mesh_obj(f"{name}_Clouds", sphere_mesh(f"{name}_CloudMesh", cloud_r, segments), coll, spin, cloud_mat)

    if config.ATMO_MODE.upper() == "VOLUME":
        top = materials.atmosphere_top(radius)
        atmo_mat = materials.build_atmosphere_volume(f"{name}_AtmoMat", radius, clip_sign, impact_sign)
        atmo = _mesh_obj(f"{name}_Atmosphere", sphere_mesh(f"{name}_AtmoMesh", top, max(48, segments // 2)),
                         coll, root, atmo_mat)
    else:
        atmo_mat = materials.build_atmosphere_shell(f"{name}_AtmoMat", clip_sign)
        atmo = _mesh_obj(f"{name}_Atmosphere", sphere_mesh(f"{name}_AtmoMesh", radius * 1.018, max(48, segments // 2)),
                         coll, root, atmo_mat)
    utils.ray_visibility(atmo, shadow=False)
    atmo.display_type = "WIRE"

    return SimpleNamespace(name=name, radius=radius, root=root, tilt=tilt, spin=spin, surface=surface,
                           clouds=clouds, atmo=atmo, mats=[surf_mat, cloud_mat, atmo_mat],
                           objects=[surface, clouds, atmo])


def animate_spin(earth, tl, deg_per_sec, cloud_deg_per_sec):
    seconds = tl.end / tl.fps
    utils.key(earth.spin, "rotation_euler", 1, 0.0, index=2)
    utils.key(earth.spin, "rotation_euler", tl.end, math.radians(deg_per_sec * seconds), index=2)
    utils.set_interpolation(earth.spin, "LINEAR")
    utils.key(earth.clouds, "rotation_euler", 1, 0.0, index=2)
    utils.key(earth.clouds, "rotation_euler", tl.end, math.radians(cloud_deg_per_sec * seconds), index=2)
    utils.set_interpolation(earth.clouds, "LINEAR")
    cloud_mat = earth.mats[1]
    utils.key_node_value(cloud_mat, "FX_cloud_time", 1, 0.0)
    utils.key_node_value(cloud_mat, "FX_cloud_time", tl.end, seconds * 0.05)
    utils.set_interpolation(cloud_mat.node_tree, "LINEAR")


def build_giants(coll, tex, quality, tl):
    seg = quality["segments"]
    # Earth A arrives from -X (it is the one the camera dives into), Earth B from +X.
    a = build_earth(coll, "EarthA", config.EARTH_RADIUS, tex, seg, clip_sign=+1, impact_sign=+1, yaw_deg=20.0)
    b = build_earth(coll, "EarthB", config.EARTH_RADIUS, tex, seg, clip_sign=-1, impact_sign=-1, yaw_deg=165.0)
    for earth in (a, b):
        animate_spin(earth, tl, config.SPIN_DEG_PER_SEC, config.CLOUD_DRIFT_DEG_PER_SEC)
    return a, b


def build_minis(coll, tex, tl):
    """Miniature Earths for the live-action shot. They are parented to tracked anchors later."""
    seg = 128
    a = build_earth(coll, "MiniEarthA", config.EARTH_RADIUS_M, tex, seg, yaw_deg=40.0, night=0.0)
    b = build_earth(coll, "MiniEarthB", config.EARTH_RADIUS_M, tex, seg, yaw_deg=200.0, night=0.0)
    for earth in (a, b):
        animate_spin(earth, tl, config.MINI_SPIN_DEG_PER_SEC, config.MINI_SPIN_DEG_PER_SEC * 0.08)
    return a, b


def build_star_dome(coll, tex):
    mat = materials.build_star_dome("StarDomeMat", tex)
    dome = _mesh_obj("StarDome", sphere_mesh("StarDomeMesh", 1.0, 64), coll, None, mat)
    dome.scale = (40000.0, 40000.0, 40000.0)
    dome.rotation_euler = (math.radians(62.0), 0.0, math.radians(25.0))   # tilt the Milky Way band
    utils.ray_visibility(dome, diffuse=False, shadow=False, volume=False)
    dome.hide_select = True
    return dome
