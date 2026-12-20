# 贡献指南（Contributing）

欢迎提交 Issue 与 Pull Request，共同让 `wallpaper-finder` 长期保持高可用、跨平台与高命中率！

## 开发与测试环境

```bash
pip install Pillow
python tests/test_we_finder.py
```

提交 PR 前请确保：
1. 离线单元测试 `python tests/test_we_finder.py` 在本地全部通过；
2. 保持零额外第三方依赖原则（仅使用 Python 3.10+ 标准库与 `Pillow`）；
3. 不在代码中硬编码本机路径、个人代理端口或任何私钥/API Key；
4. 严禁引入任何绕过或破解网站 CAPTCHA / 反爬校验的逻辑。

## 欢迎的贡献方向

- **适配外部站点变更**：若 Steam 创意工坊页面结构、Yandex / 百度 / SauceNAO 解析规则随时间变化，欢迎附上脱敏 HTML 样本与对应离线单测提交修复。
- **新增免密钥识图源**：如新增稳定、无验证码拦截的开源或公共反向识图通道，请接入 `ALL_REVERSE_ENGINES` 并补充单测。
- **更多宿主适配文档**：在 `references/troubleshooting.md` 中补充更多 AI Agent 宿主的安装与浏览器工具配合指南。
- **报错反馈**：提交 Issue 时请附上 `python scripts/we_finder.py doctor` 的脱敏输出，便于快速定位网络或环境问题。
