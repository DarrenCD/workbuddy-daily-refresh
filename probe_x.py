# -*- coding: utf-8 -*-
"""临时探针 2：细查 RSSHub / Nitter 实例 / jina 代理 syndication。验证完删除。"""
import json, time, re, urllib.request, urllib.error

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/124.0")

def get(url, headers=None, timeout=25):
    h = {"User-Agent": UA, "Accept": "text/html,application/json,application/rss+xml,*/*",
         "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        h.update(headers)
    t = time.time()
    try:
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return {"status": r.status, "len": len(b), "sec": round(time.time() - t, 1),
                    "body": b.decode("utf-8", "ignore")}
    except urllib.error.HTTPError as e:
        b = e.read() if hasattr(e, "read") else b""
        return {"status": e.code, "len": len(b), "sec": round(time.time() - t, 1),
                "body": b.decode("utf-8", "ignore")[:500]}
    except Exception as e:
        return {"status": 0, "len": 0, "sec": round(time.time() - t, 1),
                "body": "", "err": "%s: %s" % (type(e).__name__, str(e)[:100])}

print("==== A. rsshub.ktachibana.party 细查 ====")
for h in ["ShamsCharania", "trailblazers", "TrailBlazersPR"]:
    r = get("https://rsshub.ktachibana.party/twitter/user/%s" % h)
    print("-- %s status=%s len=%s" % (h, r["status"], r["len"]))
    b = r["body"]
    items = re.findall(r"<item>(.*?)</item>", b, re.S)
    print("   items=%d" % len(items))
    for it in items[:3]:
        ti = re.search(r"<title><!\[CDATA\[(.*?)\]\]></title>", it, re.S) or re.search(r"<title>(.*?)</title>", it, re.S)
        pd = re.search(r"<pubDate>(.*?)</pubDate>", it, re.S)
        lk = re.search(r"<link>(.*?)</link>", it, re.S)
        ds = re.search(r"<description>(.*?)</description>", it, re.S)
        print("   T:", (ti.group(1) if ti else "")[:120].replace("\n", " "))
        print("   D:", (pd.group(1) if pd else ""), "| L:", (lk.group(1) if lk else "")[:100])
        print("   S:", re.sub(r"<[^>]+>", " ", (ds.group(1) if ds else ""))[:160].replace("\n", " "))

print("==== B. rsshub 其他镜像 ====")
for base in ["https://rsshub.ktachibana.party", "https://rsshub.app", "https://rsshub.rssforever.com",
             "https://rsshub.feeded.xyz", "https://rsshub.liumingye.cn", "https://rsshub.umzzz.com"]:
    r = get(base + "/twitter/user/ShamsCharania", timeout=20)
    print("  %-40s status=%s len=%s err=%s" % (base, r["status"], r["len"], r.get("err")))

print("==== C. nitter 实例（status.d420.de 健康列表） ====")
r = get("https://status.d420.de/api/v1/instances")
hosts = []
try:
    d = json.loads(r["body"])
    for x in d.get("hosts", []):
        if x.get("healthy"):
            hosts.append((x["url"].rstrip("/"), x.get("rss"), x.get("points")))
except Exception as e:
    print("parse err", e)
print("healthy hosts:", [h[0] for h in hosts])
for base, rss_ok, pts in hosts[:12]:
    r = get(base + "/ShamsCharania/rss", timeout=18)
    b = r["body"]
    nitems = b.count("<item>")
    has_media = "media" in b.lower() or "tweet" in b.lower()
    print("  %-36s rss-status=%s len=%s items=%s media=%s err=%s" % (base, r["status"], r["len"], nitems, has_media, r.get("err")))
    if r["status"] == 200 and nitems:
        it = re.findall(r"<item>(.*?)</item>", b, re.S)[0]
        print("      sample:", re.sub(r"\s+", " ", it)[:400])
    # 只试前 4 个的 HTML
for base, rss_ok, pts in hosts[:4]:
    r = get(base + "/ShamsCharania", timeout=18)
    print("  HTML %-32s status=%s len=%s has-timeline=%s" % (base, r["status"], r["len"], "timeline-item" in r["body"]))

print("==== D. jina 代理 syndication ====")
for u in ["https://r.jina.ai/https://syndication.twitter.com/srv/timeline-profile/screen-name/ShamsCharania",
          "https://r.jina.ai/https://x.com/ShamsCharania/with_replies"]:
    r = get(u, timeout=45)
    print("  %s status=%s len=%s" % (u[:80], r["status"], r["len"]))
    print("    head:", re.sub(r"\s+", " ", r["body"])[:300])

print("PROBE2_DONE")
