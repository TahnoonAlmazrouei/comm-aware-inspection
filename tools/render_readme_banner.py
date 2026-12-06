#!/usr/bin/env python3
"""Render the README's original, illustrative pixel-art loop. Requires Pillow."""

import argparse
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw

WIDTH = 480
HEIGHT = 46
SCALE = 2
FRAME_MS = 80
FRAME_COUNT = 100
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "docs/media/depot-banner.gif"


def background():
    image = Image.new("RGB", (WIDTH, HEIGHT), "#e9eee3")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 23, WIDTH - 1, 29), fill="#dce5d8")
    draw.polygon([(0, 27), (61, 23), (115, 25), (152, 22), (205, 26),
                  (270, 24), (325, 26), (378, 22), (479, 27), (479, 33), (0, 33)],
                 fill="#d5dfd1")
    draw.rectangle((0, 30, WIDTH - 1, 34), fill="#baa78a")
    draw.line((0, 30, WIDTH - 1, 30), fill="#d6c7a9")
    for x in range(22, WIDTH, 57):
        draw.rectangle((x, 29, x + 2, 34), fill="#a99373")
        draw.point((x, 29), fill="#ded0b2")

    for x, fill in ((87, "#8f7959"), (355, "#978264")):
        draw.line((x - 1, 31, x + 2, 18), fill=fill, width=2)
        draw.line((x + 1, 20, x - 5, 16, x - 10, 18), fill="#718676")
        draw.line((x + 2, 19, x + 5, 14, x + 10, 16), fill="#869989")
        draw.line((x + 2, 19, x + 8, 19, x + 13, 22), fill="#748b78")
        draw.line((x + 1, 20, x - 3, 19, x - 8, 23), fill="#869989")

    draw.rectangle((405, 24, 440, 34), fill="#bfb093")
    draw.rectangle((403, 23, 442, 24), fill="#8e8b77")
    draw.rectangle((418, 27, 434, 34), fill="#7d8d87")
    for y in (29, 31, 33):
        draw.line((419, y, 433, y), fill="#687c75")
    draw.rectangle((408, 27, 412, 29), fill="#e1d1a9")

    draw.rectangle((0, 35, WIDTH - 1, HEIGHT - 1), fill="#485653")
    draw.line((0, 35, WIDTH - 1, 35), fill="#78827a")
    draw.line((0, 44, WIDTH - 1, 44), fill="#394744")
    draw.line((0, 45, WIDTH - 1, 45), fill="#394744")
    for x in range(2, WIDTH, 29):
        draw.line((x, 41, x + 11, 41), fill="#65716b")
    for x, y, size in ((40, 38, 16), (99, 43, 25), (150, 39, 10),
                       (259, 43, 21), (315, 39, 14), (379, 42, 29), (454, 38, 14)):
        draw.line((x, y, x + size, y), fill="#627875")
        draw.line((x + 3, y + 1, x + size - 2, y + 1), fill="#526461")
    dots = Random(4)
    for _ in range(65):
        draw.point((dots.randrange(WIDTH), dots.randrange(37, 44)), fill="#52605a")
    draw.rectangle((190, 38, 197, 44), fill="#ddd4b8")
    draw.line((193, 40, 195, 40, 195, 42, 193, 43, 192, 42), fill="#46544f")
    return image


def husky(wheel_phase):
    tile = Image.new("RGBA", (34, 18))
    draw = ImageDraw.Draw(tile)
    draw.rectangle((4, 9, 29, 14), fill="#354140")
    draw.polygon([(4, 12), (6, 8), (22, 8), (29, 11), (29, 14), (4, 14)],
                 fill="#d39a29")
    draw.line((7, 8, 22, 8, 27, 10), fill="#f0cc67")
    draw.line((7, 12, 24, 12), fill="#9b691b")
    draw.rectangle((13, 10, 16, 12), fill="#46616b")
    draw.rectangle((29, 11, 31, 13), fill="#4c5350")
    draw.point((30, 11), fill="#e8dcb7")
    draw.line((8, 8, 10, 3), fill="#c89636", width=2)
    draw.line((18, 8, 16, 3), fill="#e3b74c", width=2)
    draw.rectangle((7, 2, 19, 3), fill="#dbb250")
    draw.line((8, 2, 13, 2), fill="#f2d47d")
    draw.rectangle((21, 6, 22, 8), fill="#758784")
    draw.rounded_rectangle((19, 4, 25, 6), radius=1, fill="#c4cec5")
    draw.point((25, 5), fill="#344546")
    for x in (8, 24):
        draw.ellipse((x - 4, 10, x + 4, 17), fill="#2f3938")
        draw.ellipse((x - 2, 12, x + 2, 16), fill="#53615c")
        s = (wheel_phase // 2) % 4
        mark = [(x, 12), (x + 2, 14), (x, 16), (x - 2, 14)][s]
        draw.point(mark, fill="#a5aaa1")
    return tile


def survey_drone(rotor_phase):
    tile = Image.new("RGBA", (46, 19))
    draw = ImageDraw.Draw(tile)
    draw.polygon([(3, 5), (8, 7), (20, 8), (23, 11), (9, 10), (4, 9)], fill="#7b8b8a")
    draw.polygon([(3, 5), (7, 4), (12, 8), (6, 8)], fill="#52686c")
    draw.line((4, 9, 12, 9), fill="#c78637")
    draw.polygon([(17, 10), (20, 6), (25, 5), (34, 5), (40, 8), (42, 10),
                  (40, 12), (35, 14), (25, 14), (19, 13)], fill="#859390")
    draw.polygon([(20, 7), (25, 5), (34, 5), (39, 8), (41, 10), (35, 10),
                  (21, 9)], fill="#becbc2")
    draw.line((24, 6, 22, 9, 24, 13), fill="#ba6c29")
    draw.line((26, 13, 35, 13, 39, 11), fill="#d1994b")
    draw.line((34, 8, 34, 9), fill="#516866")
    draw.line((36, 8, 36, 9), fill="#516866")
    draw.point((40, 10), fill="#435b5d")
    draw.line((24, 13, 22, 17, 37, 17, 39, 16), fill="#3d524f")
    draw.line((34, 13, 32, 17), fill="#3d524f")
    draw.rectangle((27, 3, 29, 5), fill="#536769")
    draw.line((11 if rotor_phase else 15, 2, 44 if rotor_phase else 41, 2), fill="#738987")
    draw.line((20, 1, 35, 1), fill="#afbdb1")
    return tile


def interpolate(start, end, progress):
    return round(start + (end - start) * max(0, min(1, progress)))


def packet(draw, progress, start, end, color):
    for distance, size in ((0.22, 1), (0.11, 2), (0, 3)):
        t = progress - distance
        if 0 <= t < 1:
            x = interpolate(start[0], end[0], t)
            y = interpolate(start[1], end[1], t)
            draw.rectangle((x, y, x + size - 1, y + size - 1), fill=color)


def render_frame(backdrop, index):
    t = index * FRAME_MS / 1000
    rover_x = (interpolate(-36, 176, t / 2.7) if t < 2.7
               else interpolate(176, 490, (t - 4.2) / 3.45))
    drone_x = (interpolate(-48, 228, t / 2.7) if t < 2.7
               else interpolate(228, 485, (t - 4.05) / 3.45))
    frame = backdrop.copy()
    rover = husky(rover_x)
    drone = survey_drone(index % 2)
    frame.paste(rover, (rover_x, 18), rover)
    frame.paste(drone, (drone_x, 3), drone)
    draw = ImageDraw.Draw(frame)
    if 2.9 <= t < 3.45:
        packet(draw, (t - 2.9) / 0.55, (rover_x + 24, 18), (drone_x + 25, 15), "#b77826")
    if 3.55 <= t < 4.1:
        packet(draw, (t - 3.55) / 0.55, (drone_x + 25, 15), (rover_x + 24, 18), "#28756d")
    if 6.5 <= t < 7.6:
        draw.rectangle((443, 24, 454, 32), fill="#708e72")
        draw.line((445, 28, 448, 30, 452, 26), fill="#f0f2da", width=1)
    return frame.resize((WIDTH * SCALE, HEIGHT * SCALE), Image.Resampling.NEAREST)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    backdrop = background()
    frames = [render_frame(backdrop, index) for index in range(FRAME_COUNT)]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        args.out, save_all=True, append_images=frames[1:], duration=FRAME_MS,
        loop=0, optimize=True, disposal=1,
    )
    print(f"{args.out} ({args.out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
