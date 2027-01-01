"""Fallback matting for source frames the RobustVideoMatting pass did not produce.

The archive only contains matte/m_0000..m_0034. RVM (segmentation.py) is not available offline here, so
the remaining frames are propagated with OpenCV GrabCut: each frame is seeded from the previous frame's
alpha (sure-FG = eroded core, probable-BG = outside dilated band). Output has the same m_####.png names so
rotoscoping.py runs unchanged. Quality is below RVM: review the result and re-run segmentation.py when the
model is available.
"""
import os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MATTE = os.path.join(ROOT, "assets/generated_assets/matte")
SRC = os.path.join(ROOT, "assets/original_footage.mp4")

def main():
    cap = cv2.VideoCapture(SRC)
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    n = len(frames)
    prev = None
    done = 0
    for i in range(n):
        path = os.path.join(MATTE, f"m_{i:04d}.png")
        if os.path.exists(path):
            prev = cv2.imread(path, 0)
            continue
        if prev is None:
            raise RuntimeError("no seed matte")
        a = prev.astype(np.uint8)
        fg = (a > 128).astype(np.uint8)
        sure_fg = cv2.erode(fg, np.ones((9, 9), np.uint8))
        band = cv2.dilate(fg, np.ones((31, 31), np.uint8))
        mask = np.full(a.shape, cv2.GC_BGD, np.uint8)
        mask[band > 0] = cv2.GC_PR_BGD
        mask[fg > 0] = cv2.GC_PR_FGD
        mask[sure_fg > 0] = cv2.GC_FGD
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(frames[i], mask, None, bgd, fgd, 3, cv2.GC_INIT_WITH_MASK)
        out = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        # soften the boundary so the card edge is not a hard cut-out
        out = cv2.GaussianBlur(out, (0, 0), 1.2)
        cv2.imwrite(path, out)
        prev = out
        done += 1
    print(f"fallback matted {done} frames ({n} total)")

if __name__ == "__main__":
    main()
