# -*- coding: utf-8 -*-
"""
X · 场边 —— 抓 3 个 X 账号的近期推文，写 assets/x.json。
页面「X · 场边」模块（篮球页虎扑热榜上方，v464）读快照里的 x 字段。

数据源按顺序自动降级，都会尝试（每个账号独立，谁通用谁）：
  ① Nitter 镜像 HTML（可选，环境变量 XCANCEL_BASE）
  ② 官方 X API v2（可选，X_BEARER_TOKEN）
  ③ socialdata.tools（可选，SOCIALDATA_API_KEY）
  ④ RSSHub 镜像 RSS（免凭据，默认 rsshub.ktachibana.party，可用 RSSHUB_BASES 覆盖多个）
  ⑤ Nitter 实例 RSS（免凭据，自动从 status.d420.de 健康列表 + 静态兜底里挑可用的）
  ⑥ r.jina.ai 预览页（免凭据，最后的文本兜底）
免凭据源抓到的帖子，再用 FxTwitter 公开接口回填点赞/转发/评论/浏览数。
最后与线上快照里已有的 x.posts 滚动合并（按状态 id 去重、保留 4 天窗口），
这样每轮只拿到每个账号最新几条也不会丢历史，攒满 30 条。
全部失败 → 退出码 0 且不改动已有 assets/x.json，让 refresh_snapshot.py 沿用线上旧值。

只依赖标准库（GHA runner 无需 pip）。
"""
import os, re, sys, json, time, html, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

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
# 公共 Nitter 镜像 2026-12 已基本全灭（xcancel 451、nitter.net 停运、tiekoetter 撞 Anubis）。
# 需要时在仓库 Variables 里设 XCANCEL_BASE（逗号分隔多个），不要指望公共站。
NITTER_BASES = [b.strip().rstrip("/") for b in (os.environ.get("XCANCEL_BASE") or "").split(",") if b.strip()]
# 免凭据 RSSHub 镜像（2026-12-29 GHA 实测 rsshub.ktachibana.party 三个账号都通，每账号最新 5 条）
RSSHUB_BASES = [b.strip().rstrip("/") for b in (os.environ.get("RSSHUB_BASES") or "https://rsshub.ktachibana.party").split(",") if b.strip()]
# Nitter 实例 RSS：先读 status.d420.de 健康列表，再补静态兜底；可用 NITTER_RSS_BASES 覆盖静态部分
NITTER_RSS_STATIC = [b.strip().rstrip("/") for b in (os.environ.get("NITTER_RSS_BASES") or
                                                     "https://nitter.netbub.com,https://xcopy.uk").split(",") if b.strip()]
NITTER_STATUS_API = "https://status.d420.de/api/v1/instances"
PER_ACCOUNT = 14      # 每个账号最多留几条
MAX_POSTS = 30        # 账号合计上限（页面「精选」口径）
WINDOW_DAYS = 4       # 只收最近 4 天（避免镜像返回很久以前的置顶）
FX_MAX = 30           # 每轮最多回填多少条的互动数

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


def clean_text(raw):
    """RSS 的 description 可能是 HTML，也可能被二次转义成 &lt;br&gt;，先还原再清标签。"""
    s = raw or ""
    for _ in range(2):
        u = html.unescape(s)
        if u == s:
            break
        s = u
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</p\s*>", "\n", s)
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


def parse_rfc822(s):
    """RSS pubDate（RFC 822，GMT）→ UTC datetime。"""
    try:
        dt = parsedate_to_datetime((s or "").strip())
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def parse_iso_at(s):
    """快照里 at 是 +08:00 的 ISO 字符串，用于合并时判断窗口。"""
    try:
        dt = datetime.fromisoformat((s or "").replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=BJ)
        return dt
    except Exception:
        return None


def iso_bj(dt):
    return dt.astimezone(BJ).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def parse_date_iso(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    except Exception:
        try:
            return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except Exception:
            return None


# ---------------- ① Nitter 镜像 HTML ----------------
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


# ---------------- ④⑤ RSS 源（RSSHub / Nitter 实例的 /rss，免凭据） ----------------
def parse_rss_items(xml_text):
    xml_text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", xml_text or "")
    root = ET.fromstring(xml_text)
    items = []
    for node in root.iter():
        if node.tag.split("}")[-1] != "item":
            continue
        rec = {}
        for ch in node:
            tag = ch.tag.split("}")[-1]
            rec.setdefault(tag, (ch.text or "").strip())
        items.append(rec)
    return items


def from_rss(handle, base, kind):
    """kind=rsshub: {base}/twitter/user/{handle}；kind=nitter: {base}/{handle}/rss。"""
    url = ("%s/twitter/user/%s" % (base, handle)) if kind == "rsshub" else ("%s/%s/rss" % (base, handle))
    xml_text = http(url, timeout=25, tries=2,
                    headers={"Accept": "application/rss+xml,application/xml,text/xml,*/*"})
    if "<rss" not in xml_text[:600] and "<feed" not in xml_text[:600]:
        raise RuntimeError("非 RSS 响应（%d bytes）" % len(xml_text))
    items = parse_rss_items(xml_text)
    now = datetime.now(timezone.utc)
    out = []
    for rec in items:
        title = rec.get("title") or ""
        desc = rec.get("description") or ""
        creator = rec.get("creator") or ""
        link = rec.get("link") or rec.get("guid") or ""
        dt = parse_rfc822(rec.get("pubDate") or "")
        if dt is None:
            continue
        if dt - now > timedelta(hours=6):            # 时间戳异常（未来时间）
            continue
        if now - dt > timedelta(days=WINDOW_DAYS):
            continue
        if re.match(r"^(?:RT|R) (?:by|to) @", title, re.I):    # 转推 / 回复
            continue
        text = clean_text(desc) or clean_text(title)
        if not text or text.lower() in ("image", "video", "gif"):
            continue
        m = re.search(r"/status/(\d+)", link) or re.search(r"/status/(\d+)", rec.get("guid") or "")
        if not m:
            continue
        sid = m.group(1)
        out.append({
            "h": handle,
            "t": text[:900],
            "at": iso_bj(dt),
            "u": "https://x.com/%s/status/%s" % (handle, sid),
            "c": 0, "r": 0, "l": 0, "v": 0,
        })
    if not out:
        raise RuntimeError("0 条近 %d 天帖子（原始 %d 条）" % (WINDOW_DAYS, len(items)))
    return out


def nitter_rss_bases():
    """静态兜底 + status.d420.de 当前健康实例（去重，最多取前 6 个，避免逐个超时拖慢）。"""
    bases = list(NITTER_RSS_STATIC)
    try:
        d = json.loads(http(NITTER_STATUS_API, timeout=15, tries=1,
                            headers={"Accept": "application/json"}))
        for x in (d.get("hosts") or []):
            if not x.get("healthy"):
                continue
            u = (x.get("url") or "").strip().rstrip("/")
            if u and u not in bases:
                bases.append(u)
    except Exception as e:
        if DEBUG:
            print("  [debug] 读 Nitter 健康列表失败: %s" % str(e)[:80])
    return bases[:8]


# ---------------- 互动数回填：FxTwitter 公开接口 ----------------
def fx_stats(handle, sid):
    u = "https://api.fxtwitter.com/%s/status/%s" % (handle, sid)
    d = json.loads(http(u, timeout=10, tries=1, headers={"Accept": "application/json"}))
    tw = d.get("tweet") or {}
    if not tw:
        raise RuntimeError("no tweet")
    return {"l": int(tw.get("likes") or 0), "r": int(tw.get("retweets") or 0),
            "c": int(tw.get("replies") or 0), "v": int(tw.get("views") or 0)}


def enrich_stats(posts):
    """给没有互动数的帖子（RSS 源）回填 l/r/c/v；失败不影响主流程。"""
    n = 0
    for p in posts:
        if n >= FX_MAX:
            break
        if any(int(p.get(k) or 0) for k in ("l", "r", "c", "v")):
            continue
        m = re.search(r"/status/(\d+)", p.get("u") or "")
        if not m:
            continue
        try:
            st = fx_stats(p["h"], m.group(1))
            if any(st.values()):
                p.update(st)
                n += 1
        except Exception as e:
            if DEBUG:
                print("  [debug] fxtwitter %s/%s: %s" % (p.get("h"), m.group(1), str(e)[:70]))
        time.sleep(0.25)
    return n


SNAP_URL = "https://textdb.dev/api/data/wb-c7d2f4a91b6e3805fa2d1c74e9b8a603"
FRESH_HOURS = float(os.environ.get("FRESH_HOURS") or 4)   # 线上 x 比这还新就跳过，省付费额度


# ---------------- ⑥ 无凭据兜底：r.jina.ai 渲染代理 + X 的 SEO 预览页 ----------------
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
    """线上 x.updated 距今不到 FRESH_HOURS 小时 → 本轮不用抓（只对付费源省额度）。"""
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


def load_online_x():
    """取线上快照里已有的 x（用于滚动合并，也兜 fresh_enough 失败时不清空历史）。
    textdb 偶发 500，必须重试；失败只影响本轮合并范围，不影响写新帖。"""
    try:
        txt = http(SNAP_URL, timeout=30, tries=4)
        v = json.loads(txt)
        for _ in range(2):
            if isinstance(v, str):
                v = json.loads(v)
        return v or {}
    except Exception as e:
        print("[warn] 读线上快照失败（本轮不做历史合并）: %s" % str(e)[:70])
        return {}


def post_key(p):
    """滚动合并的去重键：有单帖 id 按 (账号, 状态 id)；预览/手工帖按 (账号, 链接/正文)。"""
    m = re.search(r"/status/(\d+)", p.get("u") or "")
    if m:
        return (p.get("h") or "", "id:" + m.group(1))
    return (p.get("h") or "", "u:" + (p.get("u") or "") + "|" + (p.get("t") or "")[:48])


def normalize_old(p):
    """把线上旧帖规整成与 x.py 输出相同的字段（保留 k 标注与已有互动数）。"""
    at = parse_iso_at(p.get("at") or "")
    if not (p.get("t") and at):
        return None
    return {
        "h": p.get("h") or "",
        "t": (p.get("t") or "")[:900],
        "at": iso_bj(at),
        "u": p.get("u") or "",
        "c": int(p.get("c") or 0),
        "r": int(p.get("r") or 0),
        "l": int(p.get("l") or 0),
        "v": int(p.get("v") or 0),
        **({"k": p["k"]} if p.get("k") else {}),
    }


def main():
    token = (os.environ.get("X_BEARER_TOKEN") or "").strip()
    sd_key = (os.environ.get("SOCIALDATA_API_KEY") or "").strip()

    # 4 小时去重只为省付费额度；无凭据（RSS / jina 免费）时每轮都抓，靠滚动合并补全
    if "--force" not in sys.argv and (token or sd_key) and fresh_enough():
        return 0

    now_utc = datetime.now(timezone.utc)
    nitter_rss = None
    got, used_by = {}, {}
    for acc in ACCOUNTS:
        h = acc["h"]
        posts = None
        # ① nitter 镜像（自建 HTML）
        for base in NITTER_BASES:
            try:
                posts = from_nitter(h, base)
                used_by[h] = "nitter:%s" % base
                print("[ok] %s ← %s（%d 条）" % (h, base, len(posts)))
                break
            except Exception as e:
                print("[fail] %s @ %s: %s" % (h, base, str(e)[:110]))
        # ② 官方 API
        if posts is None and token:
            try:
                posts = from_official(h, token)
                used_by[h] = "official"
                print("[ok] %s ← 官方 API（%d 条）" % (h, len(posts)))
            except Exception as e:
                print("[fail] %s @ official: %s" % (h, str(e)[:110]))
        # ③ socialdata
        if posts is None and sd_key:
            try:
                posts = from_socialdata(h, sd_key)
                used_by[h] = "socialdata"
                print("[ok] %s ← socialdata（%d 条）" % (h, len(posts)))
            except Exception as e:
                print("[fail] %s @ socialdata: %s" % (h, str(e)[:110]))
        # ④ RSSHub 镜像 RSS（免凭据，主来源）
        if posts is None:
            for base in RSSHUB_BASES:
                try:
                    posts = from_rss(h, base, "rsshub")
                    used_by[h] = "rsshub:%s" % base
                    print("[ok] %s ← RSSHub %s（%d 条）" % (h, base, len(posts)))
                    break
                except Exception as e:
                    print("[fail] %s @ rsshub %s: %s" % (h, base, str(e)[:110]))
        # ⑤ Nitter 实例 RSS（免凭据，备选；懒加载健康列表）
        if posts is None:
            if nitter_rss is None:
                nitter_rss = nitter_rss_bases()
                if DEBUG:
                    print("  [debug] nitter rss 候选: %s" % nitter_rss)
            for base in nitter_rss:
                try:
                    posts = from_rss(h, base, "nitter")
                    used_by[h] = "nitter-rss:%s" % base
                    print("[ok] %s ← Nitter RSS %s（%d 条）" % (h, base, len(posts)))
                    break
                except Exception as e:
                    print("[fail] %s @ nitter-rss %s: %s" % (h, base, str(e)[:110]))
        # ⑥ 无凭据兜底（文本版）
        if posts is None:
            try:
                posts = from_jina(h)
                used_by[h] = "jina"
                print("[ok] %s ← jina 预览页（%d 条，纯文本）" % (h, len(posts)))
            except Exception as e:
                print("[fail] %s @ jina: %s" % (h, str(e)[:110]))
        if posts:
            got[h] = posts[:PER_ACCOUNT]
        else:
            print("[warn] %s 全部数据源失败" % h)

    new_posts = []
    for h in [a["h"] for a in ACCOUNTS]:
        new_posts.extend(got.get(h) or [])

    # 线上快照：既是合并基底，也是全失败时的兜底判断
    online = load_online_x()
    old_x = online.get("x") or {}
    old_posts_raw = old_x.get("posts") or []

    if not new_posts:
        print("[warn] 本轮没有抓到任何新推文 → 保持 assets/x.json 不动，快照将沿用线上旧值")
        print("[hint] 免凭据默认走 RSSHub（%s）与 Nitter RSS；如都失效可配：" % ",".join(RSSHUB_BASES))
        print("        · 仓库 Variable RSSHUB_BASES（逗号分隔多个 RSSHub 镜像）")
        print("        · 仓库 Variable NITTER_RSS_BASES / XCANCEL_BASE")
        print("        · 仓库 Secret X_BEARER_TOKEN / SOCIALDATA_API_KEY")
        return 0

    # 补互动数（只补本轮 RSS 抓到的、还没有数字的）
    filled = enrich_stats(new_posts)
    if filled:
        print("[enrich] FxTwitter 回填互动数 %d 条" % filled)

    # 滚动合并：线上旧帖（4 天窗口内） + 本轮新帖，按单帖 id 去重；旧帖保留 k 标注
    merged = {}
    for p in old_posts_raw:
        np = normalize_old(p)
        if np is None:
            continue
        dt = parse_iso_at(np["at"])
        if now_utc - dt > timedelta(days=WINDOW_DAYS) or dt - now_utc > timedelta(hours=24):
            continue
        merged[post_key(np)] = np
    for p in new_posts:
        k = post_key(p)
        old = merged.get(k)
        if old:
            # 旧帖已有互动数就保留；没有则用新抓到的补上；正文取更长的那个
            if not any(int(old.get(x) or 0) for x in ("l", "r", "c", "v")) and \
                    any(int(p.get(x) or 0) for x in ("l", "r", "c", "v")):
                for x in ("l", "r", "c", "v"):
                    old[x] = int(p.get(x) or 0)
            if len(p.get("t") or "") > len(old.get("t") or ""):
                old["t"] = p["t"]
            if p.get("at") and p["at"] != old.get("at"):
                # 同一帖以源里的发布时间为准（手工回填的 at 是估算值）
                old["at"] = p["at"]
        else:
            merged[k] = dict(p)

    # 手工/兜底帖（#pN，无单帖 id）如果已被本轮真帖覆盖同事件，去掉重复的
    real_prefix = {}
    for p in merged.values():
        if "/status/" in (p.get("u") or ""):
            key = (p["h"], re.sub(r"\s+", " ", (p.get("t") or "")).strip()[:56].lower())
            real_prefix[key] = True
    drop = []
    for k, p in merged.items():
        if "/status/" not in (p.get("u") or ""):
            key = (p["h"], re.sub(r"\s+", " ", (p.get("t") or "")).strip()[:56].lower())
            if key in real_prefix:
                drop.append(k)
    for k in drop:
        merged.pop(k, None)

    uniq = sorted(merged.values(), key=lambda p: parse_iso_at(p["at"]) or datetime.min.replace(tzinfo=timezone.utc),
                  reverse=True)
    # 每账号上限 + 总上限
    per = {}
    capped = []
    for p in uniq:
        h = p.get("h") or ""
        if per.get(h, 0) >= PER_ACCOUNT:
            continue
        per[h] = per.get(h, 0) + 1
        capped.append(p)
    uniq = capped[:MAX_POSTS]
    uniq.sort(key=lambda p: parse_iso_at(p["at"]) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    jina_only = new_posts and all(v == "jina" for v in used_by.values())
    # 无凭据兜底只有零星 1-2 条时，多半是登录墙/警告页残片，宁可沿用旧值也不要污染页面
    if jina_only and len(uniq) < 3:
        print("[warn] jina 兜底仅 %d 条（疑似错误页残片）→ 保持 assets/x.json 不动" % len(uniq))
        return 0

    ats = [p["at"] for p in uniq]
    accs = []
    for a in ACCOUNTS:
        n = len([p for p in uniq if p["h"] == a["h"]])
        accs.append({"h": a["h"], "n": a["n"], "r": a["r"], "c": a["c"], "total": n})

    src_tags = sorted(set(v.split(":")[0] for v in used_by.values()))
    note = ("文本版：仅抓正文，无互动数与单帖链接（X 登录墙限制，配好 RSS/API 源后自动升级）"
            if jina_only else
            "自动抓取 3 个账号近 %d 天（来源 %s；每 2 小时滚动合并，已跳过转推，非全量流水）"
            % (WINDOW_DAYS, "/".join(src_tags)))

    now = datetime.now(BJ)
    data = {
        "updated": now.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "window": "%s → %s" % (ats[-1][5:16].replace("T", " "), ats[0][5:16].replace("T", " ")),
        "total": len(uniq),
        "note": note,
        "accounts": accs,
        "posts": uniq,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("[write] assets/x.json posts=%d（本轮新增源 %d 条，滚动合并后 %d 条）" %
          (len(uniq), len(new_posts), len(uniq)))
    for a in accs:
        print("        %-16s %d" % (a["h"], a["total"]))
    for h, s in used_by.items():
        print("        来源 %-16s %s" % (h, s))
    print("RESULT_JSON=" + json.dumps({"posts": len(uniq), "fresh": len(new_posts),
                                       "sources": used_by,
                                       "accounts": {a["h"]: a["total"] for a in accs}},
                                      ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
