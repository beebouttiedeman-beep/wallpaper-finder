#!/usr/bin/env python3
"""Wallpaper Engine 截图识壁纸零配置辅助 CLI 工具（v1.1.0）。

仅依赖 Python 3.10+ 标准库与 Pillow，提供四大子命令：
  1. doctor   — 环境依赖、字体、代理与各识图/工坊通道连通性一键自检
  2. rectify  — 屏幕四角透视拉正、EXIF 自动纠偏、外设/任务栏裁剪与多点水印/播放键压制
  3. reverse  — 多路免密钥并发反向识图（支持本地图与防盗链远程 URL 二跳接力）
  4. workshop — Steam 创意工坊多词并发检索、官方详情与作者昵称解析、极速编号九宫格生成
"""

from __future__ import annotations

import argparse
import concurrent.futures
import html as htmllib
import io
import json
import math
import os
import platform
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

__version__ = "1.1.0"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:
    print(
        json.dumps(
            {
                "error": "缺少 Pillow 依赖，请先执行: pip install Pillow",
                "code": "MISSING_PILLOW",
            },
            ensure_ascii=False,
        ),
        file=sys.stderr,
    )
    sys.exit(2)


UA_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/128.0.0.0 Safari/537.36"
)
STEAM_WORKSHOP_COOKIE = (
    "wants_mature_content=1; birthtime=946656001; lastagecheckage=1-January-2000;"
)
WALLPAPER_ENGINE_APPID = 431960
ALL_REVERSE_ENGINES = ("saucenao", "tracemoe", "yandex", "baidu")

# 运行期全局网络配置（由 CLI --proxy / --timeout 或环境变量覆盖）
_RUNTIME_PROXY: str | None = os.environ.get("WE_FINDER_PROXY") or None
_RUNTIME_TIMEOUT: float = 12.0

# 高价值壁纸搬运站与原画首发站域名
MIRROR_AND_SOURCE_DOMAINS: tuple[tuple[str, str], ...] = (
    ("steamcommunity.com", "steam_workshop"),
    ("vsthemes.org", "wallpaper_mirror"),
    ("mylivewallpapers.com", "wallpaper_mirror"),
    ("wallpaperengine.space", "wallpaper_mirror"),
    ("haowallpaper.com", "wallpaper_site"),
    ("livewallpaper.giantapp.cn", "wallpaper_site"),
    ("wallhaven.cc", "wallpaper_site"),
    ("wall.alphacoders.com", "wallpaper_site"),
    ("pixiv.net", "art_source"),
    ("danbooru.donmai.us", "booru_source"),
    ("safebooru.org", "booru_source"),
    ("gelbooru.com", "booru_source"),
    ("zerochan.net", "art_source"),
    ("artstation.com", "art_source"),
    ("twitter.com", "social_art"),
    ("x.com", "social_art"),
    ("bilibili.com", "video_source"),
)

# 远程二跳图片抓取防盗链 Referer 映射
REFERER_RULES: tuple[tuple[str, str], ...] = (
    ("pximg.net", "https://www.pixiv.net/"),
    ("pixiv.net", "https://www.pixiv.net/"),
    ("haowallpaper.com", "https://haowallpaper.com/"),
    ("hdslb.com", "https://www.bilibili.com/"),
    ("sinaimg.cn", "https://weibo.com/"),
    ("steamusercontent.com", "https://steamcommunity.com/"),
    ("steamstatic.com", "https://steamcommunity.com/"),
    ("duitang.com", "https://www.duitang.com/"),
)


def _build_openers(
    prefer_direct: bool = False,
    proxy: str | None = None,
) -> list[urllib.request.OpenerDirector]:
    effective_proxy = proxy if proxy is not None else _RUNTIME_PROXY
    if effective_proxy:
        explicit = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": effective_proxy, "https": effective_proxy})
        )
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return [direct, explicit] if prefer_direct else [explicit, direct]
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    system_default = urllib.request.build_opener()
    return [direct, system_default] if prefer_direct else [system_default, direct]


def http_open(
    req: urllib.request.Request,
    timeout: float | None = None,
    prefer_direct: bool = False,
    proxy: str | None = None,
    retries: int = 1,
) -> bytes:
    """自适应系统代理、显式代理、直连回退与瞬态错误重试的 HTTP 请求函数。"""
    eff_timeout = timeout if timeout is not None else _RUNTIME_TIMEOUT
    openers = _build_openers(prefer_direct=prefer_direct, proxy=proxy)
    last_err: Exception | None = None

    for attempt in range(retries + 1):
        for opener in openers:
            try:
                with opener.open(req, timeout=eff_timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as exc:
                # 502/503/504 属于网关瞬态故障，允许重试；4xx 直接抛出
                if exc.code in (502, 503, 504) and attempt < retries:
                    last_err = exc
                    break
                raise exc
            except Exception as exc:
                last_err = exc
        if attempt < retries:
            time.sleep(0.5)
    assert last_err is not None
    raise last_err


def decode_json_string_literal(raw: str) -> str:
    """将 SSR 脚本中转义的 JSON 字符串片段安全反转义为正常文本。"""
    try:
        return json.loads(f'"{raw}"')
    except Exception:
        return raw.replace('\\"', '"').replace("\\\\", "\\")


def extract_workshop_ids_from_text(text: str) -> list[str]:
    """从任意文本或 URL 中提取 Steam 创意工坊作品 ID（兼容多查询参数与 URL 编码）。"""
    if not text:
        return []
    found: list[str] = []
    patterns = (
        r"filedetails/\?(?:[^\"'\s&#]*&)*id=(\d{6,12})",
        r"filedetails(?:/|%2F)(?:\?|%3F)(?:[^\"'\s]*?(?:&|%26))*id(?:=|%3D)(\d{6,12})",
        r"CommunityFilePage/(\d{6,12})",
    )
    for pat in patterns:
        for fid in re.findall(pat, text, re.I):
            if fid not in found:
                found.append(fid)
    return found


def _clean_bbcode(text: str, max_len: int = 180) -> str:
    """清理 Steam 简介中的 BBCode 标签并压缩空白。"""
    if not text:
        return ""
    cleaned = re.sub(r"\[/?[a-zA-Z0-9*_=:#/.-]+\]", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if len(cleaned) <= max_len else cleaned[: max_len - 1] + "…"


def _referer_for_url(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower()
    for suffix, ref in REFERER_RULES:
        if suffix in host:
            return ref
    parsed = urllib.parse.urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}/" if parsed.scheme and parsed.netloc else ""


def download_remote_image(url: str, save_path: str | Path | None = None) -> bytes:
    """带防盗链 Referer 规则下载远程清晰原图并验证图像有效性。"""
    headers = {"User-Agent": UA_DESKTOP}
    ref = _referer_for_url(url)
    if ref:
        headers["Referer"] = ref
    host = urllib.parse.urlparse(url).netloc.lower()
    prefer_direct = any(
        d in host
        for d in ("haowallpaper.com", "hdslb.com", "sinaimg.cn", "duitang.com", "baidu.com", "126.net", "qq.com")
    )
    raw = http_open(
        urllib.request.Request(url, headers=headers),
        timeout=max(12.0, _RUNTIME_TIMEOUT),
        prefer_direct=prefer_direct,
    )
    # 校验确实为合法图片并统一转为 RGB JPEG 供多引擎使用
    with Image.open(io.BytesIO(raw)) as im:
        rgb = im.convert("RGB")
        if save_path:
            sp = Path(save_path)
            sp.parent.mkdir(parents=True, exist_ok=True)
            rgb.save(sp, format="JPEG", quality=92)
        if max(rgb.size) > 1280:
            rgb.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


# =============================================================================
# 子命令 0：doctor（环境与通道自检）
# =============================================================================

def _find_cjk_font_path() -> str | None:
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def run_doctor() -> dict[str, Any]:
    """一键检测运行环境、CJK 字体、代理配置以及各识图/工坊通道连通性。"""
    probes: list[tuple[str, str, bool]] = [
        ("steam_workshop", "https://steamcommunity.com/workshop/browse/?appid=431960", False),
        ("steam_api", "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/", False),
        ("yandex", "https://yandex.com/images/", False),
        ("saucenao", "https://saucenao.com/", False),
        ("tracemoe", "https://api.trace.moe/me", False),
        ("baidu", "https://graph.baidu.com/", True),
    ]

    def _probe(name: str, url: str, prefer_direct: bool) -> tuple[str, dict[str, Any]]:
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA_DESKTOP})
            if name == "steam_api":
                data = urllib.parse.urlencode({"itemcount": "1", "publishedfileids[0]": "2030591120"}).encode("utf-8")
                req = urllib.request.Request(url, data=data, headers={"User-Agent": UA_DESKTOP})
            raw = http_open(req, timeout=8.0, prefer_direct=prefer_direct, retries=0)
            ms = int((time.perf_counter() - t0) * 1000)
            return name, {"ok": True, "latency_ms": ms, "bytes": len(raw)}
        except urllib.error.HTTPError as exc:
            ms = int((time.perf_counter() - t0) * 1000)
            # 百度首页返回 403/302 也代表服务可达
            reachable = exc.code in (200, 301, 302, 400, 403, 405)
            return name, {"ok": reachable, "status": exc.code, "latency_ms": ms}
        except Exception as exc:
            ms = int((time.perf_counter() - t0) * 1000)
            return name, {"ok": False, "latency_ms": ms, "error": f"{type(exc).__name__}: {exc}"}

    channels: dict[str, Any] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_probe, n, u, d) for n, u, d in probes]
        for fut in concurrent.futures.as_completed(futs):
            name, res = fut.result()
            channels[name] = res

    font_path = _find_cjk_font_path()
    sys_proxies = urllib.request.getproxies()
    advice: list[str] = []
    if not channels.get("steam_workshop", {}).get("ok") or not channels.get("steam_api", {}).get("ok"):
        advice.append("Steam 创意工坊或官方详情 API 不可达：如在中国大陆网络环境，请开启系统代理或通过 --proxy / WE_FINDER_PROXY 指定代理地址。")
    if not channels.get("yandex", {}).get("ok"):
        advice.append("Yandex CBIR 不可达：将无法自动生成 Google Lens 公网图直达链接，可检查代理或改用本地图片上传至浏览器识图。")
    if not channels.get("baidu", {}).get("ok"):
        advice.append("百度识图不可达（海外网络常见）：可在 reverse 命令中加 --engines yandex,saucenao,tracemoe 跳过国内引擎以提速。")
    if not font_path:
        advice.append("未检测到系统 CJK 字体：九宫格中的中文标题可能显示异常，Linux 用户建议安装 fonts-noto-cjk。")
    if not advice:
        advice.append("所有核心通道与运行依赖均正常，可直接使用。")

    return {
        "version": __version__,
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "pillow": getattr(Image, "__version__", "unknown"),
        "cjk_font": font_path or "",
        "explicit_proxy": _RUNTIME_PROXY or "",
        "system_proxies": sys_proxies,
        "saucenao_api_key_configured": bool(os.environ.get("SAUCENAO_API_KEY")),
        "channels": channels,
        "advice": advice,
    }


# =============================================================================
# 子命令 1：rectify（屏幕透视矫正与净图预处理）
# =============================================================================

def solve_perspective_coeffs(
    dst_pts: list[tuple[float, float]],
    src_pts: list[tuple[float, float]],
) -> list[float]:
    """使用列主元高斯消元求解 8 自由度单应性系数（映射目标像素 -> 原图坐标）。"""
    if len(dst_pts) != 4 or len(src_pts) != 4:
        raise ValueError("透视变换需要且仅需要 4 个对应角点")
    matrix: list[list[float]] = []
    rhs: list[float] = []
    for (x, y), (sx, sy) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1.0, 0.0, 0.0, 0.0, -sx * x, -sx * y])
        rhs.append(float(sx))
        matrix.append([0.0, 0.0, 0.0, x, y, 1.0, -sy * x, -sy * y])
        rhs.append(float(sy))

    n = 8
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(matrix[r][col]))
        if abs(matrix[pivot][col]) < 1e-12:
            raise ValueError("四个角点近似共线，无法求解有效透视矩阵")
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        rhs[col], rhs[pivot] = rhs[pivot], rhs[col]
        for row in range(col + 1, n):
            factor = matrix[row][col] / matrix[col][col]
            for c in range(col, n):
                matrix[row][c] -= factor * matrix[col][c]
            rhs[row] -= factor * rhs[col]

    coeffs = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = sum(matrix[i][c] * coeffs[c] for c in range(i + 1, n))
        coeffs[i] = (rhs[i] - s) / matrix[i][i]
    return coeffs


def order_quad_points(pts: list[tuple[float, float]]) -> tuple[list[tuple[float, float]], bool]:
    """确保 4 个角点按 TL→TR→BR→BL 顺时针顺序排列，防止乱序导致图像扭曲。"""
    if len(pts) != 4:
        raise ValueError("角点数量必须为 4")
    # 检查当前顺序是否为合法凸四边形（同向叉积）且满足左上在右上方左测
    def _cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    signs = [
        _cross(pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4])
        for i in range(4)
    ]
    is_cw_convex = all(s > 0 for s in signs)
    tl_first = pts[0][0] < pts[1][0] and pts[0][1] < pts[3][1]
    if is_cw_convex and tl_first:
        return pts, False

    # 极角顺时针排序后以 x+y 最小点作为 TL
    cx = sum(p[0] for p in pts) / 4.0
    cy = sum(p[1] for p in pts) / 4.0
    ordered = sorted(pts, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    tl_idx = min(range(4), key=lambda i: ordered[i][0] + ordered[i][1])
    ordered = ordered[tl_idx:] + ordered[:tl_idx]
    return ordered, True


def _parse_numeric_list(raw: str, expected: int) -> list[float]:
    vals = [float(x.strip()) for x in raw.split(",") if x.strip()]
    if len(vals) != expected:
        raise ValueError(f"坐标数量应为 {expected} 个，实际收到 {len(vals)} 个: {raw}")
    return vals


def _to_pixel_points(vals: list[float], w: int, h: int) -> list[tuple[float, float]]:
    is_norm = all(0.0 <= v <= 1.0 for v in vals)
    pts: list[tuple[float, float]] = []
    for i in range(0, len(vals), 2):
        x, y = vals[i], vals[i + 1]
        pts.append((x * w, y * h) if is_norm else (x, y))
    return pts


def inpaint_center_play_icon(
    im: Image.Image,
    point: tuple[float, float] | None = None,
    radius_ratio: float = 0.075,
) -> Image.Image:
    """平滑压制屏幕中央（或指定坐标）的短视频白色播放按钮 ▶ / 水印干扰。"""
    out = im.copy().convert("RGB")
    w, h = out.size
    if point is not None:
        px_x, px_y = point
        cx = int(round(px_x * w)) if 0.0 <= px_x <= 1.0 else int(round(px_x))
        cy = int(round(px_y * h)) if 0.0 <= px_y <= 1.0 else int(round(px_y))
    else:
        cx, cy = w // 2, h // 2
    cx = max(0, min(w - 1, cx))
    cy = max(0, min(h - 1, cy))
    radius = max(16, int(min(w, h) * max(0.02, min(0.25, radius_ratio))))
    inner_r2 = (radius * 1.15) ** 2
    outer_r2 = (radius * 2.0) ** 2

    px = out.load()
    r_sum = g_sum = b_sum = count = 0
    x0 = max(0, cx - int(radius * 2.1))
    x1 = min(w - 1, cx + int(radius * 2.1))
    y0 = max(0, cy - int(radius * 2.1))
    y1 = min(h - 1, cy + int(radius * 2.1))
    for yy in range(y0, y1 + 1, 2):
        dy2 = (yy - cy) ** 2
        for xx in range(x0, x1 + 1, 2):
            d2 = (xx - cx) ** 2 + dy2
            if inner_r2 <= d2 <= outer_r2:
                r, g, b = px[xx, yy]
                r_sum += r
                g_sum += g
                b_sum += b
                count += 1

    if count == 0:
        return out

    fill_color = (r_sum // count, g_sum // count, b_sum // count)
    patch = Image.new("RGB", (w, h), fill_color)

    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=max(3, radius // 4)))
    return Image.composite(patch, out, mask)


def _parse_inpaint_points(raw_points: list[str] | str | None) -> list[tuple[float, float]]:
    if not raw_points:
        return []
    items = [raw_points] if isinstance(raw_points, str) else list(raw_points)
    pts: list[tuple[float, float]] = []
    for entry in items:
        for seg in entry.split(";"):
            seg = seg.strip()
            if not seg:
                continue
            vals = _parse_numeric_list(seg, 2)
            pts.append((vals[0], vals[1]))
    return pts


def rectify_image(
    input_path: str | Path,
    output_path: str | Path,
    clean_output_path: str | Path | None = None,
    quad: str | None = None,
    bbox: str | None = None,
    trim_bottom: float = 0.0,
    inpaint_center_play: bool = False,
    inpaint_point: list[str] | str | None = None,
    inpaint_radius: float = 0.075,
    auto_color: bool = False,
    max_long_edge: int = 1280,
) -> dict[str, Any]:
    """执行 EXIF 纠偏、屏幕区域裁切、透视拉正与搜索引擎净图生成。"""
    src_path = Path(input_path)
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if clean_output_path is None:
        clean_path = out_path.with_name(f"{out_path.stem}_clean{out_path.suffix or '.jpg'}")
    else:
        clean_path = Path(clean_output_path)
    clean_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(src_path) as raw_im:
        im = ImageOps.exif_transpose(raw_im).convert("RGB")
    w, h = im.size
    mode = "passthrough"
    quad_reordered = False

    if quad:
        vals = _parse_numeric_list(quad, 8)
        raw_pts = _to_pixel_points(vals, w, h)
        src_pts, quad_reordered = order_quad_points(raw_pts)
        tl, tr, br, bl = src_pts
        top_w = math.hypot(tr[0] - tl[0], tr[1] - tl[1])
        bot_w = math.hypot(br[0] - bl[0], br[1] - bl[1])
        left_h = math.hypot(bl[0] - tl[0], bl[1] - tl[1])
        right_h = math.hypot(br[0] - tr[0], br[1] - tr[1])
        est_w = max(64.0, (top_w + bot_w) / 2.0)
        est_h = max(64.0, (left_h + right_h) / 2.0)
        scale = min(1.0, max_long_edge / max(est_w, est_h))
        out_w = max(64, int(round(est_w * scale)))
        out_h = max(64, int(round(est_h * scale)))
        dst_pts = [(0.0, 0.0), (float(out_w), 0.0), (float(out_w), float(out_h)), (0.0, float(out_h))]
        coeffs = solve_perspective_coeffs(dst_pts, src_pts)
        rectified = im.transform(
            (out_w, out_h),
            Image.Transform.PERSPECTIVE,
            coeffs,
            Image.Resampling.BICUBIC,
        )
        mode = "perspective_quad"
    elif bbox:
        vals = _parse_numeric_list(bbox, 4)
        pts = _to_pixel_points(vals, w, h)
        x1, y1 = pts[0]
        x2, y2 = pts[1]
        left = max(0, min(w - 1, int(round(min(x1, x2)))))
        top = max(0, min(h - 1, int(round(min(y1, y2)))))
        right = max(left + 1, min(w, int(round(max(x1, x2)))))
        bottom = max(top + 1, min(h, int(round(max(y1, y2)))))
        rectified = im.crop((left, top, right, bottom))
        if max(rectified.size) > max_long_edge:
            rectified.thumbnail((max_long_edge, max_long_edge), Image.Resampling.LANCZOS)
        mode = "bbox_crop"
    else:
        rectified = im.copy()
        if max(rectified.size) > max_long_edge:
            rectified.thumbnail((max_long_edge, max_long_edge), Image.Resampling.LANCZOS)

    if 0.0 < trim_bottom < 0.4:
        rw, rh = rectified.size
        keep_h = max(32, int(round(rh * (1.0 - trim_bottom))))
        rectified = rectified.crop((0, 0, rw, keep_h))

    rectified.save(out_path, format="JPEG", quality=92)

    clean_im = rectified.copy()
    parsed_pts = _parse_inpaint_points(inpaint_point)
    if parsed_pts:
        for pt in parsed_pts:
            clean_im = inpaint_center_play_icon(clean_im, point=pt, radius_ratio=inpaint_radius)
    elif inpaint_center_play:
        clean_im = inpaint_center_play_icon(clean_im, point=None, radius_ratio=inpaint_radius)

    if auto_color:
        clean_im = ImageOps.autocontrast(clean_im, cutoff=1)
    clean_im.save(clean_path, format="JPEG", quality=92)

    return {
        "mode": mode,
        "input_size": [w, h],
        "output_size": list(rectified.size),
        "quad_reordered": quad_reordered,
        "trim_bottom": trim_bottom,
        "rectified_path": str(out_path),
        "clean_path": str(clean_path),
        "inpaint_center_play": bool(inpaint_center_play or parsed_pts),
        "inpaint_points_count": len(parsed_pts) if parsed_pts else (1 if inpaint_center_play else 0),
        "auto_color": auto_color,
    }


# =============================================================================
# 子命令 2：reverse（多路免密钥并发反向识图 + 远程 URL 二跳支持）
# =============================================================================

def _build_multipart(fields: list[tuple[str, str]], file_field: tuple[str, str, bytes, str]) -> tuple[bytes, str]:
    boundary = "----WebKitFormBoundaryWeFinder7MA4YWxk"
    parts: list[bytes] = []
    fname_field, filename, data, ctype = file_field
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{fname_field}"; filename="{filename}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8")
        + data
        + b"\r\n"
    )
    for k, v in fields:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
                f"{v}\r\n"
            ).encode("utf-8")
        )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def parse_saucenao_html(html_text: str) -> list[dict[str, Any]]:
    """解析 SauceNAO 免 Key 表单返回的 HTML 结果列表。"""
    results: list[dict[str, Any]] = []
    pattern = re.compile(
        r'class="resultsimilarityinfo">(.*?)</div>.*?'
        r'class="resultcontent">(.*?)</td>',
        re.S,
    )
    for m in pattern.finditer(html_text):
        sim_str = m.group(1).strip().replace("%", "")
        try:
            sim = float(sim_str)
        except ValueError:
            sim = 0.0
        block = m.group(2)
        title_m = re.search(r'class="resulttitle">(.*?)</div>', block, re.S)
        title = re.sub(r"<[^>]+>", " ", title_m.group(1)).strip() if title_m else ""
        title = re.sub(r"\s+", " ", htmllib.unescape(title))
        urls = list(dict.fromkeys(re.findall(r'href="(https?://[^"]+)"', block)))
        raw_text = re.sub(r"<[^>]+>", " ", block)
        raw_text = re.sub(r"\s+", " ", htmllib.unescape(raw_text)).strip()
        results.append(
            {
                "similarity": sim,
                "high_confidence": sim >= 62.0,
                "title": title,
                "urls": urls[:5],
                "raw_text": raw_text[:280],
            }
        )
        if len(results) >= 8:
            break
    return results


def search_saucenao(img_bytes: bytes, api_key: str | None = None) -> dict[str, Any]:
    """调用 SauceNAO（支持可选官方 API Key JSON 模式与免 Key 表单模式）。"""
    key = api_key or os.environ.get("SAUCENAO_API_KEY") or ""
    if key:
        fields = [("output_type", "2"), ("numres", "8"), ("api_key", key)]
        body, content_type = _build_multipart(fields, ("file", "crop.jpg", img_bytes, "image/jpeg"))
        req = urllib.request.Request(
            "https://saucenao.com/search.php",
            data=body,
            headers={"Content-Type": content_type, "User-Agent": UA_DESKTOP},
        )
        payload = json.loads(http_open(req, prefer_direct=False).decode("utf-8", "ignore"))
        results: list[dict[str, Any]] = []
        for item in (payload.get("results") or [])[:8]:
            hdr = item.get("header") or {}
            dat = item.get("data") or {}
            try:
                sim = float(hdr.get("similarity", 0.0))
            except (TypeError, ValueError):
                sim = 0.0
            title = str(dat.get("title") or dat.get("source") or dat.get("jp_name") or dat.get("eng_name") or "")
            author = str(dat.get("member_name") or dat.get("author_name") or dat.get("creator") or "")
            urls = [str(u) for u in (dat.get("ext_urls") or [])[:5]]
            raw_parts = [p for p in (title, f"Author: {author}" if author else "", str(dat.get("material") or ""), str(dat.get("characters") or "")) if p]
            results.append(
                {
                    "similarity": sim,
                    "high_confidence": sim >= 62.0,
                    "title": title,
                    "author": author,
                    "urls": urls,
                    "raw_text": " | ".join(raw_parts)[:280],
                }
            )
        return {"ok": True, "mode": "api_key", "count": len(results), "results": results}

    body, content_type = _build_multipart([], ("file", "crop.jpg", img_bytes, "image/jpeg"))
    req = urllib.request.Request(
        "https://saucenao.com/search.php",
        data=body,
        headers={
            "Content-Type": content_type,
            "User-Agent": UA_DESKTOP,
            "Origin": "https://saucenao.com",
            "Referer": "https://saucenao.com/",
        },
    )
    html_text = http_open(req, prefer_direct=False).decode("utf-8", "ignore")
    results = parse_saucenao_html(html_text)
    return {"ok": True, "mode": "web_form", "count": len(results), "results": results}


def search_tracemoe(img_bytes: bytes) -> dict[str, Any]:
    """调用 Trace.moe 免费番剧帧识别接口。"""
    req = urllib.request.Request(
        "https://api.trace.moe/search?anilistInfo",
        data=img_bytes,
        headers={"Content-Type": "image/jpeg", "User-Agent": UA_DESKTOP},
    )
    payload = json.loads(http_open(req, prefer_direct=False).decode("utf-8", "ignore"))
    results: list[dict[str, Any]] = []
    for item in payload.get("result", [])[:5]:
        sim = float(item.get("similarity", 0.0))
        ani = item.get("anilist") or {}
        titles = ani.get("title") if isinstance(ani, dict) else {}
        results.append(
            {
                "similarity": round(sim, 4),
                "high_confidence": sim >= 0.87,
                "titles": titles if isinstance(titles, dict) else {},
                "episode": item.get("episode"),
                "filename": item.get("filename", ""),
            }
        )
    return {"ok": True, "count": len(results), "results": results}


def parse_yandex_sites_html(shtml: str) -> tuple[bool, list[dict[str, str]], list[str]]:
    """解析 Yandex CBIR 站点匹配页 HTML，返回 (是否验证码, 站点列表, 视觉标签)。"""
    decoded = htmllib.unescape(shtml)
    captcha = ("CheckboxCaptcha" in decoded) or ("showcaptcha" in decoded)
    sites: list[dict[str, str]] = []
    for block in re.findall(r'<li class="CbirSites-Item"(.*?)</li>', decoded, re.S)[:15]:
        t_m = re.search(r"CbirSites-ItemTitle[^>]*>(.*?)</div>", block, re.S)
        u_m = re.search(r'CbirSites-ItemTitle[^>]*>.*?href="([^"]+)"', block, re.S)
        d_m = re.search(r"CbirSites-ItemDomain[^>]*>(.*?)</a>", block, re.S)
        title = re.sub(r"<[^>]+>", "", t_m.group(1)).strip() if t_m else ""
        url = u_m.group(1).strip() if u_m else ""
        domain = re.sub(r"<[^>]+>", "", d_m.group(1)).strip() if d_m else ""
        if title or url:
            sites.append({"title": title[:120], "url": url, "domain": domain})
    tags = [
        re.sub(r"<[^>]+>", "", t).strip()
        for t in re.findall(r"CbirTags-Tag[^>]*>(.*?)</span>", decoded)[:12]
    ]
    return captcha, sites, tags


def search_yandex(img_bytes: bytes) -> dict[str, Any]:
    """直传图片至 Yandex CBIR，返回公网原图链接、Google Lens 跳转链接及匹配站点。"""
    upload_url = (
        "https://yandex.com/images-apphost/image-download"
        "?cbird=111&images_avatars_size=preview&images_avatars_namespace=images-cbir"
    )
    req = urllib.request.Request(
        upload_url,
        data=img_bytes,
        headers={
            "Content-Type": "image/jpeg",
            "User-Agent": UA_DESKTOP,
            "Origin": "https://yandex.com",
            "Referer": "https://yandex.com/images/",
        },
    )
    up = json.loads(http_open(req, prefer_direct=False).decode("utf-8", "ignore"))
    shard = up.get("image_shard", "")
    image_id = up.get("image_id", "")
    cbir_id = up.get("cbir_id") or (f"{shard}/{image_id}" if shard and image_id else "")
    public_image_url = (
        (up.get("sizes") or {}).get("orig", {}).get("path")
        or (f"https://avatars.mds.yandex.net/get-images-cbir/{cbir_id}/orig" if cbir_id else "")
    )
    google_lens_url = (
        "https://lens.google.com/uploadbyurl?url=" + urllib.parse.quote(public_image_url, safe="")
        if public_image_url
        else ""
    )
    yandex_view_url = (
        f"https://yandex.com/images/search?rpt=imageview&cbir_id={urllib.parse.quote(cbir_id, safe='')}"
        if cbir_id
        else ""
    )
    sites_url = f"{yandex_view_url}&cbir_page=sites" if yandex_view_url else ""

    sites: list[dict[str, str]] = []
    tags: list[str] = []
    captcha = False
    if sites_url:
        sreq = urllib.request.Request(
            sites_url,
            headers={"User-Agent": UA_DESKTOP, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"},
        )
        shtml = http_open(sreq, prefer_direct=False).decode("utf-8", "ignore")
        captcha, sites, tags = parse_yandex_sites_html(shtml)

    return {
        "ok": True,
        "captcha": captcha,
        "public_image_url": public_image_url,
        "google_lens_url": google_lens_url,
        "yandex_view_url": yandex_view_url,
        "tags": tags,
        "sites": sites,
    }


def _fetch_domestic_page_title(url: str) -> dict[str, str]:
    """抓取国内高价值来源页标题（B站视频优先走公开 API）。"""
    bvid_m = re.search(r"(BV[0-9A-Za-z]{10})", url)
    try:
        if bvid_m:
            bvid = bvid_m.group(1)
            api_url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
            raw = http_open(
                urllib.request.Request(api_url, headers={"User-Agent": UA_DESKTOP}),
                timeout=6.0,
                prefer_direct=True,
                retries=0,
            ).decode("utf-8", "ignore")
            data = json.loads(raw).get("data") or {}
            title = data.get("title", "")
            owner = (data.get("owner") or {}).get("name", "")
            return {"url": url, "title": f"{title} (UP: {owner})" if owner else title}
        raw = http_open(
            urllib.request.Request(url, headers={"User-Agent": UA_DESKTOP}),
            timeout=6.0,
            prefer_direct=True,
            retries=0,
        ).decode("utf-8", "ignore")
        tm = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
        title = re.sub(r"\s+", " ", htmllib.unescape(tm.group(1))).strip() if tm else ""
        return {"url": url, "title": title[:120]}
    except Exception:
        return {"url": url, "title": ""}


def search_baidu(img_bytes: bytes) -> dict[str, Any]:
    """调用百度识图上传接口，抓取相同图与相似图来源并解析前 5 个高价值标题。"""
    body, content_type = _build_multipart(
        [("tn", "pc"), ("from", "pc"), ("image_source", "PC_UPLOAD_FILE")],
        ("image", "crop.jpg", img_bytes, "image/jpeg"),
    )
    req = urllib.request.Request(
        "https://graph.baidu.com/upload",
        data=body,
        headers={
            "Content-Type": content_type,
            "User-Agent": UA_DESKTOP,
            "Referer": "https://image.baidu.com/",
            "Acs-Token": "1",
        },
    )
    up = json.loads(http_open(req, prefer_direct=True).decode("utf-8", "ignore"))
    if up.get("status") != 0 or not (up.get("data") or {}).get("url"):
        return {"ok": False, "error": up.get("msg", "upload failed"), "items": []}

    page_url = up["data"]["url"]
    page_html = http_open(
        urllib.request.Request(page_url, headers={"User-Agent": UA_DESKTOP}),
        prefer_direct=True,
    ).decode("utf-8", "ignore")
    m = re.search(r"window\.cardData\s*=\s*(\[.*?\]);\s*window\.commonData", page_html, re.S)
    cards = json.loads(m.group(1)) if m else []

    raw_urls: list[dict[str, Any]] = []
    for card in cards:
        cname = card.get("cardName", "")
        if cname not in ("same", "simipic"):
            continue
        first_url = (card.get("tplData") or {}).get("firstUrl")
        if not first_url:
            continue
        try:
            res = json.loads(
                http_open(
                    urllib.request.Request(
                        first_url,
                        headers={"User-Agent": UA_DESKTOP, "Referer": page_url},
                    ),
                    timeout=10.0,
                    prefer_direct=True,
                ).decode("utf-8", "ignore")
            )
            for item in (res.get("data") or {}).get("list", [])[:15]:
                from_url = item.get("fromUrl") or item.get("url") or ""
                if from_url:
                    raw_urls.append(
                        {
                            "type": cname,
                            "url": from_url,
                            "title": item.get("fromPageTitle") or item.get("title") or "",
                        }
                    )
        except Exception:
            continue

    priority_domains = (
        "steamcommunity.com",
        "bilibili.com",
        "cheetahfun.com",
        "haowallpaper.com",
        "music.163.com",
        "y.qq.com",
        "weibo.com",
        "duitang.com",
        "zhihu.com",
        "xiaohongshu.com",
    )
    to_fetch: list[str] = []
    seen: set[str] = set()
    for it in raw_urls:
        u = it["url"]
        if u in seen or it["title"]:
            continue
        if any(d in u for d in priority_domains):
            seen.add(u)
            to_fetch.append(u)
        if len(to_fetch) >= 5:
            break

    title_map: dict[str, str] = {}
    if to_fetch:
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
            for r in ex.map(_fetch_domestic_page_title, to_fetch):
                if r["title"]:
                    title_map[r["url"]] = r["title"]

    enriched: list[dict[str, Any]] = []
    for it in raw_urls[:12]:
        enriched.append(
            {
                "type": it["type"],
                "url": it["url"],
                "title": it["title"] or title_map.get(it["url"], ""),
            }
        )

    return {"ok": True, "page_url": page_url, "items": enriched}


def _classify_source_url(url: str) -> str | None:
    low = url.lower()
    for domain, category in MIRROR_AND_SOURCE_DOMAINS:
        if domain in low:
            return category
    return None


def _compact_reverse_summary(full: dict[str, Any]) -> dict[str, Any]:
    """裁剪反向识图 stdout 摘要，保留全部关键线索并大幅节省上下文 Token。"""
    engines_brief: dict[str, Any] = {}
    for name, edata in (full.get("engines") or {}).items():
        if not isinstance(edata, dict):
            continue
        if not edata.get("ok"):
            engines_brief[name] = {"ok": False, "error": edata.get("error", "")}
            continue
        if name == "saucenao":
            engines_brief[name] = {
                "ok": True,
                "top3": [
                    {"similarity": r["similarity"], "title": r["title"], "urls": r["urls"][:2]}
                    for r in (edata.get("results") or [])[:3]
                ],
            }
        elif name == "tracemoe":
            engines_brief[name] = {
                "ok": True,
                "top2": [
                    {"similarity": r["similarity"], "titles": r["titles"], "episode": r["episode"]}
                    for r in (edata.get("results") or [])[:2]
                ],
            }
        elif name == "yandex":
            engines_brief[name] = {
                "ok": True,
                "captcha": edata.get("captcha", False),
                "tags": edata.get("tags", [])[:6],
                "top_sites": (edata.get("sites") or [])[:6],
            }
        elif name == "baidu":
            engines_brief[name] = {
                "ok": True,
                "top_items": [it for it in (edata.get("items") or []) if it.get("title") or "steamcommunity" in it.get("url", "")][:5],
            }
    return {
        "source": full.get("image") or full.get("source_url"),
        "public_image_url": full.get("public_image_url", ""),
        "google_lens_url": full.get("google_lens_url", ""),
        "yandex_view_url": full.get("yandex_view_url", ""),
        "direct_workshop_ids": full.get("direct_workshop_ids", []),
        "mirror_wallpaper_hits": full.get("mirror_wallpaper_hits", [])[:8],
        "high_confidence_hits": full.get("high_confidence_hits", []),
        "json_out": full.get("json_out", ""),
        "engines_brief": engines_brief,
    }


def run_reverse_search(
    image_path: str | Path | None = None,
    image_url: str | None = None,
    save_downloaded: str | Path | None = None,
    engines: list[str] | None = None,
    saucenao_api_key: str | None = None,
    json_out: str | Path | None = None,
) -> dict[str, Any]:
    """并发运行多路反向识图引擎并汇总直达工坊 ID、壁纸镜像站命中与高置信线索。"""
    if bool(image_path) == bool(image_url):
        raise ValueError("必须且只能提供 image_path 或 image_url 之一")

    if image_url:
        img_bytes = download_remote_image(image_url, save_path=save_downloaded)
    else:
        assert image_path is not None
        with Image.open(image_path) as raw_im:
            im = ImageOps.exif_transpose(raw_im).convert("RGB")
            if max(im.size) > 1280:
                im.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=90)
            img_bytes = buf.getvalue()

    selected = [e.strip().lower() for e in (engines or list(ALL_REVERSE_ENGINES)) if e.strip()]
    engine_fns: dict[str, Any] = {
        "saucenao": lambda b: search_saucenao(b, api_key=saucenao_api_key),
        "tracemoe": search_tracemoe,
        "yandex": search_yandex,
        "baidu": search_baidu,
    }
    active = {k: engine_fns[k] for k in selected if k in engine_fns}
    if not active:
        raise ValueError(f"未选择有效识图引擎，可选值: {', '.join(ALL_REVERSE_ENGINES)}")

    engine_results: dict[str, Any] = {}

    def _safe_run(name: str, fn: Any) -> tuple[str, dict[str, Any]]:
        try:
            return name, fn(img_bytes)
        except Exception as exc:
            return name, {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(active)) as ex:
        futs = [ex.submit(_safe_run, name, fn) for name, fn in active.items()]
        for fut in concurrent.futures.as_completed(futs):
            name, res = fut.result()
            engine_results[name] = res

    high_confidence_hits: list[dict[str, Any]] = []
    direct_ids: list[str] = []
    mirror_hits: list[dict[str, str]] = []
    seen_mirror_urls: set[str] = set()

    def _collect_url(engine_name: str, title: str, url: str) -> None:
        if not url:
            return
        direct_ids.extend(extract_workshop_ids_from_text(url))
        cat = _classify_source_url(url)
        if cat and url not in seen_mirror_urls:
            seen_mirror_urls.add(url)
            mirror_hits.append(
                {"engine": engine_name, "category": cat, "title": title[:120], "url": url}
            )

    for r in (engine_results.get("saucenao") or {}).get("results", []):
        if r.get("high_confidence"):
            high_confidence_hits.append({"engine": "saucenao", **r})
        for u in r.get("urls", []):
            _collect_url("saucenao", r.get("title", ""), u)

    for r in (engine_results.get("tracemoe") or {}).get("results", []):
        if r.get("high_confidence"):
            high_confidence_hits.append({"engine": "tracemoe", **r})

    yandex_res = engine_results.get("yandex") or {}
    for s in yandex_res.get("sites", []):
        _collect_url("yandex", s.get("title", ""), s.get("url", ""))

    baidu_res = engine_results.get("baidu") or {}
    for it in baidu_res.get("items", []):
        if it.get("type") == "same":
            high_confidence_hits.append({"engine": "baidu_same", **it})
        _collect_url("baidu", it.get("title", ""), it.get("url", ""))

    summary = {
        "image": str(image_path) if image_path else "",
        "source_url": image_url or "",
        "public_image_url": yandex_res.get("public_image_url", ""),
        "google_lens_url": yandex_res.get("google_lens_url", ""),
        "yandex_view_url": yandex_res.get("yandex_view_url", ""),
        "direct_workshop_ids": list(dict.fromkeys(direct_ids)),
        "mirror_wallpaper_hits": mirror_hits,
        "high_confidence_hits": high_confidence_hits,
        "json_out": str(json_out) if json_out else "",
        "engines": engine_results,
    }
    if json_out:
        out_p = Path(json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


# =============================================================================
# 子命令 3：workshop（Steam 创意工坊多词检索 + 作者解析 + 极速九宫格生成）
# =============================================================================

def parse_workshop_browse_html(html_text: str) -> tuple[list[str], dict[str, str]]:
    """解析 Steam 创意工坊搜索页 HTML（同时兼容 2026 React SSR 转义/非转义 JSON 与旧版链接）。"""
    ids_links = extract_workshop_ids_from_text(html_text)
    ids_escaped = re.findall(r'\\"publishedfileid\\":\\"(\d{6,12})\\"', html_text)
    ids_plain = re.findall(r'"publishedfileid"\s*:\s*"(\d{6,12})"', html_text)
    ordered_ids = list(dict.fromkeys(ids_links + ids_escaped + ids_plain))

    author_map: dict[str, str] = {}
    for pat in (
        r'\\"steamid\\":\\"(\d{15,20})\\".*?\\"persona_name\\":\\"((?:[^"\\]|\\\\.|\\[^"])*)\\"',
        r'"steamid"\s*:\s*"(\d{15,20})".*?"persona_name"\s*:\s*"((?:[^"\\]|\\.)*)"',
    ):
        for sid, raw_name in re.findall(pat, html_text):
            if sid not in author_map:
                author_map[sid] = decode_json_string_literal(raw_name)
    return ordered_ids, author_map


def browse_workshop_query(
    query: str,
    sort: str = "textsearch",
    tags: list[str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """请求 Steam 创意工坊搜索页，提取有序 ID 与作者昵称缓存。"""
    param_pairs: list[tuple[str, str]] = [
        ("appid", str(WALLPAPER_ENGINE_APPID)),
        ("searchtext", query),
        ("browsesort", sort),
        ("section", "readytouseitems"),
    ]
    for tag in tags or []:
        if tag.strip():
            param_pairs.append(("requiredtags[]", tag.strip()))
    url = f"https://steamcommunity.com/workshop/browse/?{urllib.parse.urlencode(param_pairs)}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA_DESKTOP,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": STEAM_WORKSHOP_COOKIE,
        },
    )
    html_text = http_open(req, timeout=max(14.0, _RUNTIME_TIMEOUT), prefer_direct=False).decode("utf-8", "ignore")
    return parse_workshop_browse_html(html_text)


def fetch_published_file_details(file_ids: list[str], batch_size: int = 25) -> list[dict[str, Any]]:
    """分批调用官方免 Key 接口拉取工坊作品权威元数据并过滤非壁纸/封禁条目。"""
    if not file_ids:
        return []
    valid: list[dict[str, Any]] = []
    for start in range(0, len(file_ids), batch_size):
        chunk = file_ids[start : start + batch_size]
        form: dict[str, str] = {"itemcount": str(len(chunk))}
        for idx, fid in enumerate(chunk):
            form[f"publishedfileids[{idx}]"] = str(fid)
        data = urllib.parse.urlencode(form).encode("utf-8")
        req = urllib.request.Request(
            "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/",
            data=data,
            headers={"User-Agent": UA_DESKTOP},
        )
        payload = json.loads(
            http_open(req, timeout=max(14.0, _RUNTIME_TIMEOUT), prefer_direct=False).decode("utf-8", "ignore")
        )
        for item in (payload.get("response") or {}).get("publishedfiledetails", []):
            if item.get("result") != 1:
                continue
            if int(item.get("consumer_app_id") or 0) != WALLPAPER_ENGINE_APPID:
                continue
            if int(item.get("banned") or 0) != 0:
                continue
            if not item.get("title"):
                continue
            valid.append(item)
    return valid


def fetch_steam_author_nickname(steamid: str) -> str:
    """免 Key 兜底查询 SteamID64 对应的作者昵称。"""
    if not steamid or not steamid.isdigit():
        return ""
    url = f"https://steamcommunity.com/profiles/{steamid}/?xml=1"
    try:
        xml_text = http_open(
            urllib.request.Request(url, headers={"User-Agent": UA_DESKTOP}),
            timeout=8.0,
            prefer_direct=False,
            retries=0,
        ).decode("utf-8", "ignore")
        m = re.search(r"<steamID><!\[CDATA\[(.*?)\]\]></steamID>", xml_text, re.S)
        return m.group(1).strip() if m else ""
    except Exception:
        return ""


def _load_cjk_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_path = _find_cjk_font_path()
    if font_path:
        try:
            return ImageFont.truetype(font_path, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def _steam_resized_thumb_url(url: str) -> str:
    """为 Steam UGC 图片附加官方 CDN 缩略图参数（体积减少 ~30 倍，大幅提速）。"""
    if not url or "steamusercontent.com" not in url or "?" in url:
        return url
    return url + "?imw=400&imh=225&ima=fit&impolicy=Letterbox&imcolor=%23000000&letterbox=false"


def _download_thumb(url: str) -> Image.Image | None:
    if not url:
        return None
    fast_url = _steam_resized_thumb_url(url)
    for target in (fast_url, url) if fast_url != url else (url,):
        try:
            raw = http_open(
                urllib.request.Request(target, headers={"User-Agent": UA_DESKTOP}),
                timeout=10.0,
                prefer_direct=False,
                retries=0,
            )
            with Image.open(io.BytesIO(raw)) as im:
                return im.convert("RGB")
        except Exception:
            continue
    return None


def _truncate_text(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else text[: max_chars - 1] + "…"


def render_contact_sheet(
    candidates: list[dict[str, Any]],
    out_path: Path,
    thumb_fetcher: Any = _download_thumb,
) -> None:
    """将候选壁纸封面拼成带醒目编号角标的 3 列视觉核验网格图。"""
    cols = 3
    rows = max(1, math.ceil(len(candidates) / cols))
    cell_w, cell_h = 420, 290
    thumb_w, thumb_h = 400, 225
    pad = 10

    canvas = Image.new("RGB", (cols * cell_w + pad, rows * cell_h + pad), (24, 26, 32))
    draw = ImageDraw.Draw(canvas)
    font_badge = _load_cjk_font(22)
    font_title = _load_cjk_font(15)
    font_meta = _load_cjk_font(13)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        thumbs = list(ex.map(lambda c: thumb_fetcher(c.get("preview_url", "")), candidates))

    for idx, (cand, thumb) in enumerate(zip(candidates, thumbs)):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * cell_w
        y0 = pad + r * cell_h

        draw.rectangle((x0, y0, x0 + cell_w - pad, y0 + cell_h - pad), fill=(36, 40, 48), outline=(65, 72, 86))

        tx0 = x0 + (cell_w - pad - thumb_w) // 2
        ty0 = y0 + 6
        draw.rectangle((tx0, ty0, tx0 + thumb_w, ty0 + thumb_h), fill=(15, 17, 22))
        if thumb is not None:
            im = thumb.copy()
            im.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            ox = tx0 + (thumb_w - im.width) // 2
            oy = ty0 + (thumb_h - im.height) // 2
            canvas.paste(im, (ox, oy))
        else:
            draw.text((tx0 + 120, ty0 + 100), "缩略图加载失败", fill=(180, 180, 180), font=font_title)

        badge = f"#{cand['index']}"
        draw.rectangle((tx0 + 4, ty0 + 4, tx0 + 58, ty0 + 36), fill=(255, 212, 59), outline=(20, 20, 20))
        draw.text((tx0 + 12, ty0 + 6), badge, fill=(18, 18, 18), font=font_badge)

        title_line = _truncate_text(cand.get("title", ""), 26)
        author = _truncate_text(cand.get("author_name") or cand.get("creator_steamid", ""), 14)
        subs = cand.get("lifetime_subscriptions", 0)
        subs_str = f"{subs/1000:.1f}k" if subs >= 1000 else str(subs)
        meta_line = f"作者: {author} | 订阅: {subs_str} | ID: {cand['publishedfileid']}"
        draw.text((tx0 + 4, ty0 + thumb_h + 6), title_line, fill=(242, 245, 250), font=font_title)
        draw.text((tx0 + 4, ty0 + thumb_h + 28), meta_line, fill=(165, 178, 198), font=font_meta)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=90)


def _compact_workshop_summary(full: dict[str, Any]) -> dict[str, Any]:
    return {
        "count": full.get("count", 0),
        "contact_sheet_path": full.get("contact_sheet_path", ""),
        "candidates_json_path": full.get("candidates_json_path", ""),
        "candidates": [
            {
                "index": c["index"],
                "publishedfileid": c["publishedfileid"],
                "title": c["title"],
                "author_name": c["author_name"],
                "lifetime_subscriptions": c["lifetime_subscriptions"],
                "tags": c["tags"],
                "workshop_url": c["workshop_url"],
            }
            for c in full.get("candidates", [])
        ],
    }


def run_workshop_search(
    queries: list[str],
    ids: list[str],
    sort: str,
    also_popular: bool,
    limit: int,
    out_dir: str | Path,
    tags: list[str] | None = None,
    from_reverse: str | Path | None = None,
) -> dict[str, Any]:
    """执行多词并发工坊搜索、作者解析并生成编号九宫格。"""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    merged_ids = [str(i).strip() for i in ids if str(i).strip().isdigit()]
    if from_reverse:
        rev_path = Path(from_reverse)
        if rev_path.exists():
            rev_data = json.loads(rev_path.read_text(encoding="utf-8"))
            for fid in rev_data.get("direct_workshop_ids") or []:
                s = str(fid).strip()
                if s.isdigit() and s not in merged_ids:
                    merged_ids.append(s)

    search_tasks: list[tuple[str, str]] = [(q, sort) for q in queries if q.strip()]
    if also_popular and queries:
        first_q = queries[0].strip()
        if first_q and sort != "mostpopular":
            search_tasks.append((first_q, "mostpopular"))

    author_cache: dict[str, str] = {}
    id_query_hits: dict[str, list[str]] = {}
    id_best_rank: dict[str, int] = {}
    explicit_ids = list(dict.fromkeys(merged_ids))
    ordered_pool: list[str] = list(explicit_ids)

    if search_tasks:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(search_tasks))) as ex:
            future_map = {
                ex.submit(browse_workshop_query, q, s, tags): (q, s) for q, s in search_tasks
            }
            for fut in concurrent.futures.as_completed(future_map):
                q, s = future_map[fut]
                label = f"{q}({s})"
                try:
                    found_ids, amap = fut.result()
                    author_cache.update(amap)
                    for rank, fid in enumerate(found_ids):
                        id_query_hits.setdefault(fid, [])
                        if label not in id_query_hits[fid]:
                            id_query_hits[fid].append(label)
                        if fid not in id_best_rank or rank < id_best_rank[fid]:
                            id_best_rank[fid] = rank
                        if fid not in ordered_pool:
                            ordered_pool.append(fid)
                except Exception:
                    continue

    fetch_ids = list(dict.fromkeys(explicit_ids + ordered_pool))[: max(24, limit)]
    details = fetch_published_file_details(fetch_ids)

    explicit_set = set(explicit_ids)

    def _rank_key(item: dict[str, Any]) -> tuple[int, float]:
        fid = str(item.get("publishedfileid", ""))
        if fid in explicit_set:
            return (1, float(len(explicit_ids) - explicit_ids.index(fid)))
        hits = len(id_query_hits.get(fid, []))
        best_r = id_best_rank.get(fid, 30)
        subs = int(item.get("lifetime_subscriptions") or item.get("subscriptions") or 0)
        score = hits * 3.0 + max(0.0, 20.0 - best_r) * 0.25 + math.log10(subs + 1) * 0.8
        return (0, score)

    details.sort(key=_rank_key, reverse=True)
    top_items = details[:limit]

    missing_creators = list(
        dict.fromkeys(
            str(it.get("creator", ""))
            for it in top_items
            if str(it.get("creator", "")) and str(it.get("creator", "")) not in author_cache
        )
    )
    if missing_creators:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            fetched_names = list(ex.map(fetch_steam_author_nickname, missing_creators))
            for sid, name in zip(missing_creators, fetched_names):
                if name:
                    author_cache[sid] = name

    candidates: list[dict[str, Any]] = []
    for idx, it in enumerate(top_items, start=1):
        fid = str(it.get("publishedfileid", ""))
        creator = str(it.get("creator", ""))
        item_tags = [t.get("tag", "") for t in (it.get("tags") or []) if isinstance(t, dict) and t.get("tag")]
        file_size = int(it.get("file_size") or 0)
        candidates.append(
            {
                "index": idx,
                "publishedfileid": fid,
                "title": it.get("title", ""),
                "author_name": author_cache.get(creator, "") or creator,
                "creator_steamid": creator,
                "author_profile_url": f"https://steamcommunity.com/profiles/{creator}" if creator else "",
                "workshop_url": f"https://steamcommunity.com/sharedfiles/filedetails/?id={fid}",
                "steam_client_url": f"steam://url/CommunityFilePage/{fid}",
                "preview_url": it.get("preview_url", ""),
                "subscriptions": int(it.get("subscriptions") or 0),
                "lifetime_subscriptions": int(it.get("lifetime_subscriptions") or 0),
                "favorited": int(it.get("favorited") or 0),
                "file_size_mb": round(file_size / (1024 * 1024), 2) if file_size else 0.0,
                "description_snippet": _clean_bbcode(str(it.get("description") or "")),
                "tags": item_tags,
                "matched_queries": id_query_hits.get(fid, ["explicit_id"] if fid in explicit_set else []),
            }
        )

    contact_sheet_path = out_path / "contact_sheet.jpg"
    candidates_json_path = out_path / "candidates.json"
    if candidates:
        render_contact_sheet(candidates, contact_sheet_path)

    result = {
        "queries": queries,
        "explicit_ids": explicit_ids,
        "count": len(candidates),
        "contact_sheet_path": str(contact_sheet_path) if candidates else "",
        "candidates_json_path": str(candidates_json_path),
        "candidates": candidates,
    }
    candidates_json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


# =============================================================================
# CLI 入口
# =============================================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Wallpaper Engine 截图识壁纸零配置辅助工具")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--proxy", default=None, help="显式 HTTP/HTTPS 代理地址，如 http://127.0.0.1:7890（也可通过环境变量 WE_FINDER_PROXY 设置）")
    parser.add_argument("--timeout", type=float, default=12.0, help="单次网络请求超时时间（秒，默认 12）")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="检测 Python/Pillow/字体/代理与各大识图及工坊通道连通性")

    p_rect = sub.add_parser("rectify", help="屏幕区域透视拉正、EXIF 纠偏与去干扰净图")
    p_rect.add_argument("--input", required=True, help="原始截图路径")
    p_rect.add_argument("--output", required=True, help="拉正原貌图输出路径")
    p_rect.add_argument("--clean-output", default=None, help="去干扰增强图输出路径")
    p_rect.add_argument("--quad", default=None, help="屏幕四角坐标 x1,y1,x2,y2,x3,y3,x4,y4 (TL,TR,BR,BL，乱序自动修正)")
    p_rect.add_argument("--bbox", default=None, help="矩形裁剪框 x1,y1,x2,y2")
    p_rect.add_argument("--trim-bottom", type=float, default=0.0, help="裁掉底部任务栏/Dock 比例（0.0~0.39，如 0.06）")
    p_rect.add_argument("--inpaint-center-play", action="store_true", help="压制屏幕中心白色播放图标")
    p_rect.add_argument(
        "--inpaint-point",
        action="append",
        default=None,
        help="指定需压制的播放键/水印坐标 x,y（可重复传多次或分号分隔，支持 0~1 比例或像素）",
    )
    p_rect.add_argument("--inpaint-radius", type=float, default=0.075, help="压制圆盘相对短边比例（默认 0.075）")
    p_rect.add_argument("--auto-color", action="store_true", help="轻度拉伸暗部对比度与色偏")

    p_rev = sub.add_parser("reverse", help="多路免密钥并发反向识图（支持本地图与远程 URL 二跳）")
    src_group = p_rev.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--image", default=None, help="待搜图的本地净图路径")
    src_group.add_argument("--url", default=None, help="待二跳反搜的远程清晰原图 URL（自动附带防盗链 Referer）")
    p_rev.add_argument("--save-downloaded", default=None, help="使用 --url 时顺便把下载的原图保存到本地路径")
    p_rev.add_argument("--engines", default=",".join(ALL_REVERSE_ENGINES), help="启用的识图引擎，逗号分隔（默认全开: saucenao,tracemoe,yandex,baidu）")
    p_rev.add_argument("--saucenao-api-key", default=None, help="可选 SauceNAO 官方 API Key（也可通过环境变量 SAUCENAO_API_KEY 传入）")
    p_rev.add_argument("--json-out", default=None, help="完整结果 JSON 保存路径")
    p_rev.add_argument("--compact", action="store_true", help="stdout 输出精简摘要（完整明细仍写入 --json-out）")

    p_ws = sub.add_parser("workshop", help="Steam 创意工坊多词搜索与编号九宫格生成")
    p_ws.add_argument("--queries", nargs="*", default=[], help="一个或多个搜索词")
    p_ws.add_argument("--ids", nargs="*", default=[], help="显式置顶核验的创意工坊 ID")
    p_ws.add_argument("--from-reverse", default=None, help="自动读入 reverse.json 中的 direct_workshop_ids 置顶核验")
    p_ws.add_argument("--tags", nargs="*", default=[], help="可选工坊标签筛选，如 Anime Scene")
    p_ws.add_argument(
        "--sort",
        default="textsearch",
        choices=["textsearch", "trend", "mostpopular", "toprated"],
        help="工坊排序方式",
    )
    p_ws.add_argument("--also-popular", action="store_true", help="对首个关键词额外执行一次热门排序")
    p_ws.add_argument("--limit", type=int, default=12, help="返回与拼图的最大候选数")
    p_ws.add_argument("--out-dir", required=True, help="输出目录（保存 contact_sheet.jpg 与 candidates.json）")
    p_ws.add_argument("--compact", action="store_true", help="stdout 输出精简摘要（完整明细仍写入 candidates.json）")

    return parser


def main(argv: list[str] | None = None) -> int:
    global _RUNTIME_PROXY, _RUNTIME_TIMEOUT
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.proxy:
        _RUNTIME_PROXY = args.proxy
    _RUNTIME_TIMEOUT = max(2.0, float(args.timeout))

    if args.command == "doctor":
        res = run_doctor()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "rectify":
        res = rectify_image(
            input_path=args.input,
            output_path=args.output,
            clean_output_path=args.clean_output,
            quad=args.quad,
            bbox=args.bbox,
            trim_bottom=args.trim_bottom,
            inpaint_center_play=args.inpaint_center_play,
            inpaint_point=args.inpaint_point,
            inpaint_radius=args.inpaint_radius,
            auto_color=args.auto_color,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "reverse":
        eng_list = [x.strip() for x in args.engines.split(",") if x.strip()]
        res = run_reverse_search(
            image_path=args.image,
            image_url=args.url,
            save_downloaded=args.save_downloaded,
            engines=eng_list,
            saucenao_api_key=args.saucenao_api_key,
            json_out=args.json_out,
        )
        out_obj = _compact_reverse_summary(res) if args.compact else res
        print(json.dumps(out_obj, ensure_ascii=False, indent=2))
        return 0

    if args.command == "workshop":
        if not args.queries and not args.ids and not args.from_reverse:
            parser.error("workshop 子命令至少需要提供 --queries、--ids 或 --from-reverse 之一")
        res = run_workshop_search(
            queries=args.queries,
            ids=args.ids,
            sort=args.sort,
            also_popular=args.also_popular,
            limit=args.limit,
            out_dir=args.out_dir,
            tags=args.tags,
            from_reverse=args.from_reverse,
        )
        out_obj = _compact_workshop_summary(res) if args.compact else res
        print(json.dumps(out_obj, ensure_ascii=False, indent=2))
        return 0

    parser.error(f"未知子命令: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
