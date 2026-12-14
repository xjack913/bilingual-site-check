# Bilingual Site Check

[繁體中文](README.zh-TW.md) · Private review draft v0.2

Catch broken language links and untranslated text before deploying a bilingual static site. The checker reads the generated HTML offline. It requires Python 3.10+ and no third-party packages, network access, or credentials.

## Quick start

From the project folder:

```sh
python3 check_i18n.py example/site --config example/config.json --strict
python3 -m unittest discover -s tests -v
```

Expected: two example pages, zero errors or warnings, and 19 passing tests. Use `python` if that's your Python 3 command.

## Check your site

Copy `example/config.json` and set your origin, primary language, and secondary language and prefix. Point the checker at the generated directory, not the site source:

```sh
python3 check_i18n.py dist --config site-i18n.json
```

| Setting | Meaning |
| --- | --- |
| `origin` | Site origin, such as `https://example.test`. |
| `primary.lang` | Expected language tag at the root, such as `zh-Hant-TW`. |
| `secondary.lang`, `secondary.prefix` | A language tag and its non-root path prefix, such as `en` and `/en/`. |
| `require_x_default` | Require the paired pages to declare the primary version as `x-default`. |
| `flag_unmarked_cjk` | Warn on unmarked Chinese, Japanese, or Korean text in secondary pages. Turn this off if that language legitimately uses those scripts. Use a local `lang` attribute for deliberate quotations. |
| `original_article_paths` | Explicit primary-language article paths whose secondary versions reproduce the original text. |
| `canonical_overrides`, `exclude` | Exact path overrides for canonical URLs, or pages to exclude (defaults to `/404.html`). |

Ordinary translated pairs use matching paths, for example `/about/` and `/en/about/`. Each version must point to the correct pair through `hreflang`. A primary page without a translation is allowed; a secondary page without its primary counterpart is reported. The checker also validates the document language, canonical, optional `og:url`, and unmarked CJK in text, `alt`, `title`, and `aria-label`.

For an intentional original-language reproduction, opt in per article, for example `"original_article_paths": ["/blog/example/"]`. Neither version should have `hreflang`, and the secondary page's canonical and optional `og:url` must point to the original. Its document title may retain the original language. Body text and accessibility labels still get checked.

Exit codes: **0** passes, **1** means a page check failed, **2** means invalid settings or input. Warnings are nonblocking unless you add `--strict`. Start a site integration in reporting mode and inspect the findings before making it a deployment gate.

## Scope

This checks source HTML in the generated directory, not JavaScript-rendered output, CSS, redirects, HTTP headers, sitemaps, cross-domain locales, or multilingual routing with more than two languages. It is not a general-purpose HTML, accessibility, or SEO validator.

The repository contains standalone code, synthetic examples, and tests only. It does not contain XJack.tw's site content or deployment settings. No open-source license has been applied to this private draft yet.

## Three or more locales (or two explicit prefixes)

For builds that put each language under its own URL, configure `locales` instead of `primary`/`secondary`. A locale's output path, document `<html lang>`, and `hreflang` label can differ. For example:

```json
{
  "origin": "https://example.test",
  "locales": [
    {"prefix": "/zh-tw/", "html_lang": "zh-Hant-TW", "hreflang": "zh-Hant"},
    {"prefix": "/en/", "html_lang": "en", "hreflang": "en", "flag_unmarked_cjk": true},
    {"prefix": "/ja/", "html_lang": "ja", "hreflang": "ja"}
  ],
  "language_chooser": "en",
  "x_default": "/",
  "exclude": ["/404.html", "/get/"]
}
```

The directory layout must mirror the published URLs. Every translated route must exist under each configured prefix with the same relative route. Each page is expected to have a self-canonical, matching `og:url` if present, and exactly one alternate to each language (including itself). A root language chooser must list the localized home pages. Use a lower-case configured `hreflang` value for a fixed default locale (e.g. `"en"`), or omit `x_default` when the site does not emit it. CJK detection is opt-in per locale; mark intentionally multilingual fragments with an appropriate `lang`. Language-dependent slugs and original-article canonical overrides are not supported in this profile. Keep using the original profile for bilingual sites using the original-article exception.

The checker only reads generated HTML. It doesn't crawl, deploy, validate image availability, or determine whether a translation is accurate.
