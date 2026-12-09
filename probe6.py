# -*- coding: utf-8 -*-
"""探针 #6：摸清 jina 代理抓 X 的规律（哪些账号/哪些 URL 变体能出正文）。"""
import re
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

CASES = [
    ("shams(base)", "https://r.jina.ai/https://x.com/ShamsCharania", {}),
    ("blazers(again)", "https://r.jina.ai/https://x.com/trailblazers", {}),
    ("blazers(nocache)", "https://r.jina.ai/https://x.com/trailblazers", {"x-no-cache": "true"}),
    ("blazers(mobile)", "https://r.jina.ai/https://mobile.twitter.com/trailblazers", {}),
    ("blazers(replies)", "https://r.jina.ai/https://x.com/trailblazers/with_replies", {}),
    ("pr(base)", "https://r.jina.ai/https://x.com/TrailBlazersPR", {}),
    ("pr(nocache)", "https://r.jina.ai/https://x.com/TrailBlazersPR", {"x-no-cache": "true"}),
]

NAVY = ("Title:", "Posts Posts", "See what", "Continue with", "Scan to get", "Log in",
        "Sign up", "Something went wrong", "Don't miss", "Terms of", "Privacy")


def get(url, extra, timeout=45):
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    h.update(extra)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", str(e)


def posts_of(body):
    out = []
    for l in body.splitlines():
        l = l.strip()
        if len(l) < 40 or l.startswith(NAVY) or "blob:http" in l or l.startswith("!["):
            continue
        if re.match(r"^\W", l):
            continue
        out.append(l)
    return out


for name, url, extra in CASES:
    st, body = get(url, extra)
    ps = posts_of(body)
    print("=" * 72)
    print("%-18s %s %dB  正文候选=%d" % (name, st, len(body), len(ps)))
    for p in ps[:6]:
        print("   >", p[:200])

print("=" * 72)
print("---- 完整样本（Shams，用于写解析器）----")
st, body = get("https://r.jina.ai/https://x.com/ShamsCharania", {"x-no-cache": "true"})
print(body[:3500])
