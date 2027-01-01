"""Noise helpers with the signatures the shot code uses, backed by the Drive terrain code."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "drive_terrain"))
import terrain as T  # noqa: E402


def fbm(x, y, octaves=4, seed=0):
    """Fractal noise, roughly 0..1."""
    return 0.5 + 0.5 * T.fbm(x, y, seed=seed, octaves=octaves)


def vnoise(x, y, seed=0):
    return T.vnoise(x, y, 0.0, seed)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
