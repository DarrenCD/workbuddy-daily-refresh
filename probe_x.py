# -*- coding: utf-8 -*-
"""临时探针 3：Nitter RSS / RSSHub RSS 细节、时效、字段。验证完删除。"""
import json, time, re, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/124.0")

def get(url, timeout=25):
    h = {"User-Agent": UA, "Accept": "text/html,application/json,application/rss+xml,*/*",
         "Accept-Language": "en-US,en;q=0.9"}
    t = time.time()
    try:
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return {"status": r.status, "len": len(b), "sec": round(time.time() - t, 1),
                    "body": b.decode("utf-8", "ignore")}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "len": 0, "sec": round(time.time() - t, 1), "body": ""}
    except Exception as e:
        return {"status": 0, "len": 0, "sec": round(time.time() - t, 1), "body": "", "err": str(e)[:80]}

def items(xml):
    return re.findall(r"<item>(.*?)</item>", xml, re.S)

def field(it, tag):
    m = re.search(r"<%s>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</%s>" % (tag, tag), it, re.S)
    return m.group(1).strip() if m else ""

def parse_dt(s):
    try:
        return datetime.strptime(s, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
    except Exception:
        return None

now = datetime.now(timezone.utc)
print("now_utc", now.isoformat())

for base, path in [("https://nitter.netbub.com", "/%s/rss"), ("https://xcopy.uk", "/%s/rss"),
                   ("https://rsshub.ktachibana.party", "/twitter/user/%s")]:
    print("\n########", base)
    for h in ["trailblazers", "TrailBlazersPR", "ShamsCharania"]:
        r = get(base + (path % h))
        its = items(r["body"])
        print("== %s status=%s len=%s items=%d" % (h, r["status"], r["len"], len(its)))
        if not its:
            continue
        print("  RAW first item:", re.sub(r"\s+", " ", its[0])[:900])
        dts = [parse_dt(field(it, "pubDate")) for it in its]
        dts = [d for d in dts if d]
        recent = [d for d in dts if now - d <= timedelta(days=4)]
        rts = sum(1 for it in its if field(it, "title").startswith("RT by") or field(it, "title").startswith("R to"))
        print("  dates: newest=%s oldest=%s | within4d=%d | RT-like=%d" % (
            max(dts).isoformat() if dts else None, min(dts).isoformat() if dts else None, len(recent), rts))
        # 看最近 3 条的 title/link/creator
        rec = [(parse_dt(field(it, "pubDate")), it) for it in its]
        rec = sorted([x for x in rec if x[0]], key=lambda x: x[0], reverse=True)[:3]
        for d, it in rec:
            print("   -", d.isoformat(), "|", field(it, "dc:creator"), "|", field(it, "title")[:90].replace("\n", " "), "|", field(it, "link")[:80])
    # 参数限制测试
    if "ktachibana" in base:
        for q in ["?limit=20", "?limit=50"]:
            r = get(base + "/twitter/user/ShamsCharania" + q)
            print("  rsshub %s items=%d len=%d" % (q, len(items(r["body"])), r["len"]))
    if "netbub" in base:
        for q in ["?limit=50", "?show-replies=true"]:
            r = get(base + "/trailblazers/rss" + q)
            print("  nitter rss %s items=%d len=%d" % (q, len(items(r["body"])), r["len"]))
        r2 = get(base + "/trailblazers/search?f=tweets&e-nativeretweets=on")
        print("  search page status=%s len=%s" % (r2["status"], r2["len"]))

print("\n==== status.d420 全部实例（含未健康）====")
r = get("https://status.d420.de/api/v1/instances")
try:
    d = json.loads(r["body"])
    for x in d.get("hosts", []):
        print("  %-34s healthy=%s rss=%s pts=%s" % (x["url"], x.get("healthy"), x.get("rss"), x.get("points")))
except Exception as e:
    print("err", e)
print("PROBE3_DONE")
