# -*- coding: utf-8 -*-
"""探针 #5：确认 jina 代理返回的 X 页面里是否有真实推文正文。"""
import re
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
BOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"

URLS = [
    ("jina-twitter", "https://r.jina.ai/https://twitter.com/trailblazers", UA),
    ("jina-xraw", "https://r.jina.ai/https://x.com/trailblazers", UA),
    ("x-googlebot", "https://x.com/trailblazers", BOT),
    ("jina-shams", "https://r.jina.ai/https://twitter.com/ShamsCharania", UA),
]


def get(url, ua, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", str(e)


for name, url, ua in URLS:
    st, body = get(url, ua)
    print("=" * 70)
    print("%s -> %s  %dB" % (name, st, len(body)))
    # 找有没有像推文正文的段落
    lines = [l.strip() for l in body.splitlines() if len(l.strip()) > 25]
    keep = [l for l in lines if not l.startswith(("[", "|", "!", "#")) and "http" not in l[:30]]
    print("候选正文行数:", len(keep))
    for l in keep[:12]:
        print("   >", l[:180])
    low = body.lower()
    for kw in ("log in to see", "sign up", "something went wrong", "rate limit", "no tweets"):
        if kw in low:
            print("  [wall]", kw)
