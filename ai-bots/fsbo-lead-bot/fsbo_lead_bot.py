#!/usr/bin/env python3
"""FSBO lead engine for a real estate business. Stdlib only. Data lives in ~/fsbo."""
import csv, json, os, sqlite3, sys, urllib.request, urllib.parse, datetime as dt
from zoneinfo import ZoneInfo

HOME = os.environ.get("FSBO_HOME", os.path.expanduser("~/fsbo"))
DB = os.path.join(HOME, "leads.db")
CFG = os.path.join(HOME, "config.json")
ENV = os.path.join(HOME, ".env")
TAE_ENV = os.path.expanduser("~/.hermes/profiles/examples/.env")
DEFAULT = {
    "zips": ["00000"],
    "actor": "REPLACE_WITH_APIFY_ACTOR_ID",
    "actor_input": {"searchQuery": "{zip}", "listingType": "fsbo"},
    "arv_pct": 0.70, "assignment_fee": 15000, "default_repairs": 45000,
    "tz": "America/Los_Angeles", "call_hours": [8, 21],
    "cadence": [["call", 0], ["text", 2], ["call", 5], ["text", 8], ["postcard", 12],
                ["call", 18], ["text", 25], ["call", 35]],
    "recurring_days": 30, "campaign_days": 95, "max_digest": 15,
    "telegram_chat_id": "", "stale_run_alert": 3,
}


def load_env(path):
    out = {}
    if os.path.exists(path):
        for ln in open(path):
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def cfg():
    c = dict(DEFAULT)
    if os.path.exists(CFG):
        c.update(json.load(open(CFG)))
    return c


def env():
    e = load_env(TAE_ENV)
    e.update(load_env(ENV))
    e.update({k: v for k, v in os.environ.items() if k in ("APIFY_TOKEN", "HEALTHCHECK_URL")})
    return e


def db():
    os.makedirs(HOME, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS leads(
      id TEXT PRIMARY KEY, key TEXT UNIQUE, date_added TEXT, source TEXT, address TEXT, city TEXT,
      zip TEXT, owner TEXT, mailing TEXT, phone1 TEXT, phone2 TEXT, email TEXT, list_price REAL,
      arv REAL, repairs REAL, mao REAL, max_offer REAL, score INTEGER DEFAULT 0, screen TEXT,
      status TEXT DEFAULT 'New', last_contact TEXT, next_followup TEXT, notes TEXT DEFAULT '',
      url TEXT, dom INTEGER, touches INTEGER DEFAULT 0, dnc INTEGER DEFAULT 0, optout INTEGER DEFAULT 0,
      deal_id TEXT);
    CREATE TABLE IF NOT EXISTS touches(lead_id TEXT, ts TEXT, kind TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS buyers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, email TEXT,
      areas TEXT, max_price REAL, strategy TEXT, added TEXT, last_contact TEXT, notes TEXT);
    CREATE TABLE IF NOT EXISTS runs(ts TEXT, found INTEGER, new INTEGER, ok INTEGER, err TEXT);
    """)
    return c


def now(c):
    return dt.datetime.now(ZoneInfo(c["tz"]))


def num(v):
    try:
        return float(str(v).replace("$", "").replace(",", ""))
    except Exception:
        return None


def pick(d, *names):
    low = {k.lower(): v for k, v in d.items()}
    for n in names:
        if n.lower() in low and low[n.lower()] not in (None, ""):
            return low[n.lower()]
    return None


def norm(item):
    addr = pick(item, "address", "streetAddress", "street") or ""
    if isinstance(addr, dict):
        addr = addr.get("streetAddress", "")
    return {
        "address": str(addr).strip(),
        "city": pick(item, "city") or "",
        "zip": str(pick(item, "zipcode", "zip", "postalCode") or "")[:5],
        "owner": pick(item, "sellerName", "ownerName", "owner", "contactName", "agentName") or "",
        "phone1": pick(item, "sellerPhone", "phone", "ownerPhone", "contactPhone", "phoneNumber") or "",
        "email": pick(item, "sellerEmail", "email", "contactEmail") or "",
        "list_price": num(pick(item, "price", "listPrice", "unformattedPrice")),
        "arv": num(pick(item, "zestimate", "arv", "estimatedValue")),
        "dom": int(num(pick(item, "daysOnZillow", "daysOnMarket", "dom")) or 0),
        "url": pick(item, "listingUrl", "detailUrl", "url", "link") or "",
        "mailing": pick(item, "mailingAddress") or "",
    }


def _open(*a, **k):
    import time
    for i in range(5):
        try:
            return urllib.request.urlopen(*a, **k)
        except Exception:
            if i == 4:
                raise
            time.sleep(5 * (i + 1))


def fetch_zip(c, token, z):
    import time
    inp = json.loads(json.dumps(c["actor_input"]).replace("{zip}", z))
    a = c["actor"].replace("/", "~"); t = urllib.parse.quote(token)
    req = urllib.request.Request("https://api.apify.com/v2/acts/%s/runs?token=%s" % (a, t),
                                 json.dumps(inp).encode(), {"Content-Type": "application/json"})
    run = json.loads(_open(req, timeout=60).read())["data"]
    for _ in range(100):
        r = json.loads(_open("https://api.apify.com/v2/actor-runs/%s?token=%s" % (run["id"], t), timeout=60).read())["data"]
        if r["status"] in ("SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"):
            break
        time.sleep(10)
    if r["status"] != "SUCCEEDED":
        raise RuntimeError("Apify run %s for %s" % (r["status"], z))
    u = "https://api.apify.com/v2/datasets/%s/items?token=%s" % (r["defaultDatasetId"], t)
    return json.loads(_open(u, timeout=120).read())


def screen(c, row):
    arv = row["arv"]
    rep = row["repairs"] if row["repairs"] is not None else c["default_repairs"]
    if not arv:
        return None, None, "NO ARV - comp it"
    mao = arv * c["arv_pct"] - rep
    mx = mao - c["assignment_fee"]
    lp = row["list_price"]
    if lp is None:
        return mao, mx, "no list price"
    if lp <= mx:
        v = "HOT: list <= max offer"
    elif lp <= mao:
        v = "WORKABLE: negotiate down"
    else:
        v = "PASS: list above MAO"
    return mao, mx, v


def score(row, has_scr):
    s = 0
    s += 25 if (row["phone1"] or row["email"]) else 0
    d = row["dom"] or 0
    s += 25 if d >= 60 else 15 if d >= 30 else 5
    s += {"HOT": 40, "WORK": 25, "NO A": 5, "PASS": 0}.get((has_scr or "")[:4], 5)
    s += 10 if row["owner"] else 0
    return min(s, 100)


def next_id(cx, c):
    y = now(c).year
    n = cx.execute("SELECT COUNT(*) FROM leads WHERE id LIKE ?", ("LEAD-%d-%%" % y,)).fetchone()[0] + 1
    return "LEAD-%d-%03d" % (y, n)


def upsert(cx, c, it, source):
    r = norm(it)
    if not r["address"]:
        return None
    key = (r["address"] + r["zip"]).lower().replace(" ", "")
    if cx.execute("SELECT 1 FROM leads WHERE key=?", (key,)).fetchone():
        return None
    r["repairs"] = None
    mao, mx, v = screen(c, r)
    sc = score(r, v)
    lid = next_id(cx, c)
    today = now(c).date().isoformat()
    cx.execute("""INSERT INTO leads(id,key,date_added,source,address,city,zip,owner,mailing,phone1,email,
        list_price,arv,repairs,mao,max_offer,score,screen,next_followup,url,dom)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (lid, key, today, source, r["address"], r["city"], r["zip"], r["owner"], r["mailing"],
                r["phone1"], r["email"], r["list_price"], r["arv"], None, mao, mx, sc, v, today, r["url"], r["dom"]))
    return lid


def tg(text):
    e = env(); c = cfg()
    tok = e.get("TELEGRAM_BOT_TOKEN"); chat = c.get("telegram_chat_id") or e.get("TELEGRAM_HOME_CHANNEL") \
        or (e.get("TELEGRAM_ALLOWED_USERS", "").split(",")[0] or "")
    if not tok or not chat:
        print("[telegram not configured]\n" + text); return
    for i in range(0, len(text), 3800):
        u = "https://api.telegram.org/bot%s/sendMessage" % tok
        d = urllib.parse.urlencode({"chat_id": chat, "text": text[i:i + 3800]}).encode()
        try:
            urllib.request.urlopen(u, d, timeout=30)
        except Exception as ex:
            print("telegram error", ex)


def ping(suffix=""):
    u = env().get("HEALTHCHECK_URL")
    if u:
        try:
            urllib.request.urlopen(u + suffix, timeout=15)
        except Exception:
            pass


def can_contact(c, row, kind):
    if row["optout"] or row["dnc"] or row["status"] in ("Dead", "Under Contract", "Closed"):
        return False
    if kind in ("call", "text"):
        h = now(c).hour
        if not (c["call_hours"][0] <= h < c["call_hours"][1]):
            return False
    return True


def due(cx, c):
    today = now(c).date().isoformat()
    out = []
    for r in cx.execute("SELECT * FROM leads WHERE next_followup<=? AND status NOT IN ('Dead','Under Contract','Closed') "
                        "AND optout=0 AND dnc=0 ORDER BY score DESC", (today,)):
        if r["last_contact"] == today:
            continue
        out.append((r, step_kind(c, r["touches"])))
    return out


def step_kind(c, n):
    cad = c["cadence"]
    return cad[n][0] if n < len(cad) else "call"


def log_touch(cx, c, lid, kind, note=""):
    r = cx.execute("SELECT * FROM leads WHERE id=?", (lid,)).fetchone()
    if not r:
        raise SystemExit("no such lead")
    n = r["touches"] + 1
    cad = c["cadence"]
    start = dt.date.fromisoformat(r["date_added"])
    if n < len(cad):
        nxt = start + dt.timedelta(days=cad[n][1])
    else:
        nxt = now(c).date() + dt.timedelta(days=c["recurring_days"])
    if (nxt - start).days > c["campaign_days"] and n >= len(cad):
        nxt = None
    today = now(c).date().isoformat()
    cx.execute("UPDATE leads SET touches=?,last_contact=?,next_followup=?,status=CASE WHEN status='New' THEN 'Contacted' ELSE status END WHERE id=?",
               (n, today, nxt.isoformat() if nxt else None, lid))
    cx.execute("INSERT INTO touches VALUES(?,?,?,?)", (lid, today, kind, note))
    cx.commit()


def fmt(r, kind=None):
    p = "$%s" % format(int(r["list_price"]), ",") if r["list_price"] else "n/a"
    mo = "$%s" % format(int(r["max_offer"]), ",") if r["max_offer"] else "n/a"
    s = "%s  %s, %s %s\n   List %s | Max offer %s | Score %s | %s | %sd on mkt\n   %s %s" % (
        r["id"], r["address"], r["city"], r["zip"], p, mo, r["score"], r["screen"], r["dom"],
        r["owner"] or "owner?", r["phone1"] or "no phone")
    if kind:
        s = "[%s] " % kind.upper() + s
    return s + ("\n   " + r["url"] if r["url"] else "")


def cmd_run(args):
    c = cfg(); e = env(); cx = db()
    new_ids, found, err = [], 0, ""
    try:
        if "REPLACE" in c["actor"] or not e.get("APIFY_TOKEN"):
            raise RuntimeError("Apify not configured (actor id or APIFY_TOKEN missing)")
        for z in c["zips"]:
            items = fetch_zip(c, e["APIFY_TOKEN"], z)
            found += len(items)
            for it in items:
                lid = upsert(cx, c, it, "FSBO-Apify-" + z)
                if lid:
                    new_ids.append(lid)
        cx.commit()
        cx.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (now(c).isoformat(), found, len(new_ids), 1, ""))
        cx.commit()
        last = cx.execute("SELECT found FROM runs ORDER BY ts DESC LIMIT ?", (c["stale_run_alert"],)).fetchall()
        if len(last) == c["stale_run_alert"] and all(x[0] == 0 for x in last):
            tg("ALERT: FSBO source returned 0 listings %d runs in a row. Check Apify actor/token." % c["stale_run_alert"])
    except Exception as ex:
        err = str(ex)
        cx.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (now(c).isoformat(), found, 0, 0, err))
        cx.commit()
        tg("ALERT: FSBO run failed: " + err)
        ping("/fail")
        print(err); return 1
    ping()
    send_digest(cx, c, new_ids)
    return 0


def send_digest(cx, c, new_ids):
    lines = []
    if new_ids:
        rows = [cx.execute("SELECT * FROM leads WHERE id=?", (i,)).fetchone() for i in new_ids]
        rows.sort(key=lambda r: -r["score"])
        lines.append("NEW FSBO LEADS (%d)" % len(rows))
        lines += [fmt(r) for r in rows[:c["max_digest"]]]
    else:
        lines.append("No new FSBO listings today.")
    d = due(cx, c)
    if d:
        lines.append("\nFOLLOW-UPS DUE (%d) - calls/texts only %d:00-%d:00 PT, never DNC" % (len(d), *c["call_hours"]))
        lines += [fmt(r, k) for r, k in d[:c["max_digest"]]]
    lines.append("\nLog a touch: python3.11 fsbo_lead_bot.py touch LEAD-ID call|text|postcard")
    tg("\n".join(lines))


def cmd_followups(args):
    c = cfg(); cx = db()
    send_digest(cx, c, [])


def cmd_touch(a):
    c = cfg(); cx = db()
    lid, kind = a[0], a[1]
    r = cx.execute("SELECT * FROM leads WHERE id=?", (lid,)).fetchone()
    if r and not can_contact(c, r, kind):
        print("BLOCKED by compliance (DNC/opt-out/status/calling hours)."); return 1
    log_touch(cx, c, lid, kind, " ".join(a[2:]))
    print("logged")


def cmd_flag(a):
    cx = db(); lid, what = a[0], a[1]
    if what == "optout":
        cx.execute("UPDATE leads SET optout=1,status='Dead' WHERE id=?", (lid,))
    elif what == "dnc":
        cx.execute("UPDATE leads SET dnc=1 WHERE id=?", (lid,))
    elif what == "status":
        cx.execute("UPDATE leads SET status=? WHERE id=?", (" ".join(a[2:]), lid))
    elif what in ("arv", "repairs", "phone1", "owner", "notes"):
        val = num(a[2]) if what in ("arv", "repairs") else " ".join(a[2:])
        cx.execute("UPDATE leads SET %s=? WHERE id=?" % what, (val, lid))
        if what in ("arv", "repairs"):
            r = cx.execute("SELECT * FROM leads WHERE id=?", (lid,)).fetchone()
            d = dict(r); d["dom"] = r["dom"] or 0
            mao, mx, v = screen(c := cfg(), d)
            cx.execute("UPDATE leads SET mao=?,max_offer=?,screen=?,score=? WHERE id=?",
                       (mao, mx, v, score(d, v), lid))
    cx.commit(); print("ok")


def cmd_buyer(a):
    cx = db()
    if a and a[0] == "add":
        name, phone, email, areas, mx, strat = (a[1:7] + [""] * 6)[:6]
        cx.execute("INSERT INTO buyers(name,phone,email,areas,max_price,strategy,added) VALUES(?,?,?,?,?,?,?)",
                   (name, phone, email, areas, num(mx), strat, dt.date.today().isoformat()))
        cx.commit(); print("added")
    else:
        rows = cx.execute("SELECT * FROM buyers").fetchall()
        for r in rows:
            print(r["id"], r["name"], r["phone"], r["areas"], r["max_price"], r["strategy"])
        print("%d buyers (goal: 50+ before deal #1)" % len(rows))


def cmd_status(a):
    c = cfg(); cx = db()
    n = lambda q: cx.execute(q).fetchone()[0]
    print("leads %d | new %d | due %d | buyers %d | hot %d" % (
        n("SELECT COUNT(*) FROM leads"), n("SELECT COUNT(*) FROM leads WHERE status='New'"),
        len(due(cx, c)), n("SELECT COUNT(*) FROM buyers"), n("SELECT COUNT(*) FROM leads WHERE screen LIKE 'HOT%'")))
    wk = (now(c) - dt.timedelta(days=7)).date().isoformat()
    print("touches last 7d: %d (target 50-100)" % n("SELECT COUNT(*) FROM touches WHERE ts>='%s'" % wk))
    r = cx.execute("SELECT * FROM runs ORDER BY ts DESC LIMIT 1").fetchone()
    if r:
        print("last run", r["ts"], "ok" if r["ok"] else "FAILED " + r["err"])


def cmd_export(a):
    cx = db(); p = os.path.join(HOME, "leads_export.csv")
    cols = [("id", "Lead ID"), ("date_added", "Date Added"), ("source", "Source"), ("address", "Address"),
            ("city", "City"), ("zip", "Zip"), ("owner", "Owner Name"), ("mailing", "Mailing Address"),
            ("phone1", "Phone 1"), ("phone2", "Phone 2"), ("email", "Email"), ("arv", "ARV Estimate"),
            ("repairs", "Repair Estimate"), ("mao", "MAO"), ("max_offer", "Max Offer"), ("status", "Status"),
            ("last_contact", "Last Contact Date"), ("next_followup", "Next Follow-Up Date"),
            ("notes", "Notes"), ("deal_id", "Deal ID")]
    with open(p, "w", newline="") as f:
        w = csv.writer(f); w.writerow([h for _, h in cols])
        for r in cx.execute("SELECT * FROM leads ORDER BY id"):
            w.writerow([r[k] for k, _ in cols])
    print(p)


CMDS = {"run": cmd_run, "followups": cmd_followups, "touch": cmd_touch, "set": cmd_flag,
        "buyer": cmd_buyer, "status": cmd_status, "export": cmd_export}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS:
        print("usage: fsbo.py run|followups|touch ID kind|set ID optout|dnc|status|arv|repairs VAL|buyer [add ...]|status|export")
        sys.exit(2)
    sys.exit(CMDS[sys.argv[1]](sys.argv[2:]) or 0)
