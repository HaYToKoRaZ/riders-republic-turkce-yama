"""Build Turkish disclaimer.webm opening screen for Riders Republic (preserving original design & audio).

Customizing the promo badge: edit PROMO_TITLE / PROMO_SUB below and re-run this script!
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo")
BASE_FRAME = ROOT / "build" / "disclaimer_mid.png"
ORIG_WEBM = ROOT / "build" / "disclaimer_orig.webm"
OUT_PNG = ROOT / "build" / "disclaimer_tr.png"
OUT_WEBM = ROOT / "build" / "disclaimer_tr.webm"
GAME_WEBM = Path(r"g:\CrackGame\Riders Republic\videos\en\disclaimer.webm")

FONT_PATH = r"C:\Windows\Fonts\bahnschrift.ttf"
FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"

# Easily customizable promo/credit banner
PROMO_BADGE = "TÜRKÇE YAMA"
PROMO_TITLE = "RIDERS REPUBLIC  —  %100 TÜRKÇE DENEYİM"
PROMO_SUB = "Ücretsiz & Açık Kaynak  •  İletişim: korazhayto@gmail.com  •  GitHub"

TITLE_TEXT = "UYARI / OYNAMADAN ÖNCE OKU"
PARA1 = (
    "İNSANLARIN ÇOK KÜÇÜK BİR YÜZDESİ BELİRLİ IŞIK DESENLERİNE VEYA YANIP SÖNEN IŞIKLARA MARUZ "
    "KALDIĞINDA EPİLEPTİK NÖBET GEÇİREBİLİR. BİLGİSAYAR EKRANINDAKİ BELİRLİ DESENLERE VEYA ARKA "
    "PLANLARA MARUZ KALMAK YA DA VİDEO OYUNU OYNAMAK BU KİŞİLERDE EPİLEPTİK NÖBETİ TETİKLEYEBİLİR. "
    "DAHA ÖNCE NÖBET VEYA EPİLEPSİ GEÇMİŞİ OLMAYAN KİŞİLERDE BİLE BELİRLİ KOŞULLAR ÖNCEDEN TESPİT "
    "EDİLMEMİŞ EPİLEPTİK BELİRTİLERİ ORTAYA ÇIKARABİLİR. SENİN VEYA AİLENDEN BİRİNİN EPİLEPSİ "
    "RAHATSIZLIĞI VARSA OYNAMADAN ÖNCE DOKTORUNA DANIŞ. OYUN OYNARKEN BAŞ DÖNMESİ, GÖRME BOZUKLUĞU, "
    "GÖZ VEYA KAS SEĞİRMESİ, BİLİNÇ KAYBI, YÖNELİM BOZUKLUĞU, İSTEMSİZ HAREKETLER VEYA KASILMALAR "
    "GİBİ BELİRTİLERDEN HERHANGİ BİRİNİ YAŞARSAN OYUNU HEMEN BIRAK VE TEKRAR OYNAMADAN ÖNCE DOKTORUNA DANIŞ."
)
PARA2 = (
    "RIDERS REPUBLIC İLE EKSTREM SPORLAR DÜNYASINI VE BİZE İLHAM VEREN DAĞLARI KUTLAMAK İSTİYORUZ; "
    "ANCAK OYUNDA HARİKA OLMAN, GERÇEK DÜNYADA AYNI HAREKETLERİ, ATLAYIŞLARI VE NUMARALARI DENEMEN "
    "GEREKTİĞİ ANLAMINA GELMEZ. UBISOFT ANNECY EKİBİ OLARAK DIŞARIDA DİKKATLİ OLMANI VE TEHLİKELİ "
    "HİÇBİR ŞEY YAPMAMANI RİCA EDİYORUZ."
)
AUTOSAVE_1 = "Bu oyun otomatik kayıt özelliğini destekler."
AUTOSAVE_2 = "Otomatik kayıt simgesini gördüğünde lütfen oyunu kapatma."


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split(" ")
    lines = []
    cur = ""
    for w in words:
        cand = w if not cur else f"{cur} {w}"
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def load_font(path: str, size: int, variation: str | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(path, size)
    if variation:
        try:
            f.set_variation_by_name(variation)
        except Exception:
            pass
    return f


def build_image():
    im = Image.open(BASE_FRAME).convert("RGB")
    draw = ImageDraw.Draw(im)

    # 1. Cleanly erase original English text blocks (keep top/bottom brush strokes and autosave icon!)
    draw.rectangle([190, 190, 1740, 575], fill=(255, 255, 255))
    draw.rectangle([688, 868, 1340, 940], fill=(255, 255, 255))

    # 2. Load Turkish-capable condensed fonts matching Riders Republic style
    f_title = load_font(FONT_PATH, 38, "Bold SemiCondensed")
    f_body = load_font(FONT_PATH, 24, "Regular SemiCondensed")
    f_save = load_font(FONT_REG, 24)
    f_badge = load_font(FONT_PATH, 21, "Bold")
    f_promo_t = load_font(FONT_PATH, 32, "Bold SemiCondensed")
    f_promo_s = load_font(FONT_REG, 20)

    x_left = 204
    max_w = 1512

    # 3. Title (original crimson/red accent)
    draw.text((x_left, 200), TITLE_TEXT, font=f_title, fill=(212, 58, 72))

    # 4. Paragraph 1 & 2
    y = 252
    for line in wrap_text(draw, PARA1, f_body, max_w):
        draw.text((x_left, y), line, font=f_body, fill=(38, 38, 38))
        y += 33

    y += 24
    for line in wrap_text(draw, PARA2, f_body, max_w):
        draw.text((x_left, y), line, font=f_body, fill=(38, 38, 38))
        y += 33

    # 5. Autosave text next to original floppy icon (x=628..675)
    draw.text((696, 872), AUTOSAVE_1, font=f_save, fill=(45, 45, 45))
    draw.text((696, 903), AUTOSAVE_2, font=f_save, fill=(45, 45, 45))

    # 6. Sleek Riders Republic-styled Turkish Patch promo card
    cx0, cy0, cx1, cy1 = 460, 675, 1460, 795
    draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=14, fill=(20, 26, 30))
    # Left turquoise accent bar matching top brush stroke
    draw.rounded_rectangle([cx0, cy0, cx0 + 12, cy1], radius=6, fill=(0, 196, 178))
    # Right yellow accent bar matching bottom brush stroke
    draw.rounded_rectangle([cx1 - 12, cy0, cx1, cy1], radius=6, fill=(242, 196, 48))

    # Small pill badge centered near top edge of card
    bw = int(draw.textlength(PROMO_BADGE, font=f_badge)) + 34
    bx0 = 960 - bw // 2
    draw.rounded_rectangle([bx0, cy0 - 15, bx0 + bw, cy0 + 17], radius=16, fill=(0, 196, 178))
    draw.text((960, cy0 + 1), PROMO_BADGE, font=f_badge, fill=(14, 20, 24), anchor="mm")

    draw.text((960, cy0 + 48), PROMO_TITLE, font=f_promo_t, fill=(255, 255, 255), anchor="mm")
    draw.text((960, cy0 + 88), PROMO_SUB, font=f_promo_s, fill=(185, 210, 208), anchor="mm")

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUT_PNG, format="PNG")
    print(f"Saved preview image -> {OUT_PNG}")


def encode_webm():
    # Match original: 1920x1080, 30fps, VP9 yuv420p bt709, 10.04s, original Opus 5.1 audio copied
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-framerate", "30", "-t", "10.04", "-i", str(OUT_PNG),
        "-i", str(ORIG_WEBM),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libvpx-vp9",
        "-pix_fmt", "yuv420p",
        "-b:v", "0", "-crf", "26",
        "-g", "60",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-row-mt", "1", "-cpu-used", "2",
        "-vf", "fade=t=in:st=0:d=0.4,fade=t=out:st=9.5:d=0.54",
        "-c:a", "copy",
        "-shortest",
        str(OUT_WEBM),
    ]
    print("Encoding VP9 WebM with original Opus 5.1 audio...")
    subprocess.run(cmd, check=True)
    print(f"Encoded -> {OUT_WEBM} ({OUT_WEBM.stat().st_size:,} bytes)")


if __name__ == "__main__":
    import sys
    build_image()
    if "--encode" in sys.argv:
        encode_webm()
    if "--install" in sys.argv:
        encode_webm()
        GAME_WEBM.write_bytes(OUT_WEBM.read_bytes())
        print(f"Installed -> {GAME_WEBM}")
