# Wallpaper Finder

> 面向 **Steam Wallpaper Engine（壁纸引擎 / 小红车）** 的 AI Agent Skill：把抖音 / B站 / 小红书桌搭拍屏截图直接发给 AI，自动透视拉正、多路反搜原画并生成 Steam 创意工坊编号九宫格视觉核验，精准返回**壁纸名称、作者昵称、工坊 ID 与一键直达链接**。

简体中文 | [English](./README.en.md)

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/Dependencies-Pillow%20Only-4CAF50)
![API Key](https://img.shields.io/badge/API%20Key-Zero%20Required-FF9800)
![License](https://img.shields.io/badge/License-MIT-blue)

---

## 为什么做这个 Skill？

平时刷抖音、B站看到别人酷炫的桌搭壁纸，想在 Wallpaper Engine 里找同款却经常踩坑：
1. **官方无识图功能**，社区几个知名 WE 专用反向搜图站（如 WERIS、WallSift）因个人服务器维护成本已离线。
2. **拍屏图干扰太多**：外设（键盘/耳机）、显示器边框、大角度透视畸变、暗光色偏与中心播放键 `▶`，直接丢进普通搜图引擎只会搜出“电竞桌搭”。
3. **标题玄学**：很多十几万订阅的爆款壁纸标题里压根不含画面关键词，甚至带错别字（比如 `Bukeyi32优化版`、`富纲义勇`），纯靠文字盲搜根本搜不到。

## 真实抖音拍屏实战战绩

以下三张均为真实抖音桌搭拍屏截图，经本技能端到端实测全部 100% 视觉核验命中：

| 实测场景难点 | 命中壁纸标题 | 作者 | 创意工坊 ID | 历史订阅 | 命中路径 |
|-------------|-------------|------|------------|---------|---------|
| 暗光严重偏蓝 + 中心播放键 + **标题零画面关键词** | `Bukeyi32优化版` | `bukeyi32` | `3597509632` | 133.9k | 透视净图 → Google Lens 原图 → `--url` 二跳反搜 → 工坊 ID 核验 |
| 白色破框构图 + 桌面 Dock + **标题含错别字（富纲）** | `Tomioka Giyuu 富纲义勇 -vebo` | `Vebo` | `3549275332` | 78.2k | 透视净图 → 第 1 级快筛直出工坊 ID → 九宫格视觉核验（~10 秒） |
| **极限大角度侧拍畸变** + 右下角播放键遮挡 | `Twilight` | `Ilam` | `3387459159` | 15.0k | 透视净图 → 第 1 级快筛直出工坊 ID → 九宫格视觉核验（~10 秒） |

---

## 核心架构：三级混合漏斗 + 防幻觉视觉闭环

```mermaid
flowchart LR
    A["用户上传截图<br/>(抖音拍屏/桌面截图)"] --> B["第 0 步: rectify<br/>EXIF 纠偏 + 4点透视拉正<br/>压制播放键/水印"]
    B --> C["第 1 步: reverse<br/>SauceNAO / Trace.moe<br/>Yandex / 百度四路并发"]
    C --> D["workshop 检索<br/>Steam 2026 SSR + 官方详情 API<br/>生成编号九宫格 contact_sheet.jpg"]
    D --> E{"AI 视觉比对<br/>九宫格封面?"}
    E -- "命中" --> F["交付准确名称 / 作者 / 工坊链接<br/>+ steam:// 客户端一键直达"]
    E -- "未命中(暗光重偏色/无关键词标题)" --> G["第 2 步: 浏览器 Google Lens<br/>+ reverse --url 二跳原图接力<br/>+ 年龄分级网页穿透"]
    G --> D
```

### 关键特性
- **零 API Key、极简依赖**：仅需 Python 3.10+ 和 `Pillow`（纯 Python 8×8 高斯消元求解单应性透视矩阵，无需 OpenCV / NumPy）。
- **防幻觉铁律**：强制生成带 `#1`～`#12` 编号的候选封面九宫格（接入 Steam CDN 缩略参数，体积缩小 30 倍极速渲染），要求 AI 亲眼核对确认后再输出结果，杜绝胡编壁纸名。
- **跨平台跨宿主**：原生支持 **Antigravity、Claude Code、Codex、Cursor、Gemini CLI、OpenCode** 等兼容 Agent Skills 规范的工具，内置 `doctor` 一键自检。

---

## 快速安装

### 前置依赖
```bash
pip install Pillow
```

### 方式 1：使用一键安装脚本（推荐）

**Windows（PowerShell）：**
```powershell
git clone https://github.com/beebouttiedeman-beep/wallpaper-finder.git
cd wallpaper-finder
.\install.ps1
```

**macOS / Linux：**
```bash
git clone https://github.com/beebouttiedeman-beep/wallpaper-finder.git
cd wallpaper-finder
bash install.sh
```

脚本默认安装到跨运行时标准路径 `~/.agents/skills/wallpaper-finder/`（如需同时安装到 Claude Code 专属目录 `~/.claude/skills/wallpaper-finder/`，可加 `-Target claude` 或 `--target claude`）。

### 方式 2：手动安装
将本仓库中的 `SKILL.md`、`scripts/` 与 `references/` 复制到任意支持 Agent Skills 的技能目录即可：
```text
~/.agents/skills/wallpaper-finder/
├── SKILL.md
├── references/
│   └── troubleshooting.md
└── scripts/
    └── we_finder.py
```

### 验证安装与网络通道
```bash
python ~/.agents/skills/wallpaper-finder/scripts/we_finder.py doctor
```

---

## 使用方式

### 在 AI Agent 中直接对话使用
安装完成后，直接向支持读图的 AI 发送壁纸截图即可自动触发：
> “帮我找一下这张抖音截图里的 Wallpaper Engine 壁纸叫什么名字，作者是谁？”

### 作为独立 CLI 工具使用
```bash
# 0. 环境与六大通道连通性自检
python scripts/we_finder.py doctor

# 1. 屏幕四角透视拉正 + 压制指定位置播放键/水印 + 底部任务栏裁剪
python scripts/we_finder.py rectify \
  --input raw_douyin.jpg \
  --output work/rectified.jpg \
  --quad 0.19,0.14,0.66,0.16,0.68,0.63,0.20,0.68 \
  --inpaint-point "0.60,0.66" --auto-color

# 2. 四路免密钥并发反向识图（加 --compact 节省上下文 Token）
python scripts/we_finder.py reverse \
  --image work/rectified_clean.jpg \
  --json-out work/reverse.json --compact

# 2b. 二跳清晰原图接力（直接传远程原图 URL，自动带防盗链 Referer）
python scripts/we_finder.py reverse \
  --url "https://example.com/clean_artwork.png" \
  --save-downloaded work/clean_orig.jpg \
  --json-out work/reverse_hop2.json --compact

# 3. Steam 创意工坊检索 + 作者昵称解析 + 编号九宫格生成
python scripts/we_finder.py workshop \
  --from-reverse work/reverse.json \
  --queries "Tomioka Giyuu" "富冈义勇" \
  --also-popular --limit 12 \
  --out-dir work/ws_out --compact
```

### 可选环境变量与代理配置
| 变量 / 参数 | 说明 |
|------------|------|
| `--proxy` / `WE_FINDER_PROXY` | 显式指定代理地址（如 `http://127.0.0.1:7890`）；默认自动读取系统代理并在直连间智能回退 |
| `--engines` | 在 `reverse` 中自定义引擎，海外网络可传 `yandex,saucenao,tracemoe` 跳过百度识图以提速 |
| `SAUCENAO_API_KEY` | 可选，配置免费申请的 SauceNAO API Key 以启用官方 JSON API 并获得更高限频 |

---

## 目录结构

```text
wallpaper-finder/
├── SKILL.md                       # Agent 技能核心规范（触发条件、防幻觉铁律、三级漏斗、交付模板）
├── references/
│   └── troubleshooting.md         # 跨宿主浏览器适配、代理与疑难排障手册
├── scripts/
│   └── we_finder.py               # 零配置多合一 CLI（doctor / rectify / reverse / workshop）
├── tests/
│   └── test_we_finder.py          # 离线单元测试 + 可选在线冒烟测试
├── .github/workflows/ci.yml       # Windows / macOS / Linux 跨平台自动化 CI
├── install.ps1 / install.sh       # 跨平台一键安装脚本
├── pyproject.toml                 # 项目元数据与依赖声明
├── requirements.txt               # 仅 Pillow>=9.0.0
├── README.md / README.en.md       # 中英双语文档
├── CHANGELOG.md                   # 版本变更记录
├── CONTRIBUTING.md                # 社区贡献指南
└── LICENSE                        # MIT 开源协议
```

## 运行测试

```bash
# 运行离线单元测试（零网络依赖，与 CI 一致）
python tests/test_we_finder.py

# 运行包含 Steam 创意工坊真实接口的完整冒烟测试
# PowerShell: $env:WE_RUN_LIVE_TESTS="1"; python tests/test_we_finder.py
# Bash:       WE_RUN_LIVE_TESTS=1 python tests/test_we_finder.py
```

## 开源协议与免责声明

本项目采用 [MIT License](./LICENSE) 开源。脚本仅调用公开检索接口与 Steam 官方公开只读元数据接口，严禁用于绕过任何网站的验证码（CAPTCHA）或访问控制机制。
