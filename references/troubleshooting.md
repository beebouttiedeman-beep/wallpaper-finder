# 跨平台适配与疑难排障手册

本文件作为 `SKILL.md` 的补充参考，仅在遇到网络故障、跨宿主差异或特殊疑难壁纸时按需查阅。

## 1. 一键环境自检（`doctor`）

遇到连接超时、返回为空或找不到壁纸时，先运行：

```bash
python "<skill_dir>/scripts/we_finder.py" doctor
```

常见诊断结果与处理方案：

| 现象 / 诊断字段 | 原因 | 解决方法 |
|----------------|------|----------|
| 退出码 `2`，`MISSING_PILLOW` | 未安装 Pillow | 执行 `pip install Pillow`（或 `python3 -m pip install Pillow`） |
| `steam_workshop` / `steam_api` `ok: false` | 当前网络无法直连 Steam 社区/API | 开启系统代理，或在命令前传 `--proxy http://127.0.0.1:<端口>`，或设置环境变量 `WE_FINDER_PROXY` |
| `baidu` `ok: false`（海外用户常见） | 海外节点访问百度识图慢或被拒 | 在 `reverse` 命令加 `--engines yandex,saucenao,tracemoe` 跳过百度以提速 |
| `yandex` 返回 `captcha: true` | 出口 IP 短时间内触发 Yandex 频控 | 跳过 Yandex 站点列表，依赖其余三路；第 2 步改用本地图片上传至 Google Lens |
| `cjk_font` 为空（Linux 常见） | 缺少中文字体，九宫格中文标题可能乱码 | Debian/Ubuntu 执行 `sudo apt install fonts-noto-cjk`；Arch 执行 `sudo pacman -S noto-fonts-cjk` |
| SauceNAO 偶尔返回空结果或限频 | 公共免 Key 出口共享配额 | 可到 `saucenao.com` 免费注册获取 API Key，设置环境变量 `SAUCENAO_API_KEY` 或传 `--saucenao-api-key` |

## 2. 多 Agent 宿主第 2 步浏览器适配

第 0 步与第 1 步仅需终端执行 Python 与读图能力，所有主流 AI Coding Agent 均可原生运行。仅当触发第 2 步需要浏览器打开 `google_lens_url` 时，按当前宿主能力选择：

| Agent 宿主 | 推荐浏览器执行方式 |
|-----------|-------------------|
| **Antigravity** | 委派内置 `browser` 子智能体（`Model: "flash"`）直接打开 `google_lens_url`；若 `google_lens_url` 为空，将 `rectified_clean.jpg` 复制到 `<Artifact目录>/browser_sandbox/uploads/` 后在 Google Images 上传。 |
| **Claude Code / Codex / Cursor（配 Chrome DevTools / Playwright MCP）** | 使用 MCP 浏览器工具打开 `google_lens_url` 并抓取“完全匹配 / 外观匹配”标题与链接。 |
| **纯终端 Agent（无任何浏览器工具）** | 跳过浏览器自动抓取，先用网页搜索工具结合第 1 步线索排查；若仍未命中，将 `reverse.json` 中的 `google_lens_url` 与 `yandex_view_url` 直接提供给用户，由用户点开补充原画名后再跑第 2 轮 `workshop` 核验。 |

## 3. 疑难场景实用参数技巧

- **手机横竖拍图旋转错乱**：`rectify` v1.1.0 已自动调用 `ImageOps.exif_transpose`，直接按肉眼看到的画面标定四角即可。
- **抖音/B站播放键不在屏幕正中，或角落有博主水印**：
  ```bash
  python "<skill_dir>/scripts/we_finder.py" rectify \
    --input raw.jpg --output work/rectified.jpg \
    --quad 0.18,0.27,0.56,0.11,0.57,0.44,0.28,0.72 \
    --inpaint-point "0.80,0.88;0.92,0.08" --inpaint-radius 0.06 --auto-color
  ```
- **全屏桌面截图带底部任务栏 / MyDockFinder**：加 `--trim-bottom 0.06` 裁掉底部 6% 图标栏，避免干扰识图。
- **Steam 年龄分级（Mature / Questionable）壁纸搜不到**：
  1. 未登录状态下 `workshop/browse` 默认隐藏高分级内容；
  2. 通过 Google Lens / SauceNAO 拿到准确画师名或原画名后，执行网页搜索 `site:steamcommunity.com/sharedfiles/filedetails "<画师或原画名>"` 提取 `id=`；
  3. 用 `we_finder.py workshop --ids <ID>` 直接调用官方 `GetPublishedFileDetails` 接口——按 ID 查询不受未登录分级屏蔽影响，可正常拉取封面与作者信息完成视觉验真。
