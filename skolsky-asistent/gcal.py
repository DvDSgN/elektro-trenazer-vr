"""Synchronizácia do Google Kalendára.

Všetko ide do samostatného kalendára „Škola – asistent“ (nedotkne sa tvojich ostatných kalendárov):
  - termíny a úlohy z e-mailov / EduPage (celodenné udalosti, alebo s časom, ak ho správa uvádza),
  - stretnutia z Outlooku (zrkadlenie).
Používa len štandardnú knižnicu. Oprávnenie: calendar.app.created (len kalendáre vytvorené touto aplikáciou).
Prvé prepojenie: python gcal_setup.py
"""
import base64
import datetime as dt
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BASE = Path(__file__).parent
CLIENT_FILE = BASE / "gcal_client.json"
TOKEN_FILE = BASE / "gcal_token.json"
STATE_FILE = BASE / "gcal_state.json"
API = os.environ.get("GCAL_API", "https://www.googleapis.com/calendar/v3")
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = os.environ.get("GCAL_TOKEN_URL", "https://oauth2.googleapis.com/token")
SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
TZ = "Europe/Bratislava"
SRC = "skolsky-asistent"


# ------------------------------------------------------------------ HTTP
def _http(method, url, body=None, headers=None, form=None):
    data, hdr = None, dict(headers or {})
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdr["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        hdr["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8")
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"error": raw[:300]}


# ------------------------------------------------------------------ prihlásenie (OAuth)
def _client():
    if not CLIENT_FILE.exists():
        raise RuntimeError("Chýba gcal_client.json (OAuth klient z Google Cloud Console) – pozri README.")
    c = json.loads(CLIENT_FILE.read_text(encoding="utf-8-sig"))
    c = c.get("installed") or c.get("web") or c
    return c["client_id"], c["client_secret"]


def _save_token(tok):
    TOKEN_FILE.write_text(json.dumps(tok, indent=1), encoding="utf-8")


def _load_token():
    return json.loads(TOKEN_FILE.read_text(encoding="utf-8"))


def authorize():
    """Otvorí prehliadač, používateľ potvrdí prístup, uloží refresh token."""
    cid, secret = _client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    got = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            ok = "code" in q
            self.wfile.write(("<html><body style='font-family:sans-serif;padding:2em'><h2>%s</h2>"
                              "<p>Toto okno môžeš zavrieť.</p></body></html>" %
                              ("Hotovo – Google Kalendár je prepojený." if ok else "Prepojenie sa nepodarilo.")).encode())

    srv = HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "code_challenge": challenge, "code_challenge_method": "S256"})
    print("Otváram prehliadač na prihlásenie do Google...\nAk sa neotvorí, skopíruj tento odkaz:\n" + url)
    webbrowser.open(url)
    t = threading.Thread(target=srv.handle_request, daemon=True)
    t.start()
    t.join(240)
    srv.server_close()
    if "code" not in got:
        raise RuntimeError("Prihlásenie nebolo dokončené" + (f" ({got.get('error')})" if got.get("error") else "") + ".")
    st, tok = _http("POST", TOKEN_URL, form={
        "code": got["code"], "client_id": cid, "client_secret": secret, "redirect_uri": redirect,
        "grant_type": "authorization_code", "code_verifier": verifier})
    if st != 200 or "refresh_token" not in tok:
        raise RuntimeError(f"Google nevydal prístupový token: {tok}")
    _save_token({"refresh_token": tok["refresh_token"], "access_token": tok["access_token"],
                 "expires_at": time.time() + int(tok.get("expires_in", 3600)), "calendar_id": None})


def _access_token():
    tok = _load_token()
    if tok.get("access_token") and tok.get("expires_at", 0) > time.time() + 60:
        return tok["access_token"]
    cid, secret = _client()
    st, r = _http("POST", TOKEN_URL, form={"client_id": cid, "client_secret": secret,
                                           "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"})
    if st != 200:
        raise RuntimeError("Prihlásenie do Google vypršalo – spusti znova gcal_setup.py "
                           f"({r.get('error_description') or r.get('error')}).")
    tok.update({"access_token": r["access_token"], "expires_at": time.time() + int(r.get("expires_in", 3600))})
    _save_token(tok)
    return tok["access_token"]


def _api(method, path, body=None):
    return _http(method, API + path, body=body, headers={"Authorization": "Bearer " + _access_token()})


def ensure_calendar(name="Škola – asistent"):
    tok = _load_token()
    cid = tok.get("calendar_id")
    if cid:
        st, _ = _api("GET", f"/calendars/{urllib.parse.quote(cid)}")
        if st == 200:
            return cid
    st, r = _api("POST", "/calendars", {"summary": name, "timeZone": TZ,
                                        "description": "Termíny a stretnutia zo školského asistenta"})
    if st not in (200, 201):
        raise RuntimeError(f"Kalendár sa nepodarilo vytvoriť: {r}")
    tok = _load_token()
    tok["calendar_id"] = r["id"]
    _save_token(tok)
    return r["id"]


# ------------------------------------------------------------------ udalosti
def _eid(key):
    return "sk" + hashlib.sha1(key.encode("utf-8")).hexdigest()      # povolené znaky: 0-9a-v


def _norm(s):
    return " ".join(str(s).lower().split())


def build_events(data):
    """{event_id: telo udalosti} z priorít (s termínom) a z Outlook kalendára."""
    out = {}
    priv = {"private": {"src": SRC}}
    for p in data.get("priorities", []):
        if p.get("source") == "kalendár" or not p.get("deadline"):
            continue
        day = dt.date.fromisoformat(p["deadline"])
        desc = "\n".join(x for x in [
            p.get("action") and f"Čo urobiť: {p['action']}", p.get("why"),
            f"Zdroj: {'e-mail' if p.get('source') == 'email' else 'EduPage'}" + (f" · {p['from']}" if p.get("from") else "")] if x)
        body = {"summary": "📌 " + p["title"][:90], "description": desc, "extendedProperties": priv,
                "colorId": "11" if p.get("importance") == "high" else "5"}
        if p.get("time"):
            h, m = map(int, p["time"].split(":"))
            start = dt.datetime.combine(day, dt.time(h, m))
            body["start"] = {"dateTime": start.isoformat(), "timeZone": TZ}
            body["end"] = {"dateTime": (start + dt.timedelta(minutes=45)).isoformat(), "timeZone": TZ}
        else:
            body["start"] = {"date": day.isoformat()}
            body["end"] = {"date": (day + dt.timedelta(days=1)).isoformat()}
        out[_eid(f"prio|{p.get('source')}|{_norm(p['title'])}|{p['deadline']}")] = body

    for e in data.get("calendar", []):
        s, en = dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"])
        body = {"summary": e["title"][:200], "location": e.get("location", ""), "extendedProperties": priv,
                "description": "Z Outlooku", "colorId": "9"}
        if e.get("allday"):
            last = max(s.date() + dt.timedelta(days=1), en.date())
            body["start"], body["end"] = {"date": s.date().isoformat()}, {"date": last.isoformat()}
        else:
            body["start"] = {"dateTime": s.isoformat(), "timeZone": TZ}
            body["end"] = {"dateTime": max(en, s + dt.timedelta(minutes=15)).isoformat(), "timeZone": TZ}
        out[_eid(f"ol|{e['start']}|{_norm(e['title'])}")] = body
    return out


def sync(data, cfg):
    """Nahrá udalosti do Google Kalendára. Vracia text pre info pásik, alebo None keď je vypnuté."""
    g = cfg.get("gcal", {})
    if not g.get("enabled"):
        return None
    if not TOKEN_FILE.exists():
        raise RuntimeError("Google Kalendár ešte nie je prepojený – spusti gcal_setup.py.")
    events = build_events(data)
    cal = urllib.parse.quote(ensure_calendar(g.get("calendar_name", "Škola – asistent")))
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        state = {}
    n_new = n_deleted = 0
    for eid, body in events.items():
        h = hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()
        if state.get(eid) == h:
            continue
        st, r = _api("POST", f"/calendars/{cal}/events", {**body, "id": eid})
        if st == 409:                                   # už existuje (aj zmazaná) -> prepíš
            st, r = _api("PUT", f"/calendars/{cal}/events/{eid}", {**body, "id": eid, "status": "confirmed"})
        if st not in (200, 201):
            raise RuntimeError(f"Udalosť sa nepodarilo uložiť: {r.get('error') or r}")
        state[eid] = h
        n_new += 1
    # zruš budúce udalosti asistenta, ktoré už nie sú v aktuálnom zozname
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    token = None
    while True:
        q = {"privateExtendedProperty": f"src={SRC}", "timeMin": now, "maxResults": 250, "singleEvents": "true"}
        if token:
            q["pageToken"] = token
        st, r = _api("GET", f"/calendars/{cal}/events?" + urllib.parse.urlencode(q))
        if st != 200:
            break
        for it in r.get("items", []):
            if it["id"] not in events and it.get("status") != "cancelled":
                _api("DELETE", f"/calendars/{cal}/events/{it['id']}")
                state.pop(it["id"], None)
                n_deleted += 1
        token = r.get("nextPageToken")
        if not token:
            break
    STATE_FILE.write_text(json.dumps(state), encoding="utf-8")
    return f"Google Kalendár: {len(events)} udalostí (nových/zmenených {n_new}, zrušených {n_deleted})."
