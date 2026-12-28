# Deadlock Map Drawer

A script that draws line-art images on the Deadlock map for you. Give it up to nine images, assign each to an F key, and press the key in a match to have the picture drawn instantly and cleanly.

**Video showcase:** [add your YouTube link here]

## Important notices

**AI disclosure.** This program was written entirely by Claude (Anthropic, model Claude Sonnet 5.5). I directed the features and tested it, but I did not write any of the code.

**Use at your own risk.** The script automates mouse and keyboard input. Using it in online matches could be treated as cheating or abuse by Valve, and could get your account restricted or banned. Testing in a private or practice lobby is much safer. I take no responsibility for what happens to your account.

**Not affiliated.** This project is not made by, endorsed by, or connected to Valve. Deadlock and Steam are trademarks of Valve Corporation.

## What it does

1. Loads your images and reduces them to thin, one-pixel lines.
2. Converts the lines into strokes and plans an efficient drawing order.
3. When you press an F key in game, holds Tab (to free the cursor) and draws the strokes with the right mouse button.
4. Slows down for curves, corners and small details, and speeds up on long straight lines.

## Requirements

- Windows (it uses Windows-specific input and screen calls)
- Python 3.12 or 3.13 recommended. Very new Python versions may not have prebuilt packages yet, which can make installs fail.

## Install

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

## Usage

### 1. Pick your drawing area (once)

```
python deadlock_draw.py --calibrate
```

Open the game, hold **Tab** so the map is visible and the cursor is free, move to the **top-left** corner of the area you want to draw in, and press **F8**. Then do the same for the **bottom-right** corner. The points are saved to `corners.json`, so you only need to redo this if your resolution or layout changes. Images are scaled to fit inside this area, keeping their proportions.

### 2. Preview your images (optional)

```
python deadlock_draw.py cat.png logo.png --preview
```

This saves `preview_1.png`, `preview_2.png` and so on, showing exactly what will be drawn.

### 3. Run it

```
python deadlock_draw.py cat.png logo.png skull.png
```

Start it before your match and leave it running.

| Key | Action |
|---|---|
| F1 to F9 | Draws the matching image (the first image is F1, the second is F2, and so on, up to nine) |
| F10 | Cancels the drawing in progress |
| F11 | Stops the program |

The F keys still reach the game while the script runs, so unbind any Deadlock bindings that conflict with the ones you use.

## Options

| Option | Default | What it does |
|---|---|---|
| `--invert` | off | Use for light lines on a dark background |
| `--threshold` | 128 | Brightness cutoff for what counts as a line |
| `--simplify` | 1.0 | Higher means fewer points and smoother, rougher lines |
| `--min-length` | 6 | Drops strokes shorter than this, which removes specks |
| `--step` | 4 | Screen pixels per mouse move. Lower is smoother but slower |
| `--delay` | 0.012 | Seconds per move in curves and details (the slowest speed) |
| `--fast-delay` | 0.003 | Seconds per move on long straight lines (the fastest speed) |

Example: `python deadlock_draw.py cat.png --delay 0.015 --fast-delay 0.002`

## Choosing images

The script only keeps where dark lines are, so images that already look like line art work best.

**Works well:** bold outlines on a white background, such as rage comics, simple cartoon characters, logos, and large text.

**Works poorly:** photos, images with gradients or shading, and anything where the meaning comes from color (for example, a red pill versus a blue pill). Photos turn into noise because every texture becomes lots of tiny edges. Raising `--min-length` helps a little, but not enough to rescue a busy photo.

Use `--preview` to check an image before using it. Supported formats include PNG, JPG, BMP, WebP and TIFF. PNG is best, because JPG compression can leave specks around lines. SVG is not supported, so export it to PNG first.

## Troubleshooting

- **`ModuleNotFoundError`:** make sure the virtual environment is active (you should see `(.venv)` in your prompt) and run `python -m pip install -r requirements.txt`.
- **Nothing happens in game:** run the terminal or editor as administrator, and use borderless windowed mode.
- **F keys do nothing on a laptop:** hold **Fn** with the F key, or switch your function-key mode.
- **Jagged or broken lines:** raise `--delay`, or lower `--step`.
- **Drawing fades before it finishes:** map drawings disappear after a while. Raise `--simplify` and `--min-length`, or raise `--step`.
- **"No lines found":** try `--invert`, or change `--threshold`.

## License

[Add your license here. MIT is a common choice.]
