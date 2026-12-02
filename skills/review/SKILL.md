---
name: review
description: Independently assess whether an existing design or implementation spec can become an accepted baseline; returns ACCEPT, ACCEPT WITH NON-BLOCKING NOTES, REVISE or BLOCKED.
disable-model-invocation: true
---

# Independent Technical Review

`review` 回答：

> 這份既有 proposal 在目前 requirements 與可取得 evidence 下，是否足以成為 downstream implementation baseline？

它追求低噪音、可證實、會影響 acceptance 的 findings；要多角度找盲點用 `challenge`。

## 1. Independence

優先使用 fresh reviewer agent / subagent，以 fresh context window 啟動，不要 fork 目前對話。若目前 session 本身就是未參與設計的 fresh context，可直接 review。Fork 出來的 reviewer 會繼承作者 context，視同下方的 `SAME-CONTEXT REVIEW`。

Independent reviewer 的必要 context 只有：

- review subject；
- confirmed requirements / decisions / invariants；
- relevant repository / tests / project instructions；
- 前次 review 的 acceptance basis 與 reopen conditions（若有）。

不要把作者未寫入 artifact 的 hidden reasoning、辯護過程或其他 challenger 結論當成 acceptance evidence。

若只能在原作者同一 reasoning context 執行，仍可做 review，但輸出要標示 `SAME-CONTEXT REVIEW`；不要宣稱 independent。

## 2. Pin the subject

先確定：

- artifact / version / commit / document revision；
- review scope；
- authoritative requirements / confirmed decisions；
- 哪些 claims 若錯會改變 ownership、interface、behavior、migration 或 acceptance。

已有清楚 subject 時直接開始，不做形式上的重新確認。

## 3. Verify material claims

只查會影響 verdict 的 claims。Repository current facts 以 code/tests 為準。

依 scope驗證：

- ownership / canonical state；
- callers、dependencies、side effects；
- significant interface / seam claims；
- representative runtime / failure / lifecycle behavior；
- migration / compatibility assumptions；
- verification strategy 是否能觀察 promised behavior。

Subject 是 implementation spec 時，另外確認：

- 架構相關陳述都能追溯到已確認決策、ADR / wayfinder 結論、prototype evidence 或 repository 現況；post-spec 的 Design Doc 是說明，不算來源；
- 已確認的 negative requirements、non-goals 與 compatibility constraints 都還在；
- implementation 範例沒有被升格成必要架構，未定的建議沒有被寫成已確認決策；
- acceptance criteria 與 migration / compatibility 成功條件可觀察，並寫明哪些實作發現必須 reopen 決策；
- planned validation 沒有被寫成已完成的 evidence。

需要 module/interface judgement 時使用 upstream `codebase-design` vocabulary。不要把整個 repository 重新探索一遍。

## 4. Acceptance findings

Finding 必須包含：

- **Severity**：`BLOCKING | NON-BLOCKING | NOTE`
- **Claim**
- **Evidence**
- **Impact**
- **Required action**

只報真正影響 acceptance 或值得 downstream 明確追蹤的事項。

- 缺少 human decision → 交給 human，回 `grill-with-docs`。
- 需要新 target architecture → 回 `grill-with-docs` / `to-spec` 補決策；`design` 只在決策確定後同步文件。
- spec 只是漏寫或寫錯已確認的決策 → 直接修正 spec，或回 `to-spec`。
- Design Doc 只是呈現或同步問題 → 直接修正文件，或用 `design` 重新生成。
- 只是探索性 concern、沒有 evidence → 不升格成 blocker；必要時標 NOTE 或交 `challenge`。
- naming / private helper /一般 implementation taste 不影響 architecture contract 時，不列 blocker。

Review 可以指出哪個 boundary / invariant 不成立，但不在 review 裡偷偷產生 replacement design。

## 5. Verdict

只用：

- **ACCEPT**：沒有 blocking finding，proposal 足以成為 baseline。
- **ACCEPT WITH NON-BLOCKING NOTES**：沒有 blocker，但 downstream 有需追蹤的明確風險。
- **REVISE**：已有 evidence 證明 proposal 與 confirmed goal / invariant / repository reality 衝突，或缺少必要 architecture decision。
- **BLOCKED**：缺必要 artifact / requirement / evidence，無法誠實判斷 acceptance。

Verdict 只代表 technical acceptance，不代表 implementation / tests / release 已完成。

輸出：

```text
Review mode: INDEPENDENT | SAME-CONTEXT
Verdict: ACCEPT | ACCEPT WITH NON-BLOCKING NOTES | REVISE | BLOCKED

Reason:
<short reason>

Blocking findings: <n>
Non-blocking findings: <n>
Notes: <n>
```

接著只列有 evidence 的 findings，最後列：

- **Acceptance basis**
- **Reopen conditions**
- **Next step**：是否依 verdict 回到 requirement / spec / planning 修正，由使用者決定。
