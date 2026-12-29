# -*- coding: utf-8 -*-
"""临时探针 5：fxtwitter 字段与限流。验证完删除。"""
import json, time, urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/124.0"

def get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except Exception as e:
        return 0, str(e)[:100]

ids = [("ShamsCharania", "2137657744400286059"), ("trailblazers", "2137376385702519111"),
       ("TrailBlazersPR", "2137716084946198936")]
for h, i in ids:
    t = time.time()
    st, body = get("https://api.fxtwitter.com/%s/status/%s" % (h, i))
    print("== %s/%s status=%s sec=%.1f len=%d" % (h, i, st, time.time() - t, len(body)))
    try:
        d = json.loads(body)
        tw = d.get("tweet") or {}
        print("  tweet keys:", sorted(tw.keys()))
        print("  stats:", {k: tw.get(k) for k in ("likes", "replies", "retweets", "views", "bookmarks", "quotes", "created_at", "created_timestamp", "lang", "source")})
        print("  text head:", (tw.get("text") or "")[:80].replace("\n", " "))
    except Exception as e:
        print("  parse err", e, body[:200])
    time.sleep(0.6)
print("PROBE5_DONE")
