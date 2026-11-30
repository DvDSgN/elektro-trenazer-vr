"""Diagnostika EduPage: vypíše všetko, čo sa načíta, a či to filter pustil.

Spustenie:  python debug_edupage.py            (všetko)
            python debug_edupage.py pohovor    (iba záznamy obsahujúce slovo)
Výsledok je aj v súbore debug_edupage.txt. Heslo sa nevypisuje.
"""
import datetime as dt
import sys
from pathlib import Path

import analyze
import fetch_data as f

cfg = f.load_config()
ed = cfg["edupage"]
word = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
out = []

from edupage_api import Edupage

ep = Edupage()
ep.login(ed["username"], ed["password"], ed["subdomain"])
today = dt.date.today()
events = {}
for n in ep.get_notifications():
    events[getattr(n, "event_id", id(n))] = ("aktuálne", n)
try:
    for n in (getattr(ep, 'get_notification_history', None) or ep.get_notifications_history)(today - dt.timedelta(days=int(ed.get("history_days", 14)))):
        events.setdefault(getattr(n, "event_id", id(n)), ("história", n))
except Exception as e:
    out.append(f"!! História zlyhala: {type(e).__name__}: {e}")

out.append(f"Celkom načítaných záznamov: {len(events)}")
rows, notifs = [], []
for src, n in sorted(events.values(), key=lambda x: str(getattr(x[1], "timestamp", "")), reverse=True):
    item = f._notification(n)
    et = getattr(getattr(n, "event_type", None), "name", "?")
    rows.append((src, et, item, n))
    if item:
        notifs.append(item)

data = {"notifications": notifs, "mail": [], "calendar": [], "homework": [], "accounts": [],
        "timetable": {"today": [], "tomorrow": []}}
try:
    from fetch_data import _timetable
    data["timetable"]["today"] = _timetable(ep, today)
except Exception:
    pass
analyze.heuristic(data, cfg)

for src, et, item, n in rows:
    ts = str(getattr(n, "timestamp", ""))[:16]
    if item is None:
        line = f"[{src}] {ts} {et:<22} PRESKOČENÉ (technický/zmazaný záznam)"
    else:
        line = (f"[{src}] {ts} {et:<22} {'ZOBRAZENÉ' if item.get('relevant') else 'skryté   '} "
                f"komu={item['recipient'][:20]!r} | {item['text'][:110]}")
    if not word or word in line.lower():
        out.append(line)

text = "\n".join(out)
Path(__file__).with_name("debug_edupage.txt").write_text(text, encoding="utf-8")
print(text)
print("\nUložené aj do debug_edupage.txt")
