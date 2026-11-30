"""Tell search engines about today's new pages right after the site is published (IndexNow: Bing, Yandex, Seznam,
Naver; Bing's index also feeds ChatGPT search, Copilot and DuckDuckGo). Google doesn't use IndexNow: it reads
sitemap.xml and sitemap-news.xml once the site is verified in Google Search Console.
Run by the report job in .github/workflows/daily.yml. Never fails the run."""
import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from digest.build import INDEXNOW_KEY  # noqa: E402
from digest import share  # noqa: E402

SITE, DATA = "https://stocksplain.app/", Path(__file__).resolve().parent.parent / "data"
day = dt.date.today().isoformat()
load = lambda sub: {p.stem: json.loads(p.read_text()) for p in (DATA / sub).glob(f"{day}.json")}
items = {day: [json.loads(p.read_text()) for p in (DATA / "items").glob("*.json")]}
items[day] = [i for i in items[day] if i["digest_date"] == day]
stories = share.collect(load("hot"), load("hot_earlier"), items)
urls = [SITE, f"{SITE}days/{day}.html", f"{SITE}archive.html"] + [SITE + s["path"] for s in stories]
body = json.dumps({"host": "stocksplain.app", "key": INDEXNOW_KEY, "keyLocation": f"{SITE}{INDEXNOW_KEY}.txt", "urlList": urls[:500]})
try:
    r = urllib.request.urlopen(urllib.request.Request("https://api.indexnow.org/indexnow", data=body.encode(),
                               headers={"Content-Type": "application/json; charset=utf-8"}), timeout=30)
    print(f"IndexNow: told search engines about {len(urls)} pages ({r.status})")
except Exception as e:
    print(f"IndexNow failed (harmless, next run tries again): {e}")
