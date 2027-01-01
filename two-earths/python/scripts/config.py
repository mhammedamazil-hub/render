"""Shared constants. 1 Blender unit = 1 km. Contact region at the world origin."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "assets/generated_assets")

R = 6371.0                       # both Earths
FPS = 24
FRAME_END = 1344
CAM0 = (0.0, 0.0, 1.6)           # reference-photo viewpoint
REF_W, REF_H = 1344, 756         # reference photograph pixel space
REF_LENS = 28.0
REF_F = REF_LENS / 36.0 * REF_W  # focal length in reference pixels
REF_HY = 500                     # horizon row in the reference
REF_SHIFT = (REF_HY - REF_H / 2) / REF_W

SHOT = dict(space=1, arrive=288, hold=384, push=456, human=577, pull=721, space_back=936,
            reveal=961, impact=1056)

# ledge where the performer stands: crest of the right-hand mountain (reference pixel 1045,434 at 5.5 km)
LEDGE_D = 2.3                    # Drive layout: right_big crest, 2.3 km
LEDGE_X = 0.8936
CARD_H = 0.00235                 # 2.35 m tall footage frame -> normal-sized person
CARD_W = CARD_H * 720 / 1280
CARD_CONTACT = 1117              # row of feet/knees in the 1280-row card
HCAM_DIST = 0.0063               # 6.3 m from performer
HCAM_UP = 0.0009
HUMAN_LENS = 35.0
TIP_DIST = 1.4                   # incoming-Earth peak that meets his hands (km from camera)
TIP_HANG = 1.75
