# Shabdcap

Word-by-word captions for vertical video, in Hindi and English, from one command.
*Shabd* (शब्द) means word.

![The four caption styles](demo/styles.gif)

- **Captions** that focus in as each word is spoken, with one big line for the point
- **Hindi and Hinglish** line breaks, so small words like में and से stay with their noun
- **Phone footage** as it is: HDR, 4K, sideways, quiet or backlit
- **Six colour looks**, also saved as `.cube` files for Premiere, Resolve and CapCut desktop
- **A check** for the problems that spoil an upload

It runs on your own computer, with no account. Status: early version (0.1). Expect rough
edges, and please report them.

## Install
You need Python 3.10 or newer and [FFmpeg](https://ffmpeg.org/download.html) on your PATH, built with libass.

Download this project, open a terminal in its folder, then:

```
pip install ".[transcribe]"
shabdcap fonts
```

`shabdcap fonts` saves six free fonts to a `Fonts` folder in your home folder. Leave out
`[transcribe]` if you already have subtitles and do not need speech-to-text.

## Use it

```
shabdcap transcribe raw.mp4 -o words.json
shabdcap make raw.mp4 -o final.mp4 --words words.json --style editorial --look warm
shabdcap check final.mp4
```

**Always read the words through first**, because speech-to-text makes mistakes. You can use an
`.srt` file instead. For Hindi, or for quiet voices, add `--model medium --language hi`. It is
slower but misses less. You can turn one wrong word into two by typing a space, such as `Maa jaisi?`.

**Make a word big:** put stars around it in the words file, such as `*ideas*`.
A longer span works too: `*big` then `sale*`.

**Move or colour one phrase:** add `y` (0 is the top, 1 is the bottom) or `color` to its
first word. Use this to keep text off a face or product, or to show who is speaking:

```
{"text": "Kya", "start": 9.3, "end": 9.52, "y": 0.77, "color": "FFC83C"}
```

This also starts a new phrase there. A `y` you choose can go lower than the usual safe
area, so check that app buttons will not cover it.

**Use footage straight from a phone:** HDR clips are converted to normal colour for you, and
4K is shrunk to 1080 wide (`--keep-size` turns that off). These help with common phone problems:

| Problem | Add |
|---|---|
| Face is dark against a bright sky | `--brighten 0.7` |
| Text gets lost on a busy shirt or background | `--shade 0.5` |
| Voice is quiet | `--level-sound` |
| 60 frames a second when you want 30 | `--fps 30` |

**Add a title:** `--title "Too many ideas" --kicker "The problem with"`

**Use a look in Premiere, Resolve or CapCut desktop:** `shabdcap lut warm -o warm.cube`

**See every style and look:** `shabdcap list`

![Original, clean, warm, food, night, faded and mono](demo/looks.png)

From left: original, clean, warm, food, night, faded, mono.

## Good to know
- HDR from phones (HLG and PQ) is converted to normal Rec.709. HLG was tested on a real iPhone
  clip, PQ only on test patterns. Log footage needs converting first, and Shabdcap cannot detect it.
- File details such as the filming location are removed from the finished video.
- 4K at 60 frames a second is slow. Allow several times the length of the clip.
- The safe areas around app buttons are cautious estimates, not official figures.
- SRT files only time whole lines, so word timing from them is approximate.
- Only the first video and first audio track are kept.
- Tested on Windows so far. Reports from macOS and Linux are very welcome.

## Tests
```
python -m unittest discover tests
```

The tests need FFmpeg and the fonts. They create their own clips.

## Help out
Open an issue with the command you ran, what you expected and what you got. A still frame helps.
Please only share footage you have the right to share.

## Licence
[MIT](LICENSE). The fonts are not included. They have their own open licences (SIL OFL).
