import json
from datetime import datetime, timedelta, timezone
import pymupdf
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%d-%m-%Y")
ddmmyy = now_ist.strftime("%d%m%y")
dd_mm_yyyy = now_ist.strftime("%d-%m-%Y")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
}

# Verified official PDF URL patterns for 1 PM, 6 PM, and 8 PM
PDF_CANDIDATES = {
    "pm1": [
        f"https://www.nagalandlotteries.com/old_results/MN{ddmmyy}.PDF",
        f"http://www.nagalandlotteries.com/old_results/MN{ddmmyy}.PDF",
        f"https://www.nagalandlotteries.com/todays/MN{ddmmyy}.PDF",
        f"https://www.nagalandlotteries.com/old_results/MD{ddmmyy}.PDF",
        f"https://dearlottery.com.co/results/1pm-{dd_mm_yyyy}.official.pdf",
    ],
    "pm6": [
        f"https://www.nagalandlotteries.com/old_results/DN{ddmmyy}.PDF",
        f"http://www.nagalandlotteries.com/old_results/DN{ddmmyy}.PDF",
        f"https://www.nagalandlotteries.com/todays/DN{ddmmyy}.PDF",
        f"https://www.nagalandlotteries.com/old_results/DD{ddmmyy}.PDF",
        f"https://dearlottery.com.co/results/6pm-{dd_mm_yyyy}.official.pdf",
    ],
    "pm8": [
        f"https://www.nagalandlotteries.com/old_results/EN{ddmmyy}.PDF",
        f"http://www.nagalandlotteries.com/old_results/EN{ddmmyy}.PDF",
        f"https://www.nagalandlotteries.com/todays/EN{ddmmyy}.PDF",
        f"https://www.nagalandlotteries.com/old_results/ED{ddmmyy}.PDF",
        f"https://dearlottery.com.co/results/8pm-{dd_mm_yyyy}.official.pdf",
    ]
}

def pdf_bytes_to_jpg(pdf_bytes, out_path):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(0)
    pix = page.get_pixmap(dpi=150)
    pix.save(out_path)
    doc.close()

def download_pdf(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, verify=False)
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            return r.content
        print(f"  -> {r.status_code} ({url})")
    except Exception as e:
        print(f"  -> Error ({url}): {e}")
    return None

def main():
    try:
        with open("results.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

    data["updatedAt"] = now_ist.strftime("%d-%m-%Y %I:%M %p IST")

    for key, urls in PDF_CANDIDATES.items():
        print(f"Checking {key} for {today_str}...")
        pdf_bytes = None
        for url in urls:
            pdf_bytes = download_pdf(url)
            if pdf_bytes:
                print(f"[{key}] SUCCESS: {url}")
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
            print(f"[{key}] Not published yet.")
            # Clear stale/wrong pm8 rules file if no valid draw PDF exists yet
            if key not in data or data[key].get("date") != today_str:
                data[key] = {"date": today_str, "image": "", "updatedAt": 0}

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

if __name__ == "__main__":
    main()
