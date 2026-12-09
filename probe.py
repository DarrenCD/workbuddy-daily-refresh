# -*- coding: utf-8 -*-
"""临时探针 #3：渲染代理能否绕过机房 IP 封锁。跑完可删。"""
import urllib.request, urllib.error, re, time

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

TESTS = [
    ("jina-xcancel-html", "https://r.jina.ai/https://xcancel.com/trailblazers",
     {"X-Return-Format": "html", "Accept": "text/html"}),
    ("jina-xcancel-md",   "https://r.jina.ai/https://xcancel.com/trailblazers",
     {"Accept": "text/plain"}),
    ("jina-twstalker",    "https://r.jina.ai/https://twstalker.com/trailblazers",
     {"X-Return-Format": "html", "Accept": "text/html"}),
    ("jina-tiek",         "https://r.jina.ai/https://nitter.tiekoetter.com/trailblazers",
     {"X-Return-Format": "html", "Accept": "text/html"}),
]

for name, url, extra in TESTS:
    h = {"User-Agent": UA}
    h.update(extra)
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=45) as r:
            txt = r.read().decode("utf-8", "ignore")
            keys = [k for k in ("tweet-content", "timeline-item", "status__content", "tweet_text", "Title:") if k in txt]
            print("OK   %-18s %s %7d chars %.1fs keys=%s\n     %s\n" %
                  (name, r.status, len(txt), time.time() - t0, keys,
                   re.sub(r"\s+", " ", txt)[:320]))
    except urllib.error.HTTPError as e:
        print("HTTP %-18s %s %.1fs %s\n" % (name, e.code, time.time() - t0, str(e.reason)[:60]))
    except Exception as e:
        print("ERR  %-18s %s\n" % (name, str(e)[:90]))
