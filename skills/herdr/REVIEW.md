# Herdr Independent Review

透過 Herdr 開啟獨立的 CLI agent pane 進行 code diff、spec 或 design 審查，依報告獨立查證並修正直到收斂，完成後自動關閉審查 pane。

前提：已依 `SKILL.md` 驗證 `HERDR_ENV=1` 並讀完本機 `herdr --skill`（若本 session 尚未執行，請先執行）。

## 1. Parse reviewer target & pin review subject

1. **解析審查 CLI（`--kind`）與 model / effort**：
   - 從使用者指示解析目標 CLI（例如 `agy`、`claude`、`codex`、`gemini`）與選用的 model / effort（例如 `Neon`、`opus`）。
   - 確認 CLI 可用（`command -v <kind>`）；若不確定 `--kind` 值，先查 `herdr agent start --help`。
   - 有指定 model 或 effort 但尚未驗證確切參數格式與 ID 時，先執行 `<tool> --help` 或 `<tool> models` 查證，再組合啟動參數；CLI 不存在或 model 無法解析時，直接回報並停止。
2. **選定審查對象與既有 rubric 模式**：
   - **Code diff**（`code-review`）：先確認 fixed point（`git rev-parse <ref>`）與非空 diff（`git diff <ref>...HEAD`，或未 commit 時的 working tree diff）；若有對應 spec / issue 路徑一併記錄。
   - **Spec / Design 驗收判決**（`review`）：鎖定目標文件路徑與已確認的 decisions / constraints 路徑。
   - **Spec / Design 多角度找盲點**（`challenge`）：鎖定目標文件路徑與已確認的 decisions / constraints 路徑。
   - 一併納入使用者額外指定的視角（例如 runtime / lifecycle、migration、regression）。
3. **解析目標工具的 rubric `SKILL.md` 路徑並確認檔案存在**：
   - `agy`：`~/.gemini/config/skills/<mode>/SKILL.md`
   - `claude`：`~/.claude/skills/<mode>/SKILL.md`
   - `codex` / `cursor`：`~/.agents/skills/<mode>/SKILL.md`
   - 若上述路徑不存在，檢查本機已安裝目錄確認實際路徑；找不到時回報並停止。

## 2. Prepare `/tmp/herdr-review/<run-id>/` and write Round-1 brief

所有暫存檔只放在 `/tmp/herdr-review/<run-id>/`（`<run-id>` 由時間戳記加上隨機碼或 PID 組成），絕不在專案目錄內建立任何暫存審查檔。

建立 `/tmp/herdr-review/<run-id>/r1-brief.md`，只放入**客觀事實**：

- 專案絕對路徑（`$PWD`）。
- 要完整讀取並嚴格遵循的 rubric `SKILL.md` 路徑，以及額外審查視角（若有）。
- 客觀審查目標：`git diff` 指令與 commit 清單，或 spec / design 與已確認決策的文件路徑。
- **Non-interactive `code-review` 交代**（`code-review` 模式必填）：
  - 明確寫出 `Spec: <path or issue ref>`，或 `Spec: none（無對應 spec，請直接略過 Spec 軸並標註 no spec available，不要向使用者提問）`。
  - 聲明為非互動式審查：若未設定 tracker，不要停下來要求執行 `/setup-matt-pocock-skills` 或向使用者提問，直接就 brief 與 repository 內可驗證的範圍完成審查。
- **Output contract**（嚴格依序執行）：
  1. 完成所有程式碼查證與內部 subagents 之後，才產出最終結果。
  2. 將完整審查報告寫入 `/tmp/herdr-review/<run-id>/r1-report.md`，每項 finding 須附 `file:line`（或文件段落）證據，並明確區分 `BLOCKING` 與 `NON-BLOCKING` / `NOTE`。
  3. 確認 `r1-report.md` 寫入磁碟完成後，才建立完成標記檔 `/tmp/herdr-review/<run-id>/r1.done`。
  4. 確認上述兩檔皆存在於磁碟後，才在最終回覆的最後單獨一行，將 `HERDR_REVIEW`、`DONE`、`<run-id>`、`r1` 四段以冒號 `:` 串接（無空白）印出作為完成標記；**撰寫 `r1-brief.md` 時絕不直接寫出已組裝好的完整標記字串**，以免工具展開讀檔內容時就提前命中 `wait-output`。

**防偏見洩漏原則**：只傳遞客觀路徑、git ref 與使用者限制條件；維持 reviewer 的資訊隔離，作者對話中的推論、辯護理由與未寫入 artifact 的說明一律不放進 brief。

## 3. Launch isolated reviewer pane & send short pointer prompt

1. 檢查呼叫端版面：`herdr pane layout --pane "$HERDR_PANE_ID"`，依比例向右或向下分割 sibling pane，保留 `$PWD` 與目前焦點：
   `herdr pane split --current --direction <right|down> --cwd "$PWD" --no-focus`
   從 JSON 回應解析 `.result.pane.pane_id` 作為 `<reviewer-pane-id>`。
2. 以唯一名稱（符合 `[a-z][a-z0-9_-]{0,31}`，例如 `review-<short-id>`）啟動 reviewer：
   `herdr agent start <name> --kind <kind> --pane <reviewer-pane-id> [-- <model-flags...>]`
   - 若回傳 `agent_not_ready`（例如首次開啟資料夾的信任確認對話框）：先執行 `herdr agent read <name> --source recent-unwrapped --lines 80`，保留該 pane 開啟並回報對話框內容給使用者處理；待使用者確認後，執行 `herdr agent wait <name> --until idle --timeout 300000` 等候進入 `idle` 才進行下一步（若逾時仍未就緒則回報使用者並停止）。
3. **不加 `--wait`**，只送出單行短指令讓 reviewer 去讀 brief 檔：
   `herdr agent prompt <name> "Read /tmp/herdr-review/<run-id>/r1-brief.md and follow every instruction."`

此做法避免將長篇多行內容直接貼入互動式 TUI 或污染終端輸出、防止完成標記提前出現在輸入回顯中，也避免 Antigravity / Grok 在內部 subagent 尚未完成時因畫面 `idle` 導致誤判結束。

## 4. Wait on sentinel & read report

1. 只以組裝後的唯一完成標記等待結束（不使用 `herdr agent prompt --wait` 或 `herdr agent wait` 當成完成依據）：
   `herdr pane wait-output <reviewer-pane-id> --match "HERDR_REVIEW:DONE:<run-id>:r1" --source recent-unwrapped --timeout 600000`
2. 若逾時或失敗，執行 `herdr agent get <name>` 與 `herdr agent read <name> --source recent-unwrapped --lines 120` 檢查狀態：
   - 狀態為 `blocked`（權限確認或提問對話框）：暫停流程、保留該 pane 開啟，回報 pane ID 與對話內容給使用者處理；絕不盲目重送 prompt。
   - 仍在正常執行中：可再等一次或回報進度給使用者決定。
   - 已回到 `idle` 且無進行中工作、也未產出最終報告（例如在畫面直接提問或發生錯誤）：保留該 pane 開啟，回報 pane ID 與最近輸出給使用者並停止。
3. 匹配到標記後，**先檢查 `/tmp/herdr-review/<run-id>/r1.done` 與 `/tmp/herdr-review/<run-id>/r1-report.md` 兩者是否皆已存在**，再讀取 `r1-report.md`：
   - 若任一檔案尚未出現，代表先前可能為提早誤命中。**不要重跑同一個 `herdr pane wait-output --match`（畫面已存在該字樣會立刻再次命中而空轉）**，改先執行 `herdr agent get <name>` 與 `herdr agent read <name> --source recent-unwrapped --lines 120` 依狀態處理：
     - `blocked`：暫停流程、保留該 pane 開啟，回報 pane ID 與對話內容給使用者處理。
     - `working`：改用 `herdr agent wait <name> --timeout 300000` 等候下次狀態切換，喚醒後再重查 `r1.done` 與 `r1-report.md`。
     - `idle` 但畫面顯示內部 subagent 或工具工作仍在進行：**不要送 prompt 打斷它**；改以有上限的檔案等待檢查 `r1.done`（優先使用原生 timer／排程工具，或於剩餘 timeout 內定期檢查 `r1.done` 與 `herdr agent get <name>` 是否轉為 `blocked`），直到兩檔出現、進入 `blocked` 或逾時。
     - 只有在畫面確認最終報告已輸出且 reviewer 回到 `idle`、僅漏寫檔案時，才送出一次簡短提醒請它補寫 `r1-report.md` 與 `r1.done`。
     - `idle` 且畫面無進行中工作、也未產出最終報告（例如仍向使用者提問或發生錯誤）：保留該 pane 開啟，回報 pane ID 與最近輸出給使用者並停止。

## 5. Evaluate findings, act, and converge (max 3 rounds)

1. 逐條獨立查證報告內容（對照原始碼、tests 或 spec），不盲從誤報：
   - 成立的 `BLOCKING` 或實質問題：從根因修正並執行對應驗證。
   - 有爭議的項目：整理客觀反證（`file:line`、spec 原文或實際執行/測試輸出）。
   - `NON-BLOCKING` / `NOTE` / 純風格建議：有價值再處理，不為純建議開啟下一輪複審。
2. **收斂與輪數上限（最多 3 輪）**：
   - **已收斂**：無任何未解 `BLOCKING` finding，或 `review` 回傳 `ACCEPT`／`ACCEPT WITH NON-BLOCKING NOTES` 即收斂結束。
   - **立即中止交由使用者**：`review` 回傳 `BLOCKED`（缺少必要 artifact、requirement 或決策，無法誠實判斷）時，**不開啟下一輪**，直接停止並回報缺少的項目給使用者處理。
   - **下一輪複審**（目前輪數 `< 3`，且仍有未解 `BLOCKING` 或 `review` 回傳 `REVISE`）：寫出 `/tmp/herdr-review/<run-id>/r<k+1>-brief.md`，附上更新後的 diff / 檔案參考、逐條處置摘要（已修正附 `file:line` 與驗證結果，或附反證駁回），並沿用相同的不寫出完整字面標記契約，指定新輸出檔 `r<k+1>-report.md`、完成檔 `r<k+1>.done` 與組裝標記（`HERDR_REVIEW`、`DONE`、`<run-id>`、`r<k+1>` 以 `:` 串接）；用同一位 reviewer agent 送出單行短指令，並等待新標記與 `.done`／報告檔。
   - **達 3 輪上限**：第 3 輪結束仍有 blocking 分歧時立即停止，將爭議點與雙方證據交由使用者裁決。

## 6. Close reviewer pane & report summary

1. 流程結束（已收斂或達 3 輪上限交給使用者裁決）時，僅關閉本次第 3 節建立的 pane：
   `herdr pane close <reviewer-pane-id>`
   流程中途停下交由使用者處理時（reviewer `blocked`、第 4 節的 `idle` 停止、`review` 回傳 `BLOCKED`），或使用者明確要求保留時，留下該 pane；絕不關閉非本次流程建立的 pane。
2. 向使用者回報摘要：使用的 CLI 與 model、執行輪數、最終結論與收斂狀態、已修正項目與反駁項目（附證據）、待裁決事項（若有），以及 `/tmp/herdr-review/<run-id>/` 下的報告檔路徑供查閱。
