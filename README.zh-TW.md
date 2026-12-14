# 雙語靜態網站檢查器

[English](README.md) · 私人審閱版 v0.2

可在網站建置後，掃描本機 HTML 的命令列工具。靈感來自 XJack.tw 的中英雙語建置檢查，但本草稿獨立、未接到原站。只使用 Python 3.10+ 標準函式庫，不登入、不連網、不安裝依賴。

## 試跑
```sh
python3 check_i18n.py example/site --config example/config.json --strict
python3 -m unittest discover -s tests -v
```

## 接你自己的靜態網站

複製 example/config.json，填入網站 origin、根路徑主語言和有路徑前綴的第二語言。假設 /about/ 的對應頁是 /en/about/；如果另一語言頁不存在，主語言頁可以合法地只有單語，但次語言頁沒有主語言對應則報錯。根目錄的 index.html 對應 /。非路由檔或 404 可用 exclude 排除。預設 canonical 指自己；如個別頁刻意指另一語言，可用 canonical_overrides 填「頁面路徑：預期 canonical 路徑」。require_x_default 預設不強制；啟用時要求回主語言版本。

用 `python3 check_i18n.py dist --config 你的設定.json` 掃描。回傳碼 0 是通過、1 是頁面檢查失敗、2 是輸入／設定錯誤。未標語言的中日韓文字預設只警告，可用 --strict 提升成失敗。刻意保留的原文用 lang 屬性標示；若第二語言不是拉丁字系，可以停用 flag_unmarked_cjk。

## 文章沿用原文

如果英文介面的文章其實沿用中文原稿，可在設定中加 `"original_article_paths": ["/blog/sample/"]`。只列已確認使用此規則的主語言單篇文章，不要列分類或索引頁。中文版 canonical 指自己；次語言頁 canonical 與存在時的 og:url 都指原文；兩頁不放 hreflang。允許次語言頁的 HTML 文件標題沿用原文，內文及其他受檢欄位仍檢查。未啟用這項設定的頁面維持一般雙語規則。

## 草稿範圍

檢查 lang、canonical、og:url（若有）、成對 hreflang、目標是否存在，以及頁面文案和 alt、title、aria-label 的未標語言中日韓文字。未驗證瀏覽器 JS 後插入的文字、CSS 隱藏內容、網站伺服器轉址、HTTP header、sitemap、多於兩種語言、不對稱網址或跨網域語系。使用標準 HTML 解析器，不等同瀏覽器 DOM；刻意輸出不完整標記的網站，應先過瀏覽器端測試。曾用 XJack.tw 的 62 個正式 HTML 頁面抽驗；兩篇原文文章使用此模式。這不是整站測試，也不是原站檢查腳本的直接替代。

只含獨立程式、合成範例與測試，未包含官網內容、圖片、品牌素材或部署設定。未指定開源授權，未發布。


## 多語系或兩種語言各有網址前綴

以 `locales` 取代 `primary`／`secondary`；詳見英文 README 的完整 JSON 範例。每種語言可分別指定 `prefix`（例如 `/zh-tw/`）、`html_lang`（`zh-Hant-TW`）、`hreflang`（`zh-Hant`）。工具核對同一路徑在各語系是否齊全、canonical 是否指向自己、og:url（若有）是否一致，以及各頁是否互相列出正確語系連結。

根頁若是語言選擇頁，可用 `language_chooser` 指定其 HTML 語言（例如 `en`），並用 `"x_default": "/"` 檢查預設連結。也可把 `x_default` 設成某個語系代碼的小寫，或不設定。各語系可選用 `flag_unmarked_cjk`，它只提示沒標記語言的中日韓文字，不判斷翻譯品質。多語系模式目前要求各語系使用相同的相對路徑；各語系自訂 slug、原文文章 canonical 例外不在此模式支援範圍內。工具只讀建置產物，不發網路請求或部署。
