"""Complete 1..N performer frame sequence for the live-action card.

The shipped archive can be missing frames (it was exported with 16 of 176 card frames). Any gap is
filled with the nearest real frame via hard links (no extra disk use on the build machine) and the gap
list is printed and written to assets/generated_assets/human_card_filled/GAPS.txt so it is never silent.
Re-run the build after dropping the real frames into assets/generated_assets/human_card/ to replace them.
"""
import os
from config import GEN

N_FRAMES = 176
SRC = os.path.join(GEN, "human_card")
DST = os.path.join(GEN, "human_card_filled")

def _available():
    if not os.path.isdir(SRC):
        return []
    return sorted(int(f[2:6]) for f in os.listdir(SRC) if f.startswith("h_") and f.endswith(".png"))

def ensure(n=N_FRAMES):
    avail = _available()
    if not avail:
        raise RuntimeError(f"No performer frames in {SRC}")
    os.makedirs(DST, exist_ok=True)
    gaps = []
    for i in range(1, n + 1):
        real = os.path.join(SRC, f"h_{i:04d}.png")
        if os.path.exists(real):
            src = real
        else:
            near = min(avail, key=lambda a: (abs(a - i), a))
            src = os.path.join(SRC, f"h_{near:04d}.png")
            gaps.append(i)
        link = os.path.join(DST, f"h_{i:04d}.png")
        if os.path.lexists(link):
            os.remove(link)
        try:
            os.link(src, link)
        except OSError:
            import shutil
            shutil.copyfile(src, link)
    with open(os.path.join(DST, "GAPS.txt"), "w") as fh:
        fh.write(f"{len(gaps)} of {n} frames were missing and filled with the nearest real frame.\n")
        fh.write(" ".join(f"{g:04d}" for g in gaps) + "\n")
    if gaps:
        print(f"WARNING: {len(gaps)}/{n} performer frames missing; nearest-frame fill used (see {DST}/GAPS.txt)")
    return DST, gaps
