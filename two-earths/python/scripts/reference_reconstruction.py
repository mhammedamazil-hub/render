"""The reference photograph measured as data: skyline polylines in its 1344x756 pixel space,
each with a depth in km. The photograph itself is never loaded, textured or projected."""
import numpy as np
from config import REF_F, REF_W, REF_HY, CAM0

# (name, depth_km, front_width, back_width, [(px, py), ...])
LOWER = [
    ("snow_massif", 28.0, 7.0, 7.0, [(730,505),(765,470),(795,462),(838,446),(868,464),(900,468),(932,455),(952,470),(985,490),(1030,510)]),
    ("far_left", 15.0, 3.5, 3.5, [(-300,505),(0,502),(75,480),(125,492),(185,488),(238,470),(275,488),(300,494),(335,480),(380,500),(450,530)]),
    ("central_peak", 9.5, 2.9, 2.6, [(470,600),(540,490),(575,470),(630,446),(672,427),(702,437),(722,450),(745,466),(762,468),(800,502),(840,528),(900,575)]),
    ("left_green", 7.6, 2.5, 2.2, [(40,600),(200,550),(300,510),(390,480),(432,457),(470,463),(520,466),(556,468),(600,508),(660,585),(700,630)]),
    ("far_right", 10.5, 2.6, 2.5, [(1110,520),(1180,468),(1215,455),(1270,443),(1300,425),(1344,415),(1450,398),(1700,430)]),
    ("right_green", 5.5, 1.7, 1.6, [(745,625),(830,575),(900,535),(950,488),(995,452),(1045,434),(1085,440),(1130,462),(1180,482),(1240,505),(1344,505),(1500,490),(1800,520)]),
    ("fore_left", 3.6, 0.9, 0.9, [(-500,570),(0,586),(90,602),(180,632),(270,648),(340,672),(430,710)]),
    ("fore_knoll", 2.2, 0.75, 0.6, [(120,735),(240,668),(330,622),(400,598),(455,604),(520,628),(610,668),(700,735)]),
    ("fore_right", 1.7, 0.7, 0.6, [(760,760),(860,690),(950,672),(1050,668),(1150,645),(1250,605),(1344,570),(1600,520)]),
]
# Inverted world: polylines trace the LOWEST hanging edge of each upper range.
UPPER = [
    ("edge", 25.0, 6.0, 2.6, [(-500,262),(0,258),(110,268),(230,250),(330,262),(370,284),(450,262),(530,258),(610,280),(665,300),(720,340),(762,318),(800,296),(880,276),(960,262),(1040,288),(1100,258),(1200,262),(1344,244),(1850,250)]),
    ("dark_mass", 20.0, 4.0, 3.0, [(520,130),(650,190),(720,215),(800,165),(870,175),(960,120),(1060,150),(1150,120),(1250,60)]),
    ("mid_left", 18.0, 3.5, 3.0, [(-500,130),(0,170),(150,120),(260,175),(370,130),(480,180),(560,110),(640,90)]),
    ("near", 14.5, 3.0, 2.5, [(-500,40),(100,20),(330,70),(500,30),(760,60),(1000,0),(1200,50),(1850,20)]),
]

def px_to_world(px, py, d):
    return ((px - REF_W / 2) / REF_F * d, d, CAM0[2] + (REF_HY - py) / REF_F * d)

def ridge_field(x, y, spec, ceiling=None):
    """Altitude (lower) or hang below `ceiling` (upper) contributed by one skyline ridge.
    Returns (value, closeness-to-crest)."""
    _, d, wf, wb, pts = spec
    px = np.array([p[0] for p in pts], float)
    py = np.array([p[1] for p in pts], float)
    wx = (px - REF_W / 2) / REF_F * d
    z = CAM0[2] + (REF_HY - py) / REF_F * d
    val = z if ceiling is None else ceiling - z
    v = np.interp(x, wx, val)
    ends = np.clip((wx[0] - x) / (0.5 * wf + 1e-3), 0, 1) + np.clip((x - wx[-1]) / (0.5 * wf + 1e-3), 0, 1)
    w = np.where(y < d, wf, wb)
    t = np.clip(1 - np.abs(y - d) / w, 0, 1)
    return np.maximum(v, 0) * t ** 1.15 * np.clip(1 - ends, 0, 1), t * (ends == 0)

# Target-still skylines measured from assets/reference/target_frame.png (scripts/extract_skyline.py).
# The hand-tuned depth ladder above is kept (it sets the perspective and heights); only each ridge's
# silhouette points are replaced by the measured target skyline over that ridge's own horizontal span.
import json as _json, os as _os
import numpy as _np
_SKY = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                     "assets/reference/skyline.json")
USE_TARGET_SKYLINE = False   # off: depth ladder does not transfer to the new target still (spiky ridges)
if USE_TARGET_SKYLINE and _os.path.exists(_SKY):
    _d = _json.load(open(_SKY))
    _W = _d["width"]
    _ux = _np.array([p[0] for p in _d["upper_edge"]], float)
    _uy = _np.array([p[1] for p in _d["upper_edge"]], float)
    _lx = _np.array([p[0] for p in _d["lower_ridge"]], float)
    _ly = _np.array([p[1] for p in _d["lower_ridge"]], float)
    def _resample(pts, xs, ys):
        px = [p[0] for p in pts]
        a, b = max(min(px), 0), min(max(px), _W - 1)
        if b <= a:
            return pts
        gx = _np.linspace(a, b, max(int((b - a) / 12), 4))
        return [(float(x), float(_np.interp(x, xs, ys))) for x in gx]
    LOWER = [(n, d, f, bk, _resample(pts, _lx, _ly)) for (n, d, f, bk, pts) in LOWER]
    UPPER = [(n, d, f, bk, _resample(pts, _ux, _uy)) for (n, d, f, bk, pts) in UPPER]
