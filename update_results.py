import json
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
    "http://www.nagalandlotteries.com/",
    "https://www.nagalandlotteries.com/",
    "http://www.nagalandlotteries.com/todays.php",
]

PREFIX_MAP = {
    "pm1": ("mn", "md"),
    "pm6": ("dn", "dd"),
    "pm8": ("en", "ed"),
}


def build_candidates(dt):
    d = dt.strftime("%d%m%y")
    d2 = dt.strftime("%d-%m-%Y")
    return {
        "pm1": [
            f"https://www.nagalandlotteries.com/old_results/MN{d}.PDF",
            f"http://www.nagalandlotteries.com/old_results/MN{d}.PDF",
            f"https://www.nagalandlotteries.com/todays/MN{d}.PDF",
            f"https://www.nagalandlotteries.com/old_results/MD{d}.PDF",
            f"https://dearlottery.com.co/results/1pm-{d2}.official.pdf",
        ],
        "pm6": [
            f"https://www.nagalandlotteries.com/old_results/DN{d}.PDF",
            f"http://www.nagalandlotteries.com/old_results/DN{d}.PDF",
            f"https://www.nagalandlotteries.com/todays/DN{d}.PDF",
            f"https://www.nagalandlotteries.com/old_results/DD{d}.PDF",
            f"https://dearlottery.com.co/results/6pm-{d2}.official.pdf",
        ],
        "pm8": [
            f"https://www.nagalandlotteries.com/old_results/EN{d}.PDF",
            f"http://www.nagalandlotteries.com/old_results/EN{d}.PDF",
            f"https://www.nagalandlotteries.com/todays/EN{d}.PDF",
            f"https://www.nagalandlotteries.com/old_results/ED{d}.PDF",
            f"https://dearlottery.com.co/results/8pm-{d2}.official.pdf",
        ],
    }


def fetch_dated_pdf_links(d_str):
    found = []
    for portal in PORTALS:
        try:
            r = requests.get(portal, headers=HEADERS, timeout=15, verify=False)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                full = urljoin(portal, a["href"].strip())
                fname = full.rsplit("/", 1)[-1].lower()
                if (
                    fname.endswith(".pdf")
                    and d_str in fname
                    and "rules" not in fname
                    and "regulation" not in fname
                ):
                    found.append(full)
        except Exception as e:
            print(f"Portal check warning ({portal}): {e}")
    return list(dict.fromkeys(found))


def download_pdf(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, verify=False)
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            return r.content
        print(f"  -> {r.status_code} ({url})")
    except Exception as e:
        print(f"  -> Error ({url}): {e}")
    return None


def pdf_bytes_to_jpg(pdf_bytes, out_path):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(0)
    pix = page.get_pixmap(dpi=150)
    pix.save(out_path)
    doc.close()


def try_fetch_for_date(key, dt, extra_links):
    d = dt.strftime("%d%m%y")
    urls = list(build_candidates(dt)[key])
    for link in extra_links:
        fname = link.rsplit("/", 1)[-1].lower()
        if any(f"{p}{d}" in fname for p in PREFIX_MAP[key]) and link not in urls:
            urls.append(link)

    for url in urls:
        pdf_bytes = download_pdf(url)
        if pdf_bytes:
            return pdf_bytes, url
    return None, None


def main():
    try:
        with open("results.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

    data["updatedAt"] = now_ist.strftime("%d-%m-%Y %I:%M %p IST")

    today_d = now_ist.strftime("%d%m%y")
    yest_d = yest_ist.strftime("%d%m%y")
    yest_str = yest_ist.strftime("%d-%m-%Y")

    today_links = fetch_dated_pdf_links(today_d)
    yest_links = []

    print(f"Today dated PDF links found: {len(today_links)}")

    for key in ["pm1", "pm6", "pm8"]:
        print(f"\nChecking {key} for today ({today_str})...")
        pdf_bytes, hit_url = try_fetch_for_date(key, now_ist, today_links)

        if pdf_bytes:
            out_img = f"{key}.jpg"
            pdf_bytes_to_jpg(pdf_bytes, out_img)
            data[key] = {
                "date": today_str,
                "image": out_img,
                "updatedAt": int(now_ist.timestamp()),
            }
            print(f"[{key}] UPDATED today ({today_str}) from {hit_url}")
            continue

        # Keep whatever valid sheet is already saved instead of wiping it
        existing = data.get(key, {})
        if existing.get("image"):
            print(f"[{key}] Today's PDF not live yet; keeping saved {existing.get('date')} sheet.")
            continue

        # If image was wiped out earlier, restore yesterday's valid draw PDF
        if not yest_links:
            yest_links = fetch_dated_pdf_links(yest_d)
        print(f"[{key}] Image empty; trying yesterday ({yest_str})...")
        y_bytes, y_url = try_fetch_for_date(key, yest_ist, yest_links)
        if y_bytes:
            out_img = f"{key}.jpg"
            pdf_bytes_to_jpg(y_bytes, out_img)
            data[key] = {
                "date": yest_str,
                "image": out_img,
                "updatedAt": int(now_ist.timestamp()),
            }
            print(f"[{key}] RESTORED yesterday ({yest_str}) from {y_url}")
        else:
            print(f"[{key}] No valid PDF found for today or yesterday.")
            data[key] = {"date": today_str, "image": "", "updatedAt": 0}

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()
