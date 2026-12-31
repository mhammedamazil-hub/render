"""Rig-agnostic posing solver.

The two skeletons have different rest poses and bone rolls, so poses are not
written as Euler angles. A pose describes WHERE each limb should point in
character space (+X left, -Y forward, +Z up); the solver converts that into
local bone quaternions for whichever rig it is given.

Pose spec entries (all optional):
    "LeftArm": (x, y, z)                       aim the bone
    "Head":    ((up), (forward))               aim + twist
    "LeftHand": ((fingers), (palm normal))     aim + palm orientation
    "curl_L" / "curl_R": float radians         finger curl per joint
"""
from mathutils import Matrix, Quaternion, Vector

from character_import import clean_name
from utils import basis

FWD = Vector((0, -1, 0))
UP = Vector((0, 0, 1))

CHILD = {
    "Hips": "Spine", "Spine": "Spine1", "Spine1": "Spine2", "Spine2": "Neck",
    "Neck": "Head", "Head": "HeadTop_End",
}
for _s in ("Left", "Right"):
    CHILD.update({
        f"{_s}Shoulder": f"{_s}Arm", f"{_s}Arm": f"{_s}ForeArm", f"{_s}ForeArm": f"{_s}Hand",
        f"{_s}Hand": f"{_s}HandMiddle1", f"{_s}UpLeg": f"{_s}Leg", f"{_s}Leg": f"{_s}Foot",
        f"{_s}Foot": f"{_s}ToeBase", f"{_s}ToeBase": f"{_s}Toe_End",
    })
FINGERS = ("Index", "Middle", "Ring", "Pinky")


class Poser:
    def __init__(self, character):
        self.ch = character
        arm = character.armature
        self.arm = arm
        # armature space -> character (root) space, constant for the whole shot
        root_inv = character.root.matrix_world.inverted()
        self.to_char = root_inv @ arm.matrix_world
        self.rot_to_char = self.to_char.to_3x3().normalized()
        self.rot_to_arm = self.rot_to_char.inverted()

        self.bones = {}
        order = []

        def walk(b):
            order.append(b)
            for c in b.children:
                walk(c)

        for b in arm.data.bones:
            if b.parent is None:
                walk(b)
        self.order = order
        for b in order:
            self.bones[clean_name(b.name)] = b
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"

        # Rest-pose description of each aimable bone, in bone-local space.
        self.local_axes = {}
        for name, b in self.bones.items():
            child = self._child_of(name, b)
            if child is None:
                direction = b.matrix_local.to_3x3() @ Vector((0, 1, 0))
            else:
                direction = child.head_local - b.head_local
            inv = b.matrix_local.to_3x3().inverted()
            secondary = None
            if name in ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"):
                secondary = self.rot_to_arm @ FWD
            elif name in ("LeftHand", "RightHand"):
                secondary = self._palm_normal(name[:-4])
            self.local_axes[name] = (
                (inv @ direction).normalized(),
                (inv @ secondary).normalized() if secondary is not None else None,
            )
        self.previous = {}

    def _child_of(self, name, bone):
        child = self.bones.get(CHILD.get(name, ""))
        if child is None and bone.children:
            child = bone.children[0]
        return child

    def _palm_normal(self, side):
        """Outward palm normal at rest (armature space), from finger layout."""
        h = self.bones[f"{side}Hand"].head_local
        fingers = self.bones[f"{side}HandMiddle1"].head_local - h
        across = (self.bones[f"{side}HandIndex1"].head_local
                  - self.bones[f"{side}HandPinky1"].head_local)
        n = fingers.cross(across) if side == "Left" else across.cross(fingers)
        return n.normalized()

    # ------------------------------------------------------------ solving ---
    def solve(self, spec):
        """Return ({bone: local quaternion}, {bone: posed 4x4 in armature space})."""
        quats, posed = {}, {}
        hands = {}
        for bone in self.order:
            name = clean_name(bone.name)
            if bone.parent:
                rest_rel = bone.parent.matrix_local.inverted() @ bone.matrix_local
                base = posed[bone.parent.name] @ rest_rel
            else:
                base = bone.matrix_local.copy()
            base_rot = base.to_3x3().normalized()

            target = spec.get(name)
            if target is None:
                target = self._finger_target(name, spec, hands)
            rot = base_rot
            if target is not None:
                aim_local, sec_local = self.local_axes[name]
                if isinstance(target[0], (int, float)):
                    primary, secondary = Vector(target), None
                else:
                    primary, secondary = Vector(target[0]), Vector(target[1])
                primary = (self.rot_to_arm @ primary).normalized()
                if secondary is not None and sec_local is not None:
                    secondary = (self.rot_to_arm @ secondary).normalized()
                    cur = basis(base_rot @ aim_local, base_rot @ sec_local)
                    rot = basis(primary, secondary) @ cur.inverted() @ base_rot
                else:
                    swing = (base_rot @ aim_local).rotation_difference(primary)
                    rot = swing.to_matrix() @ base_rot

            q = (base_rot.inverted() @ rot).to_quaternion()
            quats[bone.name] = q
            posed[bone.name] = base @ q.to_matrix().to_4x4()
            if name in ("LeftHand", "RightHand"):
                hands[name[:-4]] = (bone.name, posed[bone.name])
        return quats, posed

    def _finger_target(self, name, spec, hands):
        """Curl fingers towards the palm of the already-posed hand."""
        for side in ("Left", "Right"):
            prefix = f"{side}Hand"
            if not name.startswith(prefix):
                continue
            curl = spec.get("curl_" + side[0])
            if curl is None or side not in hands:
                return None
            for i, finger in enumerate(FINGERS):
                stem = prefix + finger
                if name.startswith(stem) and name[len(stem):] in ("1", "2", "3"):
                    joint = int(name[len(stem):])
                    _, mat = hands[side]
                    hand_rot = mat.to_3x3().normalized()
                    aim, sec = self.local_axes[f"{side}Hand"]
                    f = self.rot_to_char @ (hand_rot @ aim)
                    n = self.rot_to_char @ (hand_rot @ sec)
                    axis = f.cross(n).normalized()
                    # slight fan between fingers, more curl on the little ones
                    fan = (i - 1.2) * 0.09 * max(0.0, 1.0 - curl)
                    f = Quaternion(n.normalized(), fan if side == "Left" else -fan) @ f
                    return tuple(Quaternion(axis, curl * (joint - 0.5) * (1.0 + 0.08 * i)) @ f)
        return None

    # ----------------------------------------------------------- querying ---
    def point(self, posed, name, tail_of=None):
        """Head position of a posed bone, in character space."""
        return self.to_char @ posed[self.bones[name].name].translation

    def lowest(self, posed, names):
        return min(self.point(posed, n).z for n in names if n in self.bones)

    def key(self, quats, frame):
        for bone_name, q in quats.items():
            prev = self.previous.get(bone_name)
            if prev is not None:
                q.make_compatible(prev)
            self.previous[bone_name] = q.copy()
            pb = self.arm.pose.bones[bone_name]
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=frame, group=bone_name)


def blend_specs(a, b, t):
    """Interpolate two pose specs (directions are slerped-ish, scalars lerped)."""
    out = {}
    for k in set(a) | set(b):
        va, vb = a.get(k), b.get(k)
        if va is None or vb is None:
            out[k] = vb if (va is None or (t > 0.5 and vb is not None)) else va
            continue
        if isinstance(va, (int, float)):
            out[k] = va + (vb - va) * t
        elif isinstance(va[0], (int, float)):
            out[k] = tuple(_mix(Vector(va), Vector(vb), t))
        else:
            out[k] = (tuple(_mix(Vector(va[0]), Vector(vb[0]), t)),
                      tuple(_mix(Vector(va[1]), Vector(vb[1]), t)))
    return out


def _mix(a, b, t):
    a, b = a.normalized(), b.normalized()
    if a.dot(b) < -0.99:
        return (a.lerp(b + a.orthogonal() * 0.05, t)).normalized()
    q = a.rotation_difference(b)
    return Quaternion().slerp(q, t) @ a
