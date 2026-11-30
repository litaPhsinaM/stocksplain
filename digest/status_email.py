"""The owner's status email: after each daily run (morning and midday), a short plain-English report of what readers
see now, anything that went wrong (what it means, and what happens next), and how the app is doing with people.

Sent to OWNER_EMAIL, or to the Stocksplain address itself (SMTP_USER) when that isn't set. Reads only: the run log
written by run.py (data/runlog/), the published data files, the database (counts only, no addresses) and GitHub's
list of price-job runs. Run by the `report` job in .github/workflows/daily.yml.

Preview locally: python -m digest.status_email --preview /tmp/status.html
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = "https://stocksplain.app/"

# Raw error text → what it means, in words anyone understands.
_PLAIN = [
    (("no gemini model answered", "503", "unavailable", "overloaded", "high demand"),
     "Google's AI (Gemini), which writes our summaries, was overloaded."),
    (("quota", "429", "resource_exhausted"), "We used up today's free allowance with Google's AI (Gemini)."),
    (("too short",), "The podcast audio couldn't be turned into text properly (the episode may be audio-only music, "
                     "a trailer, or the download was cut off)."),
    (("timed out", "timeout", "deadline"), "A step took too long and was stopped."),
    (("check", "mismatch", "not in the transcript", "unsupported"), "Our fact checker rejected the AI's summary "
                                                                    "(a number or name didn't match the source), so it wasn't published."),
    (("download", "http error", "404", "403", "connection"), "The podcast or news website didn't respond."),
]


def plain(why: str) -> str:
    w = (why or "").lower()
    for keys, text in _PLAIN:
        if any(k in w for k in keys):
            return text
    return "Something unexpected went wrong (technical details below)."


def _load(sub: str, day: str):
    p = DATA / sub / f"{day}.json"
    return json.loads(p.read_text()) if p.exists() else None


def published(day: str) -> dict:
    items = [json.loads(p.read_text()) for p in (DATA / "items").glob("*.json")]
    today = [i for i in items if i["digest_date"] == day and i["summary"]["worth_reading"]]
    hot = _load("hot", day) or {}
    return {"episodes": len(today), "sources": len({i["source_name"] for i in today}),
            "top": [t["title"] for t in hot.get("topics", [])], "hot_updated": hot.get("updated"),
            "brief": _load("briefs", day) is not None, "quiz": _load("quiz", day) is not None,
            "audio": (DATA / "audio" / f"{day}.mp3").exists()}


def audience(db_url: str | None) -> dict | None:
    """Counts for the last 24 hours (and a 7-day line). Never reads email addresses."""
    if not db_url:
        return None
    try:
        import psycopg
        with psycopg.connect(db_url, connect_timeout=20) as c:
            one = lambda q: c.execute(q).fetchone()[0]
            since = "now() - interval '24 hours'"
            return {
                "devices": one(f"select count(distinct device) from public.events where event='open' and created_at > {since}"),
                # Opened AND did something (read, swiped, listened, quiz...): real people, not crawlers that load the page.
                "engaged": one(f"select count(distinct device) from public.events where event <> 'open' and created_at > {since}"),
                "by_platform": dict(c.execute(f"select coalesce(platform,'web'), count(distinct device) from public.events "
                                              f"where event='open' and created_at > {since} group by 1 order by 2 desc").fetchall()),
                "week": [r[1] for r in c.execute(
                    "select d::date, (select count(distinct device) from public.events e where e.event='open' "
                    "and e.created_at::date = d::date) from generate_series(current_date - 6, current_date, '1 day') d order by 1").fetchall()],
                "new_accounts": one(f"select count(*) from auth.users where created_at > {since}"),
                "accounts": one("select count(*) from auth.users where coalesce(raw_app_meta_data->>'provider','') <> 'bot'"),
                "subscribers": one("select count(*) from public.email_prefs where daily"),
                "shares": one(f"select count(*) from public.events where event='share' and created_at > {since}"),
                "share_visits": one(f"select count(distinct device) from public.events where event='open' "
                                    f"and props->>'src' in ('share','story') and created_at > {since}"),
                "quiz": one(f"select count(distinct device) from public.events where event like 'quiz%' and created_at > {since}"),
                "signin_errors": [r[0] for r in c.execute(
                    f"select props->>'msg' from public.events where event='signin_email_error' and created_at > {since}").fetchall()],
            }
    except Exception as e:
        return {"error": str(e)[:150]}


def price_jobs() -> dict | None:
    """How the 15-minute price updates went over the last 24 hours (GitHub's run list)."""
    tok, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (tok and repo):
        return None
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = f"https://api.github.com/repos/{repo}/actions/workflows/prices.yml/runs?per_page=100&created=%3E{since}"
    try:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
        runs = json.load(urllib.request.urlopen(req, timeout=30))["workflow_runs"]
    except Exception:
        return None
    done = [r for r in runs if r["status"] == "completed"]
    return {"ok": sum(r["conclusion"] == "success" for r in done), "failed": sum(r["conclusion"] == "failure" for r in done),
            "skipped": sum(r["conclusion"] in ("cancelled", "skipped") for r in done)}


def compose(day: str, edition: str, results: dict, aud: dict | None, prices: dict | None) -> dict:
    log = json.loads(p.read_text()) if (p := DATA / "runlog" / f"{day}-{edition}.json").exists() else {}
    pub = published(day)
    when = "Morning" if edition == "am" else "Midday"
    issues = []   # (headline, what it means, what happens next, technical detail)

    finished = "finished" in log.get("steps", [])
    if results.get("digest") not in ("success", None) or (log and not finished):
        issues.append(("The run didn't finish",
                       "It was stopped before the end (usually because Google's AI was slow and it ran out of time). "
                       "Everything it finished before that was saved and published.",
                       "The next run picks up whatever was left.", f"job result: {results.get('digest')}"))
    if results.get("deploy") == "failure":
        issues.append(("The website didn't update", "GitHub, which hosts the site, refused the update (usually a short "
                       "outage on their side). Readers still see the previous version.",
                       "The price job republishes the site every 15 minutes while the market is open, so it usually fixes itself.",
                       "deploy job failed"))
    for p in log.get("problems", []):
        issues.append((f"The {p['step']} couldn't be written", plain(p["why"]),
                       "It's retried automatically in the next run." if p["step"] != "market prices"
                       else "Prices refresh every 15 minutes anyway.", p["why"]))
    failed = log.get("episodes_failed", [])
    if failed:
        reasons = {plain(f["why"]) for f in failed}
        issues.append((f"{len(failed)} podcast episode{'s' if len(failed) > 1 else ''} couldn't be summarized",
                       " ".join(reasons), "They're tried again in the next run.",
                       "; ".join(f"{f['episode']}: {f['why'][:90]}" for f in failed)))
    if left := log.get("episodes_left", []):
        issues.append((f"{len(left)} episode{'s' if len(left) > 1 else ''} left for next time",
                       "The run has a time limit and stopped starting new episodes, so the rest of the day still got published.",
                       "The next run does them first.", "; ".join(left)))
    if aud and aud.get("signin_errors"):
        issues.append((f"{len(aud['signin_errors'])} sign-in email{'s' if len(aud['signin_errors']) > 1 else ''} failed to send",
                       "Someone tried to sign in or subscribe and the email didn't go out, so they couldn't finish.",
                       "Check the Supabase email (SMTP) settings, or ask Claude to look.", "; ".join(set(aud["signin_errors"]))))
    if prices and prices["failed"]:
        issues.append((f"{prices['failed']} price update{'s' if prices['failed'] > 1 else ''} failed in the last 24 hours",
                       "Usually a short GitHub or Yahoo hiccup; the next update 15 minutes later catches up.",
                       "Nothing to do unless this number is large.", f"{prices['ok']} succeeded"))

    backups = {k: v for k, v in (log.get("backups") or {}).items() if v}
    missing = [name for name, ok in (("daily brief", pub["brief"]), ("quiz", pub["quiz"]), ("audio briefing", pub["audio"])) if not ok]
    serious = any(i[0].startswith(("The run didn't", "The website didn't")) for i in issues) or missing
    status = "❌" if serious and (results.get("digest") == "failure" or not pub["top"]) else "⚠️" if issues or missing else "✅"
    word = {"✅": "all good", "⚠️": f"{len(issues) + len(missing)} thing{'s' if len(issues) + len(missing) != 1 else ''} to know",
            "❌": "needs a look"}[status]
    pretty = dt.date.fromisoformat(day).strftime("%A, %B %-d")
    subject = f"{status} {when} run: {word} · {pub['episodes']} stories, {len(pub['top'])} top stories"

    # ---------- plain text ----------
    t = [f"Stocksplain {when.lower()} run for {pretty}: {word}.", ""]
    t += ["WHAT READERS SEE NOW",
          f"- {pub['episodes']} podcast stories from {pub['sources']} shows, {len(pub['top'])} top stories"
          + (f" (updated {pub['hot_updated']})" if pub["hot_updated"] else ""),
          f"- Daily brief: {'yes' if pub['brief'] else 'MISSING'} · Quiz: {'yes' if pub['quiz'] else 'MISSING'} · "
          f"Audio: {'yes' if pub['audio'] else 'MISSING'}"]
    t += [f"  • {x}" for x in pub["top"][:5]]
    if backups:
        t += ["", "BACKUP AI", f"- Google's AI was struggling, so {', '.join(f'{k} wrote {v} job(s)' for k, v in backups.items())}. "
                               "Same fact checks applied."]
    if issues:
        t += ["", "ISSUES"]
        for head, means, nxt, tech in issues:
            t += [f"- {head}", f"  What it means: {means}", f"  What happens next: {nxt}", f"  (details: {tech})"]
    if missing and not any("couldn't be written" in i[0] for i in issues):
        t += ["", "Not published yet: " + ", ".join(missing) + ". A later run fills these in."]
    if aud and "error" not in aud:
        t += ["", "PEOPLE (last 24 hours)",
              f"- {aud['devices']} devices opened the app ({', '.join(f'{v} {k}' for k, v in aud['by_platform'].items()) or 'none'}); "
              f"{aud['engaged']} of them actually read, swiped, listened or played (the rest may be robots)",
              f"- Last 7 days, devices per day: {' → '.join(map(str, aud['week']))}",
              f"- {aud['new_accounts']} new accounts ({aud['accounts']} total) · {aud['subscribers']} daily-email subscribers",
              f"- {aud['shares']} shares · {aud['share_visits']} visitors came from a shared story · {aud['quiz']} took a quiz"]
    if prices:
        t += [f"- Price updates: {prices['ok']} OK, {prices['failed']} failed (last 24 hours)"]
    t += ["", f"Open the app: {SITE}", "This report is sent automatically after each daily run."]

    # ---------- HTML ----------
    e = html.escape
    F = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    color = {"✅": "#0b7a0b", "⚠️": "#8a5a00", "❌": "#c0302f"}[status]
    tick = lambda ok: f"<span style='color:{'#0b7a0b' if ok else '#c0302f'};font-weight:700'>{'✓' if ok else '✗ missing'}</span>"
    sec = lambda title, body: (f"<tr><td style='padding:18px 22px 0'><div style='font:700 12px/1 {F};letter-spacing:.08em;"
                               f"text-transform:uppercase;color:#6b6a65;margin-bottom:8px'>{title}</div>{body}</td></tr>")
    h = [f"<div style='background:#f4f3ef;padding:16px 0'><table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
         f"style='max-width:560px;margin:0 auto;background:#fff;border-radius:14px;border:1px solid #e4e2dc;font:15px/1.5 {F};color:#121211'>",
         f"<tr><td style='padding:22px 22px 0'><div style='font:600 13px/1 {F};color:#6b6a65'>Stocksplain · {e(when)} run · {e(pretty)}</div>"
         f"<div style='font:800 24px/1.25 {F};color:{color};margin-top:8px'>{status} {e(word[:1].upper() + word[1:])}</div></td></tr>"]
    top = "".join(f"<li style='margin:2px 0'>{e(x)}</li>" for x in pub["top"][:5])
    h.append(sec("What readers see now",
                 f"<div>{pub['episodes']} podcast stories from {pub['sources']} shows · {len(pub['top'])} top stories"
                 f"{' (updated ' + e(pub['hot_updated']) + ')' if pub['hot_updated'] else ''}</div>"
                 f"<div style='margin-top:4px'>Brief {tick(pub['brief'])} &nbsp; Quiz {tick(pub['quiz'])} &nbsp; Audio {tick(pub['audio'])}</div>"
                 f"<ul style='margin:8px 0 0;padding-left:18px;color:#45443f'>{top}</ul>"))
    if backups:
        h.append(sec("Backup AI", f"<div>Google's AI was struggling, so {e(', '.join(f'{k} wrote {v} job(s)' for k, v in backups.items()))}. "
                                  "The same fact checks were applied.</div>"))
    if issues:
        body = "".join(
            f"<div style='border-left:3px solid {color};padding:2px 0 2px 12px;margin:0 0 14px'>"
            f"<div style='font-weight:700'>{e(head)}</div><div style='color:#33332f'><b>What it means:</b> {e(means)}</div>"
            f"<div style='color:#33332f'><b>Next:</b> {e(nxt)}</div><div style='font-size:12px;color:#8f8e86;margin-top:2px'>{e(tech)}</div></div>"
            for head, means, nxt, tech in issues)
        h.append(sec("Issues", body))
    elif status == "✅":
        h.append(sec("Issues", "<div>None. Everything ran and published normally. 🎉</div>"))
    if aud and "error" not in aud:
        mx = max(aud["week"] or [1]) or 1
        bars = "".join(f"<td valign='bottom' style='padding:0 2px'><div style='background:#1f6f5c;width:22px;height:{max(3, int(40 * v / mx))}px;"
                       f"border-radius:3px'></div><div style='font-size:11px;color:#6b6a65;text-align:center'>{v}</div></td>" for v in aud["week"])
        stat = lambda n, label: (f"<td style='padding:8px 10px;background:#f8f7f4;border-radius:10px'><div style='font:800 20px/1 {F}'>{n}</div>"
                                 f"<div style='font-size:12px;color:#6b6a65'>{label}</div></td>")
        h.append(sec("People · last 24 hours",
                     f"<table role='presentation' cellspacing='6' style='margin-left:-6px'><tr>{stat(aud['devices'], 'devices opened')}"
                     f"{stat(aud['engaged'], 'actually used it')}{stat(aud['new_accounts'], 'new accounts')}{stat(aud['shares'], 'shares')}{stat(aud['share_visits'], 'came from shares')}</tr></table>"
                     f"<div style='font-size:13px;color:#45443f;margin-top:6px'>{aud['accounts']} accounts · {aud['subscribers']} daily-email "
                     f"subscribers · {aud['quiz']} took a quiz · "
                     f"{e(', '.join(f'{v} {k}' for k, v in aud['by_platform'].items()) or 'no opens')}</div>"
                     f"<div style='font-size:12px;color:#6b6a65;margin-top:10px'>Devices per day, last 7 days</div>"
                     f"<table role='presentation' cellpadding='0' cellspacing='0'><tr>{bars}</tr></table>"
                     + (f"<div style='font-size:13px;color:#45443f;margin-top:8px'>Price updates (24h): {prices['ok']} OK, {prices['failed']} failed</div>" if prices else "")))
    h.append(f"<tr><td style='padding:18px 22px 22px'><a href='{SITE}' style='display:inline-block;background:#1f6f5c;color:#fff;"
             f"text-decoration:none;font-weight:700;padding:10px 16px;border-radius:99px'>Open Stocksplain →</a>"
             f"<div style='font-size:12px;color:#8f8e86;margin-top:12px'>Sent automatically after each daily run.</div></td></tr></table></div>")
    return {"subject": subject, "text": "\n".join(t), "html": "".join(h)}


def send(msg: dict):
    import smtplib
    import ssl
    from email.message import EmailMessage
    user, pw = os.environ["SMTP_USER"].strip(), os.environ["SMTP_PASS"].replace(" ", "").strip()
    to = (os.environ.get("OWNER_EMAIL") or user).strip()
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = f"Stocksplain status <{user}>", to, msg["subject"]
    m.set_content(msg["text"])
    m.add_alternative(msg["html"], subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(user, pw)
        s.send_message(m)


def main():
    from digest import hours
    now = dt.datetime.now(hours.NY)
    day = os.environ.get("REPORT_DAY") or now.date().isoformat()
    edition = os.environ.get("REPORT_EDITION") or ("pm" if now.hour >= 12 else "am")
    results = {k: os.environ.get(f"RESULT_{k.upper()}") for k in ("digest", "deploy", "email")}
    msg = compose(day, edition, results, audience(os.environ.get("SUPABASE_DB_URL")), price_jobs())
    if len(sys.argv) > 2 and sys.argv[1] == "--preview":
        Path(sys.argv[2]).write_text(msg["html"])
        print(msg["subject"]); print(msg["text"])
        return
    if not (os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS")):
        print("No SMTP_USER / SMTP_PASS: status email skipped"); print(msg["text"])
        return
    send(msg)
    print(f"Sent: {msg['subject']}")


if __name__ == "__main__":
    main()
