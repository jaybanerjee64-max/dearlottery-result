import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
import pymupdf
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
yest_ist = now_ist - timedelta(days=1)
today_str = now_ist.strftime("%d-%m-%Y")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

PORTALS = [
    "https://www.nagalandlotteries.com/",
    "http://www.nagalandlotteries.com/",
    "https://www.nagalandlotteries.com/old_results.php",
    "http://www.nagalandlotteries.com/todays.php",
    "https://lotterysambadresult.in/",
    "https://dearlottery.in/result-today-1pm",
]

PREFIX_MAP = {
    "pm1": ("mn", "md", "1pm", "morning"),
    "pm6": ("dn", "dd", "6pm", "evening", "day"),
    "pm8": ("en", "ed", "8pm", "night"),
}


def build_candidates(dt):
    d = dt.strftime("%d%m%y")
    d_dash = dt.strftime("%d-%m-%Y")
    d_dot = dt.strftime("%d.%m.%Y")
    bases = [
        "https://www.nagalandlotteries.com/old_results",
        "http://www.nagalandlotteries.com/old_results",
        "https://www.nagalandlotteries.com/todays",
        "http://www.nagalandlotteries.com/todays",
    ]
    codes = {
        "pm1": ["MN", "MD"],
        "pm6": ["DN", "DD"],
        "pm8": ["EN", "ED"],
    }
    out = {"pm1": [], "pm6": [], "pm8": []}
    for key, prefs in codes.items():
        for b in bases:
            for p in prefs:
                out[key].append(f"{b}/{p}{d}.PDF")
                out[key].append(f"{b}/{p}{d}.pdf")
        slot = {"pm1": "1pm", "pm6": "6pm", "pm8": "8pm"}[key]
        out[key].extend([
            f"https://dearlottery.com.co/results/{slot}-{d_dash}.official.pdf",
            f"https://dearlottery.com.co/results/{slot}-{d_dot}.official.pdf",
        ])
    return out


def fetch_pdf_links(dt):
    d = dt.strftime("%d%m%y")
    d_dash = dt.strftime("%d-%m-%Y")
    d_dot = dt.strftime("%d.%m.%Y")
    tokens = (d, d_dash, d_dot)
    found = []

    for portal in PORTALS:
        try:
            r = requests.get(portal, headers=HEADERS, timeout=15, verify=False)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                full = urljoin(portal, a["href"].strip())
                low = full.lower()
                if ".pdf" not in low:
                    continue
                if any(bad in low for bad in ("rules", "regulation", "gazette-act")):
                    continue
                if any(t in low for t in tokens):
                    found.append(full)
        except Exception as e:
            print(f"Portal check warning ({portal}): {e}")
    return list(dict.fromkeys(found))


def download_pdf(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, verify=False)
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            return r.content
    except Exception as e:
        print(f"  -> Error ({url}): {e}")
    return None


def pdf_matches_date(pdf_bytes, dt):
    targets = {
        dt.strftime("%d.%m.%Y"),
        dt.strftime("%d-%m-%Y"),
        dt.strftime("%d/%m/%Y"),
        dt.strftime("%d%m%y"),
    }
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        text = doc.load_page(0).get_text("text") or ""
        doc.close()
        compact = re.sub(r"\s+", "", text)
        return any(t in text or t in compact for t in targets)
    except Exception:
        return False


def pdf_bytes_to_jpg(pdf_bytes, out_path):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(0)
    pix = page.get_pixmap(dpi=150)
    pix.save(out_path)
    doc.close()


def try_fetch_for_date(key, dt, extra_links, strict_date=True):
    d = dt.strftime("%d%m%y")
    urls = list(build_candidates(dt)[key])
    for link in extra_links:
        low = link.lower()
        if any(p in low for p in PREFIX_MAP[key]) and link not in urls:
            urls.insert(0, link)

    for url in urls:
        pdf_bytes = download_pdf(url)
        if not pdf_bytes:
            continue
        if strict_date and not pdf_matches_date(pdf_bytes, dt):
            print(f"  -> Skipped (date mismatch inside PDF): {url}")
            continue
        return pdf_bytes, url
    return None, None


def main():
    try:
        with open("results.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

    data["updatedAt"] = now_ist.strftime("%d-%m-%Y %I:%M %p IST")

    today_links = fetch_pdf_links(now_ist)
    yest_links = []
    yest_str = yest_ist.strftime("%d-%m-%Y")

    for key in ["pm1", "pm6", "pm8"]:
        pdf_bytes, hit_url = try_fetch_for_date(key, now_ist, today_links, strict_date=True)
        if pdf_bytes:
            out_img = f"{key}.jpg"
            pdf_bytes_to_jpg(pdf_bytes, out_img)
            data[key] = {
                "date": today_str,
                "isToday": True,
                "image": out_img,
                "updatedAt": int(now_ist.timestamp()),
            }
            print(f"[{key}] TODAY ({today_str}) OK: {hit_url}")
            continue

        existing = data.get(key, {})
        if existing.get("date") == today_str and existing.get("image"):
            print(f"[{key}] Already has today's sheet.")
            continue

        if not yest_links:
            yest_links = fetch_pdf_links(yest_ist)
        y_bytes, y_url = try_fetch_for_date(key, yest_ist, yest_links, strict_date=False)
        if y_bytes:
            out_img = f"{key}.jpg"
            pdf_bytes_to_jpg(y_bytes, out_img)
            data[key] = {
                "date": yest_str,
                "isToday": False,
                "image": out_img,
                "updatedAt": int(now_ist.timestamp()),
            }
            print(f"[{key}] Fallback to yesterday ({yest_str}): {y_url}")
        else:
            data[key] = {
                "date": today_str,
                "isToday": False,
                "image": existing.get("image", ""),
                "updatedAt": existing.get("updatedAt", 0),
            }

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()
