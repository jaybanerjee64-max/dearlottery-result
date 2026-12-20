import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%d-%m-%Y")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
}

# Dedicated draw pages so 1 PM, 6 PM, and 8 PM never mix up
DRAW_PAGES = {
    "pm1": [
        "https://lotterysambadresult.in/1pm-result/",
        "https://lotterysambadresult.in/"
    ],
    "pm6": [
        "https://lotterysambadresult.in/6pm-result/",
        "https://lotterysambadresult.in/"
    ],
    "pm8": [
        "https://lotterysambadresult.in/8pm-result/",
        "https://lotterysambadresult.in/"
    ]
}

KEYWORDS = {
    "pm1": ["1pm", "1-pm", "morning", "13-00", "md"],
    "pm6": ["6pm", "6-pm", "evening", "18-00", "ed"],
    "pm8": ["8pm", "8-pm", "night", "20-00", "nd"]
}

def find_sheet_image(urls, key):
    for url in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            candidates = []
            for img in soup.find_all("img"):
                src = img.get("data-src") or img.get("data-lazy-src") or img.get("src") or ""
                alt = (img.get("alt") or "").lower()
                if not src or src.startswith("data:"):
                    continue
                full_url = urljoin(url, src)
                low = (full_url + " " + alt).lower()
                if any(bad in low for bad in ["logo", "icon", "avatar", "banner", "ad", "whatsapp", "telegram"]):
                    continue
                if any(k in low for k in KEYWORDS[key]):
                    candidates.insert(0, full_url)
                elif any(ext in low for ext in [".jpg", ".jpeg", ".png", ".webp"]):
                    candidates.append(full_url)

            for img_url in candidates:
                r = requests.get(img_url, headers=HEADERS, timeout=20)
                # Official result sheets are always larger than 35 KB
                if r.status_code == 200 and len(r.content) > 35000:
                    return r.content
        except Exception as e:
            print(f"Warning for {key} on {url}: {e}")
    return None

def main():
    try:
        with open("results.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

    data["updatedAt"] = now_ist.strftime("%d-%m-%Y %I:%M %p IST")

    for key in ["pm1", "pm6", "pm8"]:
        img_bytes = find_sheet_image(DRAW_PAGES[key], key)
        if img_bytes:
            filename = f"{key}.jpg"
            with open(filename, "wb") as f:
                f.write(img_bytes)
            data[key] = {
                "date": today_str,
                "image": filename,
                "updatedAt": int(now_ist.timestamp())
            }
            print(f"Updated {filename} ({len(img_bytes)} bytes)")
        elif key not in data:
            data[key] = {"date": today_str, "image": "", "updatedAt": 0}

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

if __name__ == "__main__":
    main()
