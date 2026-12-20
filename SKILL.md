---
name: wallpaper-finder
description: >-
  Use when the user uploads or references a desktop screenshot, monitor camera photo,
  or short-video frame (Douyin/抖音, Bilibili/B站, TikTok, Xiaohongshu, Reddit) and wants
  to identify the exact Steam Wallpaper Engine (小红车 / 壁纸引擎 / 创意工坊) wallpaper title,
  creator/author, Workshop ID, or subscribe link. Also trigger on "找壁纸", "这是什么壁纸",
  "求壁纸名字", "查一下这个 wallpaper", or "帮我找小红车壁纸".
---

# Wallpaper Finder — Wallpaper Engine 截图识壁纸技能

将包含桌搭外设、透视歪斜、暗光偏色或短视频 UI 的截图，通过 **屏幕透视净图 → 多路免密钥反向识图 → Steam 创意工坊九宫格视觉验真 → 疑难图浏览器升级与二跳接力** 的闭环漏斗，精准定位 Steam Wallpaper Engine（AppID `431960`）中的壁纸名称、作者与工坊直达链接。

## 运行依赖与脚本路径

- 仅依赖 **Python 3.10+** 与 `Pillow`（缺失时先运行 `pip install Pillow`），零 API Key 开箱即用。
- 配套 CLI 位于本技能目录下的 `scripts/we_finder.py`（跨平台统一以 `python "<skill_dir>/scripts/we_finder.py" ...` 或 `python3` 调用）。
- 首次遇到网络报错或超时，先运行 `python "<skill_dir>/scripts/we_finder.py" doctor` 诊断各通道连通性，详见 [references/troubleshooting.md](references/troubleshooting.md)。

## 核心铁律（严禁违反）

1. **零幻觉视觉验真红线**：严禁仅凭肉眼看原图猜关键词或靠文字检索直接指认壁纸名。任何交付给用户的 Wallpaper Engine 标题与作者，**必须经过 `contact_sheet.jpg` 缩略图与用户屏幕画面的视觉比对确认**。
2. **先净图后搜图红线**：只要原图带有显示器边框、键盘/鼠标/耳机、透视倾斜、桌面任务栏、短视频 UI 或播放键 `▶`，**必须先运行 `rectify` 并检查 `rectified.jpg`（及 `rectified_clean.jpg`）**，严禁拿满是外设的原图直接识图。
3. **禁用已失效社区站**：`we-img-search.ordinall.me`、`api.rev-we.ordinall.dev`、`wallsift.com` 均已离线，严禁访问或推荐给用户。
4. **合规红线**：若在浏览器交互中遇到 CAPTCHA / 人机验证，立即停止浏览器操作并如实告知用户，严禁尝试绕过或破解。（若第 1 步脚本中仅单路如 Yandex 返回 `captcha: true`，跳过该路、继续使用其余通道即可。）

### 常见偷懒借口反驳表

| 错误念头 | 正确做法 |
|---------|---------|
| “画面很明显，直接靠关键词搜工坊就行” | 许多高订阅壁纸标题不含任何画面关键词或含错别字（如 `Bukeyi32优化版`、`富纲义勇`）。必须先 `rectify` + `reverse` 找原图/工坊 ID，再看 `contact_sheet.jpg` 确认。 |
| “跳过裁图直接把整张抖音截图丢去搜” | 整图大半是外设和短视频 UI，搜图引擎只会匹配桌搭照片。必须先标出显示器四角执行 `rectify`。 |
| “第 1 步没搜到，应该就是找不到” | 暗光拍屏严重偏色时轻量引擎容易失灵，必须按第 2 步自动升级浏览器 Google Lens 查无偏色原图并执行 `--url` 二跳反搜。 |
| “把 `creator_steamid` 数字直接当作者报出去” | 必须使用 `workshop` 子命令解析出的 `author_name` 作者昵称。 |

---

## 三级漏斗标准作业流程

准备一个临时工作目录 `<work>`（避免污染用户工程目录），按顺序执行：

### 第 0 步：读图双提 + 透视净图

1. 查看用户上传的原图，同时提取：
   - **场外线索**：`@博主昵称`、发布日期、文案、水印、屏幕内歌词或时钟插件文字。
   - **屏幕四角归一化坐标**（`0.0~1.0`，按 **左上 TL → 右上 TR → 右下 BR → 左下 BL**；脚本自带乱序容错与 EXIF 旋转自动纠偏）。平面截图可用 `--bbox x1,y1,x2,y2`；干净纯壁纸图可省略坐标参数。
2. 运行净图命令（参数按需启用：`--inpaint-center-play` 去中心播放键；若播放键偏离中心或有角落水印，用 `--inpaint-point x,y` 指定位置，支持分号分隔多点；桌面底部有任务栏/Dock 时加 `--trim-bottom 0.06`；暗光偏色加 `--auto-color`）：
   ```bash
   python "<skill_dir>/scripts/we_finder.py" rectify --input "<原图路径>" --output "<work>/rectified.jpg" --clean-output "<work>/rectified_clean.jpg" --quad x1,y1,x2,y2,x3,y3,x4,y4 --auto-color
   ```
3. **立即查看 `<work>/rectified.jpg` 与 `<work>/rectified_clean.jpg`**：确认屏幕主体完整、无大面积外设残留且压制点准确；若有偏差，微调 `--quad` 或 `--inpaint-point` 重跑一次再继续。

### 第 1 步：多路并发快筛 + 工坊九宫格验真

1. 运行四路免密钥反向识图（加 `--compact` 保持标准输出精炼，完整明细写入 `reverse.json`；海外网络可加 `--engines yandex,saucenao,tracemoe` 跳过国内通道）：
   ```bash
   python "<skill_dir>/scripts/we_finder.py" reverse --image "<work>/rectified_clean.jpg" --json-out "<work>/reverse.json" --compact
   ```
   - 若第 0 步提取到 `@博主昵称` + 帖子文案，可同步网页检索该博主当期壁纸清单。
2. 审阅摘要中的 `direct_workshop_ids`、`mirror_wallpaper_hits`（如 `vsthemes.org`、`haowallpaper.com`、`pixiv.net`）、`high_confidence_hits` 与站点标题；结合画面特征整理 3～5 组中/英/日精准关键词（最核心的词放第一位，因为 `--also-popular` 会对首个词额外跑热门排序）。
3. 检索 Steam 创意工坊并生成编号九宫格（`--from-reverse` 自动把 `direct_workshop_ids` 置顶核验）：
   ```bash
   python "<skill_dir>/scripts/we_finder.py" workshop --from-reverse "<work>/reverse.json" --queries "最核心词" "原画或角色名" "英文特征词" --also-popular --limit 12 --out-dir "<work>/ws_round1" --compact
   ```
4. **视觉验真**：查看 `<work>/ws_round1/contact_sheet.jpg` 与 `<work>/rectified.jpg` 逐格核对构图、服饰配饰与背景细节（忽略拍屏色温偏移与动态帧局部位移）。
   - **命中** → 读取 `<work>/ws_round1/candidates.json` 对应条目，直接按下方模板交付。
   - **未命中** → 绝不猜测，立刻进入第 2 步。

### 第 2 步：疑难拍屏升级 + 二跳清晰原图接力

仅在第 1 步九宫格无一匹配时触发：

1. **商业视觉搜图（Google Lens）**：
   - 取 `reverse.json` 中的 `google_lens_url`，调用当前宿主可用的浏览器工具打开（若宿主无浏览器工具，将 `google_lens_url` 与 `yandex_view_url` 交付给用户并说明原因；多宿主适配见 [references/troubleshooting.md](references/troubleshooting.md)）。
   - 重点查看“完全匹配 / 外观匹配”，提取无偏色无遮挡的**清晰原图直链**、原画标题、画师名、角色/作品名或 Steam 创意工坊链接。遇 CAPTCHA 立即停止并告知用户。
2. **二跳清晰原图接力（破解无关键词标题与重度偏色的关键）**：
   - 若找到了清晰原图 URL 但所在页面未写工坊名，**直接用 `reverse --url` 一键二跳反搜**（脚本自动补齐 Pixiv/哲风/B站等防盗链 `Referer`）：
     ```bash
     python "<skill_dir>/scripts/we_finder.py" reverse --url "<清晰原图URL>" --save-downloaded "<work>/clean_orig.jpg" --json-out "<work>/reverse_hop2.json" --compact
     ```
   - 重点查看 `direct_workshop_ids` 与 `mirror_wallpaper_hits`（如 `vsthemes.org`、`mylivewallpapers.com`、`wallpaperengine.space`）。若搬运站直接抓页返回 429，用网页搜索查该搬运页 URL 片段或俄/英文标题，通常即可拿到准确 Workshop ID。
3. **年龄分级屏蔽穿透与最终核验**：
   - Steam 未登录搜索会隐藏部分成人/敏感分级壁纸，但网页检索 `site:steamcommunity.com/sharedfiles/filedetails "<原画名或画师>"` 及按 ID 调用官方 `GetPublishedFileDetails` 均不受此限制。
   - 将新获得的工坊 ID 与确切词条传入第二轮 `workshop`（`--ids ... --from-reverse "<work>/reverse_hop2.json" --out-dir "<work>/ws_round2"`），再次查看 `contact_sheet.jpg` 完成 100% 视觉确认。

---

## 标准化交付模板

### 情况 A：视觉核验确认命中（字段严格取自 `candidates.json`）

- **壁纸名称**：`<title>`
- **作者**：`<author_name>`（SteamID: `<creator_steamid>`）
- **创意工坊 ID / 链接**：`<publishedfileid>` | `https://steamcommunity.com/sharedfiles/filedetails/?id=<publishedfileid>`
- **客户端一键直达**：`steam://url/CommunityFilePage/<publishedfileid>`
- **订阅热度 / 标签**：历史订阅 `<lifetime_subscriptions>`（当前订阅 `<subscriptions>`） | `<tags>`
- **视觉核验说明**：一句话说明 `contact_sheet.jpg` 对应编号与截图中哪些关键元素一致（若存在相机色偏、1:1 缩略裁切或动态帧差异，如实注明）。
- **同源热门备选**（仅当工坊中存在同一原画的多个热门动态移植版时列出 1～2 个，附标题、作者、ID 与订阅数）。

### 情况 B：已确认原画出处，但工坊无公开匹配条目

- 明确告知**未在公开 Steam 创意工坊中找到视觉一致的条目**（绝不强行凑数）。
- 交付已查证的**原画标题、画师、角色/作品出处与来源链接**。
- 给出 2～3 组建议用户在 Wallpaper Engine 客户端勾选全部年龄分级后直接搜索的精确关键词。
