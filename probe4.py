# -*- coding: utf-8 -*-
"""临时探针：在 Actions runner 上测 X 数据的无凭据获取路径。"""
import re
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

TARGETS = [
    ("jina-x", "https://r.jina.ai/https://x.com/trailblazers"),
    ("jina-twitter", "https://r.jina.ai/https://twitter.com/trailblazers"),
    ("jina-synd", "https://r.jina.ai/https://syndication.twitter.com/srv/timeline-profile/screen-name/trailblazers"),
    ("synd-srv", "https://syndication.twitter.com/srv/timeline-profile/screen-name/trailblazers"),
    ("synd-cdn", "https://cdn.syndication.twimg.com/timeline/profile?screen_name=trailblazers&with_replies=false&count=20"),
    ("twiiit", "https://twiiit.com/trailblazers"),
    ("nitter-net", "https://nitter.net/trailblazers"),
    ("rsshub", "https://rsshub.app/twitter/user/trailblazers"),
]


def get(url, timeout=30):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, len(body), body.decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        body = e.read()
        return e.code, len(body), body.decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", 0, str(e)


def look(body):
    hits = []
    for kw in ("full_text", "tweet_text", "__NEXT_DATA__", "timeline-item",
               "Portland Trail Blazers", "login", "Sign in"):
        if kw.lower() in body.lower():
            hits.append(kw)
    m = re.search(r"<title>([^<]{0,90})</title>", body, re.I)
    return hits, (m.group(1).strip() if m else "")


for name, url in TARGETS:
    st, size, body = get(url)
    hits, title = look(body)
    print("=== %-12s %s  %dB  hits=%s  title=%r" % (name, st, size, ",".join(hits), title))
    if isinstance(st, int) and st == 200 and size > 500:
        print("    head:", re.sub(r"\s+", " ", body[:260]))
