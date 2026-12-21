#!/usr/bin/env python3
"""Тренд «қарапайым жыл болды..»: фото/видео слайд-шоу в ритм (~1 с), по центру маленький белый текст.

plan.json:
{
  "intro": {"file": "a.jpg", "d": 2.1, "text": "қарапайым жыл болды.."},
  "items": ["b.jpg", "c.jpg", ...],          # каждый ~beat секунд
  "beat": 0.97,
  "final": {"file": "z.jpg", "d": 4.0},
  "text": "қарапайым?",
  "text_y": 1230
}
Использование:
  year.py sketch plan.json out.jpg      # эскиз: все кадры по порядку с текстом
  year.py render plan.json out.mp4
"""
import json, os, subprocess, sys

from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "..", "fonts", "Montserrat-Bold.ttf")


def load(path):
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return im


def cover(im, scale=1.0, fit="auto", cx=0.5):
    """кадр 9:16 с запасом scale; горизонтальные — на размытом фоне (fit="crop" — обрезать по cx)"""
    w, h = im.size
    tw, th = int(W * scale), int(H * scale)
    ar = w / h
    if fit == "crop":
        return ImageOps.fit(im, (tw, th), Image.LANCZOS, centering=(cx, 0.42))
    if ar > 0.8:  # горизонтальное фото: целиком по ширине на размытом фоне
        bg = ImageOps.fit(im, (tw, th), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.25)
        fw = tw
        fh = int(fw / ar)
        fg = im.resize((fw, fh), Image.LANCZOS)
        bg.paste(fg, (0, (th - fh) // 2))
        return bg
    return ImageOps.fit(im, (tw, th), Image.LANCZOS, centering=(0.5, 0.42))


def text_layer(text, y):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    f = ImageFont.truetype(FONT, 62)
    d = ImageDraw.Draw(lay)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((W / 2, y + 3), text, font=f, fill=(0, 0, 0, 150), anchor="mm")
    sh = sh.filter(ImageFilter.GaussianBlur(7))
    d.text((W / 2, y), text, font=f, fill=(255, 255, 255, 255), anchor="mm")
    return Image.alpha_composite(sh, lay)


def segments(plan, base):
    segs = []
    it = plan["intro"]
    segs.append((os.path.join(base, it["file"]), it.get("d", 2.1), it.get("text", plan["text"]),
                 it.get("fit", "auto"), it.get("cx", 0.5)))
    for f in plan["items"]:
        o = f if isinstance(f, dict) else {"file": f}
        segs.append((os.path.join(base, o["file"]), o.get("d", plan.get("beat", 0.97)), plan["text"],
                     o.get("fit", "auto"), o.get("cx", 0.5)))
    fi = plan["final"]
    segs.append((os.path.join(base, fi["file"]), fi.get("d", 4.0), fi.get("text", plan["text"]),
                 fi.get("fit", "auto"), fi.get("cx", 0.5)))
    return segs


def sketch(plan, base, out):
    segs = segments(plan, base)
    tw, th = 270, 480
    cols = 7
    rows = (len(segs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 10)), "white")
    t = 0.0
    for i, (f, d, txt, fit, cx) in enumerate(segs):
        fr = cover(load(f), 1.0, fit, cx).convert("RGBA")
        fr = Image.alpha_composite(fr, text_layer(txt, plan.get("text_y", 1230))).convert("RGB")
        fr = fr.resize((tw, th), Image.LANCZOS)
        dr = ImageDraw.Draw(fr)
        lab = "%d · %.1f с" % (i + 1, t)
        dr.rectangle([0, 0, 120, 30], fill="black")
        dr.text((6, 4), lab, fill="white", font=ImageFont.truetype(FONT, 18))
        sheet.paste(fr, ((i % cols) * tw, (i // cols) * (th + 10)))
        t += d
    sheet.save(out, quality=88)
    print("эскиз: %s, длительность %.1f с, кадров %d" % (out, t, len(segs)))


def render(plan, base, out):
    segs = segments(plan, base)
    total = sum(sg[1] for sg in segs)
    ty = plan.get("text_y", 1230)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                          "-r", str(FPS), "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                          "-shortest", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    n_total = int(round(total * FPS))
    frame_i = 0
    t0 = 0.0
    for si, (f, d, txt, fit, cx) in enumerate(segs):
        Z = 1.06
        big = cover(load(f), Z, fit, cx)
        tl = text_layer(txt, ty)
        end_frame = int(round((t0 + d) * FPS))
        n = end_frame - frame_i
        for k in range(n):
            u = k / max(1, n - 1)
            # медленный наезд 1.0 → 1.05 (финал — чуть дольше и мягче)
            z = 1.0 + (0.05 if si == len(segs) - 1 else 0.035) * (u * u * (3 - 2 * u))
            cw, ch = min(big.width, int(W * Z / z)), min(big.height, int(H * Z / z))
            x0, y0 = (big.width - cw) // 2, (big.height - ch) // 2
            fr = big.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.BILINEAR).convert("RGBA")
            fr.alpha_composite(tl)
            p.stdin.write(fr.convert("RGB").tobytes())
            frame_i += 1
        t0 += d
        print("  %d/%d %s" % (si + 1, len(segs), os.path.basename(f)), flush=True)
    p.stdin.close()
    p.wait()
    print("готово: %s, %.2f с, %d кадров, %.1f МБ" % (out, total, frame_i, os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    cmd, plan_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    plan = json.load(open(plan_path, encoding="utf-8"))
    base = plan.get("dir", os.path.dirname(os.path.abspath(plan_path)))
    {"sketch": sketch, "render": render}[cmd](plan, base, out)
