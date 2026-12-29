# -*- coding: utf-8 -*-
"""临时探针：从 GHA runner 探测可用的 X 抓取源。验证完删除。"""
import json, time, urllib.request, urllib.error, urllib.parse, re

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/124.0")

def get(url, headers=None, data=None, timeout=25):
    h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*", "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        h.update(headers)
    t = time.time()
    try:
        req = urllib.request.Request(url, headers=h, data=data)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return {"url": url, "status": r.status, "len": len(b), "sec": round(time.time() - t, 1),
                    "body": b.decode("utf-8", "ignore")}
    except urllib.error.HTTPError as e:
        b = e.read() if hasattr(e, "read") else b""
        return {"url": url, "status": e.code, "len": len(b), "sec": round(time.time() - t, 1),
                "body": b.decode("utf-8", "ignore")[:400], "err": "HTTPError"}
    except Exception as e:
        return {"url": url, "status": 0, "len": 0, "sec": round(time.time() - t, 1), "err": "%s: %s" % (type(e).__name__, str(e)[:120])}

def brief(r, n=300):
    body = (r.get("body") or "").replace("\n", " ")
    flags = []
    for kw in ["__NEXT_DATA__", "timeline", "tweet", "entries", "Log in", "login", "protected", "Rate limit", "rss", "<item>", "guest"]:
        if kw.lower() in body.lower():
            flags.append(kw)
    print("  status=%s len=%s sec=%s err=%s flags=%s" % (r.get("status"), r.get("len"), r.get("sec"), r.get("err"), ",".join(flags)))
    print("    head: %s" % body[:n])

handle = "ShamsCharania"
print("==== 1. syndication timeline-profile ====")
for u in [
    "https://syndication.twitter.com/srv/timeline-profile/screen-name/%s" % handle,
    "https://syndication.twitter.com/srv/timeline-profile/screen-name/%s?showHeader=false&showReplies=false&lang=en" % handle,
]:
    brief(get(u))

print("==== 2. cdn.syndication ====")
brief(get("https://cdn.syndication.twimg.com/timeline/profile?screen_name=%s&with_replies=false&dnt=false" % handle))

print("==== 3. rsshub public ====")
for base in ["https://rsshub.app", "https://rsshub.rssforever.com", "https://rsshub.pseudoyu.com",
             "https://rsshub.ktachibana.party", "https://rsshub.email-once.com", "https://rsshub.feeded.xyz",
             "https://rsshub.umzzz.com", "https://rsshub.vtran.io", "https://rsshub.liumingye.cn"]:
    brief(get(base + "/twitter/user/" + handle, timeout=20), 160)

print("==== 4. nitter instances ====")
for base in ["https://nitter.net", "https://xcancel.com", "https://nitter.poast.org",
             "https://nitter.privacyredirect.com", "https://lightbrd.com", "https://nitter.tiekoetter.com",
             "https://nitter.space", "https://nitter.catsarch.com", "https://nitter.kavin.rocks"]:
    r = get(base + "/" + handle, timeout=18)
    brief(r, 120)

print("==== 5. x.com direct ====")
for ua in [UA, "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"]:
    r = get("https://x.com/%s" % handle, headers={"User-Agent": ua})
    print("  UA=%s" % ua[:40]); brief(r, 160)

print("==== 6. guest token ====")
BEARER = "AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
r = get("https://api.twitter.com/1.1/guest/activate.json", headers={"Authorization": "Bearer " + BEARER}, data=b"")
brief(r, 200)
if r.get("status") == 200:
    try:
        gt = json.loads(r["body"]).get("guest_token")
        print("  guest_token=%s" % (gt[:12] if gt else None))
        # 尝试 v1.1 user timeline / v2 user by username / graphql
        h2 = {"Authorization": "Bearer " + BEARER, "x-guest-token": gt or ""}
        brief(get("https://api.twitter.com/1.1/statuses/user_timeline.json?screen_name=%s&count=5&tweet_mode=extended" % handle, headers=h2), 250)
        brief(get("https://api.twitter.com/2/users/by/username/%s" % handle, headers=h2), 250)
    except Exception as e:
        print("  parse err", e)

print("==== 7. fxtwitter / vxtwitter ====")
brief(get("https://api.fxtwitter.com/%s" % handle), 250)

print("==== 8. nitter status api ====")
r = get("https://status.d420.de/api/v1/instances")
brief(r, 400)

print("==== 9. google news rss ====")
brief(get("https://news.google.com/rss/search?q=site%%3Ax.com%%2F%s&hl=en-US&gl=US&ceid=US:en" % handle), 400)

print("==== 10. socialdata no key ====")
brief(get("https://api.socialdata.tools/twitter/user/%s" % handle), 200)
print("PROBE_DONE")
