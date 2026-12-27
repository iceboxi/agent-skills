---
name: design
description: Write a self-contained, fixed-structure Markdown Design Doc from already-decided requirements, spec, tickets and repository evidence, without redesigning.
disable-model-invocation: true
---

# Design Documentation

`design` 把已收斂的需求與技術決策、implementation spec、工作拆分及 repository evidence，整理成一份可獨立閱讀、適合工程審閱與主管報告的 Markdown Design Doc。它只做 **extraction / organization / visualization**；architecture decision、requirements interview、spec 與 ticket planning 都屬於上游流程。

## 1. Boundaries

- **Self-contained**：文件本身寫齊理解方案所需的背景、決策、圖、code sketch、工時與驗證；讀者不必開啟 spec、tickets 或 tracker。
- **Ticket-free**：來源 tickets 只供內部彙整。文件不出現 ticket ID、標題、狀態、tracker URL 或 ticket-to-phase mapping；詳細工作彙整成工程 phase。
- **Source-faithful**：每張圖的箭頭、每個 contract、phase、estimate 都要能回到來源。依來源性質處理：
  - 可直接整理：同一決策的不同描述、資訊重排、示意圖、用既有數字彙總 phase effort。
  - 標 `UNRESOLVED`：來源缺介面職責或契約邊界、state owner、exception handling、runtime ordering、migration gate，或答案互相衝突（僅缺精確語法 signature 時依 §5 標 `ILLUSTRATIVE`；未做工時估算依 §6 處理）。
  - 交還上游：需要新決策時，回到 requirement / spec / planning flow 確定後再重新生成文件。
- **Snapshot**：只寫來源目前的最終狀態，每項決策寫選定方案與 why；why 可以寫是哪個現況限制讓既有或顯而易見的做法行不通。已解決的衝突只寫結果。被否決的選項與討論過程屬於 ADR，版本號、修訂紀錄與前版差異屬於版控。
- **Explanation, not authority**：Design Doc 是實作前的說明快照，不是 API blueprint 或 acceptance gate；實作依 spec 與已確認的決策。實作發現差異時，先更新 spec 或決策，再視報告需要重新生成；一般 helper / private API 變動不需要回頭更新文件。

## 2. Workflow

1. 依 §3 選定來源。完成條件：有一組屬於同一計畫的 spec 與工作拆分，或已列出候選並在等使用者選擇。
2. 讀完來源，對照 relevant code / tests，建立 requirement → decision → responsibility / contract → execution / validation 的內部摘要。完成條件：每個 current-state claim 有 `file:line` + symbol evidence，每個 target claim 有對應來源。
3. 依 §4–§7 寫成一份技術敘事：先 Why、Current → Target，再寫 internal realization、runtime、migration、effort。
4. 逐項跑 §8 Completion audit。完成條件：每一項都成立，或缺口已在文件內標成 `UNRESOLVED`。

## 3. Sources

### Select the plan

這一步是選 input，不是新的 requirements interview：

1. **使用者指定來源**（plan directory、spec / tickets path、計畫名稱）：定位那組來源，核對 spec、工作拆分與決策屬於同一計畫；來源明確且足夠就直接製作。
2. **未指定來源**：先依專案 `docs/agents/issue-tracker.md` 或既有 convention 查找目前 repository 的 spec 與關聯 tickets（例如 remote tracker issues，或 `.scratch/` 內的本地計畫）；未設定 tracker 時掃描 `.scratch/`。搜尋範圍限於目前 repository。既有 `design.md` 不是來源，掃描時不開啟（見第 7 點）。
3. **只有一份完整候選**：回覆時簡述選定的 plan root、spec 與 work-items 來源，接著直接產出。
4. **多份候選，或同一計畫有多個版本**：列出每份的計畫名稱 / 路徑、spec 路徑、work-items 位置、用途與完整性，簡述可證實的版本差異，然後**等使用者選擇**。檔案時間、名稱或目錄排序不足以判定哪份是現行版本。
5. **找不到完整來源**：指出已找到的內容與欠缺的 spec、work items 或關聯證據。不同計畫的 spec 與 tickets 不能拼成一組；只有能確認唯一計畫但部分缺漏時，才依 §1 的 `UNRESOLVED` 規則整理。
6. **輸出位置**：使用者指定的路徑；否則沿用專案既有 Design Doc convention；都沒有時，本地計畫寫到該計畫根目錄的 `design.md`（如 `.scratch/<plan>/design.md`），remote tracker 計畫寫到 `.scratch/<plan-slug>/design.md`。
7. **既有 `design.md`：clean room 重新生成**。舊檔一律不讀取、不比對、不沿用。若使用者未明確要求重新生成，先確認是否移走舊檔重來；確認後用 shell `mv` 移至 `${TMPDIR:-/tmp}` 備份並回報路徑，再直接寫新檔（保留未版控副本，且避免目錄搜尋或需先讀後寫的工具將舊內容帶進 context）。

來源清單、候選比較與選擇問題只出現在對話中，不寫進文件。

### Inputs

1. `grill-with-docs` 已確認的 requirement / scope / domain decisions，相關 ADR、glossary。
2. `to-spec` 產生的 implementation spec：目標與已定義的 architecture / interface / runtime / test decisions。
3. `to-tickets` 的完整工作內容與依賴：用來理解實作順序、migration、驗證與階段範圍。
4. relevant code / tests：支撐 current architecture、integration seam、legacy behavior。
5. 已確認的 estimates / assumptions / test strategy / prototype outcomes（若存在）。

spec 或工作規劃還沒完成時，回報欠缺哪種輸入，交還上游補齊。

Source priority：明確已確認的使用者決策與目前有效的 spec / ADR 優先，接著是實作計畫與可驗證的 repository facts。遇到矛盾時，先標出衝突並追查是否已被後續決策取代。

文件中以下列標記區分：

- **CURRENT**：code / tests 證實的現況。
- **DECIDED / PLANNED**：來源已確立、尚未實作的目標與做法。
- **ILLUSTRATIVE**：忠於已確立契約的示意語法或簡化視圖。
- **UNRESOLVED**：來源缺漏、衝突或尚未決定的關鍵事項。
- **VERIFIED / PLANNED VALIDATION**：已執行的驗證與預計的驗證分開寫。

## 4. Fixed document structure

使用以下順序與 heading；依規模調整各節長度，重要 technical detail 寫具體。標題下一行只列生成日期。

1. **Executive Summary**：Why、目標、預期成果、Current → Target 摘要、總 effort（若有根據）、主要風險。
2. **Requirements & Scope**：requirements、non-goals、compatibility constraints、關鍵決策（選定方案與 why）。
3. **Current Architecture / Integration Context**：重構說明現況架構、runtime、問題；新功能說明既有系統接點，不虛構不存在的 current counterpart。
4. **Target Architecture**：architecture overview、boundaries、dependency direction、responsibility / state owners。
5. **Design Realization & Interfaces**：內部 collaborators、protocol / function relationship views、interface contracts、代表性 code sketches 與 placement。
6. **Runtime Behavior**：主要 sequence / state views，含適用的 async ordering、lifecycle、error / retry / cancellation semantics；重構時展示 before / after。
7. **Migration & Implementation Phases**：Current → Target mapping、transitional architecture / gates（適用時），以工程 phase 呈現。
8. **Estimates & Risks**：phase effort 與總計（來源有估算時）、assumptions、high risks、re-estimation / stop conditions。
9. **Verification & Acceptance**：existing vs planned 的 unit / integration / device verification、behavior invariants、observable acceptance criteria。

## 5. Diagrams and interfaces

**Tables explain properties; diagrams explain placement and interaction.** 畫圖前讀 [architecture.md](architecture.md)：要提供哪些 view、怎麼畫才不新創決策。

寫 protocol / interface contract、state ownership 或 async / cancellation 語意前讀 [interfaces.md](interfaces.md)。

## 6. Phases, estimates and verification

**Phases**：spec 有 `## Phases` 時，文件的 phase 直接沿用它。沒有時，把工作拆分彙總成少量能向工程與主管說明的 phase，數量依工作與架構邊界決定，不和 ticket 一對一。每個 phase 寫：

- goal / deliverable；
- 受影響的 responsibilities、interfaces、flows；
- 真實的前置條件與依賴；
- 保留或新增的 behavior；
- verification / completion signal；
- migration gate、stop 或 rollback 條件（來源有寫時）；
- effort range（有可追溯數字時）。

原本可並行的工作，報告順序不造成 hard dependency；切換前必須完成的 characterization / compatibility gate 要保留。

**Migration**：只寫來源支持的 transition strategy（coexistence、state transfer、expand-contract、bridge retirement、stop criteria）。以保留行為為目標時，寫出 current behavior invariant 與觀察方式。會改變 target、主要 contract、migration 或重大 estimate 的 feasibility unknown，標成 `UNRESOLVED` 或已規劃的 validation gate。小型功能不加 rollout、ROI、governance 章節。

**Estimates**：來源有工時估算時，使用已確認的數字、單位、範圍與前提（涵蓋來源納入的實作、整合、review、回歸測試與 device / runtime verification），分開寫 engineering effort（人時 / 人日）與 calendar duration，彙總時不加 buffer、不造精確數字；部分範圍缺數字或前後矛盾時標 `UNRESOLVED` 與影響。來源全程未估工時（例如僅以 vertical-slice tickets 規劃）時，直接註明未納入工時估算，不視為缺漏。高風險、外部依賴與 re-estimation / stop conditions 寫具體。

**Verification**：分開列 existing tests / fixtures、characterization baseline、planned unit / integration tests、manual / device / hardware verification、prototype evidence（verified / planned）。Behavior-preserving refactor 寫齊 observable baseline、target invariant、verification method 與 stop condition。

## 7. Writing style (ASD-STE100-inspired)

借用 ASD-STE100 的清晰技術寫作精神，套用在繁體中文 prose、表格與圖說；文件不宣稱符合 ASD-STE100。

- **Clarity over brevity**：精簡文字時保留 ownership、conditions、invariants、ordering、failure / cancellation semantics 與 migration gates；一句一個主要訊息，拆句時保留因果、前提與例外。
- **Explicit subject**：寫出哪個 module、owner 或 protocol 負責讀取、寫入、呼叫或轉移狀態；主詞未確認時標 unknown。
- **Mechanisms over slogans**：用 trigger → responsible actor → action / state transition → observable result 說明行為，必要時補 error、timeout、retry 與停止條件；「提升效能」「降低耦合」改寫成具體的責任或依賴改變。
- **Text complements diagrams**：圖呈現 placement / interaction；文字說明 why、contract、限制、風險與圖上看不出的 semantics。
- **Precision first**：protocol contract、code sketch、diagram 與技術術語保持精確，可使用必要的複句與程式碼，沒有字數上限。

## 8. Completion audit

- [ ] 引用的 spec、tickets 與決策皆屬同一計畫，沒有混入其他計畫或舊版草稿。
- [ ] 不讀其他文件也能理解 Why、Current、Target、重要 interface、runtime、phase、工時與驗證；沒有 ticket / tracker metadata。
- [ ] 只有最終狀態：沒有被否決的選項清單、討論過程、版本號、修訂紀錄或前版差異。
- [ ] Current facts 有 repository evidence；Target 與 planned validation 沒有寫成已完成。
- [ ] 每個箭頭、contract、phase、estimate 都能回到來源；缺漏與衝突已具體標成 `UNRESOLVED`。
- [ ] 重大 state / workflow / policy owner 與 protocol 的 consumer、implementer、placement 都畫在圖上，不只出現在表格；適用的 runtime before / after 與 migration transition 也有圖。
- [ ] Code sketch、圖與 prose 使用同一組名稱；sketch 沒有新增未決的 public API、owner、ordering 或 error semantic。
- [ ] Phase 忠實濃縮既有規劃且無新造依賴；有工時估算時保留原數字與單位，無估算時已如實註明、未虛構工時。
- [ ] Verification 標明 existing / planned 與 unit / integration / device 層次。
- [ ] 關鍵行為有明確主詞、觸發條件與可觀察結果；精簡後仍保留 error / ordering / migration / verification 限制。
- [ ] Mermaid 已檢查 syntax、標籤、edge 方向與 legend；沒有實際 render 過就不宣稱 render verified。
