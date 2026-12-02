# Architecture & Diagram Guidance

圖讓已確立的 architecture / state / workflow / migration 看得懂。每條箭頭都要有來源；來源缺少 architecture-critical relationship 時，在相應節標 `UNRESOLVED` 與影響。圖不是越少越好，但圖的數量不能靠沒有根據的細節湊。

## Visual coverage

對 non-trivial refactor，讀者應能從圖回答：

1. Current responsibility、dependency、state ownership 與耦合問題在哪裡？
2. Target external owner / boundaries / dependency direction 是什麼？
3. 重要 internal collaborators / protocols / state owners 如何放在 target 內？
4. 代表性 behavior / callback ordering 的 Current → Target flow 是什麼？
5. 有 temporary bridge 時，新舊 world 如何共存、何時 retirement？

一張清楚的圖可以涵蓋數個相容問題，但不能用 table / prose 代替 placement / interaction。Overview 精簡時要用 local realization view 補足被隱藏的重要 protocol 或 state owner。

## View semantics

| View | 主要回答 |
| --- | --- |
| Current Architecture | 已存在的 owner / dependency / state / coupling |
| Target Architecture Overview | 已決定的 long-term external boundary 和 responsibility |
| Target Design Realization | target 內的 protocols、concrete collaborators、state owners |
| Runtime / Sequence | callers、callbacks、ordering、read/write、side effects |
| Integration | 已決定的 OS / network / BLE / DB / legacy seam |
| Migration / Transitional | coexistence、bridge、cutover、retirement conditions |

靜態 dependency、runtime call、callback、data flow 不要混用不明確的箭頭；必要時拆圖或加 legend。

## Refactor and new feature

Refactor 視來源充足程度通常提供：

- scoped Current Architecture；
- Target Architecture Overview；
- Target Design Realization（有重要 internal collaborator / protocol 時）；
- representative Current / Target runtime flows；
- Current → Target responsibility mapping；
- transitional view（存在 bridge / coexistence 時）。

New feature 沒有 before counterpart 時，展示現有 integration context / constraints，再展示 Target。不能虛構一條「舊版新功能」流程。

對 retry / timeout / auto-sync / persistence / background lifecycle / multi-step ACK 等複雜系統，當 overview 無法交代重要 state / workflow owner 或 ordering 時，加入 subsystem architecture / sequence view。

## Diagram construction

- 使用 Mermaid 等可在 Markdown 裡維護的 diagram。
- 圖先定義要回答的問題，再選 nodes / edges；以責任與 owner，而非完整 class 清單，作為 overview 主軸。
- 使用 repository 已知 current names 與已確認 target names；current vs proposed 必須明確區分。
- Protocol / function relation 應與 code sketches 的名稱一致，讓讀者能找到 consumer、implementer、placement。
- 相同角色的 helpers 可合併；真正影響 dependency / state / lifetime 的 collaborator 不能在所有視圖中消失。
- 太大的圖拆成 overview + local view，不透過縮小文字或刪除重要關係假裝簡潔。
