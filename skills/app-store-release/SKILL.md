---
name: app-store-release
description: App Store release for the user's iOS apps: what fastlane and the App Store Connect API key can do, what needs the Apple ID or the website, where support and privacy pages live, and the known traps. Use when preparing an app for release, setting up fastlane, creating an app, in-app purchases, availability, prices or screenshots in App Store Connect, or listing what the user must do by hand.
---

# App Store 上架

使用者的 iOS 專案都用 fastlane 上架，App Store Connect 的認證用 API key。下面的能力表在 2026-12-21 對照過 Apple 的 OpenAPI 規格 4.6.1（<https://developer.apple.com/sample-code/app-store-connect/app-store-connect-openapi-specification.zip>）和 fastlane 2.243.0 原始碼。公開規格會落後線上 API（Duo 截圖類型就是例子），所以說某件事「做不到」之前，三處都要查：最新的規格檔、GitHub 上最新的 fastlane 原始碼、對已上架的 app 用唯讀 GET 試（例如 `filter[screenshotDisplayType]=<類型>` 查得到現有的組）。

## 先抄現成的設定

- `~/Documents/Workspace/TinyPet3D/fastlane/`：最完整。`create_app`、`store_setup`（地區、免費、從 `.storekit` 建 IAP）、`store_assets`、`release`。
- `~/Documents/Workspace/PriceCuter/fastlane/`：`release`、`store_assets`，以及用 API 建 Game Center 的 `game_center.rb`。
- `~/Documents/NovelReader/RELEASE.md`：Watch 截圖、用 curl 直接打 IAP API、版本號流程。

## 誰能做什麼

| 工作 | 做法 |
|---|---|
| 註冊 bundle ID | API key：`POST /v1/bundleIds`（`Spaceship::ConnectAPI::BundleId.create`；規格有，2026-12-21 還沒實測） |
| 建立 app | **Apple ID**：`/v1/apps` 沒有 POST。用 `produce`（`skip_devcenter: true`），會要密碼和雙重認證，請使用者在自己的終端機跑 |
| 文案、iPhone／iPad 截圖、年齡分級、審查資訊 | API key：`upload_to_app_store`（deliver） |
| 上架地區 | API key：`POST /v2/appAvailabilities`；fastlane 沒有 action |
| App 價格（含免費） | API key：`POST /v1/appPriceSchedules`；fastlane 沒有 action |
| IAP 建立、在地化、價格、地區、審查截圖 | API key：`/v2/inAppPurchases`、`/v1/inAppPurchaseLocalizations`、`/v1/inAppPurchasePriceSchedules`、`/v1/inAppPurchaseAvailabilities`、`/v1/inAppPurchaseAppStoreReviewScreenshots`；fastlane 和 spaceship 都沒有，要自己呼叫 API |
| Game Center 成就、排行榜 | API key：PriceCuter 的 `game_center.rb` |
| 上傳 build | API key：`xcodebuild archive`／`-exportArchive` 加上 `upload_to_testflight` |
| App 隱私問卷 | **Apple ID 或網頁**：公開 API 沒有 data usage。`upload_app_privacy_details_to_app_store` 用 Apple ID 登入 |
| iPhone Duo 截圖 | API key：`APP_IPHONE_DUO`（公開規格 4.6.1 沒列，線上 API 有）。deliver 從 fastlane 2.241.1 起依尺寸對應，內外螢幕放同一組 |
| Vision Pro 上架與否 | **網頁**：相容的 iPhone／iPad app 預設會在 Vision Pro 上架。公開 API 只有 TestFlight 群組的 `iosBuildsAvailableForAppleVision`。在 Vision Pro 上前鏡頭只拍得到 Persona、Core Motion 不能用，依賴它們的 app 要在網頁關掉 |
| 付費 App 協議、稅務、銀行 | **網頁** |
| 送審 | 由使用者在網頁上選 build 並送審；lane 都設 `submit_for_review: false` |

寫進 lane 的 API 呼叫：只新增缺的，不刪除、不改價（product ID 建立後不能改也不能重用；改價由使用者決定）。寫完先用假的 client 跑一次，把 POST 的 payload 對照規格檔的 `*CreateRequest` schema 驗證，再對已上架的 app 跑 dry run，確認 GET 都通。

## 認證與執行

- API key 放在各專案的 `fastlane/.env`（`ASC_KEY_ID`、`ASC_ISSUER_ID`、`ASC_KEY_PATH`，已 gitignore），新專案從 PriceCuter 或 NovelReader 複製。不要印出值，也不要自己去找 `.p8` 檔。
- 用 mise 的 fastlane：`~/.local/share/mise/installs/ruby/3.4.7/bin/fastlane`，版本至少 2.241.1（Duo 截圖），Fastfile 開頭寫 `min_fastlane_version("2.241.1")`。`bundle exec fastlane` 會因為 `multi_json` 失敗。自己跑 Ruby 時加 `env -u BUNDLE_GEMFILE -u BUNDLE_BIN_PATH -u RUBYOPT`。
- 直接呼叫 API 時用 spaceship 的 client（`Spaceship::ConnectAPI.client.tunes_request_client`）。NovelReader 用 Ruby `Net::HTTP` 時遇過 `certificate verify failed (unable to get certificate CRL)`，那時改用 curl（加 `-g`，因為 URL 有方括號）。

## 陷阱

- **gym 開不了 Xcode 27 的專案**：`project.xcproj` 是 JSON，xcodeproj gem 讀不了。archive 和 export 直接呼叫 `xcodebuild`，build 號只從命令列帶，不寫回專案。
- **上傳成功卻回報失敗**：altool 印出 `ERROR:` 時，`upload_to_testflight` 就判定失敗，即使同一段輸出寫著 `UPLOAD SUCCEEDED`。重跑之前先用 API 確認 build 有沒有上去（要等 2–7 分鐘），同一個 build 號重傳會被拒絕。
- **截圖會被整批刪掉**：`overwrite_screenshots: true` 會刪除該語言的所有截圖組，包括在網頁上傳的。每一組都放進 `fastlane/screenshots/`，或改用 `overwrite_screenshots: false` 只補新的組。deliver 依檔名排序，編號超過 9 張要補零（`01`…`10`）。
- **新的 extension 或 App Group**：帶 API key 的 `-allowProvisioningUpdates` 註冊不了新的 bundle ID 或 App Group。先用 Xcode 登入的 Apple ID（不帶 key）跑一次 Release build。
- **憑證換新**：Apple Development 憑證每年到期。換新後，team profile 不含新憑證，archive 會失敗；帶 key 跑一次 `-allowProvisioningUpdates` build 就會重產。

## 截圖

- Apple 的截圖規格頁寫必附的 iPhone 組是 6.3 吋（1206×2622）或 6.1 吋（1179×2556），6.9 吋（1320×2868）可以另外附；上傳前在 App Store Connect 的 Media Manager 確認。PNG 或 JPEG，不能有 alpha：存檔前先確認 alpha 全是 255，再轉成 RGB。
- 狀態列用 `xcrun simctl status_bar <UDID> override --time 9:41 ...` 固定。
- iPhone Duo：外螢幕 1398×2034，內螢幕 2007×2853 或 2853×2007。Xcode 27 沒有 Simulator.app，模擬器在 `Xcode.app/Contents/Applications/DeviceHub.app`。內螢幕要先在 Device Hub 選 iPhone Duo，按工具列的 Partially Open 或 Open 展開（可用 AppleScript：System Events 找 help 是 `Open` 的 button），再用 `xcrun simctl io <UDID> screenshot --display=3` 拍。沒展開時內螢幕是黑的；用 `simctl io screenConfig` 切螢幕電源會讓 SpringBoard 當掉。
- IAP 審查截圖拍購買畫面，要等商品在 App Store Connect 建好後，在 TestFlight 或實機上拍。

## 支援與隱私權頁面

放在 `~/Documents/Workspace/iceboxi-studio.github.io`（GitHub Pages，push 到 `main` 約一分鐘後上線）。

- 每個 app 一頁 `<slug>.html`，含 `#support` 和 `#privacy` 兩段，每段放 `zh-Hant`、`en`（有日文版的 app 再加 `ja`）的語言區塊。照 `tiny-pet-3d.html` 或 `timebank.html` 的結構寫。
- `index.html` 的產品列表加一張卡片，最新的放最前面；圖示放 `assets/<slug>-icon.jpg`（256×256）。
- 聯絡信箱用 `iceboxi.dev+<app>@gmail.com`。
- 上架資料裡的網址：`privacy_url` 用 `…/<slug>.html#privacy`，`support_url` 用 `#support`，`marketing_url` 用頁面本身。
- 隱私權政策裡的每一句都要對照程式碼確認（例如有沒有網路呼叫、語音是不是在裝置上辨識）。
