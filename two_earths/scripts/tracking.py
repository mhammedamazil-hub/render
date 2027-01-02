"""Camera-motion analysis of the footage: KLT tracks on background only (matte excluded).
The result decides whether the CG camera may move during the live-action shot."""
import json, os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    cap = cv2.VideoCapture(os.path.join(ROOT, "assets/original_footage.mp4"))
    prev, i, steps = None, 0, []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        m = cv2.imread(os.path.join(ROOT, f"assets/generated_assets/matte/m_{i:04d}.png"), 0)
        bg = (cv2.dilate(m, np.ones((31, 31), np.uint8)) < 20).astype(np.uint8) * 255
        if prev is not None:
            p0 = cv2.goodFeaturesToTrack(prev, 200, 0.01, 8, mask=pmask)
            p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, g, p0, None)
            d = (p1 - p0)[st.ravel() == 1].reshape(-1, 2)
            steps.append(np.median(d, axis=0).tolist())
        prev, pmask, i = g, bg, i + 1
    path = np.cumsum(np.array(steps), axis=0)
    rep = {"max_drift_px": float(np.abs(path).max()), "median_step_px": float(np.median(np.linalg.norm(steps, axis=1))),
           "resolution": [360, 640]}
    rep["verdict"] = "static camera: lock CG camera" if rep["max_drift_px"] < 8 else "moving camera: review"
    json.dump(rep, open(os.path.join(ROOT, "assets/generated_assets/tracking_report.json"), "w"), indent=2)
    print(rep)

if __name__ == "__main__":
    main()
