#!/usr/bin/env python3
"""Offline checks for generated multilingual HTML sites (Python 3.10+)."""
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

CJK = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u3400-\u9fff\uac00-\ud7af\U00020000-\U0002FA1F]")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
SKIP = {"script", "style", "template"}

def route(url):
    p = unquote(urlsplit(url).path)
    if p.endswith("/index.html"):
        return p[:-10]
    return p if p.endswith("/") or Path(p).suffix else p + "/"

class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.lang, self.canonical, self.og, self.alternates = "", [], None, {}
        self.stack, self.cjk = [], []
        self.feed(html)
        self.close()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "html":
            self.lang = a.get("lang", "")
        if tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel:
                self.canonical.append(a.get("href", ""))
            if "alternate" in rel and "hreflang" in a:
                self.alternates.setdefault(a["hreflang"].lower(), []).append(a.get("href", ""))
        if tag == "meta" and a.get("property", "").lower() == "og:url":
            self.og = a.get("content", "")
        if tag not in VOID:
            self.stack.append((tag, "" if tag == "html" else a.get("lang", ""), "hidden" in a))
        lang = a.get("lang") if tag != "html" else None
        for k in ("alt", "title", "aria-label"):
            if k in a and "hidden" not in a:
                self.capture(a[k], k, lang)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def capture(self, text, label, local_lang=None):
        if any(tag in SKIP or hidden for tag, _, hidden in self.stack):
            return
        lang = local_lang or next((lng for _, lng, _ in reversed(self.stack) if lng), "")
        if lang.lower().split("-")[0] in {"zh","ja","ko"}:
            return
        if CJK.search(text):
            self.cjk.append((label, " ".join(text.split())[:60],
                             label == "文字" and any(tag == "head" for tag, _, _ in self.stack)
                             and any(tag == "title" for tag, _, _ in self.stack)))

    def handle_data(self, data):
        self.capture(data, "文字")

def check(root, cfg):
    origin = cfg["origin"].rstrip("/")
    allowed = urlsplit(origin)
    if allowed.scheme not in {"http", "https"} or not allowed.netloc or allowed.path or allowed.query or allowed.fragment:
        raise ValueError("origin 必須是完整的網站來源，例如 https://example.test")
    if not root.is_dir():
        raise ValueError("找不到 HTML 輸出資料夾")
    pages = {}
    for f in sorted(root.rglob("*.html")):
        if f.is_symlink():
            continue
        key = route("/" + f.relative_to(root).as_posix())
        if key in pages:
            raise ValueError(f"兩份 HTML 對應同一路徑：{key}")
        pages[key] = Page(f.read_text(encoding="utf-8-sig"))
    if not pages:
        raise ValueError("輸出資料夾沒有 HTML")
    excluded = {route(p) for p in cfg.get("exclude", ["/404.html"])}
    if "locales" in cfg:
        if "primary" in cfg or "secondary" in cfg:
            raise ValueError("locales 不可與 primary/secondary 混用")
        return check_locales(pages, excluded, cfg, origin, allowed)
    primary, secondary = cfg["primary"], cfg["secondary"]
    prefix = secondary["prefix"].rstrip("/") + "/"
    if not prefix.startswith("/") or prefix == "/" or "?" in prefix or "#" in prefix:
        raise ValueError("secondary.prefix 必須是非根目錄網址，例如 /en/")
    if primary["lang"].lower() == secondary["lang"].lower():
        raise ValueError("兩種語言不可相同")
    overrides = {route(p): route(q) for p, q in cfg.get("canonical_overrides", {}).items()}
    original_paths = cfg.get("original_article_paths", [])
    if not isinstance(original_paths, list):
        raise ValueError("original_article_paths 必須是主語言文章路徑的陣列")
    originals = set()
    for path in original_paths:
        if (not isinstance(path, str) or not path.startswith("/") or path.startswith("//")
                or path.startswith(prefix) or path == "/" or "?" in path or "#" in path):
            raise ValueError(f"請指定單篇主語言文章路徑：{path}")
        normalized = route(path)
        if normalized not in pages or normalized in excluded:
            raise ValueError(f"找不到指定的主語言文章：{normalized}")
        originals.add(normalized)
    errors, warnings = [], []
    def resolve(value, path):
        if not value:
            return None
        u = urlsplit(urljoin(origin + path, value.strip()))
        if (u.scheme, u.netloc) != (allowed.scheme, allowed.netloc) or u.query or u.fragment:
            return None
        return route(u.path)
    for p, page in pages.items():
        if p in excluded:
            continue
        en = p.startswith(prefix)
        lang = (secondary if en else primary)["lang"].lower()
        peer = ("/" + p[len(prefix):]) if en else (prefix + p.lstrip("/"))
        peer = route(peer)
        use_original = (peer if en else p) in originals
        expected = (peer if en else p) if use_original else overrides.get(p, p)
        report = lambda msg: errors.append(f"{p} {msg}")
        if page.lang.lower() != lang:
            report(f'html lang 應為 {lang}，實際為 {page.lang or "(空白)"}')
        if len(page.canonical) != 1 or resolve(page.canonical[0], p) != expected or expected not in pages:
            report(f"canonical 必須唯一且指向 {expected}")
        if page.og is not None and resolve(page.og, p) != expected:
            report("og:url 與預期 canonical 不一致")
        if en and cfg.get("flag_unmarked_cjk", True):
            for label, fragment, in_document_title in sorted(set(page.cjk)):
                if use_original and in_document_title:
                    continue
                warnings.append(f"{p} {label} 有未標語言的中日韓文字：{fragment}")
        if use_original:
            if page.alternates:
                report("原文文章模式不得有 hreflang")
            if en and peer not in pages:
                report(f"找不到主語言原文 {peer}")
        elif peer in pages and peer not in excluded:
            pair = {primary["lang"].lower(): peer if en else p,
                    secondary["lang"].lower(): p if en else peer}
            if cfg.get("require_x_default"):
                pair["x-default"] = peer if en else p
            for code, target in pair.items():
                links = page.alternates.get(code, [])
                if len(links) != 1 or resolve(links[0], p) != target:
                    report(f"hreflang={code} 必須唯一且指向 {target}")
        elif en:
            report(f"找不到主語言對應頁 {peer}")
        for code, links in page.alternates.items():
            if len(links) > 1:
                report(f"hreflang={code} 重複")
            for link in links:
                target = resolve(link, p)
                if target not in pages or target in excluded:
                    report(f"hreflang={code} 未指向本站有效頁面：{link or '(空白)'}")
    count = len([p for p in pages if p not in excluded])
    if not count:
        raise ValueError("所有 HTML 頁面均被排除")
    return count, errors, warnings

def check_locales(pages, excluded, cfg, origin, allowed):
    """Explicit URL prefixes, document languages and search locale codes."""
    locales = cfg["locales"]
    if not isinstance(locales, list) or len(locales) < 2:
        raise ValueError("locales 至少要有兩種語言")
    prefixes, codes = set(), set()
    specs = []
    for spec in locales:
        prefix = spec["prefix"]
        lang = spec["html_lang"]
        code = spec["hreflang"].lower()
        if not re.fullmatch(r"/(?:[a-z0-9-]+/)?", prefix):
            raise ValueError(f"無效的語系前綴：{prefix}")
        if not all(re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", v)
                   for v in (lang, code)) or code == "x-default":
            raise ValueError(f"無效的語言標籤：{lang} / {code}")
        if prefix in prefixes or code in codes:
            raise ValueError("語系前綴和 hreflang 不得重複")
        prefixes.add(prefix)
        codes.add(code)
        specs.append((prefix, lang.lower(), code, spec.get("flag_unmarked_cjk", False)))
    specs.sort(key=lambda x: -len(x[0]))
    default = cfg.get("x_default")
    if default is not None and default not in codes and default != "/":
        raise ValueError("x_default 必須為 / 或設定中的 hreflang")
    chooser = cfg.get("language_chooser")
    if chooser is not None and (not isinstance(chooser, str) or not chooser or "/" in prefixes):
        raise ValueError("language_chooser 須為根頁的 html lang，且不能與根語系共存")
    if chooser is not None and ("/" not in pages or "/" in excluded):
        raise ValueError("缺少語言選擇頁 /")
    if default == "/" and ("/" not in pages or "/" in excluded):
        raise ValueError("x_default 指定了不存在的根頁 /")
    active = {path: page for path, page in pages.items() if path not in excluded}
    groups = {}
    for path, page in active.items():
        if path == "/" and chooser is not None:
            continue
        match = next((s for s in specs if path.startswith(s[0])), None)
        if match is None:
            raise ValueError(f"未設定頁面的語系：{path}（非語系頁可加入 exclude）")
        prefix, lang, code, scan = match
        groups.setdefault(path[len(prefix):], {})[code] = (path, page, lang, scan)
    groups.setdefault("", {})
    errors, warnings = [], []
    def resolve(value, path):
        u = urlsplit(urljoin(origin + path, value.strip())) if value and value.strip() else None
        if u is None or (u.scheme, u.netloc) != (allowed.scheme, allowed.netloc) or u.query or u.fragment:
            return None
        return route(u.path)
    def verify(path, page, lang, scan, targets):
        if page.lang.lower() != lang:
            errors.append(f"{path} html lang 應為 {lang}，實際為 {page.lang or '(空白)'}")
        if len(page.canonical) != 1 or resolve(page.canonical[0], path) != path:
            errors.append(f"{path} canonical 必須唯一且指向 {path}")
        if page.og is not None and resolve(page.og, path) != path:
            errors.append(f"{path} og:url 與預期 canonical 不一致")
        for code, target in sorted(targets.items()):
            links = page.alternates.get(code, [])
            if len(links) != 1 or resolve(links[0], path) != target or target not in active:
                errors.append(f"{path} hreflang={code} 必須唯一且指向 {target}")
        for code in sorted(page.alternates.keys() - targets.keys()):
            errors.append(f"{path} 未預期的 hreflang={code}")
        if scan:
            for label, fragment, _ in sorted(set(page.cjk)):
                warnings.append(f"{path} {label} 有未標語言的中日韓文字：{fragment}")
    for suffix, group in sorted(groups.items()):
        targets = {code: prefix + suffix for prefix, _, code, _ in specs}
        for code in sorted(codes - group.keys()):
            errors.append(f"找不到語系頁 {targets[code]}")
        if default is not None:
            targets["x-default"] = "/" if default == "/" else targets[default]
        for path, page, lang, scan in group.values():
            verify(path, page, lang, scan, targets)
        if not suffix and chooser is not None:
            verify("/", active["/"], chooser.lower(), False, targets)
    return len(active), errors, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path, help="靜態站建置輸出，例如 dist")
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--strict", action="store_true", help="警告也令檢查失敗")
    args = ap.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8-sig"))
        count, errors, warnings = check(args.directory, config)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        ap.exit(2, f"無法檢查：{e}\n")
    for label, entries in (("錯誤", errors), ("警告", warnings)):
        for entry in entries:
            print(f"{label}：{entry}")
    print(f"檢查 {count} 頁：{len(errors)} 個錯誤、{len(warnings)} 個警告")
    return int(bool(errors or (args.strict and warnings)))

if __name__ == "__main__":
    raise SystemExit(main())

