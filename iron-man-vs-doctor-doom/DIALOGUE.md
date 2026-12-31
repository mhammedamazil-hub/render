# Dialogue for the new 15-second coda (frames 721-1080)

The original 30-second cut ended on frame 720. The coda (shot `S7_aftermath`)
adds 15 seconds: the standoff settles, the two fighters hold their poses, and
the camera pulls out to a wide two-shot. Speech here is written to fit the
gaps between lines, about 2 to 3 seconds per line.

Timecodes are at 24 fps: `seconds = frame / 24`.

| Time | Frames | Speaker | Line |
|---|---|---|---|
| 30.0-32.5 s | 721-780 | Doom | "You broke my wall, Stark. You did not break my throne." |
| 33.0-35.0 s | 792-840 | Iron Man | "Your magic is borrowed, Victor. The bill is due." |
| 36.0-38.5 s | 864-924 | Doom | "Nothing is borrowed. I take what I need, as I took this realm." |
| 39.5-41.5 s | 948-996 | Iron Man | "Then let's see who is still standing when the sparks settle." |
| 42.5-44.5 s | 1020-1068 | Iron Man | "Relax, Victor. Dinner's on me." |

Silence is left between lines so the pull-out to the wide shot can breathe.
The last 0.5 s (1068-1080) is held on the wide frame.

## Notes for recording or generating the voices

- The characters have no facial or mouth rig, so the lines cannot be lip-synced.
  Add them as voiceover in the final edit. Don't expect mouth movement from the
  render.
- The coda poses are held, not animated: Doom in his casting pose and Iron Man in
  his recoil pose. The lines work as voiceover over a held shot.
- Mix the audio at the output. The renderer writes PNG frames only, so combine
  the frames and the audio in ffmpeg, for example:
  `ffmpeg -i output/sequence.mp4 -i dialogue.wav -c:v copy -c:a aac -shortest final.mp4`
