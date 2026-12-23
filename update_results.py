import json
import re
import warnings
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
import pymupdf
import requests
from bs4 import BeautifulSoup
from urllib3.exceptions import InsecureRequestWarning

warnings.simplefilter("ignore", InsecureRequestWarning)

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
    "https://www.nagalandlotteries.net/old-result/",
    "https://dearlottery.in/old-lottery-sambad",
    "https://dearresult.in/",
    "https://lotterysambadresult.in/",
]

PREFIX_MAP = {
    "pm1": ("mn", "md", "1pm", "1-pm", "morning"),
    "pm6": ("dn", "dd", "6pm", "6-pm", "evening", "day"),
    "pm8": ("en", "ed", "8pm", "8-pm", "night"),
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
    tokens = (
        dt.strftime("%d%m%y"),
        dt.strftime("%d-%m-%Y"),
        dt.strftime("%d.%m.%Y"),
        dt.strftime("%d.%m.%y"),
    )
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
            print(f"[portal] {portal} -> ERR {e}")
    return list(dict.fromkeys(found))


def download_pdf(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, verify=False)
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            return r.content
    except Exception:
        pass
    return None


def pdf_matches_date(pdf_bytes, dt, url=""):
    targets = {
        dt.strftime("%d.%m.%Y"),
        dt.strftime("%d-%m-%Y"),
        dt.strftime("%d/%m/%Y"),
        dt.strftime("%d%m%y"),
    }
    url_low = (url or "").lower()
    if any(t in url_low for t in targets):
        return True

    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        text = doc.load_page(0).get_text("text") or ""
        doc.close()
        compact = re.sub(r"\s+", "", text)
        if any(t in text or t in compact for t in targets):
            return True
        if len(compact) < 40:
            return True
        return False
    except Exception:
        return False


def pdf_bytes_to_jpg(pdf_bytes, out_path):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = doc.load_page(0)
        pix = page.get_pixmap(dpi=150)
        pix.save(out_path)
        return True
    except Exception as e:
        print(f"[render] Failed {out_path}: {e}")
        return False
    finally:
        doc.close()


def try_fetch_for_date(key, dt, extra_links, strict_date=True):
    urls = list(build_candidates(dt)[key])
    for link in extra_links:
        low = link.lower()
        if any(p in low for p in PREFIX_MAP[key]) and link not in urls:
            urls.insert(0, link)

    for url in urls:
        pdf_bytes = download_pdf(url)
        if not pdf_bytes:
            continue
        if strict_date and not pdf_matches_date(pdf_bytes, dt, url):
            print(f"  -> Date mismatch inside PDF: {url}")
            continue
        return pdf_bytes, url
    return None, None


def main():
    try:
        with open("results.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

    data["date"] = now_ist.strftime("%d %b %Y")
    data["updatedAt"] = now_ist.strftime("%d-%m-%Y %I:%M %p IST")

    today_links = fetch_pdf_links(now_ist)
    yest_links = []
    yest_str = yest_ist.strftime("%d-%m-%Y")

    for key in ["pm1", "pm6", "pm8"]:
        pdf_bytes, hit_url = try_fetch_for_date(key, now_ist, today_links, strict_date=True)
        if pdf_bytes:
            out_img = f"{key}.jpg"
            if pdf_bytes_to_jpg(pdf_bytes, out_img):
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
            data[key]["isToday"] = True
            print(f"[{key}] Already has today's sheet.")
            continue

        if not yest_links:
            yest_links = fetch_pdf_links(yest_ist)
        y_bytes, y_url = try_fetch_for_date(key, yest_ist, yest_links, strict_date=False)
        if y_bytes:
            out_img = f"{key}.jpg"
            if pdf_bytes_to_jpg(y_bytes, out_img):
                data[key] = {
                    "date": yest_str,
                    "isToday": False,
                    "image": out_img,
                    "updatedAt": int(now_ist.timestamp()),
                }
                print(f"[{key}] Fallback to yesterday ({yest_str}): {y_url}")
                continue

        print(f"[{key}] No PDF for {today_str} or {yest_str}; keeping existing.")
        data[key] = {
            "date": existing.get("date", today_str),
            "isToday": False,
            "image": existing.get("image", ""),
            "updatedAt": existing.get("updatedAt", 0),
        }

    for k in ["pm1", "pm6", "pm8"]:
        entry = data.get(k, {})
        print(f"SUMMARY {k}: date={entry.get('date')} isToday={entry.get('isToday')} image={entry.get('image')}")

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()
