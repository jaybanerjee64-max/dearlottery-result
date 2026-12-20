import json
import re
from datetime import datetime, timedelta, timezone
import requests
from bs4 import BeautifulSoup

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
}

def load_existing():
    try:
        with open("results.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {
            "updatedAt": now_ist.strftime("%d-%m-%Y %I:%M %p IST"),
            "pm1": {"drawName": "1:00 PM Morning", "date": "", "firstPrize": "Pending", "secondPrize": [], "thirdPrize": [], "fourthPrize": [], "fifthPrize": []},
            "pm6": {"drawName": "6:00 PM Evening", "date": "", "firstPrize": "Pending", "secondPrize": [], "thirdPrize": [], "fourthPrize": [], "fifthPrize": []},
            "pm8": {"drawName": "8:00 PM Night", "date": "", "firstPrize": "Pending", "secondPrize": [], "thirdPrize": [], "fourthPrize": [], "fifthPrize": []}
        }

def extract_draw_numbers(text):
    first = re.search(r"\b\d{2}[A-Z]\s?\d{5}\b", text)
    five_digit = list(dict.fromkeys(re.findall(r"\b\d{5}\b", text)))
    four_digit = list(dict.fromkeys(re.findall(r"\b\d{4}\b", text)))
    return {
        "firstPrize": first.group(0) if first else None,
        "secondPrize": five_digit[:10],
        "thirdPrize": four_digit[:10],
        "fourthPrize": four_digit[10:20],
        "fifthPrize": four_digit[20:120]
    }

def main():
    data = load_existing()
    data["updatedAt"] = now_ist.strftime("%d-%m-%Y %I:%M %p IST")

    try:
        resp = requests.get("https://lotterysambadresult.in/", headers=HEADERS, timeout=20)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            full_text = soup.get_text(" ", strip=True)

            # Split text roughly by draw sections if present
            for key, marker in [("pm1", "1:00 PM"), ("pm6", "6:00 PM"), ("pm8", "8:00 PM")]:
                idx = full_text.find(marker)
                if idx != -1:
                    chunk = full_text[idx:idx + 3500]
                    parsed = extract_draw_numbers(chunk)
                    if parsed["firstPrize"]:
                        data[key]["firstPrize"] = parsed["firstPrize"]
                        data[key]["date"] = now_ist.strftime("%d-%m-%Y")
                        if parsed["secondPrize"]: data[key]["secondPrize"] = parsed["secondPrize"]
                        if parsed["thirdPrize"]: data[key]["thirdPrize"] = parsed["thirdPrize"]
                        if parsed["fourthPrize"]: data[key]["fourthPrize"] = parsed["fourthPrize"]
                        if parsed["fifthPrize"]: data[key]["fifthPrize"] = parsed["fifthPrize"]
    except Exception as e:
        print("Fetch warning:", e)

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

if __name__ == "__main__":
    main()
