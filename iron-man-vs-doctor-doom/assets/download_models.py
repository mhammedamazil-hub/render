"""Download the two character models from Google Drive into assets/.

Usage (from the project root, or anywhere):

    python3 assets/download_models.py [--assets DIR]

Requires: pip install gdown

The Drive file IDs match .github/workflows/import.yml in this repo.
drive-file-1 = victor-von-doom.zip (Doctor Doom, glTF, ~66 MB)
drive-file-2 = iron-man-mark-85-rigged.zip (Iron Man Mark 85, FBX, ~166 MB)
"""
import argparse
import os
import sys

MODELS = [
    # (drive file ID, local filename, expected size in bytes)
    ("126EQ0mHga-P_Vboydcob5LvP7PvxtJX9", "drive-file-1", 68860437),
    ("1QM9xKcSiUbTUZmVpcmGNbxYEaRbcunfT", "drive-file-2", 173986337),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_assets = os.path.join(os.path.dirname(os.path.abspath(__file__)))
    parser.add_argument("--assets", default=default_assets,
                        help="folder to download into (default: this folder)")
    args = parser.parse_args()

    try:
        import gdown
    except ImportError:
        sys.exit("gdown is not installed. Run: pip install gdown")

    os.makedirs(args.assets, exist_ok=True)
    for file_id, name, expected in MODELS:
        dest = os.path.join(args.assets, name)
        if os.path.isfile(dest) and os.path.getsize(dest) == expected:
            print(f"[skip] {name} already present ({expected} bytes)")
            continue
        print(f"[download] {name} <- Drive ID {file_id} ...")
        gdown.download(id=file_id, output=dest, quiet=False)
        size = os.path.getsize(dest)
        if size != expected:
            print(f"[warn] {name}: got {size} bytes, expected {expected}",
                  file=sys.stderr)
        else:
            print(f"[ok] {name} ({size} bytes)")

    print("Done. Run: blender -b -P python/main.py -- --verify")


if __name__ == "__main__":
    main()
