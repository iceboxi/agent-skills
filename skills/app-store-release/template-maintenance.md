# 維護 fastlane 範本

範本只新增缺的，不刪除、不改價：product ID、成就和排行榜 ID 建立後不能改也不能重用，改價由使用者決定。要判斷「設定過了沒」，就去讀資源本身：

- 以 app 為 key 的資源不能看 relationship：新 app 的 `appPriceSchedule` 也會回一個 id（就是 app 的 id），`appAvailabilityV2` 回 404。要讀 `manualPrices`、`availableTerritories` 這類內容，`NOT_FOUND` 代表還沒設定（`store_setup.rb` 的 `holds_data?`）。
- 獨立資源的 to-one 關聯，沒設定時回 200 `data: null`（2026-12-21 對沒有 Game Center 的 app 實測 `gameCenterDetail`、`gameCenterAppVersion`）。`game_center.rb` 的 `related_id` 把 404 `NOT_FOUND` 也當成沒設定。

改完跑：

~~~sh
env -u BUNDLE_GEMFILE -u BUNDLE_BIN_PATH -u RUBYOPT ASC_OPENAPI_SPEC=<解壓出的 openapi.oas.json> mise x ruby -- ruby tests/templates_test.rb
~~~

它用假的 client 模擬新 app、已設定好的 app 和 dry run，並把新 app 的 POST／PATCH 交給 `scripts/check-asc-payloads.py` 對照規格。過了之後，再對真的 app 跑 `dry_run:true`。已上架的 app 每個讀取都回 200，dry run 也會跳過新建資源的後續步驟，所以這兩種都測不出新 app 的情況。
