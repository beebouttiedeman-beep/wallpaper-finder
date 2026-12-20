# Wallpaper Finder

> An AI Agent Skill for **Steam Wallpaper Engine**: drop any desktop screenshot, monitor camera photo, or short-video frame (TikTok / Douyin / Bilibili / Reddit) to your AI, and it rectifies the skewed monitor screen, runs multi-engine reverse image search, and visually verifies Steam Workshop thumbnails via a numbered contact sheet to deliver the exact **wallpaper title, creator nickname, Workshop ID, and one-click Steam link**.

[简体中文](./README.md) | English

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/Dependencies-Pillow%20Only-4CAF50)
![API Key](https://img.shields.io/badge/API%20Key-Zero%20Required-FF9800)
![License](https://img.shields.io/badge/License-MIT-blue)

---

## Why This Skill?

Finding a Wallpaper Engine wallpaper from a desk-setup video is notoriously frustrating:
1. **No native reverse search** inside Steam Workshop, and hobbyist vector-search websites (like WERIS / WallSift) frequently go offline.
2. **Noisy camera photos**: keyboards, headsets, monitor bezels, extreme perspective skew, dark-room color shifts, and play button overlays make regular reverse-image search return generic "gaming desk setup" results.
3. **Unsearchable titles**: many top-subscribed wallpapers have titles with zero scene keywords or typos (e.g., `Bukeyi32优化版`), making text search impossible.

## Verified Real-World Benchmarks

All three real desk-setup phone-camera screenshots below were identified and visually verified end-to-end:

| Challenge in Photo | Matched Title | Creator | Workshop ID | Subscriptions | Winning Path |
|-------------------|---------------|---------|-------------|---------------|--------------|
| Severe dark-room blue cast + play overlay + **zero keyword title** | `Bukeyi32优化版` | `bukeyi32` | `3597509632` | 133.9k | Rectify → Google Lens clean artwork → `reverse --url` 2-hop relay → ID verification |
| Framed border art + desktop dock + **typo in title** | `Tomioka Giyuu 富纲义勇 -vebo` | `Vebo` | `3549275332` | 78.2k | Rectify → Stage-1 fast funnel direct Workshop ID → visual grid check (~10s) |
| **Extreme side-angle skew** + play overlay | `Twilight` | `Ilam` | `3387459159` | 15.0k | Rectify → Stage-1 fast funnel direct Workshop ID → visual grid check (~10s) |

---

## Key Features

- **Zero API Keys, Minimal Dependencies**: Python 3.10+ stdlib + `Pillow` only (pure-Python 8-DOF homography perspective warp—no OpenCV or NumPy needed).
- **Anti-Hallucination Visual Verification**: generates a numbered 3-column Steam Workshop thumbnail contact sheet (`contact_sheet.jpg`, accelerated 30x via Steam CDN resize parameters) so the AI visually confirms an exact match before answering.
- **3-Stage Escalation Funnel**:
  - **Stage 0 (`rectify`)**: EXIF auto-orientation, 4-corner perspective warp (with automatic corner reordering), taskbar trimming, and multi-point play-button/watermark suppression.
  - **Stage 1 (`reverse` + `workshop`)**: concurrent SauceNAO, Trace.moe, Yandex CBIR, and Baidu visual search + Steam 2026 React SSR Workshop search & official `GetPublishedFileDetails` metadata + creator nickname resolution.
  - **Stage 2 (Escalation)**: Google Lens via auto-generated public image URL + one-command `reverse --url` 2-hop clean-image relay (with automatic anti-hotlink `Referer` headers) + age-gated Workshop ID lookup.
- **Built-in `doctor` Diagnostics**: one command checks Python, Pillow, CJK fonts, proxies, and latency across all 6 endpoints.

---

## Installation

### Prerequisites
```bash
pip install Pillow
```

### Quick Install
**macOS / Linux:**
```bash
git clone https://github.com/beebouttiedeman-beep/wallpaper-finder.git
cd wallpaper-finder
bash install.sh
```

**Windows (PowerShell):**
```powershell
git clone https://github.com/beebouttiedeman-beep/wallpaper-finder.git
cd wallpaper-finder
.\install.ps1
```

By default this installs to `~/.agents/skills/wallpaper-finder/` (discovered automatically by **Antigravity, Codex, Gemini CLI, OpenCode**, etc.). Pass `--target claude` (`-Target claude` on Windows) to install into `~/.claude/skills/wallpaper-finder/` for Claude Code.

### Verify Your Environment
```bash
python3 ~/.agents/skills/wallpaper-finder/scripts/we_finder.py doctor
```

---

## CLI Usage

```bash
# 1. Rectify a skewed monitor photo and suppress play-button overlay
python3 scripts/we_finder.py rectify \
  --input photo.jpg --output work/rectified.jpg \
  --quad 0.19,0.14,0.66,0.16,0.68,0.63,0.20,0.68 \
  --inpaint-point "0.60,0.66" --auto-color

# 2. Multi-engine reverse search (skip Baidu outside China with --engines)
python3 scripts/we_finder.py reverse \
  --image work/rectified_clean.jpg \
  --engines yandex,saucenao,tracemoe \
  --json-out work/reverse.json --compact

# 3. Search Steam Workshop & build visual verification contact sheet
python3 scripts/we_finder.py workshop \
  --from-reverse work/reverse.json \
  --queries "Twilight" \
  --also-popular --limit 12 \
  --out-dir work/ws_out --compact
```

## Testing

```bash
# Offline unit tests (zero network required, runs in CI)
python3 tests/test_we_finder.py

# Include live Steam Workshop smoke test
WE_RUN_LIVE_TESTS=1 python3 tests/test_we_finder.py
```

## License

[MIT License](./LICENSE)
