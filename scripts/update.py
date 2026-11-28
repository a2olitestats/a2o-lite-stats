"""Coleta charts, streams e views e grava data.json. Só biblioteca padrão."""
import datetime, json, os, pathlib, re, urllib.parse, urllib.request, urllib.robotparser
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
NOW = datetime.datetime.now(datetime.timezone.utc)
KST_TODAY = (NOW + datetime.timedelta(hours=9)).strftime("%Y%m%d")
KST_YESTERDAY = (NOW + datetime.timedelta(hours=9, days=-1)).strftime("%Y%m%d")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8"}

def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read().decode("utf-8", "replace")

class Rows(HTMLParser):
    """Extrai as linhas <tr> com células <td> de qualquer tabela."""
    def __init__(s):
        super().__init__(); s.rows = []; s.row = None; s.cell = None
    def handle_starttag(s, t, a):
        if t == "tr": s.row = []
        elif t == "td" and s.row is not None: s.cell = []
    def handle_endtag(s, t):
        if t == "td" and s.cell is not None and s.row is not None:
            s.row.append(" ".join("".join(s.cell).split())); s.cell = None
        elif t == "tr" and s.row is not None:
            if s.row: s.rows.append(s.row)
            s.row = None
    def handle_data(s, d):
        if s.cell is not None: s.cell.append(d)

_rp = {}
def allowed(url):
    """Respeita o robots.txt do site (desligue com "respect_robots": false no config)."""
    if not cfg.get("respect_robots", True): return True
    sp = urllib.parse.urlsplit(url); base = f"{sp.scheme}://{sp.netloc}"
    if base not in _rp:
        rp = urllib.robotparser.RobotFileParser(base + "/robots.txt")
        try: rp.read()
        except Exception: rp = None
        _rp[base] = rp
    return True if _rp[base] is None else _rp[base].can_fetch(UA["User-Agent"], url)

def table_rows(url):
    if not allowed(url): raise ValueError("bloqueado pelo robots.txt do site")
    p = Rows(); p.feed(fetch(url)); return p.rows

# ---------- charts ----------
def biggest_list(o):
    best = []
    def walk(x):
        nonlocal best
        if isinstance(x, list):
            if x and all(isinstance(i, dict) for i in x) and len(x) > len(best): best = x
            for i in x: walk(i)
        elif isinstance(x, dict):
            for v in x.values(): walk(v)
    walk(o); return best

def leaves(o, out):
    if isinstance(o, str): out.append(o)
    elif isinstance(o, dict): [leaves(v, out) for v in o.values()]
    elif isinstance(o, list): [leaves(v, out) for v in o]

def chart_rows(c):
    urls = [u.replace("{today}", KST_TODAY).replace("{yesterday}", KST_YESTERDAY) for u in c["urls"]]
    rows = []
    for u in urls:
        if c["type"] == "json":
            for it in biggest_list(json.loads(fetch(u))):
                l = []; leaves(it, l)
                rows.append(" · ".join(s for s in l if s and len(s) < 80 and not s.startswith("http")))
        else:
            rows += [" · ".join(x for x in r if x) for r in table_rows(u)]
    if not rows: raise ValueError("nenhuma linha lida (bloqueio por região ou layout mudou)")
    return rows

aliases = [a.lower() for a in cfg["aliases"]]
def run_chart(c):
    base = {"id": c["id"], "group": c["group"], "name": c["name"]}
    if not c["urls"]: return {**base, "status": "pending", "hits": []}
    try:
        rows = chart_rows(c)
        hits = [{"rank": i + 1, "text": t[:110]} for i, t in enumerate(rows) if any(a in t.lower() for a in aliases)]
        return {**base, "status": "ok", "size": len(rows), "hits": hits}
    except Exception as e:
        return {**base, "status": "error", "error": str(e)[:150], "hits": []}

charts = list(cfg["charts"])
for cc in cfg.get("apple_countries", []):
    A = f"https://rss.applemarketingtools.com/api/v2/{cc}/music/most-played/100/"
    I = f"https://itunes.apple.com/{cc}/rss/"
    U = cc.upper()
    charts += [
        {"id": f"apple-songs-{cc}", "group": "global", "name": f"Apple Music Top 100 Músicas ({U})", "type": "json", "urls": [A + "songs.json"]},
        {"id": f"apple-albums-{cc}", "group": "global", "name": f"Apple Music Top 100 Álbuns ({U})", "type": "json", "urls": [A + "albums.json"]},
        {"id": f"itunes-songs-{cc}", "group": "global", "name": f"iTunes Músicas ({U})", "type": "json", "urls": [I + "topsongs/limit=100/json"]},
        {"id": f"itunes-albums-{cc}", "group": "global", "name": f"iTunes Álbuns ({U})", "type": "json", "urls": [I + "topalbums/limit=100/json"]},
    ]
out = {"group": cfg["group"], "updated": NOW.isoformat(timespec="seconds"),
       "charts": [run_chart(c) for c in charts]}

# ---------- streams: álbuns/faixas (Deezer) + streams (kworb/Spotify) ----------
def norm(t): return re.sub(r"[^\w]", "", re.sub(r"\(.*?\)|\[.*?\]", "", t).lower())
def num(s):
    d = re.sub(r"[^\d]", "", s); return int(d) if d else None

spot, deezer_fans = {}, None
try:
    sid = cfg["spotify_artist_id"]
    if sid:
        for r in table_rows(f"https://kworb.net/spotify/artist/{sid}_songs.html"):
            if len(r) >= 3 and num(r[1]) is not None:
                spot[norm(r[0])] = {"streams": num(r[1]), "daily": num(r[2])}
except Exception as e:
    print("kworb falhou:", e)

def jget(u): return json.loads(fetch(u))
albums = []
try:
    did = cfg["deezer_artist_id"]
    if not did:  # procura o artista pelo nome
        res = jget("https://api.deezer.com/search/artist?q=" + urllib.parse.quote(cfg["group"]))["data"]
        did = next(a["id"] for a in res if norm(a["name"]) == norm(cfg["group"]))
    deezer_fans = jget(f"https://api.deezer.com/artist/{did}")["nb_fan"]
    for al in jget(f"https://api.deezer.com/artist/{did}/albums?limit=50")["data"]:
        tr = []
        for t in jget(f"https://api.deezer.com/album/{al['id']}/tracks?limit=100")["data"]:
            s = spot.get(norm(t["title"]), {})
            tr.append({"title": t["title"], "streams": s.get("streams"), "daily": s.get("daily")})
        got = [x for x in tr if x["streams"] is not None]
        albums.append({"title": al["title"], "cover": al.get("cover_medium"), "release": al.get("release_date"),
                       "total": sum(x["streams"] for x in got) if got else None,
                       "daily": sum(x["daily"] or 0 for x in got) if got else None, "tracks": tr})
    albums.sort(key=lambda a: a["release"] or "", reverse=True)
except Exception as e:
    print("Deezer falhou:", e)
out["albums"] = albums
out["deezer_fans"] = deezer_fans

# ---------- MVs (YouTube) ----------
try:
    key, vids = os.environ.get("YOUTUBE_API_KEY"), [v for v in cfg["youtube_videos"] if v["id"]]
    if key and vids:
        q = urllib.parse.urlencode({"part": "statistics", "id": ",".join(v["id"] for v in vids), "key": key})
        st = {i["id"]: i["statistics"] for i in jget("https://www.googleapis.com/youtube/v3/videos?" + q)["items"]}
        out["mvs"] = [{"title": v["title"], "id": v["id"], "views": int(st.get(v["id"], {}).get("viewCount", 0)),
                       "likes": int(st.get(v["id"], {}).get("likeCount", 0))} for v in vids]
except Exception as e:
    print("YouTube falhou:", e)

# ---------- histórico ----------
hp = ROOT / "history.json"
hist = json.loads(hp.read_text()) if hp.exists() else []
uniq = {k: v for k, v in spot.items()}
snap = {"date": NOW.date().isoformat(),
        "mv_views": sum(v["views"] for v in out.get("mvs", [])) or None,
        "streams": sum(v["streams"] for v in uniq.values()) or None}
hist = [h for h in hist if h["date"] != snap["date"]] + [snap]
hp.write_text(json.dumps(hist, indent=1))
out["history"] = hist
(ROOT / "data.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("data.json atualizado")
