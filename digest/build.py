"""Render saved summaries into a static site in ./site."""
import datetime as dt
import json
import re
import shutil
import os
from collections import defaultdict
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from zoneinfo import ZoneInfo

from digest import carousel, social
from digest.moves import spark_path, why_moved


def _minutes(secs):
    return round((secs or 0) / 60)


def _num(v, digits=2):
    return "—" if v is None else f"{v:,.{digits}f}"


def _big(v):
    if v is None:
        return "—"
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(v) >= div:
            return f"{v / div:.2f}{suf}"
    return f"{v:,.0f}"


def _initials(name):
    words = [w for w in name.split() if w[0].isalpha() and w.lower() not in ("the", "from", "of", "and")]
    return "".join(w[0].upper() for w in words[:2])


def _quote_fmt(q):
    """Display strings for a quote. Yields are shown in % with basis-point moves, like on a trading desk."""
    if q["symbol"] == "^TNX":
        bp = q["change"] * 100
        return {"price": f"{q['price']:.2f}%", "change": f"{'+' if bp >= 0 else '−'}{abs(bp):.0f} bp"}
    prefix = "$" if q["symbol"] == "BTC-USD" or not q["symbol"].startswith("^") else ""
    digits = 0 if q["symbol"] == "BTC-USD" else 2
    pct = q["change_pct"]
    return {"price": f"{prefix}{q['price']:,.{digits}f}", "change": f"{'+' if pct >= 0 else '−'}{abs(pct):.2f}%"}


def _search_index(items, hots, glossary, markets):
    """Everything searchable from the ⌘K palette: stories, hot topics, glossary terms, companies."""
    idx = []
    for it in items:
        if it["summary"]["worth_reading"]:
            idx.append({"k": "Story", "t": it["summary"]["headline"], "s": it["summary"]["tldr"], "m": it["source_name"],
                        "d": it["digest_date"], "u": f"days/{it['digest_date']}.html#{it['id']}"})
    for date, hot in hots.items():
        for t in hot["topics"]:
            idx.append({"k": "Hot", "t": t["title"], "s": t["explanation"], "m": "What's hot", "d": date, "u": f"days/{date}.html#hot-h"})
    for t in glossary:
        idx.append({"k": "Term", "t": t["term"], "s": t["definition"], "m": "Glossary", "u": "glossary.html#" + _slug(t["term"])})
    if markets:
        latest = markets[max(markets)]
        for c in latest["companies"]:
            idx.append({"k": "Company", "t": f"{c['name']} ({c['symbol']})", "s": c.get("sector") or "", "m": c["symbol"],
                        "u": f"index.html#co-{c['symbol']}"})
    return idx


def _bold(text):
    """Course text may use **bold**; everything else is escaped."""
    from markupsafe import Markup, escape
    return Markup(re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", str(escape(text))))


def _scorecard(data):
    path = data / "claims.json"
    ledger = json.loads(path.read_text()) if path.exists() else []
    scored = [c for c in ledger if c["status"] in ("right", "wrong")]
    acc = lambda cs: round(100 * sum(c["status"] == "right" for c in cs) / len(cs)) if cs else None
    people = defaultdict(list)
    for c in scored:
        people[c["speaker"]].append(c)
    speakers = sorted(({"speaker": k, "role": v[-1]["role"], "scored": len(v), "right": sum(c["status"] == "right" for c in v), "accuracy": acc(v)}
                       for k, v in people.items() if len(v) >= 3), key=lambda s: (-s["accuracy"], -s["scored"]))
    shows = defaultdict(list)
    for c in ledger:
        shows[c["source"]].append(c)
    show_rows = sorted(({"source": k, "total": len(v), "scored": sum(c["status"] in ("right", "wrong") for c in v),
                         "accuracy": acc([c for c in v if c["status"] in ("right", "wrong")])} for k, v in shows.items()), key=lambda s: -s["total"])
    return {"stats": {"total": len(ledger), "open": sum(c["status"] == "open" for c in ledger), "scored": len(scored), "accuracy": acc(scored)},
            "since": min((c["said_on"] for c in ledger), default=None), "speakers": speakers, "shows": show_rows,
            "open": sorted((c for c in ledger if c["status"] in ("open", "awaiting_check")), key=lambda c: c["deadline"]),
            "resolved": sorted(scored, key=lambda c: c.get("resolved_on", ""), reverse=True)[:50]}


def _slug(text):
    return "".join(ch if ch.isalnum() else "-" for ch in text.lower()).strip("-")



# ---------- "Today in 60 seconds": one slide per different story ----------
# Every podcast leads with the day's biggest story, so slides are de-duplicated: a slide is skipped when it shares a
# company/ticker or a name with one already shown, and an episode whose lead repeats falls back to its next key
# point about something else.
_STOP = set("""The This That These What Why How When Where Who CEO CFO AI US UK EU Inc Corp Co Wall Street Stocks Stock
Market Markets Global New Big Today Week Year America American Americans World Says Said After Amid Over From With And
For Into Its Their Our Your Not More Less First Last Top Q1 Q2 Q3 Q4 January February March April May June July August
September October November December Monday Tuesday Wednesday Thursday Friday Saturday Sunday""".split())


def _keys(text: str, tickers=()) -> set[str]:
    text = re.sub(r"[’']s\b", "", text or "")
    words = {w for w in re.findall(r"\b[A-Z][A-Za-z]{2,}\b", text) if w not in _STOP}
    tks = set()
    for t in tickers or ():
        m = re.search(r"\(([A-Z.]{1,6})\)", t)
        tks.add(m.group(1) if m else t.split()[0])
        name = re.sub(r"\s*\(.*", "", t).split()
        if name and name[0][0].isupper() and not name[0].isupper():
            tks.add(name[0])
    return {k.lower() for k in words | tks}


def _named(tickers, text: str) -> list[str]:
    """Only the tickers whose company is actually named in this text (an episode's ticker list covers all of it)."""
    out = []
    for t in tickers or ():
        name = re.sub(r"\s*\(.*", "", t).split()
        sym = re.search(r"\(([A-Z.]{1,6})\)", t)
        if (name and name[0] in text) or (sym and sym.group(1) in text) or (t.isupper() and re.search(rf"\b{t}\b", text)):
            out.append(t)
    return out


def story_slides(hot: dict | None, items: list[dict], max_hot: int = 8, max_total: int = 14) -> list[dict]:
    used: set[str] = set()
    out = []
    for n, t in enumerate((hot or {}).get("topics", [])[:max_hot], 1):
        k = _keys(t["title"] + " " + t["why_it_matters"], _named(t.get("tickers"), t["title"]))
        if k & used:
            continue
        used |= k
        out.append({"kind": "hot", "label": "What’s hot · " + str(len(out) + 1), "title": t["title"],
                    "text": t["explanation"], "why": t["why_it_matters"], "anchor": f"hot-{n}"})
    for it in items:
        s = it["summary"]
        cands = [(s["headline"], s["tldr"], {"lesson": s["lesson"]}, _keys(s["headline"], _named(s.get("tickers"), s["headline"])))]
        for kp in s.get("key_points", []):
            both = kp["point"] + " " + kp["why_it_matters"]
            cands.append((kp["point"], kp["why_it_matters"], {}, _keys(both, _named(s.get("tickers"), both))))
        for title, text, extra, k in cands:
            if not (k & used):
                used |= k
                out.append({"kind": "story", "label": it["source_name"], "title": title, "text": text,
                            "href": "#" + it["id"], "anchor": it["id"], **extra})
                break
        if len(out) >= max_total:
            break
    return out



def _arch_stats(root: Path, data: Path, items: list, hots: dict) -> dict:
    """Real numbers for the engineering page, counted from the code and data at build time."""
    import glob as _glob
    lines = lambda pats: sum(sum(1 for _ in open(f, encoding="utf-8", errors="ignore")) for p in pats for f in _glob.glob(str(root / p)))
    sql = "".join(Path(f).read_text() for f in sorted(_glob.glob(str(root / "supabase/migrations/*.sql"))))
    tables = sorted(set(re.findall(r"create table if not exists public\.(\w+)", sql)))
    summ = (root / "digest/summarize.py").read_text()
    tasks = re.search(r"_TASKS = \{(.*?)\n\}", summ, re.S)
    routing = [{"job": k.replace("_", " "), "models": [m.replace("gemini-", "") for m in v.split(",")]}
               for k, v in re.findall(r'"(\w+)":\s*"([^"]+)"', tasks.group(1))] if tasks else []
    tests = sum(len(re.findall(r"^def test_", Path(f).read_text(), re.M)) for f in _glob.glob(str(root / "tests/*.py")))
    per_day = {}
    for it in items:
        per_day[it["digest_date"]] = per_day.get(it["digest_date"], 0) + 1
    days = sorted(set(per_day) | set(hots))[-14:]
    series = [{"date": d, "episodes": per_day.get(d, 0), "headlines": (hots.get(d) or {}).get("scanned", 0)} for d in days]
    return {
        "loc": [{"lang": "Python", "n": lines(["digest/*.py", "run.py", "migrate.py", "scripts/*.py"]), "c": "#3fbf8f"},
                {"lang": "JavaScript", "n": lines(["templates/*.js"]), "c": "#e0a33b"},
                {"lang": "SQL", "n": lines(["supabase/migrations/*.sql"]), "c": "#6aa0ff"},
                {"lang": "HTML templates", "n": lines(["templates/*.html"]), "c": "#ef7d7d"},
                {"lang": "CSS", "n": lines(["templates/*.css"]), "c": "#b48cff"}],
        "tables": tables, "n_functions": len(re.findall(r"create or replace function", sql)),
        "n_policies": len(re.findall(r"create policy", sql)), "n_migrations": len(_glob.glob(str(root / "supabase/migrations/*.sql"))),
        "n_tests": tests, "routing": routing, "series": series,
        "max_ep": max([d["episodes"] for d in series] or [1]) or 1, "max_hl": max([d["headlines"] for d in series] or [1]) or 1,
    }


INDEXNOW_KEY = "1152f40067903c9af5c11a5d69d3dfd9"  # public by design (served at /<key>.txt)


def build(root: Path):
    # Build into a temporary folder and swap it in at the end, so the live site is never half-built,
    # and a failed build leaves the previous site untouched.
    data, final, out = root / "data", root / "site", root / "site.tmp"
    items = [json.loads(p.read_text()) for p in sorted((data / "items").glob("*.json"))]
    briefs = {p.stem: json.loads(p.read_text()) for p in (data / "briefs").glob("*.json")}
    cfg = yaml.safe_load((root / "sources.yaml").read_text())
    srcs, feeds = cfg["sources"], cfg.get("news", [])
    load = lambda sub: {p.stem: json.loads(p.read_text()) for p in (data / sub).glob("*.json")} if (data / sub).exists() else {}
    hots, quizzes, audio, econs = load("hot"), load("quiz"), load("audio"), load("econ")
    hots_earlier = load("hot_earlier")  # the morning's top stories, kept when the midday update replaces them

    days = defaultdict(list)
    for it in items:
        days[it["digest_date"]].append(it)
    dates = sorted(set(days) | set(hots), reverse=True)
    from digest import share
    stories = share.collect(hots, hots_earlier, days)

    glossary = {}
    for it in sorted(items, key=lambda i: i["digest_date"]):
        for t in it["summary"]["glossary"]:
            key = t["term"].strip().lower()
            entry = glossary.setdefault(key, {**t, "seen": []})
            entry["seen"].append({"date": it["digest_date"], "id": it["id"], "title": it["summary"]["headline"]})
    course_path = data / "learn" / "course.json"
    if course_path.exists():
        for u in json.loads(course_path.read_text())["units"]:
            for l in u["lessons"]:
                for t in l.get("key_terms", []):
                    entry = glossary.setdefault(t["term"].strip().lower(), {"term": t["term"], "definition": t["definition"], "example": "", "seen": []})
                    entry.setdefault("lessons", []).append({"id": l["id"], "title": l["title"]})
    # dictionary: merge duplicate spellings into one entry, give every word a topic (data/glossary_meta.json)
    from digest import glossary_meta
    meta = glossary_meta.load()
    for key in list(glossary):
        target = meta.get(key, {}).get("same_as")
        if target and target in glossary and target != key:
            main, dup = glossary[target], glossary.pop(key)
            main["seen"] = main.get("seen", []) + dup.get("seen", [])
            main["lessons"] = main.get("lessons", []) + [l for l in dup.get("lessons", []) if l not in main.get("lessons", [])]
            main.setdefault("aka", []).append(dup["term"])
            if dup.get("lessons") and not main.get("lessons_def"):  # a lesson's definition is the reviewed one: prefer it
                main["definition"], main["lessons_def"] = dup["definition"], True
    topics = {k: (label, emoji) for k, label, emoji, _ in glossary_meta.TOPICS}
    for key, t in glossary.items():
        t["topic"] = meta.get(key, {}).get("topic", "other")
        t["topic_label"], t["topic_emoji"] = topics.get(t["topic"], topics["other"])
        first = t["term"].strip()[:1].upper()
        t["letter"] = first if first.isalpha() else "#"
        t["seen"] = sorted({s["id"]: s for s in t.get("seen", [])}.values(), key=lambda s: s["date"], reverse=True)
    glossary = sorted(glossary.values(), key=lambda t: t["term"].lower().lstrip("'\"("))
    finance = [t for t in glossary if t["topic"] != "other" and len(t["definition"]) > 40]
    used = set()  # each finance word gets its own page, glossary/<word>.html (rendered further down)
    for t in finance:
        page = (_slug(t["term"]) or "term")[:70] + ".html"
        if page not in used:
            used.add(page); t["page"] = page
    word_of_day = finance[dt.date.today().toordinal() % len(finance)] if finance else None
    glossary_topics = [{"key": k, "label": label, "emoji": e, "n": sum(t["topic"] == k for t in glossary)}
                       for k, label, e, _ in glossary_meta.TOPICS if any(t["topic"] == k for t in glossary)]

    env = Environment(loader=FileSystemLoader(root / "templates"), autoescape=select_autoescape())
    env.filters["minutes"] = _minutes
    env.filters["num"] = _num
    env.filters["big"] = _big
    env.filters["qf"] = _quote_fmt
    env.filters["initials"] = _initials
    env.filters["slug"] = _slug
    env.filters["bold"] = _bold
    env.filters["spark"] = spark_path
    course_path = data / "learn" / "course.json"
    course = json.loads(course_path.read_text()) if course_path.exists() else None
    lessons = [{**l, "unit": u["title"]} for u in course["units"] for l in u["lessons"]] if course else []
    practice_path = data / "learn" / "practice.json"
    practice = json.loads(practice_path.read_text()) if practice_path.exists() else None
    for l in lessons:
        l["slug"] = f"{l['id']}-" + re.sub(r"[^a-z0-9]+", "-", l["title"].lower()).strip("-")[:60]
    env.globals["lesson_by_id"] = {l["id"]: l for l in lessons}  # "Why it moved" links each move to a lesson
    env.globals["supabase"] = cfg.get("supabase") or {"url": "", "key": ""}
    markets = {p.stem: json.loads(p.read_text()) for p in (data / "market").glob("*.json")}
    heads = {p.stem: json.loads(p.read_text()) for p in (data / "headlines").glob("*.json")} if (data / "headlines").exists() else {}

    def moves_for(date, mkt, its, limit=8):
        """'Why stocks moved' for one day: that day's top stories, its hourly headlines, then the day before's stories."""
        prev = max((d for d in hots if d < date), default=None)
        fresh = {"topics": [], "headlines": {}, "latest": heads[date]["items"]} if date in heads else None
        return why_moved(mkt, [hots.get(date), fresh, hots.get(prev) if prev else None], its, limit)
    src_index = {s["id"]: n for n, s in enumerate(srcs)}

    if out.exists():
        shutil.rmtree(out)
    (out / "days").mkdir(parents=True)
    for asset in ("style.css", "app.js", "features.js", "account.js", "social.js", "learn.js", "admin.js", "quant.js", "supabase.js", "manifest.webmanifest"):
        shutil.copy(root / "templates" / asset, out / asset)
    shutil.copytree(root / "templates" / "icons", out / "icons")
    shutil.copy(root / "templates" / "icons" / "favicon.ico", out / "favicon.ico")  # browsers and Google look here first
    version = dt.datetime.now().strftime("%Y%m%d%H%M%S")
    (out / "sw.js").write_text((root / "templates" / "sw.js").read_text().replace("__VERSION__", version))
    (out / "audio").mkdir()
    for date in audio:
        mp3 = data / "audio" / f"{date}.mp3"
        if mp3.exists():
            shutil.copy(mp3, out / "audio" / mp3.name)

    def day_ctx(date):
        its = sorted(days[date], key=lambda i: (not i["summary"]["worth_reading"], i["source_name"]))
        # Prices: the newest snapshot on or after this day (the home page gets intraday updates filed under a later
        # date, e.g. by the cloud job running on UTC), falling back to the last one before it for older days.
        later = sorted(d for d in markets if d >= date)
        mkt = markets[later[-1]] if later and date == dates[0] else markets.get(date) or (markets[later[0]] if later else None)
        hot = hots.get(date)
        if hot:  # one link per outlet, so "Bloomberg ×3" reads as three different newsrooms
            for t in hot["topics"]:
                by_src = {}
                for i in t["headline_ids"]:
                    h = hot["headlines"].get(i)
                    if h:
                        by_src.setdefault(h["source"], h)
                t["links"] = list(by_src.values())[:4]
        if mkt:
            for c in mkt["companies"]:
                if c.get("next_earnings") and c["next_earnings"] < date:
                    c["next_earnings"] = None
        soon = (dt.date.fromisoformat(date) + dt.timedelta(days=14)).isoformat()
        earnings = sorted((c for c in (mkt or {}).get("companies", []) if c.get("next_earnings") and c["next_earnings"] <= soon),
                          key=lambda c: c["next_earnings"])
        cos = (mkt or {}).get("companies", [])
        pool = [c for c in cos if c.get("mentioned_in")] or cos
        call_co = pool[dt.date.fromisoformat(date).toordinal() % len(pool)] if pool else None
        good = [i for i in its if i["summary"]["worth_reading"]]
        econ_day = max((d for d in econs if d <= date), default=None)
        seen_keys, repeats = set(), set()
        for it in good:  # the first episode on a story stays up front; later ones on the same story fold away
            lead = re.split(r"[;:]", it["summary"]["headline"])[0]  # the episode's main story, not its second item
            k = _keys(lead, _named(it["summary"].get("tickers"), lead))
            if k and k & seen_keys:
                repeats.add(it["id"])
            seen_keys |= k
        moves = moves_for(date, mkt, its)
        share_urls = {s["anchor"]: site_url + s["path"] for s in stories if s["date"] == date and s["anchor"]}
        slides = story_slides(hots.get(date), good)
        for sl in slides:  # each "Today in 60 seconds" card can be shared as a link to its own story page
            sl["share"] = share_urls.get(sl.get("anchor"), "")
        return {"date": date, "moves": moves, "moves_asof": (mkt or {}).get("as_of"), "heads_updated": heads.get(date, {}).get("updated"), "brief": briefs.get(date), "items": its, "story_slides": slides,
                "repeat_ids": repeats,
                "econ": econs.get(econ_day) if econ_day else None, "market": mkt, "hot": hots.get(date), "call_co": call_co,
                "quiz": quizzes.get(date), "earnings": earnings,
                "audio": audio.get(date) if (out / "audio" / f"{date}.mp3").exists() else None,
                "n_podcasts": len(srcs), "n_feeds": len(feeds),
                "by_id": {i["id"]: i for i in its}, "src_index": src_index,
                "pretty_date": dt.date.fromisoformat(date).strftime("%A, %B %-d, %Y"),
                "share_urls": share_urls,
                "listen_min": sum(_minutes(i["duration"]) for i in its)}

    today_iso = dt.date.today().isoformat()
    site_url = os.environ.get("SITE_URL", "https://stocksplain.app/")
    pages = []  # (path, lastmod) for sitemap.xml

    def render(name, path, prefix, lastmod=None, **ctx):
        canonical = site_url + ("" if path == "index.html" else path)
        (out / path).parent.mkdir(parents=True, exist_ok=True)
        (out / path).write_text(env.get_template(name).render(prefix=prefix, canonical=canonical, site_url=site_url, **ctx))
        if name not in ("admin.html", "empty.html", "unsubscribe.html"):
            pages.append((canonical, lastmod or today_iso))

    # One page per stock: every explained move we have, newest first (built from each day's snapshot + news).
    stock_hist = defaultdict(list)
    for d in sorted(markets):
        if markets[d].get("companies") or (markets[d].get("movers") or {}).get("day_gainers"):
            for m in moves_for(d, markets[d], days.get(d, []), limit=60):
                m["date"] = m.get("date") or d  # older snapshots didn't stamp each quote
                if not any(x["date"] == m["date"] for x in stock_hist[m["symbol"]]):
                    stock_hist[m["symbol"]].append(m)
    latest_cos = {c["symbol"]: c for d in sorted(markets) for c in markets[d].get("companies", [])}
    stock_slug = {sym: re.sub(r"[^A-Za-z0-9-]", "-", sym) for sym in stock_hist}
    env.globals["stock_slug"] = stock_slug  # Today's cards link to these pages

    for i, date in enumerate(dates):
        nav = {"newer": dates[i - 1] if i else None, "older": dates[i + 1] if i + 1 < len(dates) else None}
        render("day.html", f"days/{date}.html", "../", lastmod=date, **day_ctx(date), nav=nav)
    if dates:
        render("day.html", "index.html", "", lastmod=dates[0], **day_ctx(dates[0]),
               nav={"newer": None, "older": dates[1] if len(dates) > 1 else None}, is_home=True)
    else:
        render("empty.html", "index.html", "")
    render("archive.html", "archive.html", "",
           days=[{"date": d, **day_ctx(d)} for d in dates])
    render("glossary.html", "glossary.html", "", terms=glossary, topics=glossary_topics, word_of_day=word_of_day,
           letters=sorted({t["letter"] for t in glossary}))
    claims_ledger = json.loads((data / "claims.json").read_text()) if (data / "claims.json").exists() else []
    show_stats = {}
    for src in srcs:
        mine = [i for i in items if i["source_id"] == src["id"] and i["summary"]["worth_reading"]]
        latest = max(mine, key=lambda i: (i["digest_date"], i.get("published", "")), default=None)
        show_stats[src["id"]] = {"episodes": len(mine), "forecasts": sum(c["source"] == src["name"] for c in claims_ledger),
                                 "latest": {"title": latest["summary"]["headline"], "date": latest["digest_date"], "id": latest["id"]} if latest else None}
    latest_hot = hots.get(dates[0]) if dates else None
    used_today = {}
    if latest_hot:
        for t in latest_hot.get("topics", []):
            for hid in t.get("headline_ids", []):
                h = latest_hot.get("headlines", {}).get(hid)
                if h:
                    used_today[h["source"]] = used_today.get(h["source"], 0) + 1
    beats = [("markets", "Markets & companies", "📈"), ("economy", "Economy & the Fed", "🏛"), ("tech", "Technology", "🤖"),
             ("energy", "Energy & resources", "⚡"), ("policy", "Policy & politics", "🧾"), ("world", "World business", "🌍")]
    feed_groups = [{"key": k, "label": label, "emoji": e, "feeds": [f for f in feeds if f.get("beat", "markets") == k]} for k, label, e in beats]
    render("sources.html", "sources.html", "", sources=srcs, feeds=feeds, show_stats=show_stats, used_today=used_today,
           feed_groups=[g for g in feed_groups if g["feeds"]], src_index=src_index,
           n_episodes=sum(v["episodes"] for v in show_stats.values()), today=dates[0] if dates else None)
    render("about.html", "about.html", "", n_podcasts=len(srcs), n_feeds=len(feeds),
           arch=_arch_stats(root, data, items, hots), n_terms=len(glossary), n_lessons=sum(len(u["lessons"]) for u in json.loads(course_path.read_text())["units"]) if course_path.exists() else 0)
    render("play.html", "play.html", "")
    render("unsubscribe.html", "unsubscribe.html", "")
    render("admin.html", "admin.html", "")
    render("scorecard.html", "scorecard.html", "", **_scorecard(data))
    today_moves = day_ctx(dates[0])["moves"] if dates else []  # "Learn from today's market" on the Learn page
    render("learn.html", "learn.html", "", course=course, lessons=lessons, practice=practice, moves=today_moves[:3])
    for i, l in enumerate(lessons):  # one indexable page per lesson
        render("lesson.html", f"lessons/{l['slug']}.html", "../", l=l, total=len(lessons), all=lessons,
               next=lessons[i + 1] if i + 1 < len(lessons) else None)
    # One page per finance word ("What is a P/E ratio?"): what people actually search for, and what AI answers quote.
    for t in finance:
        if not t.get("page"):
            continue
        related = [r for r in finance if r["topic"] == t["topic"] and r is not t and r.get("page")]
        related = related[(sum(map(ord, t["term"])) % max(1, len(related))):][:8] or related[:8]
        render("term.html", f"glossary/{t['page']}", "../", t=t, related=related, n_terms=len(glossary))

    # One shareable page per story, with its own link-preview image (recent days only; older pages use the site's).
    newest = dates[0] if dates else None
    cutoff = (dt.date.today() - dt.timedelta(days=share.IMAGE_DAYS)).isoformat()
    for s in stories:
        d = s["date"]
        pretty = dt.date.fromisoformat(d).strftime("%a, %b %-d")
        later = sorted(m for m in markets if m >= d)
        mkt = markets.get(d) or (markets[later[0]] if later else None)
        by_sym = {c["symbol"]: c for c in (mkt or {}).get("companies", [])}
        quotes = [by_sym[t] for t in s["tickers"] if t in by_sym and by_sym[t].get("change_pct") is not None
                  and by_sym[t].get("date") == d]  # before the open, the snapshot still holds the last session's move
        og = None
        if d >= cutoff:
            try:
                share.image(s, out / s["path"].replace(".html", ".jpg"), pretty, {c["symbol"]: c["change_pct"] for c in quotes})
                og = site_url + s["path"].replace(".html", ".jpg")
            except Exception as e:  # a missing image only means the site's own preview picture is shown
                print(f"! preview image failed for {s['path']}: {e}")
        others = [o for o in stories if o["date"] == d and o is not s][:5]
        day_path = "index.html" if d == newest else f"days/{d}.html"
        render("story.html", s["path"], "../../", lastmod=d, s=s, others=others, quotes=quotes, og_image=og,
               pretty_date=dt.date.fromisoformat(d).strftime("%A, %B %-d, %Y"), day_path=day_path,
               is_latest=d == newest, has_quiz=bool(quizzes.get(d)), n_day=sum(o["date"] == d for o in stories))

    newest_mkt = max(markets) if markets else None
    stock_rows = []
    for sym, hist in stock_hist.items():
        hist = sorted(hist, key=lambda m: m["date"], reverse=True)
        last = hist[0]
        co = latest_cos.get(sym, {})
        page = f"stocks/{stock_slug[sym]}.html"
        og = None
        try:  # its own link-preview picture, so a shared stock page shows the move and the news
            social.stock_card(last, out / page.replace(".html", ".jpg"))
            og = site_url + page.replace(".html", ".jpg")
        except Exception as e:
            print(f"! stock preview failed for {sym}: {e}")
        pretty_d = dt.date.fromisoformat(last["date"]).strftime("%b %-d")
        render("stock.html", page, "../", lastmod=last["date"], sym=sym, coname=last["name"], hist=hist,
               last=last, is_today=last["date"] == newest_mkt, co=co, og_image=og,
               reddit=social.reddit_reply(last, site_url + page, pretty_d),
               pretty=lambda d: dt.date.fromisoformat(d).strftime("%a, %b %-d"))
        stock_rows.append({"sym": sym, "slug": stock_slug[sym], "name": last["name"], "n": len(hist), "last": last})
    stock_rows.sort(key=lambda r: (r["last"]["date"], abs(r["last"]["change_pct"])), reverse=True)
    if stock_rows:
        render("stocks.html", "stocks/index.html", "../", rows=stock_rows, newest=newest_mkt)
    # Today's social card + post text: the admin page shows them for posting by hand; prices.yml can post to X.
    if today_moves:
        d0 = today_moves[0]["date"] or dates[0]
        label = dt.date.fromisoformat(d0).strftime("%a, %b %-d")
        try:
            if social.card(today_moves, label, out / "social" / "latest.jpg"):
                when = "today" if d0 == dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat() else f"on {label}"
                (out / "social" / "latest.json").write_text(json.dumps({
                    "date": d0, "label": label, "text": social.post_text(today_moves, when),
                    # Instagram: a portrait card under a dated name (the API fetches it by URL, so it must not change
                    # under a post) and its caption. digest/instagram.py posts it after the close.
                    "ig_image": f"social/ig-{d0}.jpg" if social.ig_card(today_moves, label, out / "social" / f"ig-{d0}.jpg") else None,
                    "ig_caption": social.ig_caption(today_moves, when),
                    # The carousel (real chart, what happened, the lesson, other movers); instagram.py prefers it.
                    "ig_slides": [f"social/{n}" for n in carousel.build(today_moves, label, out / "social", f"ig-{d0}")],
                    "ig_carousel_caption": carousel.caption(today_moves, label, when),
                    "moves": [{"symbol": m["symbol"], "change_pct": round(m["change_pct"], 2), "reason": m["reason"]["title"]}
                              for m in today_moves[:3]]}, indent=1))
            (out / "social" / "moves.json").write_text(json.dumps(today_moves, default=str))  # for previews/debugging
        except Exception as e:
            print(f"! social card failed: {e}")

    # Backfill (owner-run, local): SOCIAL_BACKFILL=N writes past days' cards to assets/social/<date>/ for review and
    # one-off posting. Committed assets/social is copied into the site so Instagram can fetch the images by URL.
    nback = int(os.environ.get("SOCIAL_BACKFILL") or 0)
    for d in dates[1:nback + 1]:
        try:
            mv = day_ctx(d)["moves"]
            if not mv:
                continue
            bdir = root / "assets" / "social" / d
            bdir.mkdir(parents=True, exist_ok=True)
            lab = dt.date.fromisoformat(d).strftime("%a, %b %-d")
            slides = carousel.build(mv, lab, bdir, f"ig-{d}")
            single = social.ig_card(mv, lab, bdir / f"ig-{d}.jpg")
            (bdir / "moves.json").write_text(json.dumps(mv, default=str))
            (bdir / "post.json").write_text(json.dumps({
                "date": d, "label": lab, "text": social.post_text(mv, f"on {lab}"),
                "ig_slides": [f"social/{d}/{n}" for n in slides], "ig_image": f"social/{d}/ig-{d}.jpg" if single else None,
                "ig_caption": carousel.caption(mv, lab, f"on {lab}") if slides else social.ig_caption(mv, f"on {lab}"),
                "moves": [{"symbol": m["symbol"], "change_pct": round(m["change_pct"], 2), "reason": m["reason"]["title"],
                           "strong": m["reason"].get("strong"), "source": (m["reason"].get("links") or [{}])[0].get("source")}
                          for m in mv[:5]]}, indent=1, default=str))
        except Exception as e:
            print(f"! backfill {d} failed: {e}")
    if (root / "assets" / "social").exists():
        shutil.copytree(root / "assets" / "social", out / "social", dirs_exist_ok=True)

    # Search engines: sitemap of every public page, and robots.txt pointing to it (admin stays out).
    urls = "".join(f"<url><loc>{u}</loc><lastmod>{m}</lastmod></url>" for u, m in pages)
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>'
                                     f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
    # Short, branded link for the Android app: stocksplain.app/android → the newest GitHub release.
    rel = "https://github.com/litaPhsinaM/stocksplain/releases/latest"
    (out / "android").mkdir(exist_ok=True)
    (out / "android" / "index.html").write_text(
        f'<!doctype html><meta charset="utf-8"><title>Stocksplain for Android</title>'
        f'<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={rel}">'
        f'<script>location.replace("{rel}")</script><p>Opening the Stocksplain Android download… '
        f'<a href="{rel}">Tap here if nothing happens</a>.</p>')
    # Google News sitemap: the last two days' story pages (what Google News and "Top stories" pick up quickly).
    from xml.sax.saxutils import escape as xesc
    recent = [s for s in stories if s["date"] >= (dt.date.today() - dt.timedelta(days=2)).isoformat()]
    news = "".join(f"<url><loc>{site_url}{s['path']}</loc><news:news><news:publication><news:name>Stocksplain</news:name>"
                   f"<news:language>en</news:language></news:publication><news:publication_date>{s['date']}</news:publication_date>"
                   f"<news:title>{xesc(s['title'])}</news:title></news:news></url>" for s in recent)
    (out / "sitemap-news.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
                                          f'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">{news}</urlset>\n')
    (out / "robots.txt").write_text(f"User-agent: *\nDisallow: /admin.html\nSitemap: {site_url}sitemap.xml\n"
                                    f"Sitemap: {site_url}sitemap-news.xml\n")
    # IndexNow: proves we own the site, so scripts/indexnow.py can tell Bing (which feeds ChatGPT search, Copilot and
    # DuckDuckGo), Yandex and others about new pages the minute they're published.
    (out / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY)
    # llms.txt: a plain map of the site for AI assistants and AI search.
    (out / "llms.txt").write_text(
        "# Stocksplain\n\n> The market, decoded: why stocks moved today, matched to the news around each move, plus free "
        "lessons and a glossary. Every number is checked against its source. Education, not financial advice.\n\n"
        f"- [Today's market news explained]({site_url}): top stories, podcast summaries, quiz, audio briefing\n"
        f"- [Archive of every day]({site_url}archive.html)\n"
        f"- [Free beginner investing course]({site_url}learn.html): {len(lessons)} lessons\n"
        f"- [Investing glossary]({site_url}glossary.html): finance terms in plain English\n"
        f"- [Pundit scorecard]({site_url}scorecard.html): how podcast forecasts turned out\n"
        f"- [Sources]({site_url}sources.html) and [About]({site_url}about.html)\n\n## Latest stories\n\n"
        + "".join(f"- [{s['title']}]({site_url}{s['path']}): {s['text'][:160]}\n" for s in stories[:15]))
    (out / "search.json").write_text(json.dumps(_search_index(items, hots, glossary, markets), separators=(",", ":")))
    old = root / "site.old"
    if old.exists():
        shutil.rmtree(old)
    if final.exists():
        final.rename(old)
    out.rename(final)
    shutil.rmtree(old, ignore_errors=True)
    print(f"Built site: {len(dates)} days, {len(items)} items, {len(glossary)} glossary terms → {final}/index.html")
