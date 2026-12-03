# Herdr Independent Review

透過 Herdr 開啟獨立的 CLI agent pane，在不共享目前對話 memory 的情況下進行獨立審查，依報告獨立查證並修正直到收斂，完成後自動關閉審查 pane。

前提與所有 Herdr 操作語法（分割 sibling pane、啟動／等待／讀取 agent、`agent_not_ready`、`blocked` 與安全規則）均以本機 `herdr --skill` 為唯一準則；若本 session 尚未執行 `HERDR_ENV=1` 驗證與讀取 `herdr --skill`，請先依 `SKILL.md` 完成。

## 1. Parse reviewer target & pin review subject

1. **確認目標 CLI 與 model / effort**：
   - 解析目標 `--kind` 與選用的 model / effort，確認 CLI 存在（`command -v <kind>`）。
   - 有指定 model 或 effort 但未確認確切參數格式／ID 時，先執行 `<tool> --help` 或 `<tool> models` 查證；CLI 不存在或無法解析時直接回報並停止。
2. **鎖定客觀審查對象**：
   - **Code diff**：確認 fixed point（`git rev-parse <ref>`）與非空 diff（`git diff <ref>...HEAD` 或 working tree diff）、commit 清單，以及對應的 spec / ticket / issue 參考（若有）。
   - **Spec / Ticket / Design / 文件**：鎖定目標文件路徑與已確認的客觀決策／限制條件。
   - **使用者額外指定的視角**：僅納入使用者明確點名的審查重點。

## 2. Prompt with strict memory isolation

依 `herdr --skill` 開啟 sibling pane 並啟動獨立 reviewer agent 後，送出精簡、非互動式的獨立審查 prompt（使用 `herdr agent prompt <name> ... --wait`）：

- **只提供客觀事實與來源**：
  - 審查對象（`git diff` 指令與 commit 清單，及／或 spec、ticket、issue、文件路徑）。
  - Repo 既有文件／規範路徑（如 `AGENTS.md`、`GLOSSARY.md`，只給路徑讓 reviewer 自讀）。
  - 目前對話中**已由使用者確認、但尚未寫入檔案的客觀需求或決策**（只寫定案結論，不附推論過程）。
  - **使用者明確指定的視角**（若有才列）。
  - 要求非互動式完成獨立查證，僅回報有具體證據（`file:line` 或文件／spec／ticket 段落）的可執行發現（actionable findings），並區分實質問題與可選建議。
- **防偏見洩漏原則**：作者對話中的推論、辯護理由、未寫入 artifact 的說明，以及**作者自行整理的實作 checklist 或 spec 摘要**一律不放進 prompt。
- **暫存檔原則（僅在需要時使用）**：預設直接透過 `herdr agent prompt --wait` 與 `herdr agent read` 傳遞與讀取；只有在 prompt 過長不便單行傳送，或 `agent read` 無法完整取回回覆時，才將暫存 brief／報告放在 `/tmp/herdr-review/<run-id>/`，絕不在專案目錄內建立暫存審查檔。

## 3. Read result & handle wait edge cases

- 透過 `herdr agent get` 與 `herdr agent read` 取得完整審查結果；依 `herdr --skill` 處理 `blocked`、逾時或輸出截斷（絕不盲目重送 prompt）。
- 若 reviewer 為 Antigravity／Grok 等背景 subagent 執行期間仍可能呈現 `idle` 的 CLI，在 `--wait` 返回後先由 `agent read` 確認最終回覆已完成；若畫面顯示內部工作仍在進行，勿送 prompt 打斷，等其完成後再讀取。
- 若 reviewer 回到 `idle`、無進行中工作且未產出審查結果（例如在畫面直接提問或發生錯誤），保留該 pane 開啟，回報 pane ID 與最近輸出給使用者並停止。

## 4. Evaluate findings, act, and converge (max 3 rounds)

1. 逐條獨立查證報告內容（對照原始碼、tests、spec 或 ticket），不盲從誤報：
   - 成立的實質問題：從根因修正並執行對應驗證。
   - 有爭議的項目：整理客觀反證（`file:line`、spec 原文或實際執行／測試輸出）。
   - 純風格或可選建議：有價值再處理，不為純建議開啟下一輪複審。
2. **收斂與輪數上限（最多 3 輪）**：
   - **已收斂**：沒有未解的實質問題即收斂結束。
   - **立即中止交由使用者**：reviewer 回報缺少必要文件、spec、ticket 或決策而無法判斷時，**不開啟下一輪**，直接停止並回報缺少的項目給使用者處理。
   - **下一輪複審**（目前輪數 `< 3`，且有已修正項目需複檢或仍有未解的實質問題）：對同一位 reviewer 送出更新後的 diff／檔案參考與逐條處置摘要（已修正附 `file:line` 與驗證結果，或附反證駁回）進行複審。
   - **達 3 輪上限**：第 3 輪結束仍有實質分歧時立即停止，將爭議點與雙方證據交由使用者裁決。

## 5. Close reviewer pane & report summary

1. 流程結束（已收斂或達 3 輪上限交給使用者裁決）時，關閉本次建立的 reviewer pane（`herdr pane close <reviewer-pane-id>`）；流程中途停下交由使用者處理（`agent_not_ready`、`blocked`、未產出結果的 `idle` 停止、或因缺必要 spec／決策中止），或使用者明確要求保留時，留下該 pane。
2. 向使用者回報摘要：使用的 CLI 與 model、執行輪數、最終結論與收斂狀態、已修正項目與反駁項目（附證據）、待裁決事項（若有），以及暫存報告路徑（若有產生）。
