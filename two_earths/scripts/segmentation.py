"""Rotoscoping pass: RobustVideoMatting (recurrent, temporally stable) over every source frame.

Run with system Python (not inside Blender):  python scripts/segmentation.py --model rvm.onnx
Writes assets/generated_assets/matte/m_####.png (8-bit alpha, source resolution).
Model: github.com/PeterL1n/RobustVideoMatting (GPL-3.0), rvm_mobilenetv3_fp32.onnx.
"""
import argparse, json, os
import cv2
import numpy as np
import onnxruntime as ort

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main(model):
    out = os.path.join(ROOT, "assets/generated_assets/matte")
    os.makedirs(out, exist_ok=True)
    cap = cv2.VideoCapture(os.path.join(ROOT, "assets/original_footage.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS)
    sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4
    # warm the recurrent state on the first frame so frame 0 is as solid as the rest
    ok, first = cap.read()
    src = cv2.cvtColor(first, cv2.COLOR_BGR2RGB).astype(np.float32).transpose(2, 0, 1)[None] / 255
    for _ in range(12):
        feed = {"src": src, "downsample_ratio": np.array([0.8], np.float32)}
        feed.update({f"r{i+1}i": rec[i] for i in range(4)})
        _, _, *rec = sess.run(None, feed)
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    n = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        src = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32).transpose(2, 0, 1)[None] / 255
        feed = {"src": src, "downsample_ratio": np.array([0.8], np.float32)}
        feed.update({f"r{i+1}i": rec[i] for i in range(4)})
        fgr, pha, *rec = sess.run(None, feed)
        os.makedirs(os.path.join(out, "fgr"), exist_ok=True)
        cv2.imwrite(os.path.join(out, "fgr", f"f_{n:04d}.jpg"), cv2.cvtColor((fgr[0].transpose(1, 2, 0).clip(0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR), [1, 97])
        cv2.imwrite(os.path.join(out, f"m_{n:04d}.png"), (pha[0, 0] * 255).astype(np.uint8))
        n += 1
    json.dump({"fps": fps, "frames": n, "width": bgr.shape[1] if bgr is not None else 360, "height": 640},
              open(os.path.join(out, "source.json"), "w"))
    print("matted", n, "frames at", fps)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    main(ap.parse_args().model)
