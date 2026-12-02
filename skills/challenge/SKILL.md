---
name: challenge
description: Stress-test an existing design, spec or Design Doc from several independent perspectives; returns a consolidated challenge set, not a verdict.
disable-model-invocation: true
---

# Design Challenge

用多個彼此獨立的角度檢查既有 Design Doc / spec / technical proposal，目標是**找盲點並強化設計**；輸出是 challenge set，acceptance verdict 屬於 `review`。

這是高-recall critique pass：可以提出值得調查的 hypothesis，但要和已證實的 finding 分開，speculative concern 不寫成 repository fact。

## 1. Choose perspectives

依 scope 選 3–6 個真正不同、在這份 design 有實際 failure mode 的角色，不湊數。常用 perspectives：

- **Architecture / ownership**：state、workflow、policy owner，dependency direction，module depth / locality；
- **Interface / seam**：consumer surface、protocol placement、adapter necessity、cross-language contract；
- **Runtime / lifecycle**：ordering、retry、timeout、concurrency、callback lifetime、background / device behavior；
- **Migration / compatibility**：coexistence、cutover、rollback、state transfer、legacy contract；
- **Verification**：characterization、regression seam、independent oracle、device-only evidence；
- **Simplicity / extensibility**：speculative abstraction、middle-man layers、shotgun surgery、representative change locality。

## 2. Independence

每個 perspective 交給不同的 fresh agent / subagent 並行執行，以 fresh context window 啟動。Fork 目前對話會繼承作者的 reasoning，失去獨立性。

每個 challenger 只拿：

- review subject（Design Doc / proposal）；
- confirmed goals、scope、constraints、accepted decisions；
- repository 與 project instructions，讓 factual challenge 能自行查證；
- 自己的 perspective brief。

其他 challenger 的 findings、作者沒寫進 artifact 的辯護 reasoning，都不給。

harness 無法建立獨立 agent 時，改做明確分隔的 sequential perspective passes，並在輸出標示 independence 已降級。

## 3. Challenger contract

每個 challenger：

1. 先查 facts，再 challenge。
2. 需要 module / interface vocabulary 時使用 `codebase-design`；repository 外的 technical fact 用 `research`；paper reasoning 回答不了的 runtime / UI / integration question 指向 `prototype`。
3. Product / engineering trade-off 留給 human 決定。

每個 finding 寫：

- **Perspective**
- **Challenge**
- **Type**：`EVIDENCE GAP | DESIGN GAP | HUMAN DECISION | VALIDATION GAP | HYPOTHESIS`
- **Evidence**：repository `file:line` / accepted requirement / doc section；hypothesis 可寫明尚無 evidence
- **Impact**
- **Question / next investigation**

可以提出 alternative shape 來暴露 trade-off，並標明它是待評估的選項，不是 accepted replacement design。

## 4. Synthesis

所有 perspective 完成後才合併：

- 去除換句話說的重複 finding；
- 保留不同角色對同一處的不同 failure mode；
- 標出彼此衝突的 challenger assumptions；
- 分成：
  - **Document correction**：不需要新 decision；
  - **Design gap**：回 `grill-with-docs` / `to-spec` 補技術決策；
  - **Human decision gap**：交給 human，用 `grill-with-docs` 問；challenger 不代答；
  - **Validation gap**：需要 research / prototype / characterization。

## 5. Output

先給 3–8 個最高價值的 challenges（依價值排序，不標 severity），再給完整 consolidated set，最後列：

- **Decisions to grill**
- **Design revisions suggested**
- **Validation work suggested**
- **What survived challenge**：重要、且沒有被任何 perspective 推翻的核心 decisions

哪些 findings 要處理由使用者決定。
