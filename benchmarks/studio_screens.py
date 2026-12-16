"""Text recognition of 30 made-up app windows: how much of the text is read and how long it takes. No real window is used.

  python -B benchmarks/studio_screens.py [--verbose]
"""
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTS = {"ui": "segoeui.ttf", "bold": "segoeuib.ttf", "mono": "consola.ttf", "serif": "times.ttf", "arial": "arial.ttf"}
THEMES = [((255, 255, 255), (20, 20, 20)), ((0, 0, 0), (235, 235, 235)), ((30, 30, 46), (205, 214, 244)), ((243, 243, 243), (60, 60, 60)), ((12, 59, 46), (232, 245, 233))]
TEXTS = [
    ["Connection failed", "The server at port 8080 did not answer within 30 seconds.", "Check the cable and try again.", "Retry", "Cancel"],
    ["Level 14", "Score 28,450", "Lives 3", "Press Space to continue", "High score 31,200"],
    ["Invoice 2041", "Design work   12 hours", "Hosting   1 year", "Total due 4,860.00", "Pay before 30 June"],
    ["def area(radius):", "    return 3.14159 * radius ** 2", "print(area(4))", "TypeError: unsupported operand", "line 27, in main"],
    ["Monday 14 July", "09:30 Team meeting", "11:00 Dentist appointment", "15:45 Call with Meera", "No more events today"],
    ["Update available", "Version 7.2.1 fixes a problem with printing.", "Restart now", "Remind me tomorrow"],
]


def screens():
    rnd = random.Random(7)
    for i in range(30):
        back, ink = THEMES[i % len(THEMES)]
        size = (1280, 720) if i % 3 else (1920, 1080)
        image = Image.new("RGB", size, back)
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(FONTS[list(FONTS)[i % len(FONTS)]], [15, 17, 20, 26][i % 4])
        x, y = rnd.randint(30, size[0] // 3), rnd.randint(30, size[1] // 4)
        lines = TEXTS[i % len(TEXTS)]
        for line in lines:
            draw.text((x, y), line, font=font, fill=ink)
            y += int(font.size * rnd.uniform(1.7, 3.2))
        draw.rectangle((0, 0, size[0] - 1, 24), fill=tuple(min(255, c + 25) for c in back))
        yield lines, np.asarray(image)


words = lambda text: re.findall(r"[a-z0-9]+", text.casefold())


def run(verbose=False):
    from desktop_vision import read_picture
    good, times, shares = 0, [], []
    for number, (lines, picture) in enumerate(screens(), 1):
        started = time.perf_counter()
        text = read_picture(picture)
        times.append((time.perf_counter() - started) * 1000)
        wanted, found = words(" ".join(lines)), "".join(words(text))
        share = sum(word in found for word in wanted) / len(wanted)
        shares.append(share); good += share >= .95
        if verbose and share < .95:
            print(number, round(share, 2), repr(text))
    times = sorted(times[1:])
    return {"screens": len(shares), "read_correctly": good, "words_read": round(sum(shares) / len(shares), 3),
            "ms_p50": round(times[len(times) // 2]), "ms_p90": round(times[len(times) * 9 // 10])}


if __name__ == "__main__":
    print(json.dumps(run("--verbose" in sys.argv)))
