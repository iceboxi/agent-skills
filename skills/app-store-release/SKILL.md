---
name: app-store-release
description: First App Store release of the user's iOS apps: set up fastlane from templates and help use it. Use when an app has no fastlane yet or is released for the first time, or when a fastlane or App Store Connect API task fails or seems impossible (what the API key, the Apple ID or only the website can do).
---

# App Store 上架

使用者的 iOS app 都用 fastlane 上架，App Store Connect 的認證用 API key。這個 skill 負責首次上架：建立 fastlane，從設定到可以送審，只在開頭問使用者一次；之後的改版照專案自己的 `docs/release.md` 做。下面的能力表在 2026-12-21 對照過 Apple 的 OpenAPI 規格 4.6.1（<https://developer.apple.com/sample-code/app-store-connect/app-store-connect-openapi-specification.zip>）和 fastlane 2.243.0 原始碼。公開規格會落後線上 API（Duo 截圖類型就是例子），所以說某件事「做不到」之前，三處都要查：最新的規格檔、GitHub 上最新的 fastlane 原始碼、對已上架的 app 用唯讀 GET 試（例如 `filter[screenshotDisplayType]=<類型>` 查得到現有的組）。

## 開頭一次問完

只有使用者能決定的事，開始時一起問：

- App Store 上的名稱、主要語言
- 免費，或美元價格
- 不上架的地區（素材授權、法規）
- 年齡分級裡從程式碼看不出來的項目
- 這台電腦還沒有 `~/.appstoreconnect/asc.env` 時（用 `test -f` 查），請使用者照 `templates/asc.env.example` 建立。每台電腦只要一次。

scheme、bundle ID、team、版本號、`.storekit`、IAP、語系、有沒有用 Game Center，都從專案讀。

## 設定專案的 fastlane

1. 把 `templates/fastlane/` 複製成專案的 `fastlane/`，填 `Fastfile` 開頭的常數和 `Appfile` 的 bundle ID（`xcodebuild -list`、`-showBuildSettings`）。有 IAP 才填 `STOREKIT`。
2. 專案的 `.gitignore` 加上 `fastlane/.env`、`fastlane/report.xml`、`fastlane/Preview.html`、`fastlane/README.md`。
3. `rating_config.json` 每一項都依 app 內容回答，範本裡的值只是格式。
4. 文案放在 `fastlane/metadata/`：每個語系的 `name`、`subtitle`、`keywords`、`description`、`promotional_text`、`support_url`、`privacy_url`、`marketing_url`（見「支援與隱私權頁面」），加上 `copyright.txt`、`primary_category.txt`、`review_information/notes.txt`。字數上限用程式算字元數。
5. 用 Game Center 的 app：照 `templates/game_center.example.json` 寫 `fastlane/game_center/config.json`，成就圖 1024×1024 放在同一層的 `achievements/`。

完成條件：`fastlane lanes` 列出 `create_app`、`store_setup`、`game_center`、`store_assets`、`release`。常數沒填完的話，跑任何 lane 都會停在 `Fill in`。

## 首次上架順序

每一步都要從 App Store Connect 讀回來確認做完，才進下一步；lane 印出成功不算。

1. 用唯讀 GET 查 app、版本、IAP、build 目前的狀態。還沒有 app 就請使用者在自己的終端機跑 `fastlane create_app`（會要 Apple ID 密碼和雙重認證）。
2. 改 `MARKETING_VERSION`（見「陷阱」的 project.xcproj）並 commit，因為 `release` lane 不會 archive 有未 commit 修改的工作區。App Store Connect 上的版本號，deliver 會自動改成一樣。
3. 先跑 `store_setup dry_run:true`，再正式跑。完成條件：讀得到 app 的地區和價格，每個 IAP 的價格和地區也都讀得到。
4. 自己拍 IAP 審查截圖並上傳（見「截圖」），完成條件是每個 IAP 都是 `READY_TO_SUBMIT`。
5. 用 Game Center 的 app：先跑 `game_center dry_run:true`，再正式跑。完成條件：每個成就和排行榜都有編輯中的版本和每個語系的文字，成就圖都是 `COMPLETE`，編輯中的 App 版本已啟用 Game Center。
6. `store_assets` 和 `release` 放背景同時跑。60 張截圖約 20 分鐘，中途的 500 deliver 會自己重試；archive 加上傳約 8 分鐘。
7. 讀回確認：版本號；每張截圖的 `assetDeliveryState` 都是 `COMPLETE`；審查資訊和年齡分級都有；build 是 `VALID`，`usesNonExemptEncryption` 也有答。deliver 第一次會印 `Error fetching app store review detail - No data`，之後照樣會建立，以讀回結果為準。
8. 把這個專案的改版流程寫進 `docs/release.md`，並在專案的 `AGENTS.md` 加一行指向它（只有 `CLAUDE.md` 就加在那裡）。內容是改版時要跑的 lane 和順序、每一步的完成條件、交給使用者的工作，以及這個專案自己的決定（排除地區和原因、價格、有哪些截圖組）。通用的陷阱留在這個 skill，不抄過去。完成條件：只讀 `AGENTS.md` 和 `docs/release.md`，就能從改 `MARKETING_VERSION` 做到可以送審。
9. 交給使用者的只有下表標「Apple ID」或「網頁」的工作。

## 誰能做什麼

| 工作 | 做法 |
|---|---|
| 註冊 bundle ID | API key：`create_app` 先用 `Spaceship::ConnectAPI::BundleId.create` 註冊（`POST /v1/bundleIds`；2026-12-21 還沒實測） |
| 建立 app | **Apple ID**：`/v1/apps` 沒有 POST。`create_app` 用 `produce`（`skip_devcenter: true`），會要密碼和雙重認證，請使用者在自己的終端機跑 |
| 文案、截圖、年齡分級、審查資訊 | API key：`store_assets`（deliver） |
| 上架地區、App 價格（含免費） | API key：`POST /v2/appAvailabilities`、`POST /v1/appPriceSchedules`；fastlane 沒有 action，`store_setup` 直接呼叫 |
| 一次性 IAP 的建立、在地化、價格、地區、審查截圖 | API key：fastlane 和 spaceship 都沒有，`store_setup` 直接呼叫 API |
| 訂閱 | API key：規格有 `/v1/subscriptionGroups`、`/v1/subscriptions` 等，範本還沒做；`.storekit` 有訂閱時 `store_setup` 會停下來 |
| Game Center 成就、排行榜 | API key：`game_center`（v2 API） |
| 上傳 build | API key：`release`（`xcodebuild archive`／`-exportArchive` 加上 `upload_to_testflight`） |
| App 隱私問卷 | **Apple ID 或網頁**：公開 API 沒有 data usage。`upload_app_privacy_details_to_app_store` 用 Apple ID 登入 |
| iPhone Duo 截圖 | API key：`APP_IPHONE_DUO`（公開規格 4.6.1 沒列，線上 API 有）。deliver 從 fastlane 2.241.1 起依尺寸對應，內外螢幕放同一組 |
| Vision Pro 上架與否 | **網頁**：相容的 iPhone／iPad app 預設會在 Vision Pro 上架。公開 API 只有 TestFlight 群組的 `iosBuildsAvailableForAppleVision`。在 Vision Pro 上前鏡頭只拍得到 Persona、Core Motion 不能用，依賴它們的 app 要在網頁關掉 |
| 付費 App 協議、稅務、銀行 | **網頁** |
| 送審 | 由使用者在網頁上選 build 並送審；第一次上架的 IAP 要在版本頁的「App 內購買項目」勾選，跟 App 一起送審。lane 都設 `submit_for_review: false` |

## 改範本的 API 呼叫

範本只新增缺的，不刪除、不改價：product ID、成就和排行榜 ID 建立後不能改也不能重用，改價由使用者決定。要判斷「設定過了沒」，就去讀資源本身：

- 以 app 為 key 的資源不能看 relationship：新 app 的 `appPriceSchedule` 也會回一個 id（就是 app 的 id），`appAvailabilityV2` 回 404。要讀 `manualPrices`、`availableTerritories` 這類內容，`NOT_FOUND` 代表還沒設定（`store_setup.rb` 的 `holds_data?`）。
- 獨立資源的 to-one 關聯，沒設定時回 200 `data: null`（2026-12-21 對沒有 Game Center 的 app 實測 `gameCenterDetail`、`gameCenterAppVersion`）。`game_center.rb` 的 `related_id` 把 404 `NOT_FOUND` 也當成沒設定。

改完跑 `ASC_OPENAPI_SPEC=<解壓出的 openapi.oas.json> ruby tests/templates_test.rb`（用 mise 的 Ruby）。它用假的 client 模擬新 app、已設定好的 app 和 dry run，並把新 app 的 POST／PATCH 交給 `scripts/check-asc-payloads.py` 對照規格。過了之後，再對真的 app 跑 `dry_run:true`。已上架的 app 每個讀取都回 200，dry run 也會跳過新建資源的後續步驟，所以這兩種都測不出新 app 的情況。

## 認證與執行

- API key、`produce` 用的 Apple ID 和審查聯絡人放在 `~/.appstoreconnect/asc.env`：每台電腦一份，在所有 repo 之外，`.p8` 放在旁邊的 `private_keys/`。Fastfile 用 `Dotenv.load` 讀它，這個 load 不覆蓋已有的值，所以 shell、CI 或專案的 `fastlane/.env` 設定的值優先；某個專案要用別的 key，就放在它的 `fastlane/.env`。不要讀或印出裡面的值，也不要自己去找 `.p8` 檔。
- 用 mise 的 fastlane：`~/.local/share/mise/installs/ruby/3.4.7/bin/fastlane`，版本至少 2.241.1（Duo 截圖）。`bundle exec fastlane` 會因為 `multi_json` 失敗。自己跑 Ruby 時加 `env -u BUNDLE_GEMFILE -u BUNDLE_BIN_PATH -u RUBYOPT`。
- 直接呼叫 API 時用 spaceship 的 client（`Spaceship::ConnectAPI.client.tunes_request_client`）。用 Ruby `Net::HTTP` 遇過 `certificate verify failed (unable to get certificate CRL)`，那時改用 curl（加 `-g`，因為 URL 有方括號）。

## 陷阱

- **Xcode 27 的 project.xcproj**：是 JSON 而且有結尾逗號，xcodeproj gem（gym 靠它）和 JSON parser 都讀不了。改版本號用 sed，再用 `xcodebuild -showBuildSettings` 確認。archive 和 export 直接呼叫 `xcodebuild`，build 號只從命令列帶，不寫回專案。
- **上傳成功卻回報失敗**：altool 印出 `ERROR:` 時，`upload_to_testflight` 就判定失敗，即使同一段輸出寫著 `UPLOAD SUCCEEDED`。重跑之前先用 API 確認 build 有沒有上去（要等 2–7 分鐘），同一個 build 號重傳會被拒絕。
- **截圖會被整批刪掉**：`overwrite_screenshots: true` 會刪除該語言的所有截圖組，包括在網頁上傳的。每一組都放進 `fastlane/screenshots/`，或改用 `overwrite_screenshots: false` 只補新的組。deliver 依檔名排序，編號超過 9 張要補零（`01`…`10`）。
- **新的 extension 或 App Group**：帶 API key 的 `-allowProvisioningUpdates` 註冊不了新的 bundle ID 或 App Group。先用 Xcode 登入的 Apple ID（不帶 key）跑一次 Release build。
- **憑證換新**：Apple Development 憑證每年到期。換新後，team profile 不含新憑證，archive 會失敗；帶 key 跑一次 `-allowProvisioningUpdates` build 就會重產。

## 截圖

- Apple 的截圖規格頁寫必附的 iPhone 組是 6.3 吋（1206×2622）或 6.1 吋（1179×2556），6.9 吋（1320×2868）可以另外附；上傳前在 App Store Connect 的 Media Manager 確認。PNG 或 JPEG，不能有 alpha。`simctl` 拍的截圖帶 alpha 通道，用 `swift scripts/opaque-png.swift <png>...` 處理：它先確認每個像素都完全不透明，再拿掉 alpha 通道（`sips` 拿不掉，系統 Python 也沒有 PIL）。
- 狀態列用 `xcrun simctl status_bar <UDID> override --time 9:41 ...` 固定。
- iPhone Duo：外螢幕 1398×2034，內螢幕 2007×2853 或 2853×2007。Xcode 27 沒有 Simulator.app，模擬器在 `Xcode.app/Contents/Applications/DeviceHub.app`。內螢幕要先在 Device Hub 選 iPhone Duo，按工具列的 Partially Open 或 Open 展開（可用 AppleScript：System Events 找 help 是 `Open` 的 button），再用 `xcrun simctl io <UDID> screenshot --display=3` 拍。沒展開時內螢幕是黑的；用 `simctl io screenConfig` 切螢幕電源會讓 SpringBoard 當掉。
- Apple Watch：有 Watch app 時，沒有 Watch 截圖會擋送審。Apple Watch SE 3（44mm）模擬器拍出來是 368×448，deliver 依尺寸當成 `APP_WATCH_SERIES_4`（`deliver/lib/deliver/app_screenshot.rb`；2026-12-21 還沒用 deliver 傳過），跟 iPhone 截圖放在同一個語系資料夾。
  - 用 `xcrun simctl pair <watch> <iphone>` 配對到有資料的 iPhone 模擬器，再一定要 `xcrun simctl pair_activate`，配對沒啟用時 WatchConnectivity 完全不通。兩邊的 app 都重啟，讓 WCSession 對啟用的配對重新握手。程式化點擊會被 macOS 的輔助使用權限擋，要點畫面的步驟請使用者手動。
  - 不能用 XCUITest 拍：`xcodebuild test` 會 clone 模擬器，clone 不會繼承配對。
- **IAP 審查截圖由你拍、你上傳，不用等 TestFlight。**
  - **為什麼可以**：IAP 在 App Store Connect 建好後，就算還在 `MISSING_METADATA`，用 `simctl launch` 啟動的 DEBUG build 也從沙盒載得到價格（2026-12-21 實測）。scheme 的 StoreKit 設定檔只在 Xcode 執行時生效。
  - **拍什麼**：每個 IAP 一張英文介面的購買畫面，選中那個商品，看得到價格和購買按鈕。App 沒有能直接開到那個畫面並選中商品的 DEBUG 啟動參數，就加一組。
  - **上傳**：存成 `fastlane/iap_review/<product ID>.png`，`store_setup` 會上傳。沒有審查截圖的 IAP 會停在 `MISSING_METADATA`，不能跟 App 一起送審。

## 支援與隱私權頁面

放在 `~/Documents/Workspace/iceboxi-studio.github.io`（GitHub Pages，push 到 `main` 約一分鐘後上線）。

- 每個 app 一頁 `<slug>.html`，含 `#support` 和 `#privacy` 兩段，每段放 `zh-Hant`、`en`（有日文版的 app 再加 `ja`）的語言區塊，照現有 app 頁面的結構寫。
- `index.html` 的產品列表加一張卡片，最新的放最前面；圖示放 `assets/<slug>-icon.jpg`（256×256）。
- 聯絡信箱用 `iceboxi.dev+<app>@gmail.com`。
- 上架資料裡的網址：`privacy_url` 用 `…/<slug>.html#privacy`，`support_url` 用 `#support`，`marketing_url` 用頁面本身。
- 隱私權政策裡的每一句都要對照程式碼確認（例如有沒有網路呼叫、語音是不是在裝置上辨識）。
