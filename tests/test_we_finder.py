#!/usr/bin/env python3
"""we_finder.py 离线单元测试与可选在线冒烟测试。

默认仅运行零网络依赖的离线单元测试（适配 GitHub Actions CI）：
    python tests/test_we_finder.py

如需同时运行 Steam 创意工坊真实在线接口冒烟测试：
    WE_RUN_LIVE_TESTS=1 python tests/test_we_finder.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import we_finder  # noqa: E402


class TestParsingAndUtils(unittest.TestCase):
    def test_extract_workshop_ids_variants(self) -> None:
        sample = (
            "https://steamcommunity.com/sharedfiles/filedetails/?id=3549275332 "
            "https://steamcommunity.com/sharedfiles/filedetails/?l=polish&id=3387459159&utm_medium=organic "
            "https://steamcommunity.com/workshop/filedetails/?searchtext=a&id=3597509632 "
            "encoded=filedetails%2F%3Fl%3Dschinese%26id%3D2030591120 "
            "steam://url/CommunityFilePage/2673622958 "
            "dup=filedetails/?id=3549275332"
        )
        ids = we_finder.extract_workshop_ids_from_text(sample)
        self.assertEqual(
            ids,
            ["3549275332", "3387459159", "3597509632", "2030591120", "2673622958"],
        )

    def test_order_quad_points_auto_fix(self) -> None:
        valid = [(10.0, 20.0), (210.0, 15.0), (220.0, 140.0), (15.0, 150.0)]
        out_valid, reordered_valid = we_finder.order_quad_points(valid)
        self.assertFalse(reordered_valid)
        self.assertEqual(out_valid, valid)

        # 刻意打乱顺序（TL, BL, TR, BR）应自动修正为 TL→TR→BR→BL
        scrambled = [(10.0, 20.0), (15.0, 150.0), (210.0, 15.0), (220.0, 140.0)]
        out_fixed, reordered_fixed = we_finder.order_quad_points(scrambled)
        self.assertTrue(reordered_fixed)
        self.assertEqual(out_fixed, valid)

    def test_parse_workshop_browse_html_ssr_and_plain(self) -> None:
        fake_html = (
            '<a href="https://steamcommunity.com/sharedfiles/filedetails/?l=schinese&id=3549275332">x</a>'
            r'{\"publishedfileid\":\"3597509632\",\"steamid\":\"76561199447513308\",\"persona_name\":\"\u6728\u4ee3\"}'
            '{"publishedfileid":"3387459159","steamid":"76561199232197207","persona_name":"Ilam"}'
        )
        ids, authors = we_finder.parse_workshop_browse_html(fake_html)
        self.assertEqual(ids, ["3549275332", "3597509632", "3387459159"])
        self.assertEqual(authors["76561199447513308"], "木代")
        self.assertEqual(authors["76561199232197207"], "Ilam")

    def test_parse_saucenao_and_yandex_html(self) -> None:
        sn_html = (
            '<table><tr><td class="resulttablecontent">'
            '<div class="resultsimilarityinfo">89.45%</div>'
            '<td class="resultcontent"><div class="resulttitle">Rainy Day</div>'
            '<a href="https://www.pixiv.net/artworks/123456">pixiv</a></td>'
            "</tr></table>"
        )
        sn_res = we_finder.parse_saucenao_html(sn_html)
        self.assertEqual(len(sn_res), 1)
        self.assertTrue(sn_res[0]["high_confidence"])
        self.assertEqual(sn_res[0]["title"], "Rainy Day")

        yx_html = (
            '<li class="CbirSites-Item">'
            '<div class="CbirSites-ItemTitle"><a href="https://steamcommunity.com/sharedfiles/filedetails/?l=polish&amp;id=3387459159">Warsztat Steam::Twilight</a></div>'
            '<a class="CbirSites-ItemDomain">steamcommunity.com</a>'
            '</li><span class="CbirTags-Tag">Anime</span>'
        )
        captcha, sites, tags = we_finder.parse_yandex_sites_html(yx_html)
        self.assertFalse(captcha)
        self.assertEqual(len(sites), 1)
        self.assertIn("id=3387459159", sites[0]["url"])
        self.assertEqual(tags, ["Anime"])

        captcha_flag, _, _ = we_finder.parse_yandex_sites_html("<div>CheckboxCaptcha</div>")
        self.assertTrue(captcha_flag)

    def test_steam_resized_thumb_url_and_bbcode_clean(self) -> None:
        base = "https://images.steamusercontent.com/ugc/123/ABC/"
        resized = we_finder._steam_resized_thumb_url(base)
        self.assertIn("?imw=400&imh=225", resized)
        self.assertEqual(we_finder._steam_resized_thumb_url("https://example.com/a.jpg"), "https://example.com/a.jpg")
        self.assertEqual(we_finder._clean_bbcode("[h1]Title[/h1]   by [url=x]Artist[/url]"), "Title by Artist")


class TestRectifyAndContactSheet(unittest.TestCase):
    def test_perspective_warp_play_inpaint_and_trim_bottom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_img = tmp_dir / "raw.jpg"
            out_img = tmp_dir / "rect.jpg"
            clean_img = tmp_dir / "rect_clean.jpg"

            canvas = Image.new("RGB", (600, 400), (20, 20, 20))
            draw = ImageDraw.Draw(canvas)
            quad_pts = [(120, 60), (480, 80), (500, 320), (100, 340)]
            draw.polygon(quad_pts, fill=(30, 110, 210))
            draw.polygon([(285, 180), (285, 220), (325, 200)], fill=(255, 255, 255))
            canvas.save(src_img, format="JPEG", quality=95)

            # 刻意传入乱序四角测试自动排序容错 + 底部裁剪 + 播放键压制
            res = we_finder.rectify_image(
                input_path=src_img,
                output_path=out_img,
                clean_output_path=clean_img,
                quad="120,60,100,340,480,80,500,320",
                trim_bottom=0.05,
                inpaint_center_play=True,
                auto_color=False,
            )
            self.assertEqual(res["mode"], "perspective_quad")
            self.assertTrue(res["quad_reordered"])
            self.assertTrue(out_img.exists())
            self.assertTrue(clean_img.exists())

            with Image.open(out_img) as rect, Image.open(clean_img) as clean:
                w, h = rect.size
                self.assertGreater(w, 200)
                self.assertGreater(h, 150)

                for x, y in [(15, 15), (w - 15, 15), (w - 15, h - 15), (15, h - 15)]:
                    r, g, b = rect.getpixel((x, y))
                    self.assertGreater(b, r + 80, f"角点 ({x},{y}) 未正确拉正为蓝色: {(r, g, b)}")

                raw_max_r = max(
                    rect.getpixel((x, y))[0]
                    for x in range(w // 2 - 12, w // 2 + 13, 3)
                    for y in range(h // 2 - 12, h // 2 + 13, 3)
                )
                clean_max_r = max(
                    clean.getpixel((x, y))[0]
                    for x in range(w // 2 - 10, w // 2 + 11, 3)
                    for y in range(h // 2 - 10, h // 2 + 11, 3)
                )
                self.assertGreater(raw_max_r, 180)
                self.assertLess(clean_max_r, 110, f"中心播放键未被有效压制: {clean_max_r}")

    def test_exif_orientation_auto_transpose(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_img = tmp_dir / "rotated.jpg"
            out_img = tmp_dir / "out.jpg"

            im = Image.new("RGB", (300, 150), (40, 80, 160))
            exif = im.getexif()
            exif[274] = 6  # EXIF Orientation = Rotate 90 CW (显示时应为 150x300)
            im.save(src_img, format="JPEG", exif=exif.tobytes())

            res = we_finder.rectify_image(input_path=src_img, output_path=out_img)
            self.assertEqual(res["input_size"], [150, 300])
            self.assertEqual(res["output_size"], [150, 300])

    def test_render_contact_sheet_offline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sheet_path = Path(tmp) / "contact_sheet.jpg"
            candidates = [
                {
                    "index": 1,
                    "publishedfileid": "3597509632",
                    "title": "Bukeyi32优化版",
                    "author_name": "bukeyi32",
                    "creator_steamid": "76561199447513308",
                    "lifetime_subscriptions": 133908,
                    "preview_url": "mock://1",
                },
                {
                    "index": 2,
                    "publishedfileid": "3387459159",
                    "title": "Twilight",
                    "author_name": "Ilam",
                    "creator_steamid": "76561199232197207",
                    "lifetime_subscriptions": 15034,
                    "preview_url": "mock://2",
                },
            ]
            mock_img = Image.new("RGB", (320, 180), (90, 130, 190))
            we_finder.render_contact_sheet(candidates, sheet_path, thumb_fetcher=lambda _u: mock_img)
            self.assertTrue(sheet_path.exists())
            with Image.open(sheet_path) as sheet:
                self.assertEqual(sheet.size, (3 * 420 + 10, 290 + 10))


@unittest.skipUnless(
    os.environ.get("WE_RUN_LIVE_TESTS") == "1",
    "在线冒烟测试默认跳过（设置 WE_RUN_LIVE_TESTS=1 启用）",
)
class TestLiveIntegration(unittest.TestCase):
    def test_workshop_search_and_contact_sheet_live(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "ws_out"
            res = we_finder.run_workshop_search(
                queries=["Raining Umbrella"],
                ids=["3597509632"],
                sort="textsearch",
                also_popular=False,
                limit=3,
                out_dir=out_dir,
            )
            self.assertGreaterEqual(res["count"], 1, "Steam 创意工坊搜索未返回候选")
            first = res["candidates"][0]
            self.assertEqual(first["publishedfileid"], "3597509632")
            self.assertEqual(first["title"], "Bukeyi32优化版")
            self.assertEqual(first["author_name"], "bukeyi32")
            self.assertTrue(first["preview_url"].startswith("http"))

            sheet_path = Path(res["contact_sheet_path"])
            self.assertTrue(sheet_path.exists())
            with Image.open(sheet_path) as sheet_im:
                self.assertGreater(sheet_im.width, 400)
                self.assertGreater(sheet_im.height, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
