---
name: shabdcap
description: Add word-by-word captions, a title, a colour look or an upload check to a vertical video with the shabdcap command. Use when someone wants a reel, Short or TikTok captioned, graded, titled or checked before posting.
license: MIT
---

# Shabdcap

Run commands from the folder that contains this file. `README.md` has the full options.

1. **Check the source:** `python -m shabdcap check raw.mp4`. Phone HDR and 4K are handled by `make`.
   Use `--brighten` for a face against the light, `--level-sound` for a quiet voice, `--fps 30` for 60 fps.
2. **Get word timings:** `python -m shabdcap transcribe raw.mp4 -o words.json`, or use the person's `.srt`.
3. **Correct the words.** Read them against the script or audio. Never caption unread speech-to-text.
   Put stars around the one word per phrase that carries the point.
4. **Pick a style and look:** `python -m shabdcap list`. Match the subject. When unsure, show two stills.
5. **Render:** `python -m shabdcap make raw.mp4 -o final.mp4 --words words.json --style editorial --look warm`
6. **Look at the result.** Pull frames at several captions. Check that text is readable (`--shade 0.5` on busy pictures) and off the face;
   move everything with `--position` (0 is the top, 1 is the bottom), or one phrase with `"y"` on
   its first word. Never cover a face or the product. Give a second speaker a `"color"`.
7. **Check the export:** `python -m shabdcap check final.mp4`, then report every warning.

Never overwrite the original video. Use `--overwrite` only on a file this tool made.
