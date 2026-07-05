"""
Generates the images used in the README (assets/results.png and
assets/matching_demo.gif). Numbers are from the Chinaz district run.

    pip install matplotlib pillow
    python scripts/make_charts.py
"""

import os

import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")

# Chinaz run results
TOTAL          = 7056   # people on the memorial list
YEAR_CONFIRMED = 2098   # name matched AND birth year matched
NAME_ONLY      = 4882 - 2098
NO_MATCH       = 2174

SCRAPED = {"Chinaz": 8410, "Mirzachul": 10182}

INK    = "#24292f"
GREEN  = "#2da44e"
YELLOW = "#d4a72c"
GRAY   = "#afb8c1"
BLUE   = "#0969da"


def results_chart():
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(9, 4.6),
        gridspec_kw={"height_ratios": [1.15, 1]},
    )
    fig.subplots_adjust(hspace=0.75, left=0.12, right=0.95, top=0.87, bottom=0.12)

    # ── top: what happened to the 7,056 people we searched for ──
    segments = [
        (YEAR_CONFIRMED, GREEN,  f"{YEAR_CONFIRMED:,}\nname + birth year"),
        (NAME_ONLY,      YELLOW, f"{NAME_ONLY:,}\nname only"),
        (NO_MATCH,       GRAY,   f"{NO_MATCH:,}\nnot found"),
    ]
    left = 0
    for value, color, label in segments:
        ax1.barh(0, value, left=left, color=color, height=0.55)
        ax1.text(left + value / 2, 0, label, ha="center", va="center",
                 fontsize=9.5, color="white" if color != GRAY else INK,
                 fontweight="bold", linespacing=1.4)
        left += value

    ax1.set_title(
        f"Matching a memorial list of {TOTAL:,} people against the archive "
        f"(Chinaz district, 80% threshold)",
        fontsize=10.5, loc="left", color=INK, pad=10,
    )
    ax1.set_xlim(0, TOTAL)
    ax1.axis("off")

    pct = (YEAR_CONFIRMED + NAME_ONLY) / TOTAL * 100
    ax1.text(0, -0.18, f"{pct:.0f}% of people recovered despite transcription errors",
             fontsize=9, color=INK, style="italic", transform=ax1.transAxes)

    # ── bottom: how much was scraped per district ──
    names = list(SCRAPED)
    values = [SCRAPED[n] for n in names]
    bars = ax2.barh(names, values, color=BLUE, height=0.5)
    for bar, v in zip(bars, values):
        ax2.text(v + 120, bar.get_y() + bar.get_height() / 2, f"{v:,}",
                 va="center", fontsize=9.5, color=INK)
    ax2.set_title("Records scraped from pamyat-naroda.ru per district",
                  fontsize=10.5, loc="left", color=INK, pad=8)
    ax2.set_xlim(0, max(values) * 1.15)
    ax2.invert_yaxis()
    ax2.spines[["top", "right", "bottom"]].set_visible(False)
    ax2.tick_params(left=False, bottom=False, labelbottom=False, labelsize=10)

    out = os.path.join(ASSETS, "results.png")
    fig.savefig(out, dpi=160)
    print("wrote", out)


# ─────────────────────────────────────────────
# Terminal-style GIF showing how one name gets matched.
# The person is made up; the spelling problems are real.
# ─────────────────────────────────────────────

W, H = 720, 400
BG   = "#0d1117"
FG   = "#e6edf3"
DIM  = "#7d8590"
OK   = "#3fb950"
WARN = "#d29922"
BAD  = "#f85149"
ACC  = "#58a6ff"

SCRIPT = [
    # (text, color, pause_frames_after)
    ("$ searching the archive for:",                          DIM,  2),
    ("  Ҳакимов Ғулом Ўразович, born 1922",                   FG,   4),
    ("",                                                      FG,   0),
    ("exact search .................... 0 results",           BAD,  6),
    ("",                                                      FG,   0),
    ("$ normalizing Uzbek Cyrillic -> Russian Cyrillic",      DIM,  2),
    ("  Ҳ->Х   Ғ->Г   Ў->У",                                  ACC,  3),
    ("  ХАКИМОВ ГУЛОМ УРАЗОВИЧ",                              FG,   5),
    ("",                                                      FG,   0),
    ("$ fuzzy search, threshold 80% ...",                     DIM,  3),
    ("",                                                      FG,   0),
    ("  92%  Хакимов Гулям Аразович      1922 [+]",           OK,   3),
    ("  88%  Хакимов Гулом               1923 [-]",           WARN, 3),
    ("  84%  Хакимов Гулям Уриазович     ---- [-]",           WARN, 3),
    ("",                                                      FG,   0),
    ("found: same person, three different spellings",         OK,   12),
]


def matching_demo_gif():
    # Consolas ships with Windows and covers Cyrillic; fall back to
    # PIL's default if it's not around.
    try:
        font = ImageFont.truetype("consola.ttf", 19)
    except OSError:
        font = ImageFont.load_default()

    def render(lines):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        y = 24
        for text, color in lines:
            d.text((28, y), text, font=font, fill=color)
            y += 23
        return img

    # One frame per line; the pause value stretches how long
    # that frame stays on screen before the next line appears.
    BASE_MS = 200
    frames, durations = [], []
    visible = []
    for text, color, pause in SCRIPT:
        visible.append((text, color))
        frames.append(render(visible))
        durations.append(BASE_MS * (1 + pause))

    out = os.path.join(ASSETS, "matching_demo.gif")
    frames[0].save(
        out, save_all=True, append_images=frames[1:],
        duration=durations, loop=0,
    )
    print("wrote", out)


if __name__ == "__main__":
    os.makedirs(ASSETS, exist_ok=True)
    results_chart()
    matching_demo_gif()
