"""Stiahne dáta z EduPage a Outlooku a uloží ich do data.json.

Každý zdroj je v samostatnom try/except: keď jeden zlyhá, ostatné sa
zobrazia a chyba sa ukáže v hornom pásiku dashboardu.
"""
import datetime as dt
import json
import sys
from pathlib import Path

BASE = Path(__file__).parent
DATA_FILE = BASE / "data.json"
CONFIG_FILE = BASE / "config.json"


def load_config():
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))   # znáša aj BOM z Poznámkového bloku
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"config.json má chybu v zápise na riadku {e.lineno}, stĺpci {e.colno}: {e.msg}.\n"
            "Skontroluj čiarky na koncoch riadkov (posledný riadok v bloku nemá mať čiarku) a uvodzovky.")


def _name(x):
    """Z objektu knižnice (Subject, Teacher, Classroom...) vytiahne názov."""
    if x is None:
        return ""
    if isinstance(x, str):
        return x
    if isinstance(x, (list, tuple)):
        return ", ".join(filter(None, (_name(i) for i in x)))
    for attr in ("name", "short", "title"):
        v = getattr(x, attr, None)
        if v:
            return str(v)
    return str(x)


def _hhmm(t):
    if t is None:
        return ""
    if hasattr(t, "strftime"):
        return t.strftime("%H:%M")
    return str(t)[:5]


def _iso(d):
    return d.isoformat(timespec="minutes") if hasattr(d, "isoformat") else (str(d) if d else "")


# ---------------------------------------------------------------- EduPage

SKIP_TYPES = {"H_CLEARCACHE", "H_CLEARDBI", "H_CLEARISICDATA", "H_CLEARPLANS", "H_USERPHOTO",
              "H_SETTINGS", "H_EDUSETTINGS", "H_IGROUPS", "H_PROCESSTYPES", "H_ATTENDANCE",
              "H_BEE", "H_DAILYPLAN", "H_TIMETABLE", "SETTINGS", "TWO_FACTOR_AUTHENTICATION"}
KIND_SK = {
    "MESSAGE": "Správa", "H_HOMEWORK": "Domáca úloha", "HOMEWORK": "Domáca úloha",
    "SUBSTITUTION": "Suplovanie", "H_SUBSTITUTION": "Suplovanie", "GRADE": "Známka",
    "H_GRADES": "Známky", "NEWS": "Oznam", "EVENT": "Udalosť", "SCHOOL_EVENT": "Školská udalosť",
    "EXCURSION": "Exkurzia", "CLASS_BOOK": "Triedna kniha", "POLL": "Anketa",
    "GENERIC_NOTIFICATION": "Oznámenie", "TEACHER_MEETING": "Porada", "CHANGE_ROOM": "Zmena učebne",
}


def _notification(n):
    """TimelineEvent -> čitateľný záznam (alebo None, ak je technický / zmazaný)."""
    if getattr(n, "is_removed", False):
        return None
    et = getattr(n, "event_type", None)
    et_name = getattr(et, "name", None) or str(et or "")
    if et_name in SKIP_TYPES:
        return None
    kind = KIND_SK.get(et_name, et_name.replace("_", " ").capitalize() if et_name else "Oznámenie")
    author = _name(getattr(n, "author", None))
    if author in ("*", "None"):
        author = ""
    text = " ".join(str(getattr(n, "text", "") or "").split())
    if not text:
        text = kind + (f" – {author}" if author else "")
    elif author:
        text = f"{text} ({author})" if len(text) < 200 else text
    recipient = _name(getattr(n, "recipient", None))
    return {"id": getattr(n, "event_id", None), "time": _iso(getattr(n, "timestamp", "")), "kind": kind,
            "author": author, "recipient": "" if recipient == "None" else recipient, "text": text[:600]}

def _timetable(ep, day):
    getter = getattr(ep, "get_my_timetable", None) or ep.get_timetable
    tt = getter(day)
    lessons = getattr(tt, "lessons", None) or []
    out = []
    for l in lessons:
        out.append({
            "from": _hhmm(getattr(l, "start_time", None) or getattr(l, "start_of_lesson", None)),
            "to": _hhmm(getattr(l, "end_time", None) or getattr(l, "end_of_lesson", None)),
            "period": getattr(l, "period", ""),
            "subject": _name(getattr(l, "subject", None)),
            "room": _name(getattr(l, "classrooms", None)),
            "klass": _name(getattr(l, "classes", None)),
            "note": "zrušené" if getattr(l, "is_cancelled", False) else "",
        })
    out.sort(key=lambda x: x["from"])
    return out


def fetch_edupage(cfg, result):
    from edupage_api import Edupage

    ep = Edupage()
    ep.login(cfg["username"], cfg["password"], cfg["subdomain"])
    today = dt.date.today()

    for key, day in (("today", today), ("tomorrow", today + dt.timedelta(days=1))):
        try:
            result["timetable"][key] = _timetable(ep, day)
        except Exception as e:
            result["errors"].append(f"EduPage rozvrh ({key}): {e}")

    try:
        events = {}
        for n in ep.get_notifications():
            events[getattr(n, "event_id", id(n))] = n
        days = int(cfg.get("history_days", 14))
        try:                                     # aj staršie správy a oznámenia
            for n in (getattr(ep, 'get_notification_history', None) or ep.get_notifications_history)(today - dt.timedelta(days=days)):
                events.setdefault(getattr(n, "event_id", id(n)), n)
        except Exception as e:
            result["info"].append(f"EduPage história sa nenačítala ({type(e).__name__}); zobrazené sú len najnovšie oznámenia.")
        ordered = sorted(events.values(), key=lambda n: str(getattr(n, "timestamp", "")), reverse=True)
        for n in ordered:
            item = _notification(n)
            if item:
                result["notifications"].append(item)
            if len(result["notifications"]) >= 80:
                break
    except Exception as e:
        result["errors"].append(f"EduPage notifikácie: {e}")

    if hasattr(ep, "get_homework"):
        try:
            for h in ep.get_homework():
                result["homework"].append({
                    "title": str(getattr(h, "title", None) or getattr(h, "name", None) or h)[:200],
                    "subject": _name(getattr(h, "subject", None)),
                    "due": _iso(getattr(h, "due_date", None) or getattr(h, "date", None)),
                })
        except Exception as e:
            result["errors"].append(f"EduPage úlohy: {e}")


# ---------------------------------------------------------------- Outlook
def _py_dt(x):
    return dt.datetime(x.year, x.month, x.day, x.hour, x.minute)


def _addr(m):
    """SMTP adresa odosielateľa (aj pre interných používateľov Exchange)."""
    try:
        if str(m.SenderEmailType) == "SMTP":
            return str(m.SenderEmailAddress).lower()
        u = m.Sender.GetExchangeUser()
        return str(u.PrimarySmtpAddress).lower() if u else ""
    except Exception:
        return ""


def _fetch_outlook(cfg, result):
    import win32com.client

    ns = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
    now = dt.datetime.now()
    days = int(cfg.get("calendar_days", 7))
    start = now.replace(hour=0, minute=0)
    end = start + dt.timedelta(days=days)
    since = now - dt.timedelta(days=int(cfg.get("mail_days", 14)))
    preview = cfg.get("mail_preview", True)
    stores_info = []

    # Prejdi VŠETKY účty (školský M365 nemusí byť predvolený)
    for store in ns.Stores:
        name = str(store.DisplayName)
        if "@" in name:
            result["accounts"].append(name)
        n_cal = n_mail = 0

        # --- kalendár
        try:
            items = store.GetDefaultFolder(9).Items
            items.IncludeRecurrences = True
            items.Sort("[Start]")
            found = []
            for fmt in ("%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M %p"):  # formát závisí od jazyka Windows
                flt = f"[Start] >= '{start.strftime(fmt)}' AND [Start] < '{end.strftime(fmt)}'"
                found = list(items.Restrict(flt))
                if found:
                    break
            for it in found:
                try:
                    result["calendar"].append({
                        "start": _iso(_py_dt(it.Start)), "end": _iso(_py_dt(it.End)),
                        "title": str(it.Subject or "(bez názvu)"), "location": str(it.Location or ""),
                        "allday": bool(it.AllDayEvent),
                    })
                    n_cal += 1
                except Exception:
                    continue
        except Exception:
            pass

        # --- pošta: všetky správy (aj prečítané) za posledných mail_days dní; relevantné vyberie analyze.py
        try:
            inbox = store.GetDefaultFolder(6).Items
            inbox.Sort("[ReceivedTime]", True)
            for i, m in enumerate(inbox):
                if i > 1500 or n_mail >= 150:
                    break
                try:
                    received = _py_dt(m.ReceivedTime)
                    if received < since:
                        break
                    unread = bool(m.UnRead)
                    flagged = getattr(m, "FlagStatus", 0) == 2
                    important = getattr(m, "Importance", 1) == 2
                    body = " ".join(str(m.Body or "").split())
                    result["mail"].append({
                        "from": str(m.SenderName or ""), "from_addr": _addr(m), "subject": str(m.Subject or "(bez predmetu)"),
                        "received": _iso(received), "unread": unread, "flagged": flagged,
                        "important": important,
                        "preview": body[:200] if preview else "",
                        "body": body[:1500],
                    })
                    n_mail += 1
                except Exception:
                    continue
        except Exception:
            pass
        stores_info.append(f"{name}: {n_cal} udalostí, {n_mail} správ")

    result["calendar"].sort(key=lambda e: e["start"])
    result["mail"].sort(key=lambda m: m["received"], reverse=True)
    result["info"].append("Outlook účty – " + "; ".join(stores_info))


def fetch_outlook(cfg, result):
    import pythoncom
    pythoncom.CoInitialize()          # nutné, keď to beží vo vlákne na pozadí
    try:
        _fetch_outlook(cfg, result)
    finally:
        pythoncom.CoUninitialize()


# ---------------------------------------------------------------- hlavná funkcia
def collect():
    cfg = load_config()
    result = {
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
        "errors": [], "info": [], "accounts": [],
        "timetable": {"today": [], "tomorrow": []},
        "calendar": [], "mail": [], "notifications": [], "homework": [],
    }
    ed = cfg.get("edupage", {})
    if ed.get("username") and ed.get("password") and ed.get("subdomain"):
        try:
            fetch_edupage(ed, result)
        except Exception as e:
            result["errors"].append(f"EduPage: {e}")
    else:
        result["errors"].append("EduPage: v config.json chýba subdomain / username / password.")

    ol = cfg.get("outlook", {})
    if ol.get("enabled", True):
        try:
            fetch_outlook(ol, result)
        except Exception as e:
            result["errors"].append(f"Outlook: {e}")

    try:
        import analyze
        result.update({"priorities": [], "digest": ""})
        res = analyze.run(result, cfg)
        result["priorities"], result["digest"], result["ai"] = res["items"], res.get("digest", ""), res.get("ai", False)
    except Exception as e:
        result["errors"].append(f"Analýza: {e}")

    try:
        import gcal
        msg = gcal.sync(result, cfg)
        if msg:
            result["info"].append(msg)
    except Exception as e:
        result["errors"].append(f"Google Kalendár: {e}")

    DATA_FILE.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


# ---------------------------------------------------------------- ukážkové dáta
def demo():
    now = dt.datetime.now().replace(second=0, microsecond=0)
    today = now.replace(hour=0, minute=0)

    def at(day_offset, hh, mm=0):
        return _iso(today + dt.timedelta(days=day_offset, hours=hh, minutes=mm))

    def lesson(f, t, p, subj, room, klass):
        return {"from": f, "to": t, "period": p, "subject": subj, "room": room, "klass": klass, "note": ""}

    data = {
        "generated": now.isoformat(timespec="seconds"),
        "errors": [], "info": [],
        "timetable": {
            "today": [
                lesson("07:30", "08:15", 1, "Odborný výcvik", "D12", "2.ME"),
                lesson("08:20", "09:05", 2, "Odborný výcvik", "D12", "2.ME"),
                lesson("09:15", "10:00", 3, "Odborný výcvik", "D12", "2.ME"),
                lesson("10:10", "10:55", 4, "Automatizácia - PLC", "D14", "3.ME"),
                lesson("11:05", "11:50", 5, "Automatizácia - PLC", "D14", "3.ME"),
                lesson("12:40", "13:25", 6, "Robotika - Dobot", "D14", "4.ME"),
            ],
            "tomorrow": [
                lesson("08:20", "09:05", 2, "Elektropneumatika", "D13", "3.ME"),
                lesson("09:15", "10:00", 3, "Elektropneumatika", "D13", "3.ME"),
                lesson("10:10", "10:55", 4, "Odborný výcvik", "D12", "1.ME"),
            ],
        },
        "calendar": [
            {"start": at(0, 13, 30), "end": at(0, 14, 15), "title": "Porada majstrov OV", "location": "Zborovňa", "allday": False},
            {"start": at(1, 14, 0), "end": at(1, 15, 0), "title": "Konzultácia k súťažnému projektu", "location": "D14", "allday": False},
            {"start": at(3, 0), "end": at(4, 0), "title": "Exkurzia – priemyselný podnik", "location": "", "allday": True},
            {"start": at(5, 15, 0), "end": at(5, 16, 0), "title": "Termín: podklady ku grantu", "location": "", "allday": False},
        ],
        "mail": [
            {"from": "Vedenie školy", "subject": "Zmena rozvrhu na štvrtok", "received": _iso(now - dt.timedelta(hours=2)),
             "unread": True, "flagged": False, "important": True, "preview": "Dobrý deň, vo štvrtok sa upravuje rozvrh z dôvodu exkurzie 3. ročníkov..."},
            {"from": "Dodávateľ licencií", "subject": "Akademická licencia – potvrdenie objednávky", "received": _iso(now - dt.timedelta(hours=20)),
             "unread": True, "flagged": True, "important": False, "preview": "Ďakujeme za objednávku. Do 3 pracovných dní vám zašleme licenčné kľúče..."},
            {"from": "Sekretariát", "subject": "Podklady na triednu schôdzku", "received": _iso(now - dt.timedelta(days=1, hours=3)),
             "unread": False, "flagged": True, "important": False, "preview": ""},
        ],
        "notifications": [
            {"time": _iso(now - dt.timedelta(hours=1)), "kind": "Zmena", "text": "Suplovanie: 4. hodina – zmena učebne D14 → D15"},
            {"time": _iso(now - dt.timedelta(hours=6)), "kind": "Správa", "text": "Nová správa od triedneho učiteľa 3.ME"},
            {"time": _iso(now - dt.timedelta(days=1)), "kind": "Udalosť", "text": "Zápis do triednej knihy – doplniť do piatku"},
        ],
        "homework": [
            {"title": "Zadanie: ladder diagram – semafor", "subject": "Automatizácia", "due": at(2, 0)},
            {"title": "Protokol z merania", "subject": "Odborný výcvik", "due": at(4, 0)},
        ],
    }
    def day(n):
        return (today + dt.timedelta(days=n)).date().isoformat()

    data["ai"] = True
    data["digest"] = ("Dnes máš jednu zmenu rozvrhu na štvrtok a čaká ťa potvrdenie licencie. "
                      "Najbližší termín je odovzdanie podkladov ku grantu o 5 dní.")
    data["priorities"] = [
        {"title": "Zmena rozvrhu na štvrtok (exkurzia 3. ročníkov)", "source": "email", "from": "Vedenie školy",
         "importance": "high", "deadline": day(3), "action": "Skontrolovať rozvrh a upraviť plán hodín",
         "why": "Vo štvrtok odpadnú hodiny 3.ME kvôli exkurzii."},
        {"title": "Zápis do triednej knihy", "source": "edupage", "from": "EduPage",
         "importance": "medium", "deadline": day(4), "action": "Doplniť zápisy", "why": "Pripomienka od triedneho učiteľa."},
        {"title": "Potvrdenie akademickej licencie", "source": "email", "from": "Dodávateľ licencií",
         "importance": "medium", "deadline": None, "action": "Počkať na licenčné kľúče (do 3 prac. dní)",
         "why": "Objednávka bola prijatá."},
    ]
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data


if __name__ == "__main__":
    d = demo() if "--demo" in sys.argv else collect()
    print("OK, chyby:", d["errors"] or "žiadne")
