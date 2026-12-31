"""Check a saved .blend is self-contained (packed images, no linked libraries).

    blender -b file.blend --python-exit-code 1 -P python/check_packed.py

Fails only on real problems: an image whose data is not packed, or a linked
library. A packed image keeps its original path as a label, so that label is
reported as info only.
"""
import sys

import bpy

images = list(bpy.data.images)
unpacked = [i.name for i in images if i.source == "FILE" and not i.packed_file]
libraries = [lib.filepath for lib in bpy.data.libraries]
labels = [i.name for i in images if i.packed_file and i.filepath.startswith("/")]
print(f"[check] images={len(images)} objects={len(bpy.data.objects)} "
      f"unpacked={len(unpacked)} libraries={len(libraries)} "
      f"packed-with-original-path={len(labels)} (info only)")
if unpacked or libraries:
    print("[check] FAIL:", (unpacked + libraries)[:10])
    sys.exit(1)
print("[check] OK: self-contained")
