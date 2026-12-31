# Pose-wrist fallback hand tracker (used for the shipped hand_tracks.json).
# MediaPipe Hands found no palms in the 360x640 plate, so slots are
# derived from MediaPipe Pose wrists, screen-sorted (slot A = image-left),
# with a grasp-centre offset and palm size estimated from shoulder width.
# Edit SRC/OUT for your machine, then run with the analysis venv python.
import cv2, json
import mediapipe as mp
import numpy as np
SRC="/home/user/render/two-earths/extracted/ef2ccc18-ceda-49f1-8046-b1ed31d76e2d.mp4"
OUT="/home/user/render/two-earths/extracted/python/assets/generated_assets/hand_tracks.json"
cap=cv2.VideoCapture(SRC)
pose=mp.solutions.pose.Pose(static_image_mode=False, model_complexity=1, min_detection_confidence=0.4)
frames=[]; idx=0
while True:
    ok,bgr=cap.read()
    if not ok: break
    h,w=bgr.shape[:2]
    res=pose.process(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB))
    entry={"f":idx,"A":None,"B":None}
    if res.pose_landmarks:
        L=res.pose_landmarks.landmark
        def xy(i): return np.array([L[i].x,L[i].y])
        shoulder_px=float(np.linalg.norm((xy(11)-xy(12))*[w,h]))
        palm_px=max(6.0, shoulder_px*0.095/0.42)
        wrists=[]
        for li in (15,16):  # anatomical R/L wrists; re-sorted by SCREEN x below (author's slot rule)
            p=L[li]
            if p.visibility>=0.3: wrists.append((float(p.x),float(p.y)))
        wrists.sort(key=lambda t:t[0])
        for slot,(wx,wy) in zip("AB",wrists):
            ox = 0.030 if slot=="A" else -0.030   # grasp centre: slightly toward head centre, above wrist
            entry[slot]=dict(cx=round(float(np.clip(wx+ox,0,1)),5), cy=round(float(np.clip(wy-0.045,0,1)),5),
                             palm_px=round(palm_px,2), lm=[[round(wx,5),round(wy,5)]])
    frames.append(entry); idx+=1
cap.release(); pose.close()
for slot in ("A","B"):
    last=None
    for e in frames:
        if e[slot] is None and last is not None: e[slot]=last
        elif e[slot] is not None: last=e[slot]
        e[slot]=e[slot].copy() if e[slot] else None
det={s:sum(1 for e in frames if e[s]) for s in "AB"}
print("frames",idx,"A",det["A"],"B",det["B"],"f120: A",frames[120]["A"],"B",frames[120]["B"])
json.dump(dict(width=w,height=h,fps=29.91667,frames=frames,source="pose-wrist fallback, screen-sorted slots (MediaPipe Hands found no palms in 360x640 plate)"), open(OUT,"w"), indent=1)
print("wrote",OUT)
