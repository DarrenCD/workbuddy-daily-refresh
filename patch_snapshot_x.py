# -*- coding: utf-8 -*-
"""
把 assets/x.json 合并进线上快照的 x 字段（不动其他任何字段）。
用于：① Actions 之外的补数（本地/自动化抓到 X 数据后调用）；② 手工改完 x.json 立刻生效。

用法：
    python patch_snapshot_x.py                 # 用 assets/x.json
    python patch_snapshot_x.py --file a.json   # 指定文件
    python patch_snapshot_x.py --dry           # 只打印将要写入的内容，不 POST

⚠ 只读改写 x 字段：ts / date / basketball / hupu / opinion 等一律原样带回，避免把别人的数据覆盖掉。
"""
import os, sys, json, time, urllib.request

URL = "https://textdb.dev/api/data/wb-c7d2f4a91b6e3805fa2d1c74e9b8a603"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
HERE = os.path.dirname(os.path.abspath(__file__))
MAX_POSTS, TEXT_MAX, SIZE_LIMIT = 30, 400, 150 * 1024


def call(method="GET", body=None, timeout=45):
    h = {"User-Agent": UA, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        h["Content-Type"] = "application/json"      # 带 charset 会 500
    req = urllib.request.Request(URL, data=data, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def cut(s, n):
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[:n] + "…"


def trim(raw):
    posts = []
    for p in (raw.get("posts") or [])[:MAX_POSTS]:
        if not (p.get("t") and p.get("at")):
            continue
        it = {"h": p.get("h") or "", "t": cut(p.get("t"), TEXT_MAX), "at": p.get("at") or "",
              "u": p.get("u") or "", "l": int(p.get("l") or 0), "r": int(p.get("r") or 0),
              "c": int(p.get("c") or 0), "v": int(p.get("v") or 0)}
        if p.get("k"):
            it["k"] = cut(p.get("k"), 80)
        posts.append(it)
    if not posts:
        raise SystemExit("x.json 里没有可用推文（需要 t 与 at 字段）")
    return {"updated": raw.get("updated") or time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
            "window": raw.get("window") or "",
            "total": raw.get("total") or len(posts),
            "note": raw.get("note") or "",
            "accounts": raw.get("accounts") or [],
            "posts": posts}


def parse_snap(txt):
    """textdb 偶发把整份 JSON 当字符串再编码一次，这里统一拆包。"""
    v = json.loads(txt)
    for _ in range(2):
        if isinstance(v, str):
            v = json.loads(v)
    return v


def main():
    args = sys.argv[1:]
    path = os.path.join(HERE, "assets", "x.json")
    if "--file" in args:
        path = args[args.index("--file") + 1]
    dry = "--dry" in args

    raw = json.load(open(path, encoding="utf-8"))
    xx = trim(raw)
    print("[ok] 本地 x.json：%d 条，updated=%s" % (len(xx["posts"]), xx["updated"]))

    snap = parse_snap(call("GET"))
    if not isinstance(snap, dict):
        raise SystemExit("线上快照不是对象，放弃写入")
    before = len(json.dumps(snap, ensure_ascii=False).encode("utf-8"))
    snap["x"] = xx
    body = json.dumps(snap, ensure_ascii=False).encode("utf-8")
    print("[ok] 线上快照 %d 字节 → 写入后 %d 字节（上限 %d）" % (before, len(body), SIZE_LIMIT))
    if len(body) > SIZE_LIMIT:
        raise SystemExit("超体积上限，已放弃")

    if dry:
        print("[dry] 不写入。x=%s" % json.dumps(xx, ensure_ascii=False)[:300])
        return

    print("[post]", call("POST", body)[:120])
    chk = json.loads(call("GET"))
    x2 = chk.get("x") or {}
    print("[verify] x.updated=%s posts=%d 其他字段 date=%s basketball=%s hupu=%s" % (
        x2.get("updated"), len(x2.get("posts") or []), chk.get("date"),
        "ok" if chk.get("basketball") else "空", "ok" if chk.get("hupu") else "空"))


if __name__ == "__main__":
    main()
