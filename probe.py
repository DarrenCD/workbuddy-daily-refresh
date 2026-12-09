# -*- coding: utf-8 -*-
"""临时探针：在 GHA runner 上测哪些 X 数据源可达。跑完可删。"""
import urllib.request, urllib.error, time

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

TARGETS = [
    ("syndication",  "https://syndication.twitter.com/srv/timeline-profile/screen-name/trailblazers", "__NEXT_DATA__"),
    ("syndication2", "https://cdn.syndication.twimg.com/timeline/profile?screen_name=trailblazers",     "tweet"),
    ("nitter-tiek",  "https://nitter.tiekoetter.com/trailblazers",      "tweet-content"),
    ("nitter-space", "https://nitter.space/trailblazers",               "tweet-content"),
    ("nitter-net",   "https://nitter.net/trailblazers",                 "tweet-content"),
    ("nitter-kylrth","https://nitter.kylrth.com/trailblazers",          "tweet-content"),
    ("nitter-esmail","https://nitter.esmailelbob.xyz/trailblazers",     "tweet-content"),
    ("lightbrd",     "https://lightbrd.com/trailblazers",               "tweet-content"),
    ("nitter-kuuro", "https://nitter.kuuro.net/trailblazers",           "tweet-content"),
    ("nitter-prired","https://nitter.privacyredirect.com/trailblazers", "tweet-content"),
    ("xcancel",      "https://xcancel.com/trailblazers",                "tweet-content"),
    ("rsshub-app",   "https://rsshub.app/twitter/user/trailblazers",    "<rss"),
    ("rsshub-slark", "https://hub.slarker.me/twitter/user/trailblazers","<rss"),
    ("fx-profile",   "https://api.fxtwitter.com/2/profile/trailblazers","screen_name"),
    ("socialdata",   "https://api.socialdata.tools/twitter/user/trailblazers/tweets", "tweets"),
]

for name, url, marker in TARGETS:
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=15) as r:
            body = r.read()
            txt = body.decode("utf-8", "ignore")
            print("OK   %-14s %s  %dB  %.1fs  marker=%s" %
                  (name, r.status, len(body), time.time() - t0, marker in txt))
    except urllib.error.HTTPError as e:
        print("HTTP %-14s %s  %.1fs  %s" % (name, e.code, time.time() - t0, str(e.reason)[:60]))
    except Exception as e:
        print("ERR  %-14s %s  %.1fs" % (name, str(e)[:70], time.time() - t0))
