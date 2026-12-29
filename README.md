# 工作台每日快照自动刷新（GitHub Actions）

把工作台所有「需要刷新的信息模块」（微博/百度热榜、60s要闻、AI简报、每日一句、全网舆情+知乎、篮球、虎扑）从「手动喊一声」变成「每 2 小时自动跑」，无需本地开电脑——任务跑在 GitHub 服务器上，关电脑也照常更新。

数据源：`refresh_snapshot.py` / `basketball.py` 抓取后写入 textdb 快照，工作台页面直接读取该快照。

## 这个仓库包含什么

- `refresh_snapshot.py` —— 抓取 60s 要闻 / AI 简报 / 微博 / 百度 / 知乎 热榜，生成 `opinion` 舆情字段，并合并篮球数据，POST 整份快照。
- `basketball.py` —— 从 ESPN 官方 API 抓杨瀚森/开拓者赛程、赛果、新闻，写出 `assets/basketball.json`。
- `merge_basketball_logos.py` —— **仅用于云端自动化**：本地客户端能把队徽转存到图床得到 URL，但 GitHub 的 Linux runner 上没有这个上传脚本，队徽字段会为空；本脚本用线上快照里已有的稳定图片字段（logos/bg/porLogo/球员照）回填，避免刷新后图片变空。
- `.github/workflows/daily-refresh.yml` —— 每 2 小时（北京 0/2/4…22 点整，UTC 为 `0 */2 * * *`）自动执行上面的三步；也支持在 Actions 页面手动触发。

无需任何第三方依赖（全是 Python 标准库），无需任何密钥（textdb 快照为免密读写）。

## 部署步骤（一次性）

1. 在 GitHub 新建一个**私有**仓库（例如 `workbench-daily-refresh`）。
2. 把本文件夹全部内容（含 `.github/`）推上去：
   ```bash
   cd wb_github_actions
   git init
   git add .
   git commit -m "init: 每日舆情+篮球自动刷新"
   git branch -M main
   git remote add origin https://github.com/<你的用户名>/<仓库名>.git
   git push -u origin main
   ```
3. 打开仓库的 **Actions** 标签页，启用 Workflow（首次推送后默认可能需点一下 "I understand..." 启用）。
4. 之后每 2 小时自动刷新；想立刻看效果，去 Actions 页面点 **Run workflow** 手动触发一次。

## 验证

本地也可直接复现云端逻辑（需本机装了 WorkBuddy 客户端才有队徽上传，否则队徽为空但脚本不崩）：

```bash
python hupu.py
python basketball.py
python merge_basketball_logos.py
python refresh_snapshot.py
```

## 注意事项

- 虎扑热榜（`hupu.py`）**已纳入自动刷新**：抓取「开拓者专区 · 24 小时榜」的榜单 + 前 8 帖正文/亮评/评论，写入 `assets/hupu.json`，再由 `refresh_snapshot.py` 裁剪后并入快照的 `hupu` 字段。
  - bbs.hupu.com 走阿里云 WAF，机房 IP 有被拦概率。脚本对策：Cookie 会话预热 + 完整浏览器头 + 请求间隔 ≥1s + 验证页退避重试。
  - 若仍被拦导致榜单条数不足，脚本**不写 `assets/hupu.json`** 并以退出码 1 结束；workflow 里配了 `continue-on-error: true`，`refresh_snapshot.py` 会自动沿用线上旧数据，不会清空。
  - 榜单分页是前端路由，服务端只返回第一页（当前约 32 条），属正常现象。
  - `assets/` 已被 `.gitignore` 忽略，抓取产物不入库。
- X · 场边（`x.py`）**免凭据自动刷新**：按 Nitter 镜像 HTML（可选）→ 官方 API（可选）→ socialdata（可选）→ **RSSHub 镜像 RSS**（默认 `https://rsshub.ktachibana.party/twitter/user/<账号>`）→ **公共 Nitter 实例 RSS**（`https://nitter.netbub.com/<账号>/rss` 等，自动读 status.d420.de 健康列表）→ r.jina.ai 预览页 逐级降级；RSS 源抓到的帖子用 FxTwitter 公开接口（`api.fxtwitter.com/<账号>/status/<id>`）回填点赞/转发/评论/浏览数。
  - 免凭据源每轮只给每个账号最新几条（RSSHub 约 5 条），所以 `x.py` 会拉线上快照已有的 `x.posts`，按单帖 id 去重后滚动合并（保留 4 天窗口、每账号上限 14 条、总计 30 条），每 2 小时跑一次即可攒出完整时间线。
  - 需要换源时在仓库 Variables 配 `RSSHUB_BASES` / `NITTER_RSS_BASES`（逗号分隔），或配 `X_BEARER_TOKEN` / `SOCIALDATA_API_KEY` 切到付费稳定源。
  - 全部源失败时不改 `assets/x.json`，`refresh_snapshot.py` 沿用线上旧 `x` 字段，页面不会变空。
- 若日后改了 `refresh_snapshot.py` / `basketball.py` / `hupu.py` / `x.py`，请在本仓库里改并推送，云端才会用新版。本仓库是自动化脚本的「唯一真源」。
- 想改刷新时间：编辑 `daily-refresh.yml` 里的 `cron`（注意是 UTC）。
