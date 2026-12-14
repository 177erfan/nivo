import re, io, json, html, subprocess, sys, urllib.request
from PIL import Image

ROWS = [505, 574, 653, 733, 810, 891, 969, 1054, 1116]  # 995, 999, lux, 500, 250, 100, 50, two small bars

def ocr(img, box):
    c = img.crop(box).convert("L")
    c = c.resize((c.width * 3, c.height * 3), Image.LANCZOS)
    b = io.BytesIO(); c.save(b, "PNG")
    return subprocess.run(["tesseract", "-", "-", "--psm", "7", "-c", "tessedit_char_whitelist=0123456789,:/"],
                          input=b.getvalue(), capture_output=True).stdout.decode().strip()

def price(img, x0, x1, y):
    t = ocr(img, (x0, y - 20, x1, y + 20))
    if not re.fullmatch(r"\d{1,3},\d{3}", t):
        raise ValueError(f"unreadable cell: {t!r}")
    return int(t.replace(",", ""))

def parse(img):
    img = img.convert("RGB")
    img = img.resize((684, round(img.height * 684 / img.width)), Image.LANCZOS)
    if abs(img.height - 1280) > 40:
        raise ValueError("different layout")
    date = ocr(img, (65, 352, 250, 390)); time = ocr(img, (475, 352, 585, 390))
    if not re.fullmatch(r"14\d\d/\d\d/\d\d", date):
        raise ValueError(f"unreadable date: {date!r}")
    rows = [(price(img, 185, 355, y), price(img, 18, 165, y)) for y in ROWS]  # (customer, buy)
    small = sorted(rows[7:])  # 20g is always the cheaper one
    keys = ["s995", "s999", "lux", "b500", "b250", "b100", "b50", "b20", "b30"]
    grams = {"b500": 500, "b250": 250, "b100": 100, "b50": 50, "b30": 30, "b20": 20}
    data = dict(zip(keys, rows[:7] + small))
    ref = data["lux"][0]
    for k, (sell, buy) in data.items():
        per = sell * 1000 / grams[k] if k in grams else sell
        if not (buy < sell and 0.8 < per / ref < 1.25):
            raise ValueError(f"suspicious price for {k}: {sell} / {buy}")
    values = {}
    for k, (sell, buy) in data.items():
        unit = 1000 if k in grams else 1
        values[k + "sell"] = sell * unit + 7000 * grams.get(k, 1)
        values[k + "buy"] = buy * unit
    return date, time, values

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()

def main():
    page = get("https://t.me/s/tghsilver").decode()
    photos = re.findall(r"tgme_widget_message_photo_wrap[^>]*?background-image:url\('([^']+)'\)", page)
    found = None
    missed = False
    for url in reversed(photos):
        try:
            img = Image.open(io.BytesIO(get(url))).convert("RGB")
            found = parse(img)
            break
        except Exception as e:
            print("skipped:", e)
            r, g, b = img.getpixel((5, 5)) if "img" in locals() else (0, 0, 0)
            if b > r + 30 and 1.75 < img.height / img.width < 2:
                missed = True  # looks like a newer price table we could not read
    if not found:
        sys.exit("no readable price table; data.json not changed")
    date, time, values = found
    text = html.unescape(re.sub(r"<[^>]+>", " ", page.replace("<br/>", "\n")))
    text = text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    for key, pat in {"ons": r"انس\s*:?\s*(\d+(?:\.\d+)?)", "teh": r"دلار\s*تهران\D{0,15}(\d{5,7})",
                     "msh": r"دلار\s*مشهد\D{0,15}(\d{5,7})"}.items():
        m = re.findall(pat, text)
        values[key] = m[-1] if m else "-"
    note = f"قیمت TGH: {date} ساعت {time} | کانال دوم هنوز وصل نیست"
    if missed:
        note = "⚠️ جدول جدیدتر خونده نشد، این قیمت‌ها قدیمی‌ان | " + note
    json.dump({"sample": False, "note": note, "values": values}, open("data.json", "w"), ensure_ascii=False)
    print(note)

if __name__ == "__main__":
    main()
