import json, os, re, sys, urllib.request
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

CHANNEL = "svitlobot_group2pk"
KYIV = ZoneInfo("Europe/Kyiv")
MONTHS = "січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня".split()
RANGE = re.compile(r"(\d\d):(\d\d)\s*-\s*(\d\d):(\d\d)")
DAY = re.compile(r"(\d{1,2}) (" + "|".join(MONTHS) + ")")

def minutes(text):
    out = set()
    for a, b, c, d in RANGE.findall(text):
        s, e = int(a) * 60 + int(b), int(c) * 60 + int(d)
        out |= set(range(s, e if e > s else 1440))
    return out

def ranges(mins):
    out = []
    for m in sorted(mins):
        if out and out[-1][1] == m: out[-1][1] = m + 1
        else: out.append([m, m + 1])
    return out

def day_of(match, posted):
    d, month = int(match[1]), MONTHS.index(match[2]) + 1
    year = posted.year + (posted.month == 12 and month == 1) - (posted.month == 1 and month == 12)
    return date(year, month, d).isoformat()

def apply(state, text, posted):
    days = state["days"]
    text = text.replace("\xa0", " ")
    if "Екстрені відключення" in text:
        state["emergency"] = "скасован" not in text.lower()
    status = re.search(r"Світло (зникло|з.явилося)", text)
    if status:
        state["actual"] = {"on": status[1] != "зникло", "at": posted.isoformat()}
    if "Розклад" in text:
        head = re.search(r"(\d\d)\.(\d\d)\.(\d{4})", text)
        if head:
            key = f"{head[3]}-{head[2]}-{head[1]}"
            days[key] = ranges(minutes("\n".join(l for l in text.split("\n") if "❌" in l)))
    elif "Змінився графік" in text:
        head = DAY.search(text)
        if head and (key := day_of(head, posted)) in days:
            cur = {m for s, e in days[key] for m in range(s, e)}
            for line in text.split("\n"):
                if "Додали" in line: cur |= minutes(line)
                if "Скасували" in line: cur -= minutes(line)
            days[key] = ranges(cur)
    elif "Графік відключень на" in text:
        for part in text.split("Графік відключень на")[1:]:
            head = DAY.search(part.split("\n")[0])
            if head:
                days[day_of(head, posted)] = ranges(minutes(part))

def messages():
    from bs4 import BeautifulSoup
    req = urllib.request.Request(f"https://t.me/s/{CHANNEL}", headers={"User-Agent": "Mozilla/5.0"})
    soup = BeautifulSoup(urllib.request.urlopen(req, timeout=30).read(), "html.parser")
    for msg in soup.select(".tgme_widget_message_wrap"):
        body = msg.select_one(".tgme_widget_message_text.js-message_text")
        time = msg.select_one(".tgme_widget_message_date time")
        if body and time:
            for br in body.find_all("br"): br.replace_with("\n")
            yield body.get_text(), datetime.fromisoformat(time["datetime"]).astimezone(KYIV)

def main():
    state = {"days": {}, "emergency": False, "actual": None}
    try:
        url = os.environ["SITE_URL"].rstrip("/") + "/data.json"
        state.update(json.load(urllib.request.urlopen(url, timeout=30)))
    except Exception as err:
        print("Старых данных нет:", err)
    found = list(messages())
    if not found:
        sys.exit("Сообщения не найдены: проверьте канал")
    for text, posted in found:
        apply(state, text, posted)
    old = (datetime.now(KYIV).date() - timedelta(days=1)).isoformat()
    state["days"] = {k: v for k, v in state["days"].items() if k >= old}
    state["updated"] = datetime.now(KYIV).isoformat()
    os.makedirs("public", exist_ok=True)
    with open("public/data.json", "w") as f:
        json.dump(state, f)
    print(state["days"])

if __name__ == "__main__":
    main()
