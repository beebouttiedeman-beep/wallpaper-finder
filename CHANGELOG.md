# 更新日志（Changelog）

## [1.1.0] - 2026-12-20

### 新增功能
- **`doctor` 自检子命令**：一键检测 Python/Pillow 版本、系统 CJK 字体、代理配置与 6 大核心通道连通性及延迟，并给出中文排障建议。
- **`reverse --url` 二跳远程原图反搜**：内置 Pixiv / 哲风壁纸 / B站 / 微博 / Steam 等防盗链 `Referer` 规则，一键完成清晰原图二跳接力。
- **`--compact` 精简输出与 `--from-reverse` 联动**：降低 Agent 上下文 Token 占用 ~70%，并自动把 `reverse.json` 中命中的工坊 ID 置顶核验。
- **`rectify` 增强**：新增 EXIF 方向自动纠偏（解决手机照片旋转 90° 问题）、乱序四角自动顺时针重排、`--trim-bottom` 底部任务栏裁剪、以及多点 `--inpaint-point` 与 `--inpaint-radius`。
- **全球与跨平台适配**：支持显式 `--proxy` / `WE_FINDER_PROXY`、`--timeout`、瞬态网络重试、`--engines` 引擎裁剪、`SAUCENAO_API_KEY` 可选加速，以及 Windows/macOS/Linux 多平台 CJK 字体探测。
- **开源工程体系**：新增离线单元测试 + GitHub Actions 三平台 CI、中英文双语 README、MIT 协议、跨平台一键安装脚本（`install.ps1` / `install.sh`）以及 `references/troubleshooting.md`。

### 缺陷修复与性能优化
- 修复 `extract_workshop_ids_from_text` 漏匹配带多查询参数的 Steam 创意工坊链接（如 `?l=polish&id=3387459159`）及 URL 编码 ID 的问题。
- 为 Steam UGC 缩略图附加官方 CDN 缩放参数（`?imw=400&imh=225&...`），单张缩略图下载体积减少约 30 倍，九宫格拼图大幅提速。
- 强化 `workshop` 解析器，同时兼容 Valve 2026 React SSR 转义 JSON、非转义 JSON 与标准链接，并过滤已封禁条目、保留清理后的简介摘要与文件大小。

## [1.0.0] - 2026-12-20

- 首个可用版本：实现 `rectify` / `reverse` / `workshop` 三大子命令与“三级混合漏斗 + 九宫格视觉验真”技能规范，实测命中 `Bukeyi32优化版`、`Tomioka Giyuu 富纲义勇 -vebo`、`Twilight` 三张真实抖音拍屏截图。
