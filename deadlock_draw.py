"""Draw line art on the Deadlock map (Windows).

Install:    pip install opencv-python numpy pydirectinput keyboard
Set points: python deadlock_draw.py --calibrate
Preview:    python deadlock_draw.py a.png b.jpg --preview
Run:        python deadlock_draw.py a.png b.jpg     (F1 = a, F2 = b, up to F9)
            F10 cancels the current drawing, F11 stops the program.
"""
import argparse
import ctypes
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np

CORNERS_FILE = Path(__file__).with_name("corners.json")


def skeletonize(ink):
    """Thin lines to one pixel wide (Zhang-Suen), using only numpy."""
    img = np.pad(ink.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            p = [np.roll(np.roll(img, -dy, 0), -dx, 1) for dy, dx in
                 ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))]
            p2, p3, p4, p5, p6, p7, p8, p9 = p
            neighbours = sum(p)
            seq = [p2, p3, p4, p5, p6, p7, p8, p9, p2]
            transitions = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.uint8)
                              for i in range(8))
            if step == 0:
                cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            kill = ((img == 1) & (neighbours >= 2) & (neighbours <= 6)
                    & (transitions == 1) & cond)
            if kill.any():
                img[kill] = 0
                changed = True
        if not changed:
            return img[1:-1, 1:-1].astype(bool)


def load_skeleton(path, invert, threshold):
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise SystemExit(f"Could not read {path}")
    if img.dtype == np.uint16:
        img = (img // 257).astype(np.uint8)
    if img.ndim == 3 and img.shape[2] == 4:  # put transparency on white
        alpha = img[:, :, 3:] / 255.0
        img = (img[:, :, :3] * alpha + 255 * (1 - alpha)).astype(np.uint8)
    if img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ink = img > threshold if invert else img < threshold
    return skeletonize(ink)


def trace(skel):
    """Turn a one-pixel-wide skeleton into a list of (x, y) paths."""
    pixels = {(int(x), int(y)) for y, x in zip(*np.nonzero(skel))}
    links = {p: set() for p in pixels}
    for x, y in pixels:
        for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 1)):
            q = (x + dx, y + dy)
            if q not in pixels:
                continue
            # skip diagonals that just cut across a corner
            if dx and dy and ((x + dx, y) in pixels or (x, y + dy) in pixels):
                continue
            links[(x, y)].add(q)
            links[q].add((x, y))

    paths = []
    # start at line ends and junctions first, then handle closed loops
    for start in sorted(pixels, key=lambda p: len(links[p]) % 2 == 0):
        while links[start]:
            path = [start]
            cur = start
            while links[cur]:
                nxt = links[cur].pop()
                links[nxt].discard(cur)
                path.append(nxt)
                cur = nxt
            paths.append(path)
    return paths


def simplify(paths, epsilon, min_length):
    out = []
    for p in paths:
        arr = np.array(p, dtype=np.int32).reshape(-1, 1, 2)
        if cv2.arcLength(arr, False) < min_length:
            continue
        approx = cv2.approxPolyDP(arr, epsilon, False)
        out.append([tuple(map(int, pt[0])) for pt in approx])
    return out


def order(paths):
    """Always go to the nearest next stroke to cut travel time."""
    remaining, done, pos = list(paths), [], (0, 0)
    while remaining:
        i, rev = min(
            ((i, r) for i in range(len(remaining)) for r in (False, True)),
            key=lambda c: math.dist(pos, remaining[c[0]][-1 if c[1] else 0]),
        )
        path = remaining.pop(i)
        if rev:
            path.reverse()
        done.append(path)
        pos = path[-1]
    return done


def fit(paths, left, top, right, bottom):
    """Scale paths into the box, keeping the aspect ratio, centred."""
    xs = [x for p in paths for x, _ in p]
    ys = [y for p in paths for _, y in p]
    w, h = max(xs) - min(xs) or 1, max(ys) - min(ys) or 1
    s = min((right - left) / w, (bottom - top) / h)
    ox = left + (right - left - w * s) / 2 - min(xs) * s
    oy = top + (bottom - top - h * s) / 2 - min(ys) * s
    return [[(round(x * s + ox), round(y * s + oy)) for x, y in p] for p in paths]


def plan(paths, step, slow, fast, window=15.0):
    """Turn each stroke into (x, y, delay) points: slow in curves, corners,
    stroke ends and tiny strokes, fast on long straight runs."""
    k = max(1, round(window / step))
    out = []
    for path in paths:
        pts = [path[0]]
        for (x0, y0), (x1, y1) in zip(path, path[1:]):
            n = max(1, math.ceil(math.dist((x0, y0), (x1, y1)) / step))
            pts += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n)
                    for i in range(1, n + 1)]
        length = len(pts) * step
        sharp = []
        for i in range(len(pts)):
            if i < k or i >= len(pts) - k or length < 60:
                sharp.append(1.0)  # pen just went down/up, or a tiny detail
                continue
            a = math.atan2(pts[i][1] - pts[i - k][1], pts[i][0] - pts[i - k][0])
            b = math.atan2(pts[i + k][1] - pts[i][1], pts[i + k][0] - pts[i][0])
            turn = abs(math.degrees((b - a + math.pi) % (2 * math.pi) - math.pi))
            sharp.append(min(1.0, turn / 45))
        # start slowing down before a bend, not on it
        spread = [max(sharp[max(0, i - k):i + k + 1]) for i in range(len(sharp))]
        out.append([(round(x), round(y), fast + (slow - fast) * f)
                    for (x, y), f in zip(pts, spread)])
    return out


class Cancel(Exception):
    pass


class Quit(Exception):
    pass


def wait_release(keyboard, *keys):
    while any(keyboard.is_pressed(k) for k in keys):
        time.sleep(0.01)


def check_stop(keyboard):
    if keyboard.is_pressed("f11"):
        raise Quit
    if keyboard.is_pressed("f10"):
        raise Cancel


def calibrate(keyboard, pdi):
    corners = []
    for name in ("TOP-LEFT", "BOTTOM-RIGHT"):
        print(f"Hover over the {name} corner of the drawing area, then press F8.")
        while not keyboard.is_pressed("f8"):
            check_stop(keyboard)
            time.sleep(0.01)
        corners.extend(pdi.position())
        wait_release(keyboard, "f8")
    left, top, right, bottom = corners
    if right <= left or bottom <= top:
        raise SystemExit("Corners are in the wrong order, run --calibrate again.")
    CORNERS_FILE.write_text(json.dumps(corners))
    print(f"Saved {corners} to {CORNERS_FILE.name}")


def draw(keyboard, pdi, strokes):
    def pause(d):
        check_stop(keyboard)
        time.sleep(d)

    try:
        pdi.keyDown("tab")
        time.sleep(0.5)  # let the map open
        for stroke in strokes:
            pdi.moveTo(stroke[0][0], stroke[0][1])
            pause(stroke[0][2])
            pdi.mouseDown(button="right")
            pause(stroke[0][2])
            for x, y, d in stroke[1:]:
                pdi.moveTo(x, y)
                pause(d)
            pdi.mouseUp(button="right")
            pause(0.01)
    finally:
        pdi.mouseUp(button="right")
        pdi.keyUp("tab")


def listen(keyboard, pdi, drawings):
    for key, (name, _) in drawings.items():
        print(f"{key.upper()} = {name}")
    print("Ready. F10 cancels a drawing, F11 stops the program.")
    while True:
        if keyboard.is_pressed("f11"):
            raise Quit
        for key, (name, paths) in drawings.items():
            if keyboard.is_pressed(key):
                wait_release(keyboard, key, "tab")
                print(f"Drawing {name}...")
                try:
                    draw(keyboard, pdi, paths)
                    print("Done.")
                except Cancel:
                    print("Cancelled.")
                    wait_release(keyboard, "f10")
                except pdi.FailSafeException:
                    print("Cancelled: mouse hit a screen corner.")
        time.sleep(0.01)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="*", help="up to 9, assigned to F1-F9 in order")
    ap.add_argument("--calibrate", action="store_true", help="set and save the corners")
    ap.add_argument("--preview", action="store_true", help="save preview images only")
    ap.add_argument("--invert", action="store_true", help="for light lines on dark")
    ap.add_argument("--threshold", type=int, default=128)
    ap.add_argument("--simplify", type=float, default=1.0, help="higher = fewer points")
    ap.add_argument("--min-length", type=float, default=6, help="drop tiny strokes")
    ap.add_argument("--step", type=float, default=4, help="screen pixels per move")
    ap.add_argument("--delay", type=float, default=0.015,
                    help="seconds per move in curves and small details (slowest)")
    ap.add_argument("--fast-delay", type=float, default=0.003,
                    help="seconds per move on long straight lines (fastest)")
    args = ap.parse_args()

    if len(args.images) > 9:
        ap.error("9 images at most (F1-F9)")
    if not args.images and not args.calibrate:
        ap.error("give at least one image, or use --calibrate")

    loaded = []
    for number, image in enumerate(args.images, 1):
        skel = load_skeleton(image, args.invert, args.threshold)
        paths = order(simplify(trace(skel), args.simplify, args.min_length))
        if not paths:
            raise SystemExit(f"No lines found in {image}. Try --invert or --threshold.")
        print(f"{image}: {len(paths)} strokes, {sum(map(len, paths))} points")
        loaded.append((image, paths))
        if args.preview:
            canvas = np.full(skel.shape, 255, np.uint8)
            for p in paths:
                cv2.polylines(canvas, [np.array(p, np.int32)], False, 0, 1)
            cv2.imwrite(f"preview_{number}.png", canvas)
    if args.preview:
        return

    import keyboard
    import pydirectinput as pdi

    pdi.PAUSE = 0
    ctypes.windll.user32.SetProcessDPIAware()  # correct coords on scaled screens
    ctypes.windll.winmm.timeBeginPeriod(1)  # 1 ms sleeps instead of ~15 ms

    try:
        if args.calibrate:
            calibrate(keyboard, pdi)
        if not loaded:
            return
        if not CORNERS_FILE.exists():
            raise SystemExit("No saved points yet. Run with --calibrate first.")
        box = json.loads(CORNERS_FILE.read_text())
        drawings = {f"f{i}": (name, plan(fit(paths, *box), args.step,
                                         args.delay, args.fast_delay))
                    for i, (name, paths) in enumerate(loaded, 1)}
        listen(keyboard, pdi, drawings)
    except (Quit, KeyboardInterrupt):
        print("Stopped.")


if __name__ == "__main__":
    main()