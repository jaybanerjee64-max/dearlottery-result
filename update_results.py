import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
import fitz  # PyMuPDF
import requests
from bs4 import BeautifulSoup

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%d-%m-%Y")
ddmmyy = now_ist.strftime("%d%m%y")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
}

def pdf_bytes_to_jpg(pdf_bytes, out_path):
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(0)
    pix = page.get_pixmap(dpi=150)
    pix.save(out_path)
    doc.close()

def fetch_pdf_links(page_url):
    links = []
    try:
        r = requests.get(page_url, headers=HEADERS, timeout=20, verify=False)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if ".pdf" in href.lower():
                    links.append((urljoin(page_url, href), a.get_text(" ", strip=True).lower()))
    except Exception as e:
        print(f"Page fetch warning ({page_url}): {e}")
    return links

def try_download_pdf(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=25, verify=False)
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            return r.content
    except Exception as e:
        print(f"PDF fetch warning ({url}): {e}")
    return None

def main():
    try:
        with open("results.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

    data["updatedAt"] = now_ist.strftime("%d-%m-%Y %I:%M %p IST")

    # Collect PDF links from official portals
    all_links = []
    for portal in [
        "http://www.nagalandlotteries.com/",
        "http://www.nagalandlotteries.com/todays.php",
        "https://www.dearlotteries.com/",
        "https://sikkimlotteries.com/"
    ]:
        all_links.extend(fetch_pdf_links(portal))

    print(f"Found {len(all_links)} PDF links across official portals.")

    # Direct official filename patterns + scraped link matching
    patterns = {
        "pm1": {
            "direct": [
                f"http://www.nagalandlotteries.com/todays/MD{ddmmyy}.PDF",
                f"http://www.nagalandlotteries.com/todays/MN{ddmmyy}.PDF",
            ],
            "keys": ["1pm", "1 pm", "1:00", "morning", "md", "mn"]
        },
        "pm6": {
            "direct": [
                f"http://www.nagalandlotteries.com/todays/DD{ddmmyy}.PDF",
                f"http://www.nagalandlotteries.com/todays/DN{ddmmyy}.PDF",
            ],
            "keys": ["6pm", "6 pm", "6:00", "evening", "day", "dd", "dn"]
        },
        "pm8": {
            "direct": [
                f"http://www.nagalandlotteries.com/todays/ED{ddmmyy}.PDF",
                f"http://www.nagalandlotteries.com/todays/EN{ddmmyy}.PDF",
                f"http://www.nagalandlotteries.com/todays/ND{ddmmyy}.PDF",
            ],
            "keys": ["8pm", "8 pm", "8:00", "night", "ed", "en", "nd"]
        }
    }

    for key in ["pm1", "pm6", "pm8"]:
        pdf_bytes = None

        # 1. Try scraped links matching this draw
        for url, label in all_links:
            combined = (url + " " + label).lower()
            if any(k in combined for k in patterns[key]["keys"]):
                pdf_bytes = try_download_pdf(url)
                if pdf_bytes:
                    print(f"[{key}] Downloaded from link: {url}")
                    break

        # 2. Fallback to direct official filename URLs
        if not pdf_bytes:
            for url in patterns[key]["direct"]:
                pdf_bytes = try_download_pdf(url)
                if pdf_bytes:
                    print(f"[{key}] Downloaded from direct URL: {url}")
                    break

        if pdf_bytes:
            out_img = f"{key}.jpg"
            pdf_bytes_to_jpg(pdf_bytes, out_img)
            data[key] = {
                "date": today_str,
                "image": out_img,
                "updatedAt": int(now_ist.timestamp())
            }
            print(f"[{key}] Saved {out_img}")
        else:
            print(f"[{key}] No PDF found yet.")
            if key not in data:
                data[key] = {"date": today_str, "image": "", "updatedAt": 0}

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

if __name__ == "__main__":
    main()
