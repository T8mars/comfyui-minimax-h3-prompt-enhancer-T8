"""Draw small original, self-contained navigation cards for the HappyWan examples."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1] / "example_workflows"
CASES = [
    ("text", "TEXT TO VIDEO", "01", "Creative brief", "TEXT", "Reference to Video"),
    ("image", "FIRST FRAME", "02", "Starting frame", "IMAGE", "Image to Video"),
    ("reference", "MULTIMODAL REFERENCE", "03", "Subject reference", "IMAGE", "Reference to Video"),
    ("edit", "VIDEO EDIT", "04", "Original clip", "VIDEO", "Video Edit"),
    ("extend", "VIDEO EXTENSION", "05", "Ending of clip", "VIDEO", "Video Extend"),
    ("drama85", "85-SECOND SHORT DRAMA", "06", "Story outline", "TEXT", "Two independent parts"),
]


def font(size, bold=False):
    for path in (("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
                 ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def render(case):
    key, title, i, src, media, end = case
    im = Image.new("RGB", (960, 540), "#101921")
    d = ImageDraw.Draw(im)
    ink, light, dim, rule = "#eaf4f2", "#66dfba", "#a4b5c1", "#34515a"
    for x in range(0, 960, 28):
        for y in range(0, 540, 28):
            d.point((x, y), fill="#3a494d")
    d.rectangle((0, 0, 13, 540), fill=light)
    d.text((54, 34), "T8    /    WORKFLOW FIELD GUIDE", font=font(19, True), fill=light)
    d.text((808, 34), f"{i}  /  06", font=font(20, True), fill=dim)
    d.line((54, 89, 904, 89), fill=rule, width=2)
    d.text((52, 111), "HappyWan", font=font(65, True), fill=ink)
    d.text((56, 205), title, font=font(29, True), fill=light)
    data = [(54, 231, "01   INPUT", src, media), (358, 235, "02   WRITE", "T8 Enhancer", "STRING"),
            (665, 240, "03   ROUTE", end, "PLAN" if key=="drama85" else "PARTNER")]
    for x, w, tag, head, typ in data:
        d.rounded_rectangle((x, 304, x+w, 421), radius=14, fill="#172731", outline=rule, width=2)
        d.text((x+15, 318), tag, font=font(14, True), fill=dim)
        d.text((x+15, 344), head, font=font(18, True), fill=ink)
        d.text((x+15, 381), typ, font=font(13, True), fill=light)
    for x in (285,593):
        d.line((x,363,x+68,363), fill=light, width=3)
        d.polygon([(x+68,363),(x+56,357),(x+56,369)],fill=light)
    d.line((54, 462, 904, 462), fill=rule, width=1)
    d.text((54, 484), "40 s  +  45 s   /   Part selector" if key=="drama85"
           else "Preview text first. Video rendering is disabled in this example.", font=font(18), fill=dim)
    im.save(ROOT/f"happywan_{key}_example.jpg", quality=90, optimize=True)


if __name__ == "__main__":
    for case in CASES:
        render(case)
