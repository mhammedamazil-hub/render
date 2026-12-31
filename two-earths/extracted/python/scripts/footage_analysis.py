#!/usr/bin/env python3
"""Analyse the live-action plate. Runs with SYSTEM Python (not Blender's).

    pip install -r requirements.txt
    python3 scripts/footage_analysis.py --footage /mnt/data/1000010751.mp4

What it measures and writes to assets/generated_assets/:
  footage_meta.json     resolution, fps, frame count, rotation, camera-motion
                        estimate, exposure, white balance, key-light direction,
                        noise level, sharpness, body landmarks summary
  hand_tracks.json      per-frame 21-point landmarks for two stable hand slots
  mattes/person|hands|fingers|front_fingers/#####.png   holdout mattes
  grain/grain_###.png   grain plates generated at the measured noise level
  plate_reference.png, plate_env_blur.png   stills used for lighting/reflections
  plate/#####.png       upright lossless plate (only when the video is rotated,
                        or with --plate-sequence)
  analysis_report.md    human-readable summary - READ IT before building

Nothing here alters your appearance: the plate is only measured, masked and
(optionally) upscaled with plain super-resolution - no face restoration.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts import config  # noqa: E402

try:
    import cv2
    import numpy as np
except ImportError:
    sys.exit("Missing dependency. Run: pip install opencv-python numpy mediapipe")

FINGERS = [(1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20)]


def ffprobe(path: str) -> dict:
    exe = shutil.which("ffprobe")
    if not exe:
        return {}
    try:
        out = subprocess.run(
            [exe, "-v", "error", "-select_streams", "v:0", "-show_streams", "-show_format", "-of", "json", path],
            capture_output=True, text=True, check=True).stdout
        data = json.loads(out)
        st = data["streams"][0]
        num, den = (st.get("avg_frame_rate") or "0/1").split("/")
        rot = 0
        for sd in st.get("side_data_list", []):
            if "rotation" in sd:
                rot = int(sd["rotation"])
        rot = int(st.get("tags", {}).get("rotate", rot))
        return dict(codec=st.get("codec_name"), pix_fmt=st.get("pix_fmt"),
                    coded_width=st.get("width"), coded_height=st.get("height"),
                    avg_fps=(float(num) / float(den)) if float(den) else 0.0,
                    r_frame_rate=st.get("r_frame_rate"), nb_frames=int(st.get("nb_frames") or 0),
                    duration=float(data.get("format", {}).get("duration") or 0.0),
                    bit_rate=int(data.get("format", {}).get("bit_rate") or 0), rotation=rot)
    except Exception as exc:  # noqa: BLE001
        print(f"ffprobe failed: {exc}")
        return {}


def load_mediapipe():
    try:
        import mediapipe as mp
        _ = mp.solutions.hands
        return mp
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] MediaPipe legacy solutions unavailable ({exc}).")
        print("       Install a build that ships mp.solutions, e.g.  pip install mediapipe==0.10.14")
        return None


def palm_metrics(lm, w, h):
    pts = np.array([[p[0] * w, p[1] * h] for p in lm], dtype=np.float32)
    palm_px = max(float(np.linalg.norm(pts[0] - pts[9])), float(np.linalg.norm(pts[5] - pts[17])) * 1.2)
    grasp = pts[[4, 8, 12, 16, 20, 5, 9, 13, 17]].mean(axis=0)   # centre of the grasp volume
    return pts, palm_px, grasp


def assign_slots(hands, prev):
    """Keep hand identity stable: slot A = image-left hand, slot B = image-right."""
    slots = {"A": None, "B": None}
    if len(hands) >= 2:
        hands = sorted(hands, key=lambda hd: hd["cx"])[:2]
        slots["A"], slots["B"] = hands[0], hands[1]
    elif len(hands) == 1:
        hd = hands[0]
        da = abs(hd["cx"] - prev["A"]["cx"]) if prev.get("A") else None
        db = abs(hd["cx"] - prev["B"]["cx"]) if prev.get("B") else None
        if da is not None and (db is None or da <= db):
            slots["A"] = hd
        elif db is not None:
            slots["B"] = hd
        else:
            slots["A" if hd["cx"] < 0.5 else "B"] = hd
    return slots


def draw_hand_mattes(shape, hand, person):
    h, w = shape
    pts = np.array(hand["px"], dtype=np.int32)
    palm = hand["palm_px"]
    hull = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(hull, cv2.convexHull(pts), 255)
    k = max(3, int(palm * 0.30) | 1)
    hull = cv2.dilate(hull, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    fingers = np.zeros((h, w), np.uint8)
    front = np.zeros((h, w), np.uint8)
    thick = max(2, int(palm * 0.24))
    z = hand["z"]
    z_knuckles = float(np.mean([z[i] for i in (5, 9, 13, 17)]))
    for chain in FINGERS:
        seg = pts[list(chain)].reshape(-1, 1, 2)
        cv2.polylines(fingers, [seg], False, 255, thick, cv2.LINE_AA)
        # MediaPipe z: smaller = closer to camera. A finger curling towards the lens
        # is treated as being in FRONT of the miniature Earth.
        if float(np.mean([z[i] for i in chain[1:]])) < z_knuckles - 0.01:
            cv2.polylines(front, [seg], False, 255, thick, cv2.LINE_AA)
    if person is not None:
        hull = cv2.bitwise_and(hull, person)
        fingers = cv2.bitwise_and(fingers, cv2.dilate(person, np.ones((5, 5), np.uint8)))
        front = cv2.bitwise_and(front, cv2.dilate(person, np.ones((5, 5), np.uint8)))
    return hull, fingers, front


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--footage", default=None)
    ap.add_argument("--max-frames", type=int, default=0, help="analyse only the first N frames (debug)")
    ap.add_argument("--plate-sequence", action="store_true", help="always write an upright PNG plate sequence")
    ap.add_argument("--no-mattes", action="store_true")
    ap.add_argument("--upscale", action="store_true", help="run realesrgan-ncnn-vulkan x2 on the plate sequence")
    args = ap.parse_args()

    path = config.find_footage(args.footage)
    if not path:
        print("No footage found. Looked for:")
        for c in config.FOOTAGE_CANDIDATES:
            if c:
                print("   ", c)
        return 2
    print(f"Footage: {path}")

    gen = config.GENERATED
    gen.mkdir(parents=True, exist_ok=True)
    probe = ffprobe(path)
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print("OpenCV could not open the footage.")
        return 2
    fps = probe.get("avg_fps") or cap.get(cv2.CAP_PROP_FPS) or config.FALLBACK_FPS
    rotation = int(probe.get("rotation") or 0)
    write_plate = args.plate_sequence or args.upscale or (rotation % 360 != 0)

    mp = load_mediapipe()
    hands_model = seg_model = pose_model = None
    if mp is not None:
        hands_model = mp.solutions.hands.Hands(static_image_mode=False, max_num_hands=2, model_complexity=1,
                                               min_detection_confidence=0.5, min_tracking_confidence=0.5)
        seg_model = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=0)
        pose_model = mp.solutions.pose.Pose(static_image_mode=False, model_complexity=1)

    matte_kinds = ("person", "hands", "fingers", "front_fingers")
    if not args.no_mattes:
        for kind in matte_kinds:
            (config.MATTE_DIR / kind).mkdir(parents=True, exist_ok=True)
    if write_plate:
        config.PLATE_SEQ_DIR.mkdir(parents=True, exist_ok=True)

    frames_out, prev_slots = [], {}
    motion, lum_samples, wb_samples, key_dirs, noise_samples, sharp_samples, pose_samples = [], [], [], [], [], [], []
    prev_gray = None
    idx = 0
    w = h = 0
    mid_frame = None
    total_guess = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    while True:
        ok, bgr = cap.read()                    # OpenCV applies rotation metadata by default
        if not ok or (args.max_frames and idx >= args.max_frames):
            break
        h, w = bgr.shape[:2]
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        if write_plate:
            cv2.imwrite(str(config.PLATE_SEQ_DIR / f"{idx + 1:05d}.png"), bgr)
        if total_guess and idx == total_guess // 2 or mid_frame is None:
            mid_frame = bgr.copy()

        person = None
        if seg_model is not None:
            m = seg_model.process(rgb).segmentation_mask
            person = cv2.GaussianBlur((np.clip(m, 0, 1) * 255).astype(np.uint8), (0, 0), 1.2)

        hands = []
        if hands_model is not None:
            res = hands_model.process(rgb)
            for hl in (res.multi_hand_landmarks or []):
                lm = [(p.x, p.y, p.z) for p in hl.landmark]
                pts, palm_px, grasp = palm_metrics(lm, w, h)
                hands.append(dict(cx=float(grasp[0] / w), cy=float(grasp[1] / h), palm_px=palm_px,
                                  px=pts.tolist(), z=[p[2] for p in lm],
                                  lm=[[round(p[0], 5), round(p[1], 5)] for p in lm]))
        slots = assign_slots(hands, prev_slots)
        for kslot, v in slots.items():
            if v:
                prev_slots[kslot] = v

        if not args.no_mattes:
            hull_all = np.zeros((h, w), np.uint8)
            fing_all = np.zeros((h, w), np.uint8)
            front_all = np.zeros((h, w), np.uint8)
            for hd in hands:
                hull, fing, front = draw_hand_mattes((h, w), hd, person)
                hull_all = cv2.max(hull_all, hull)
                fing_all = cv2.max(fing_all, fing)
                front_all = cv2.max(front_all, front)
            name = f"{idx + 1:05d}.png"
            cv2.imwrite(str(config.MATTE_DIR / "person" / name), person if person is not None else np.zeros((h, w), np.uint8))
            cv2.imwrite(str(config.MATTE_DIR / "hands" / name), hull_all)
            cv2.imwrite(str(config.MATTE_DIR / "fingers" / name), fing_all)
            cv2.imwrite(str(config.MATTE_DIR / "front_fingers" / name), front_all)

        frames_out.append({"f": idx, **{k: (None if v is None else
                                            dict(cx=v["cx"], cy=v["cy"], palm_px=v["palm_px"], lm=v["lm"]))
                                        for k, v in slots.items()}})

        # camera motion: track background features frame to frame
        if prev_gray is not None:
            bg_mask = None if person is None else cv2.bitwise_not(cv2.dilate(person, np.ones((25, 25), np.uint8)))
            p0 = cv2.goodFeaturesToTrack(prev_gray, 300, 0.01, 12, mask=bg_mask)
            if p0 is not None and len(p0) >= 12:
                p1, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, p0, None)
                good = st.reshape(-1) == 1
                if good.sum() >= 12:
                    mat, _inl = cv2.estimateAffinePartial2D(p0[good], p1[good])
                    if mat is not None:
                        sc = math.hypot(mat[0, 0], mat[1, 0])
                        motion.append((float(mat[0, 2]), float(mat[1, 2]), sc))
        prev_gray = gray

        if idx % 8 == 0:
            lin = (rgb.astype(np.float32) / 255.0) ** 2.2
            lum = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
            lum_samples.append(float(lum.mean()))
            mean_rgb = lin.reshape(-1, 3).mean(axis=0)
            wb_samples.append((mean_rgb / max(mean_rgb[1], 1e-6)).tolist())
            hp = gray.astype(np.float32) - cv2.GaussianBlur(gray, (0, 0), 2).astype(np.float32)
            noise_samples.append(float(1.4826 * np.median(np.abs(hp - np.median(hp))) / 255.0))
            sharp_samples.append(float(cv2.Laplacian(gray, cv2.CV_32F).var()))
            if person is not None and person.max() > 128:
                ys, xs = np.nonzero(person > 128)
                wts = lum[ys, xs] + 1e-4
                cxm, cym = xs.mean(), ys.mean()
                dx = (np.average(xs, weights=wts) - cxm) / max(xs.std(), 1.0)
                dy = -(np.average(ys, weights=wts) - cym) / max(ys.std(), 1.0)
                key_dirs.append((float(dx), float(dy)))
            if pose_model is not None:
                pr = pose_model.process(rgb)
                if pr.pose_landmarks:
                    L = pr.pose_landmarks.landmark
                    pose_samples.append({n: [L[i].x, L[i].y] for n, i in
                                         dict(nose=0, l_shoulder=11, r_shoulder=12, l_wrist=15, r_wrist=16,
                                              l_hip=23, r_hip=24).items()})
        idx += 1
        if idx % 30 == 0:
            print(f"  frame {idx}/{total_guess or '?'}", flush=True)
    cap.release()
    if idx == 0:
        print("No frames decoded.")
        return 2

    # ------------------------------------------------------------------ summaries
    mot = np.array(motion) if motion else np.zeros((1, 3))
    mean_shift = float(np.abs(mot[:, :2]).mean())
    drift = float(np.linalg.norm(mot[:, :2].sum(axis=0)))
    zoom = float(np.prod(mot[:, 2])) if motion else 1.0
    if mean_shift < 0.35 and drift < 0.01 * max(w, h):
        cam_class = "locked-off (tripod or resting phone)"
    elif mean_shift < 2.5:
        cam_class = "handheld, small motion"
    else:
        cam_class = "moving camera"
    noise = float(np.median(noise_samples)) if noise_samples else 0.01
    sharp = float(np.median(sharp_samples)) if sharp_samples else 100.0
    key_dir = np.mean(key_dirs, axis=0).tolist() if key_dirs else [-0.3, 0.5]
    wb = np.mean(wb_samples, axis=0).tolist() if wb_samples else [1.0, 1.0, 1.0]
    detect = {s: sum(1 for fr in frames_out if fr[s]) / len(frames_out) for s in ("A", "B")}
    pose_avg = {}
    if pose_samples:
        for n in pose_samples[0]:
            pose_avg[n] = np.mean([p[n] for p in pose_samples], axis=0).round(4).tolist()

    if mid_frame is not None:
        cv2.imwrite(str(config.PLATE_STILL), mid_frame)
        env = cv2.GaussianBlur(cv2.resize(mid_frame, (512, 256), interpolation=cv2.INTER_AREA), (0, 0), 18)
        cv2.imwrite(str(config.PLATE_ENV), env)

    config.GRAIN_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    for i in range(8):
        g = rng.normal(0.5, max(noise, 0.004) * 1.6, (h, w)).astype(np.float32)
        g = cv2.GaussianBlur(g, (0, 0), 0.6)
        cv2.imwrite(str(config.GRAIN_DIR / f"grain_{i + 1:03d}.png"), np.clip(g * 255.0, 0, 255).astype(np.uint8))

    plate_path, is_seq = path, False
    if write_plate:
        plate_path, is_seq = str(config.PLATE_SEQ_DIR / "00001.png"), True
    upscaled = False
    if args.upscale:
        exe = shutil.which("realesrgan-ncnn-vulkan")
        if exe:
            config.PLATE_UPSCALED_DIR.mkdir(parents=True, exist_ok=True)
            rc = subprocess.run([exe, "-i", str(config.PLATE_SEQ_DIR), "-o", str(config.PLATE_UPSCALED_DIR),
                                 "-n", "realesrgan-x4plus", "-s", "2", "-f", "png"]).returncode
            upscaled = rc == 0
            if upscaled:
                plate_path = str(config.PLATE_UPSCALED_DIR / "00001.png")
        else:
            print("[warn] realesrgan-ncnn-vulkan not on PATH - skipping super-resolution.")

    meta = dict(
        source=path, plate_path=plate_path, plate_is_sequence=is_seq, upscaled_x2=upscaled,
        width=w, height=h, fps=round(float(fps), 5), frame_count=idx, duration=idx / float(fps),
        aspect=w / h, orientation="portrait" if h > w else "landscape", rotation_metadata=rotation, probe=probe,
        camera=dict(classification=cam_class, mean_shift_px_per_frame=mean_shift, total_drift_px=drift,
                    cumulative_zoom=zoom),
        lighting=dict(mean_linear_luminance=float(np.mean(lum_samples)) if lum_samples else 0.18,
                      white_balance_rgb=wb, key_dir_screen=key_dir),
        noise_sigma=noise, sharpness_laplacian_var=sharp,
        cg_soften_px=float(np.clip(1.6 - sharp / 400.0, 0.3, 1.6)),
        hands=dict(detected_fraction=detect, mediapipe=mp is not None),
        body=pose_avg,
    )
    with open(config.FOOTAGE_META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
    with open(config.HAND_TRACKS, "w", encoding="utf-8") as fh:
        json.dump(dict(width=w, height=h, fps=meta["fps"], frames=frames_out), fh)

    report = f"""# Footage analysis report

Source: `{path}`

| Property | Value |
|---|---|
| Resolution | {w} x {h} ({meta['orientation']}) |
| Frame rate | {meta['fps']} fps |
| Frames / duration | {idx} / {meta['duration']:.2f} s |
| Rotation metadata | {rotation} deg |
| Camera | {cam_class} (mean shift {mean_shift:.2f} px/frame, drift {drift:.1f} px, zoom x{zoom:.3f}) |
| Mean linear luminance | {meta['lighting']['mean_linear_luminance']:.3f} |
| White balance (R,G,B rel. G) | {wb[0]:.3f}, {wb[1]:.3f}, {wb[2]:.3f} |
| Key light, screen space (x right, y up) | {key_dir[0]:+.2f}, {key_dir[1]:+.2f} |
| Noise sigma (0-1) | {noise:.4f} |
| Sharpness (Laplacian var) | {sharp:.1f} -> CG soften {meta['cg_soften_px']:.2f} px |
| Hand A / B detected | {detect['A'] * 100:.0f} % / {detect['B'] * 100:.0f} % of frames |
| Body landmarks (normalised) | {json.dumps(pose_avg) if pose_avg else 'not available'} |

These are measurements, not judgements. Open `plate_reference.png` and a few
mattes and check them by eye. If a hand is detected in fewer than ~90 % of
frames, use the layout tool (index.html -> export manual_layout.json) or refine
the tracks in Blender's Movie Clip Editor.
"""
    with open(gen / "analysis_report.md", "w", encoding="utf-8") as fh:
        fh.write(report)
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
