import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI = Path(__file__).resolve().parents[1] / "check_i18n.py"
LOCALES = [
    {"prefix": "/zh-tw/", "html_lang": "zh-Hant-TW", "hreflang": "zh-Hant"},
    {"prefix": "/en/", "html_lang": "en", "hreflang": "en", "flag_unmarked_cjk": True},
    {"prefix": "/ja/", "html_lang": "ja", "hreflang": "ja"},
]

class Multilingual(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = {"origin": "https://example.test", "locales": copy.deepcopy(LOCALES),
                    "x_default": "/", "language_chooser": "en", "exclude": ["/get/"]}
        self.generate()

    def generate(self):
        for path, lang in [("/", "en")] + [(s["prefix"], s["html_lang"]) for s in self.cfg["locales"]]:
            file = self.file(path)
            file.parent.mkdir(parents=True, exist_ok=True)
            links = "".join(f'<link rel="alternate" hreflang="{s["hreflang"]}" href="{s["prefix"]}">'
                            for s in self.cfg["locales"])
            default = self.cfg["x_default"]
            default_path = next((s["prefix"] for s in self.cfg["locales"] if s["hreflang"] == default), default)
            if default_path:
                links += f'<link rel="alternate" hreflang="x-default" href="{default_path}">'
            file.write_text(f'<html lang="{lang}"><head><link rel="canonical" href="{path}">'
                            f'{links}</head><body><span lang="ja">日本語</span></body></html>',
                            encoding="utf-8")
        self.file("/get/").parent.mkdir(exist_ok=True)
        self.file("/get/").touch()

    def file(self, path):
        return self.root / path.strip("/") / "index.html"

    def replace(self, path, before, after):
        f = self.file(path)
        old = f.read_text(encoding="utf-8")
        self.assertIn(before, old)
        f.write_text(old.replace(before, after), encoding="utf-8")

    def run_cli(self, *flags):
        config = self.root / "config.json"
        config.write_text(json.dumps(self.cfg), encoding="utf-8")
        return subprocess.run([sys.executable, "-B", str(CLI), str(self.root), "--config", str(config), *flags],
                              capture_output=True, text=True, encoding="utf-8")

    def bad(self, fragment):
        out = self.run_cli("--strict")
        self.assertEqual(out.returncode, 1, out)
        self.assertIn(fragment, out.stdout)

    def test_exact_differing_locale_codes(self):
        out = self.run_cli("--strict")
        self.assertEqual(out.returncode, 0, out)
        self.assertIn("4 頁", out.stdout)

    def test_missing_translation(self):
        self.file("/ja/").unlink()
        self.bad("找不到語系頁 /ja/")

    def test_wrong_alternate_on_one_peer(self):
        self.replace("/en/", 'hreflang="ja" href="/ja/"', 'hreflang="ja" href="/zh-tw/"')
        self.bad("/en/ hreflang=ja")

    def test_duplicate_and_wrong_default(self):
        tag = '<link rel="alternate" hreflang="x-default" href="/">'
        self.replace("/zh-tw/", tag, tag + tag.replace('href="/"', 'href="/en/"'))
        self.bad("/zh-tw/ hreflang=x-default")

    def test_unique_canonical_and_document_locale(self):
        self.replace("/zh-tw/", 'lang="zh-Hant-TW"', 'lang="zh-Hant"')
        self.replace("/ja/", 'rel="canonical" href="/ja/"', 'rel="canonical" href="/en/"')
        self.bad("/zh-tw/ html lang")
        self.bad("/ja/ canonical")

    def test_per_locale_script_warning(self):
        self.replace("/en/", '<span lang="ja">', '<span>')
        self.replace("/ja/", '<span lang="ja">', '<span>')
        self.bad("/en/ 文字")
        self.assertNotIn("/ja/ 文字", self.run_cli("--strict").stdout)

    def test_fixed_default_locale(self):
        self.cfg["x_default"] = "en"
        self.generate()
        out = self.run_cli("--strict")
        self.assertEqual(out.returncode, 0, out)

    def test_invalid_duplicate_configuration(self):
        self.cfg["locales"][2]["hreflang"] = "EN"
        self.assertEqual(self.run_cli().returncode, 2)

    def test_unconfigured_page(self):
        self.cfg["exclude"] = []
        self.assertIn("/get/", self.run_cli().stderr)

    def test_additional_page_requires_a_full_locale_group(self):
        f = self.file("/en/help/")
        f.parent.mkdir()
        f.write_text(self.file("/en/").read_text(encoding="utf-8"), encoding="utf-8")
        self.bad("找不到語系頁 /ja/help/")
