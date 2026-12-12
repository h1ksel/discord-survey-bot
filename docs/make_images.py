"""Generate docs images: social preview (1280x640) and screenshot placeholders.

Run from the project folder:  python docs/make_images.py
Needs Pillow and the Inter font (falls back to DejaVu Sans). Not used by the bot itself.
Replace a placeholder by saving a real screenshot under the same file name.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DOCS = Path(__file__).resolve().parent
SHOTS = DOCS / "screenshots"
FONT_DIRS = ["/usr/share/fonts/opentype/inter", "/Library/Fonts", str(Path.home() / "Library/Fonts")]

BG, CARD, BLURPLE, WHITE, MUTED = "#1E2130", "#2B2F42", "#5865F2", "#FFFFFF", "#A9B0C7"

SCREENSHOTS = {
    "01-survey-post.png": "Пост опитування з кнопкою «Пройти опитування»",
    "02-interview-thread.png": "Інтерв'ю в приватній гілці: онбординг і перше питання",
    "03-voice.png": "Голосова відповідь: «Я почув: …»",
    "04-followup.png": "Уточнення неповної відповіді з варіантами",
    "05-summary.png": "/summary: короткий підсумок і файл звіту",
    "06-excel-summary.png": "Excel з /export: аркуш «Підсумок»",
    "07-server-channels.png": "Канали сервера після /setup",
}


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for folder in FONT_DIRS:
        path = Path(folder) / f"Inter-{weight}.otf"
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if weight == "Bold" else "DejaVuSans.ttf", size)


def bubble(d: ImageDraw.ImageDraw, x: int, y: int, w: int, lines: list[str], fill: str, who: str) -> int:
    h = 52 + 34 * len(lines)
    d.rounded_rectangle((x, y, x + w, y + h), radius=18, fill=fill)
    d.text((x + 22, y + 14), who, font=font("Bold", 20), fill=WHITE)
    for i, line in enumerate(lines):
        d.text((x + 22, y + 46 + 34 * i), line, font=font("Regular", 24), fill=WHITE)
    return y + h + 18


def social_preview() -> None:
    img = Image.new("RGB", (1280, 640), BG)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 14, 640), fill=BLURPLE)
    d.text((80, 110), "AI-бот опитувань", font=font("Bold", 68), fill=WHITE)
    d.text((80, 190), "для Discord", font=font("Bold", 68), fill=BLURPLE)
    for i, line in enumerate(["Інтерв'ю замість анкет: текст і голос,",
                              "уточнення, суперечності, звіт і Excel."]):
        d.text((80, 300 + 40 * i), line, font=font("Medium", 30), fill=MUTED)
    x = 80
    for chip in ("Gemini", "discord.py", "Python 3.12", "SQLite"):
        w = d.textlength(chip, font=font("SemiBold", 24)) + 36
        d.rounded_rectangle((x, 450, x + w, 496), radius=23, outline=BLURPLE, width=2)
        d.text((x + 18, 459), chip, font=font("SemiBold", 24), fill=WHITE)
        x += w + 14
    y = bubble(d, 760, 120, 440, ["Питання 2 з 5. Скільки хвилин", "ви стоїте в черзі?"], CARD, "survey-bot")
    y = bubble(d, 820, y, 380, ["Я почув: «ну хвилин десять»"], BLURPLE, "Респондент")
    bubble(d, 760, y, 440, ["Записав: 10 хв. Питання 3 з 5…"], CARD, "survey-bot")
    img.save(DOCS / "social-preview.png", optimize=True)


def placeholder(name: str, caption: str) -> None:
    path = SHOTS / name
    if path.exists() and path.stat().st_size > 60_000:  # looks like a real screenshot: keep it
        return
    img = Image.new("RGB", (1200, 675), "#F2F3F7")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((30, 30, 1170, 645), radius=28, outline="#C5C9D6", width=4)
    d.text((600, 290), caption, font=font("SemiBold", 38), fill="#3A3F55", anchor="mm")
    d.text((600, 360), f"Скриншот буде тут · docs/screenshots/{name}", font=font("Regular", 26),
           fill="#8A90A6", anchor="mm")
    img.save(path, optimize=True)


if __name__ == "__main__":
    SHOTS.mkdir(exist_ok=True)
    social_preview()
    for file_name, text in SCREENSHOTS.items():
        placeholder(file_name, text)
    print("done:", DOCS / "social-preview.png", f"+ {len(SCREENSHOTS)} placeholders")
