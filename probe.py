# -*- coding: utf-8 -*-
"""临时探针 #2：看 200 页面到底是什么，并试公开镜像站。跑完可删。"""
import urllib.request, urllib.error, re, time

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
H = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
     "Accept-Language": "en-US,en;q=0.9"}

TARGETS = [
    ("nitter-net",   "https://nitter.net/trailblazers"),
    ("nitter-tiek",  "https://nitter.tiekoetter.com/trailblazers"),
    ("twstalker",    "https://twstalker.com/trailblazers"),
    ("sotwe",        "https://www.sotwe.com/trailblazers"),
    ("xtrending",    "https://xtrending.com/trailblazers"),
    ("synd2-cdn",    "https://cdn.syndication.twimg.com/timeline/profile?screen_name=trailblazers&with_replies=false"),
    ("fx-statuses",  "https://api.fxtwitter.com/2/profile/trailblazers/statuses?count=20&with_replies=0"),
    ("nitter-blanks", "https://nitter.blank-tape.com/trailblazers"),
    ("nitter-drgn",  "https://nitter.drgns.space/trailblazers"),
]

for name, url in TARGETS:
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers=H)
        with urllib.request.urlopen(req, timeout=18) as r:
            raw = r.read()
            txt = raw.decode("utf-8", "ignore")
            has = [k for k in ("tweet-content", "timeline-item", "__NEXT_DATA__", "<article", "tweet_text", "status__content") if k in txt]
            snippet = re.sub(r"\s+", " ", re.sub(r"<(script|style)[\s\S]*?</\1>", " ", txt))[:260]
            print("OK   %-13s %s %6dB %.1fs keys=%s\n     %s" %
                  (name, r.status, len(raw), time.time() - t0, has, snippet))
    except urllib.error.HTTPError as e:
        print("HTTP %-13s %s %.1fs" % (name, e.code, time.time() - t0))
    except Exception as e:
        print("ERR  %-13s %s" % (name, str(e)[:80]))
