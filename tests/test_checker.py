import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
CONFIG = json.loads((BASE / "example/config.json").read_text(encoding="utf-8"))
SOURCE = BASE / "example/site"
ZH = (SOURCE / "index.html").read_text(encoding="utf-8")
EN = (SOURCE / "en/index.html").read_text(encoding="utf-8")

class CLI(unittest.TestCase):
    def run_cli(self, zh=ZH, en=EN, config=None, strict=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "site/en").mkdir(parents=True)
            if zh is not None:
                (root / "site/index.html").write_text(zh, encoding="utf-8")
            if en is not None:
                (root / "site/en/index.html").write_text(en, encoding="utf-8")
            (root / "config.json").write_text(json.dumps(config or CONFIG), encoding="utf-8")
            cmd = [sys.executable, str(BASE / "check_i18n.py"), str(root / "site"), "--config", str(root / "config.json")]
            return subprocess.run(cmd + (["--strict"] if strict else []), text=True, capture_output=True)

    def test_good_fixture(self):
        self.assertEqual(self.run_cli(strict=True).returncode, 0)
    def test_missing_return_alternate(self):
        out = self.run_cli(en=EN.replace('<link rel="alternate" hreflang="zh-Hant-TW" href="/">',''))
        self.assertEqual(out.returncode, 1)
        self.assertIn("hreflang=zh-hant-tw", out.stdout)
    def test_wrong_canonical(self):
        out = self.run_cli(en=EN.replace('rel="canonical" href="/en/"','rel="canonical" href="/"'))
        self.assertEqual(out.returncode, 1)
        self.assertIn("canonical", out.stdout)
    def test_wrong_html_lang(self):
        self.assertEqual(self.run_cli(en=EN.replace('lang="en"','lang="fr"',1)).returncode, 1)
    def test_external_and_missing_alternate(self):
        for target in ("https://elsewhere.test/en/", "/missing/"):
            out = self.run_cli(zh=ZH.replace('hreflang="en" href="/en/"',f'hreflang="en" href="{target}"'))
            self.assertEqual(out.returncode, 1)
            self.assertIn("未指向本站有效頁面", out.stdout)
    def test_duplicate_alternate(self):
        out = self.run_cli(en=EN.replace("</head>",'<link rel="alternate" hreflang="en" href="/en/"></head>'))
        self.assertEqual(out.returncode, 1)
        self.assertIn("重複", out.stdout)
    def test_cjk_warning_and_strict(self):
        en = EN.replace("</body>", '<img alt="沒翻譯"><div>混入中文</div></body>')
        out = self.run_cli(en=en)
        self.assertEqual(out.returncode, 0)
        self.assertIn("2 個警告", out.stdout)
        self.assertEqual(self.run_cli(en=en, strict=True).returncode, 1)
    def test_hidden_explicit_language_and_inline_script(self):
        en = EN.replace("</body>", '<div hidden>預設隱藏</div><div lang="ja">漢字</div><script>const text="資料";</script></body>')
        self.assertEqual(self.run_cli(en=en, strict=True).returncode, 0)
    def test_missing_primary_page(self):
        out = self.run_cli(zh=None)
        self.assertEqual(out.returncode, 1)
        self.assertIn("找不到主語言對應頁", out.stdout)
    def test_intentional_single_language_page(self):
        self.assertEqual(self.run_cli(zh=ZH.replace(ZH[ZH.index('<link rel="alternate"'):ZH.index("</head>")],""),en=None).returncode, 0)
    def test_optional_canonical_override(self):
        config = dict(CONFIG, canonical_overrides={"/en/": "/"})
        en = EN.replace('rel="canonical" href="/en/"','rel="canonical" href="/"')
        self.assertEqual(self.run_cli(en=en, config=config).returncode, 0)
    def test_prefix_configurable(self):
        config = dict(CONFIG, secondary={"lang":"en","prefix":"/english/"})
        out = self.run_cli(config=config)
        self.assertEqual(out.returncode, 1)
        self.assertIn("html lang", out.stdout)
    def test_empty_directory_and_invalid_origin(self):
        self.assertEqual(self.run_cli(zh=None,en=None).returncode, 2)
        self.assertEqual(self.run_cli(config=dict(CONFIG, origin="https://example.test/path")).returncode, 2)

class OriginalArticle(unittest.TestCase):
    def run_article(self, alt=False, wrong=False, body="", mode=True, title=True, original=True, og_wrong=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for path in ("site/blog/story", "site/en/blog/story"):
                (root / path).mkdir(parents=True)
            if original:
                (root / "site/blog/story/index.html").write_text(
                    '<html lang="zh-Hant-TW"><head><link rel="canonical" href="/blog/story/"></head><body>中文文章</body></html>',
                    encoding="utf-8")
            target = "/en/blog/story/" if wrong else "/blog/story/"
            og = "/en/blog/story/" if og_wrong else target
            label = "中文標題" if title else "Title"
            extra = '<link rel="alternate" hreflang="en" href="/en/blog/story/">' if alt else ""
            (root / "site/en/blog/story/index.html").write_text(
                f'<html lang="en"><head><title>{label}</title><link rel="canonical" href="{target}"><meta property="og:url" content="{og}">{extra}</head><body>{body}</body></html>',
                encoding="utf-8")
            cfg = dict(CONFIG, original_article_paths=["/blog/story/"]) if mode else CONFIG
            (root / "config.json").write_text(json.dumps(cfg),encoding="utf-8")
            return subprocess.run([sys.executable,str(BASE / "check_i18n.py"),str(root / "site"),
                                   "--config",str(root / "config.json"),"--strict"],text=True,capture_output=True)
    def test_original_article_passes(self):
        self.assertEqual(self.run_article().returncode, 0)
    def test_mode_is_opt_in(self):
        out = self.run_article(mode=False)
        self.assertEqual(out.returncode, 1)
        self.assertIn("canonical", out.stdout)
    def test_wrong_canonical_or_og_rejected(self):
        self.assertIn("canonical", self.run_article(wrong=True).stdout)
        self.assertIn("og:url", self.run_article(og_wrong=True).stdout)
    def test_hreflang_rejected(self):
        self.assertIn("原文文章模式不得有 hreflang", self.run_article(alt=True).stdout)
    def test_body_chinese_not_exempt(self):
        out = self.run_article(body="<p>仍須檢查內文</p>")
        self.assertEqual(out.returncode, 1)
        self.assertIn("仍須檢查內文", out.stdout)
    def test_missing_original_rejected(self):
        self.assertEqual(self.run_article(original=False).returncode, 2)

if __name__ == "__main__":
    unittest.main()

