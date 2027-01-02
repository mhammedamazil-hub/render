"""Shrink human_card PNGs: zero RGB where alpha is ~0 (the graded wall behind
the performer is invisible in the composite but dominated the PNG entropy).
Visually lossless for alpha >= 16; run after rotoscoping.py."""
import glob, os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = os.path.join(ROOT, "assets/generated_assets/human_card")

total0 = total1 = 0
for p in sorted(glob.glob(os.path.join(CARDS, "h_*.png"))):
    im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
    total0 += os.path.getsize(p)
    im[..., :3][im[..., 3] < 16] = 0
    cv2.imwrite(p, im, [cv2.IMWRITE_PNG_COMPRESSION, 9])
    total1 += os.path.getsize(p)
print(f"cards: {total0/1e6:.1f} MB -> {total1/1e6:.1f} MB")
