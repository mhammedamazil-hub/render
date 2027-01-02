"""Two linked suns (one per world) so the planet overhead never blacks out the valley."""
import bpy
from mathutils import Vector

def sun(name, toward, colour, strength, coll, scene_coll):
    l = bpy.data.lights.new(name, "SUN")
    l.energy, l.color, l.angle = strength, colour, 0.0093
    o = bpy.data.objects.new(name, l)
    o.rotation_euler = Vector(toward).normalized().to_track_quat("Z", "Y").to_euler()
    scene_coll.objects.link(o)
    o.light_linking.receiver_collection = coll
    o.light_linking.blocker_collection = coll
    return o

def build(scene, coll_a, coll_b):
    sun("sun_lower_world", (-0.66, -0.40, 0.55), (1.0, 0.90, 0.76), 6.3, coll_a, scene.collection)
    sun("sun_upper_world", (-0.70, -0.45, -0.50), (0.96, 0.97, 1.0), 3.6, coll_b, scene.collection)
