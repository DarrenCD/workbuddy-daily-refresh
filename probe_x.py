# -*- coding: utf-8 -*-
"""临时探针 4：fxtwitter 统计、RSSHub 公共实例池、Nitter RSS 全量体检。验证完删除。"""
import json, time, re, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/124.0")

def get(url, timeout=15, accept="application/rss+xml,application/json,text/html,*/*"):
    h = {"User-Agent": UA, "Accept": accept, "Accept-Language": "en-US,en;q=0.9"}
    t = time.time()
    try:
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return {"status": r.status, "len": len(b), "body": b.decode("utf-8", "ignore"), "sec": round(time.time() - t, 1)}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "len": 0, "body": "", "sec": round(time.time() - t, 1)}
    except Exception as e:
        return {"status": 0, "len": 0, "body": "", "sec": round(time.time() - t, 1), "err": str(e)[:60]}

now = datetime.now(timezone.utc)

def parse_rss_dates(xml):
    dts = []
    for m in re.finditer(r"<pubDate>(.*?)</pubDate>", xml, re.S):
        try:
            dts.append(datetime.strptime(m.group(1).strip(), "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc))
        except Exception:
            pass
    return dts

print("==== A. fxtwitter / vxtwitter 单帖 ====")
for u in ["https://api.fxtwitter.com/ShamsCharania/status/2137657744400286059",
          "https://api.vxtwitter.com/ShamsCharania/status/2137657744400286059",
          "https://api.fxtwitter.com/2/status/2137657744400286059"]:
    r = get(u, accept="application/json")
    print("  %s -> %s len=%s" % (u, r["status"], r["len"]))
    print("    ", r["body"][:400].replace("\n", " "))

print("==== B. RSSHub 公共实例池 ====")
bases = set()
r = get("https://raw.githubusercontent.com/DIYgod/RSSHub/master/README.md", timeout=20)
for m in re.finditer(r"https?://[a-zA-Z0-9.-]*rsshub[a-zA-Z0-9.-]*\.[a-z]{2,}", r["body"]):
    bases.add(m.group(0).rstrip("/"))
print("from README:", len(bases))
for u in ["https://rsshub.app", "https://rsshub.rssforever.com", "https://rsshub.feeded.xyz",
          "https://rsshub.ktachibana.party", "https://rsshub.email-once.com", "https://rsshub.umzzz.com",
          "https://rsshub.vtran.io", "https://rsshub.pseudoyu.com", "https://rsshub.liumingye.cn",
          "https://rsshub.moeyy.cn", "https://rsshub.woodland.cafe", "https://rsshub.keiju.co",
          "https://rsshub.dup.plus", "https://rsshub.321179.xyz", "https://rsshub.ovo.cool"]:
    bases.add(u)
res = []
for b in sorted(bases):
    r = get(b + "/twitter/user/ShamsCharania", timeout=12)
    b2 = r["body"]
    its = re.findall(r"<item>(.*?)</item>", b2, re.S)
    dts = parse_rss_dates(b2)
    fresh = len([d for d in dts if now - d <= timedelta(days=4)])
    print("  %-40s status=%s items=%d fresh=%d len=%s err=%s" % (b, r["status"], len(its), fresh, r["len"], r.get("err", "")))
    if its:
        ti = re.search(r"<title>(.*?)</title>", its[0], re.S)
        print("      newest:", max(dts).isoformat() if dts else None, "|", (ti.group(1) if ti else "")[:80])

print("==== C. Nitter 实例全量体检（RSS） ====")
r = get("https://status.d420.de/api/v1/instances", timeout=15)
hosts = []
try:
    for x in json.loads(r["body"]).get("hosts", []):
        hosts.append(x)
except Exception as e:
    print("parse err", e)
print("total hosts:", len(hosts))
for x in hosts:
    u = x["url"].rstrip("/")
    r = get(u + "/ShamsCharania/rss", timeout=12)
    b = r["body"]
    its = re.findall(r"<item>(.*?)</item>", b, re.S)
    dts = parse_rss_dates(b)
    fresh = len([d for d in dts if now - d <= timedelta(days=4)])
    print("  %-34s healthy=%-5s status=%s items=%d fresh=%d newest=%s" % (
        u, x.get("healthy"), r["status"], len(its), fresh,
        max(dts).strftime("%m-%d %H:%M") if dts else "-"))
print("PROBE4_DONE")
