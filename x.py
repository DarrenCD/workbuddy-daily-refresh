# -*- coding: utf-8 -*-
"""
X · 场边 —— 抓 3 个 X 账号的近期推文，写 assets/x.json。
页面「X · 场边」模块（篮球页虎扑热榜上方，v464）读快照里的 x 字段。

数据源按顺序自动降级，任一成功即停：
  ① Nitter 镜像 HTML（默认 xcancel.com，可用环境变量 XCANCEL_BASE 覆盖多个，逗号分隔）
  ② 官方 X API v2（需 X_BEARER_TOKEN）
  ③ socialdata.tools（需 SOCIALDATA_API_KEY）
全部失败 → 退出码 0 且不改动已有 assets/x.json，让 refresh_snapshot.py 沿用线上旧值。

只依赖标准库（GHA runner 无需 pip）。
"""
import os, re, sys, json, time, html, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

BJ = timezone(timedelta(hours=8))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets", "x.json")

ACCOUNTS = [
    {"h": "trailblazers",  "n": "Portland Trail Blazers", "r": "球队官方",     "c": "#E03A3E"},
    {"h": "TrailBlazersPR", "n": "Trail Blazers PR",      "r": "公关 / 伤情", "c": "#F2952E"},
    {"h": "ShamsCharania",  "n": "Shams Charania",        "r": "NBA 名记",    "c": "#1D9BF0"},
]
# 公共 Nitter 镜像 2026-12 已基本全灭（xcancel 因法律程序停运返 451、nitter.net 停运、
# tiekoetter 撞 Anubis、twstalker/sotwe 对机房 IP 返 403）。只有自建实例才值得配。
# 需要时在仓库 Variables 里设 XCANCEL_BASE（逗号分隔多个），不要指望公共站。
NITTER_BASES = [b.strip().rstrip("/") for b in (os.environ.get("XCANCEL_BASE") or "").split(",") if b.strip()]
PER_ACCOUNT = 14      # 每个账号最多留几条
MAX_POSTS = 30        # 账号合计上限（页面「精选」口径）
WINDOW_DAYS = 4       # 只收最近 4 天（避免镜像返回很久以前的置顶）

DEBUG = "--debug" in sys.argv


def http(url, timeout=25, headers=None, tries=2):
    h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*",
         "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        h.update(headers)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            time.sleep(1.2 * (i + 1))
    raise last


def num(s):
    s = (s or "").replace(",", "").strip()
    m = re.match(r"^([\d.]+)\s*([KMB])?$", s, re.I)
    if not m:
        return 0
    v = float(m.group(1))
    u = (m.group(2) or "").upper()
    if u == "K":
        v *= 1000
    elif u == "M":
        v *= 1000000
    elif u == "B":
        v *= 1000000000
    return int(v)


def strip_tags(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "", flags=re.I)
    s = re.sub(r"</p\s*>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


DATE_PATTERNS = [
    "%b %d, %Y · %I:%M %p %Z",
    "%b %d, %Y · %H:%M %Z",
    "%b %d, %Y, %I:%M %p %Z",
    "%b %d, %Y, %H:%M %Z",
    "%d %b %Y · %H:%M %Z",
]


def parse_date(title):
    t = (title or "").replace("\u00b7", "·").strip()
    t = re.sub(r"\s+", " ", t)
    for fmt in DATE_PATTERNS:
        try:
            dt = datetime.strptime(t, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return None


def iso_bj(dt):
    return dt.astimezone(BJ).strftime("%Y-%m-%dT%H:%M:%S+08:00")


# ---------------- ① Nitter 镜像 ----------------
def from_nitter(handle, base):
    page = http("%s/%s" % (base, handle))
    if DEBUG:
        print("  [debug] %s/%s len=%d head=%s" % (base, handle, len(page), page[:200].replace("\n", " ")))
    if "timeline-item" not in page:
        raise RuntimeError("no timeline markup (%d bytes)" % len(page))
    chunks = page.split('class="timeline-item')[1:]
    out = []
    for ch in chunks:
        ch = ch[:9000]
        if "retweet-header" in ch:      # 跳过转推
            continue
        cm = re.search(r'class="tweet-content[^"]*"[^>]*>(.*?)</div>', ch, re.S)
        if not cm:
            continue
        text = strip_tags(cm.group(1))
        if not text:
            continue
        idm = re.search(r'href="(/[^/"]+/status/(\d+))', ch)
        if not idm:
            continue
        sid = idm.group(2)
        dm = re.search(r'class="tweet-date"[^>]*>\s*<a[^>]*title="([^"]+)"', ch) or \
            re.search(r'title="([^"]*(?:AM|PM)[^"]*UTC[^"]*)"', ch)
        dt = parse_date(dm.group(1)) if dm else None
        if dt is None:
            continue
        if datetime.now(timezone.utc) - dt > timedelta(days=WINDOW_DAYS):
            continue

        def stat(icon):
            m = re.search(r'icon-%s[\s\S]{0,220}?>\s*([\d.,]+[KMB]?)' % icon, ch, re.I)
            return num(m.group(1)) if m else 0

        out.append({
            "h": handle,
            "t": text[:900],
            "at": iso_bj(dt),
            "u": "https://x.com/%s/status/%s" % (handle, sid),
            "c": stat("comment"),
            "r": stat("retweet"),
            "l": stat("heart"),
            "v": stat("chart"),
        })
    if not out:
        raise RuntimeError("0 posts parsed")
    return out


# ---------------- ② 官方 X API v2 ----------------
def from_official(handle, token):
    hdr = {"Authorization": "Bearer %s" % token, "Accept": "application/json"}
    u = json.loads(http("https://api.twitter.com/2/users/by/username/%s" % handle,
                        headers=hdr, tries=1))
    uid = ((u.get("data") or {}).get("id")) or ""
    if not uid:
        raise RuntimeError("user id not found")
    q = ("?max_results=20&exclude=retweets,replies"
         "&tweet.fields=created_at,public_metrics,text")
    d = json.loads(http("https://api.twitter.com/2/users/%s/tweets%s" % (uid, q),
                        headers=hdr, tries=1))
    out = []
    for it in (d.get("data") or []):
        pm = it.get("public_metrics") or {}
        dt = parse_date_iso(it.get("created_at"))
        if dt is None:
            continue
        out.append({
            "h": handle,
            "t": (it.get("text") or "").strip()[:900],
            "at": iso_bj(dt),
            "u": "https://x.com/%s/status/%s" % (handle, it.get("id")),
            "c": int(pm.get("reply_count") or 0),
            "r": int(pm.get("retweet_count") or 0),
            "l": int(pm.get("like_count") or 0),
            "v": int(pm.get("impression_count") or 0),
        })
    if not out:
        raise RuntimeError("0 tweets")
    return out


def parse_date_iso(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    except Exception:
        try:
            return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except Exception:
            return None


# ---------------- ③ socialdata.tools ----------------
# 文档：profile = GET /twitter/user/{username}；时间线 = GET /twitter/user/{user_id}/tweets
# 时间线只认数字 user_id，所以先解析一次（成本极低），同一次运行内缓存。
_SD_ID = {}


def sd_user_id(handle, key):
    if handle in _SD_ID:
        return _SD_ID[handle]
    hdr = {"Authorization": "Bearer %s" % key, "Accept": "application/json"}
    d = json.loads(http("https://api.socialdata.tools/twitter/user/%s" % handle,
                        headers=hdr, tries=1))
    uid = d.get("id_str") or (str(d.get("id")) if d.get("id") else "")
    if not uid:
        raise RuntimeError("profile 里没有 id")
    _SD_ID[handle] = uid
    return uid


def from_socialdata(handle, key):
    hdr = {"Authorization": "Bearer %s" % key, "Accept": "application/json"}
    uid = sd_user_id(handle, key)
    d = json.loads(http("https://api.socialdata.tools/twitter/user/%s/tweets" % uid,
                        headers=hdr, tries=1))
    out = []
    for it in (d.get("tweets") or []):
        if it.get("retweeted_status") or it.get("in_reply_to_status_id_str"):
            continue                                     # 跳过转推与回复
        dt = parse_date_iso(it.get("tweet_created_at"))
        if dt is None:
            continue
        if datetime.now(timezone.utc) - dt > timedelta(days=WINDOW_DAYS):
            continue
        txt = (it.get("full_text") or it.get("text") or "").strip()
        if not txt:
            continue
        out.append({
            "h": handle,
            "t": txt[:900],
            "at": iso_bj(dt),
            "u": "https://x.com/%s/status/%s" % (handle, it.get("id_str") or it.get("id")),
            "c": int(it.get("reply_count") or 0),
            "r": int(it.get("retweet_count") or 0),
            "l": int(it.get("favorite_count") or 0),
            "v": int(it.get("views_count") or 0),
        })
    if not out:
        raise RuntimeError("0 tweets")
    return out


SNAP_URL = "https://textdb.dev/api/data/wb-c7d2f4a91b6e3805fa2d1c74e9b8a603"
FRESH_HOURS = float(os.environ.get("FRESH_HOURS") or 4)   # 线上 x 比这还新就跳过，省额度


# ---------------- ④ 无凭据兜底：r.jina.ai 渲染代理 + X 的 SEO 预览页 ----------------
# 现实：X 现在对未登录访客只放「profile 预览」，能给几条最新正文，但没有时间/互动数/单帖链接。
# 不同账号命中率不同（名记常能出，球队官号常撞登录墙），所以只当最后的兜底。
JINA_BASE = (os.environ.get("JINA_BASE") or "https://r.jina.ai").rstrip("/")

# 2026-12-24 实测：r.jina.ai 被 X 登录墙挡住时会返回「Title: X URL Source:
# Markdown Content: ... Log inSign up ...」或「Warning: This page maybe not yet
# fully loaded ...」这类代理错误页；旧的「Log in to」正则漏过它们，2 条垃圾被写进
# x.json 并合入线上快照。这里在整页与逐条两级都拦住。
JINA_GATE = re.compile(
    r"See what.s happening|Log in to|Log inSign up|Log in\s*Sign up"
    r"|Continue with Google|Title:\s*X URL Source"
    r"|This page maybe not yet fully loaded|Warning:\s*This page"
    r"|enable JavaScript|Something went wrong",
    re.I,
)
JINA_GARBAGE = re.compile(
    r"Title:\s*X URL Source|Markdown Content:|\[\]\(|Log inSign up"
    r"|Log in\s*Sign up|This page maybe not yet fully loaded"
    r"|Warning:\s*This page|Consider using|enable JavaScript"
    r"|Something went wrong|Sign in to X",
    re.I,
)


def clean_md(s):
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s or "")          # 图片
    s = re.sub(r"\[(?:Video|GIF)\s*\d*\]\([^)]*\)", " ", s)      # 视频占位
    s = re.sub(r"\[([^\]]{1,80})\]\(https?://x\.com/[^)]*\)", r"\1", s)  # 站内链接留文字
    s = re.sub(r"\[([^\]]{1,80})\]\([^)]*\)", r"\1", s)
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def from_jina(handle):
    md = http("%s/https://x.com/%s" % (JINA_BASE, handle), timeout=50, tries=2,
              headers={"x-no-cache": "true", "Accept-Language": "en-US,en;q=0.9"})
    body = md
    m = re.search(r"^##\s+.*?posts.*?$", body, re.M | re.I)
    if m:
        body = body[m.end():]
    for stop in ("Post job cleanup", "\n## ", "Don't miss what", "Terms of Service"):
        i = body.find(stop)
        if i > 0:
            body = body[:i]
    if JINA_GATE.search(md[:2000]) or JINA_GATE.search(body[:1200]):
        raise RuntimeError("登录墙/代理错误页")
    posts, now = [], datetime.now(BJ).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    for item in re.split(r"^\s*\*\s{2,}", body, flags=re.M):
        t = clean_md(item)
        t = re.sub(r"^(?:Pinned|Show more)\b[\s:：]*", "", t, flags=re.I)   # 置顶标记不是正文
        t = re.sub(r"\bShow more\s*$", "", t, flags=re.I).strip()
        if len(t) < 40 or JINA_GARBAGE.search(t):
            continue
        if len(re.findall(r"[A-Za-z\u4e00-\u9fff]", t)) < 25:
            continue
        # 页面按 u 去重，预览页拿不到单帖 id，这里用 #pN 让每条唯一（点开仍是主页）
        posts.append({"h": handle, "t": t[:900], "at": now,
                      "u": "https://x.com/%s#p%d" % (handle, len(posts) + 1),
                      "l": 0, "r": 0, "c": 0, "v": 0})
    if not posts:
        raise RuntimeError("无正文")
    return posts


def fresh_enough():
    """线上 x.updated 距今不到 FRESH_HOURS 小时 → 本轮不用抓（Actions 每 2 小时一轮）。"""
    try:
        txt = http(SNAP_URL, timeout=25, tries=1)
        v = json.loads(txt)
        for _ in range(2):
            if isinstance(v, str):
                v = json.loads(v)
        up = ((v or {}).get("x") or {}).get("updated") or ""
        if not up:
            return False
        dt = datetime.fromisoformat(up.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=BJ)
        age = (datetime.now(BJ) - dt).total_seconds() / 3600.0
        if 0 <= age < FRESH_HOURS:
            print("[skip] 线上 x 数据 %.1f 小时前刚更新（阈值 %.1fh），本轮不抓" % (age, FRESH_HOURS))
            return True
    except Exception as e:
        print("[warn] 读线上 x 时间失败: %s" % str(e)[:70])
    return False


def main():
    token = (os.environ.get("X_BEARER_TOKEN") or "").strip()
    sd_key = (os.environ.get("SOCIALDATA_API_KEY") or "").strip()

    # 4 小时去重只为省付费额度；无凭据（jina 兜底）时免费，就一直抓
    if "--force" not in sys.argv and (token or sd_key) and fresh_enough():
        return 0

    got, used = {}, None
    for acc in ACCOUNTS:
        h = acc["h"]
        posts = None
        # ① nitter 镜像
        for base in NITTER_BASES:
            try:
                posts = from_nitter(h, base)
                used = used or "nitter:%s" % base
                print("[ok] %s ← %s（%d 条）" % (h, base, len(posts)))
                break
            except Exception as e:
                print("[fail] %s @ %s: %s" % (h, base, str(e)[:110]))
        # ② 官方 API
        if posts is None and token:
            try:
                posts = from_official(h, token)
                used = used or "official"
                print("[ok] %s ← 官方 API（%d 条）" % (h, len(posts)))
            except Exception as e:
                print("[fail] %s @ official: %s" % (h, str(e)[:110]))
        # ③ socialdata
        if posts is None and sd_key:
            try:
                posts = from_socialdata(h, sd_key)
                used = used or "socialdata"
                print("[ok] %s ← socialdata（%d 条）" % (h, len(posts)))
            except Exception as e:
                print("[fail] %s @ socialdata: %s" % (h, str(e)[:110]))
        # ④ 无凭据兜底（文本版）
        if posts is None:
            try:
                posts = from_jina(h)
                used = used or "jina"
                print("[ok] %s ← jina 预览页（%d 条，纯文本）" % (h, len(posts)))
            except Exception as e:
                print("[fail] %s @ jina: %s" % (h, str(e)[:110]))
        if posts:
            posts.sort(key=lambda p: p["at"], reverse=True)
            got[h] = posts[:PER_ACCOUNT]
        else:
            print("[warn] %s 全部数据源失败" % h)

    posts = []
    for h in [a["h"] for a in ACCOUNTS]:
        posts.extend(got.get(h) or [])
    if not posts:
        print("[warn] 没有抓到任何推文 → 保持 assets/x.json 不动，快照将沿用线上旧值")
        print("[hint] 需要以下任一凭据才能稳定抓取：")
        print("        · 仓库 Secret X_BEARER_TOKEN（X 官方 API v2，Basic 档）")
        print("        · 仓库 Secret SOCIALDATA_API_KEY（socialdata.tools）")
        print("        · 仓库 Variable  XCANCEL_BASE（自建 Nitter 实例地址）")
        print("        · 或本地用 AE 互联（AgentEarth）抓到后用 patch_snapshot_x.py 合并")
        return 0

    seen, uniq = set(), []
    for p in posts:
        k = (p["h"], p["u"], (p["t"] or "")[:60])   # jina 源的 u 都是主页，不能只按链接去重
        if k in seen:
            continue
        seen.add(k)
        uniq.append(p)
    uniq.sort(key=lambda p: p["at"], reverse=True)
    uniq = uniq[:MAX_POSTS]

    # 无凭据兜底只有零星 1-2 条时，多半是登录墙/警告页残片，宁可沿用旧值也不要污染页面
    if used == "jina" and len(uniq) < 3:
        print("[warn] jina 兜底仅 %d 条（疑似错误页残片）→ 保持 assets/x.json 不动" % len(uniq))
        return 0

    now = datetime.now(BJ)
    ats = sorted(p["at"] for p in uniq)
    accs = []
    for a in ACCOUNTS:
        n = len([p for p in uniq if p["h"] == a["h"]])
        accs.append({"h": a["h"], "n": a["n"], "r": a["r"], "c": a["c"], "total": n})

    data = {
        "updated": now.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "window": "%s → %s" % (ats[0][5:16].replace("T", " "), ats[-1][5:16].replace("T", " ")),
        "total": len(uniq),
        "note": ("文本版：仅抓正文，无互动数与单帖链接（X 登录墙限制，配好 API 凭据后自动升级）"
                 if used == "jina" else
                 "自动抓取 3 个账号近 %d 天；已跳过转推，非全量流水。" % WINDOW_DAYS),
        "accounts": accs,
        "posts": uniq,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("[write] assets/x.json posts=%d 来源=%s" % (len(uniq), used))
    for a in accs:
        print("        %-16s %d" % (a["h"], a["total"]))
    print("RESULT_JSON=" + json.dumps({"posts": len(uniq), "source": used,
                                       "accounts": {a["h"]: a["total"] for a in accs}},
                                      ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
