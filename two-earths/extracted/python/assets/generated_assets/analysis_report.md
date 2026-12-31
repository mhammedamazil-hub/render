# Footage analysis report

Source: `../ef2ccc18-ceda-49f1-8046-b1ed31d76e2d.mp4`

| Property | Value |
|---|---|
| Resolution | 360 x 640 (portrait) |
| Frame rate | 29.91667 fps |
| Frames / duration | 220 / 7.35 s |
| Rotation metadata | 0 deg |
| Camera | handheld, small motion (mean shift 0.41 px/frame, drift 42.0 px, zoom x0.928) |
| Mean linear luminance | 0.124 |
| White balance (R,G,B rel. G) | 0.916, 1.000, 0.896 |
| Key light, screen space (x right, y up) | -0.27, -0.01 |
| Noise sigma (0-1) | 0.0058 |
| Sharpness (Laplacian var) | 55.9 -> CG soften 1.46 px |
| Hand A / B detected | 0 % / 2 % of frames |
| Body landmarks (normalised) | {"nose": [0.6516, 0.3753], "l_shoulder": [0.7757, 0.4063], "r_shoulder": [0.5428, 0.4061], "l_wrist": [0.8178, 0.2909], "r_wrist": [0.4232, 0.3072], "l_hip": [0.7223, 0.6353], "r_hip": [0.5994, 0.63]} |

These are measurements, not judgements. Open `plate_reference.png` and a few
mattes and check them by eye. If a hand is detected in fewer than ~90 % of
frames, use the layout tool (index.html -> export manual_layout.json) or refine
the tracks in Blender's Movie Clip Editor.
