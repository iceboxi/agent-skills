# Agent Environment

個人的跨裝置 agent engineering environment。這個 repository 以 Matt Pocock skills 作為 pinned upstream base，只保留 upstream 沒有的 local skills 與少量 global overlay。

- Matt Pocock skills = generic engineering workflow base
- local skills = 獨立 Design Doc artifact / 手動 cleanup / 手動 HTML report / iOS app 首次上架
- `instructions/common.md` = 輕量 workflow / Apple-platform overlay
- `skills-manifest.json` = 決定哪些 upstream skills 會被安裝
- Git submodule gitlink = upstream 版本唯一 pin

Matt upstream 採 MIT License；upstream 原始內容保持在 submodule，不直接修改。

## Layering

~~~text
Matt upstream
├─ ask-matt / setup-matt-pocock-skills
├─ grilling / grill-me / grill-with-docs / domain-modeling
├─ research / diagnosing-bugs
├─ codebase-design / improve-codebase-architecture
├─ prototype / tdd / wayfinder
├─ to-spec / to-tickets
├─ implement / implement-spec / code-review
├─ triage / pr / wizard
├─ handoff / teach / wait-what / to-questionnaire
└─ retro / writing-for-agents

Our local skills
├─ design       # optional standalone post-spec/post-tickets Design Doc
├─ cleanup      # manual .scratch working-artifact cleanup
├─ report       # manual HTML report from a bundled template
└─ app-store-release  # fastlane templates for a new app, what the ASC API key can and cannot do, traps

Lightweight overlay
└─ instructions/common.md
   ├─ Engineering Rules / UI Rules
   ├─ Workflow Overlay
   ├─ Phased Delivery Overlay
   ├─ Prototype / Verification Overlay
   ├─ Temp Artifact Overlay
   └─ Code Navigation
~~~

原則：**沒有新的 authority / artifact，就不要 fork upstream skill。** 平台差異、handoff 差異與 verification nuance 優先寫成短 overlay；只有 upstream 無法表達的正式流程才保留 local skill。

## Main engineering flow

不知道該用哪支 skill 時，直接使用 upstream router：

~~~text
$ask-matt
~~~

工程主流程依 Matt upstream 的預設分工：

~~~text
grill-with-docs / decisions
        ↓
      to-spec
        ↓
     to-tickets
        ├──────────────→ implement / implement-spec → code-review
        │
        └── 需要獨立 Design Doc 時（使用者指定）
                         ↓
                       design
                standalone Markdown
                         ↓
                implement / implement-spec → code-review
~~~

小型 single-context 工作可照 upstream 跳過不必要的 ticket 拆分。使用者要求把 spec 拆成多個 phase 時，依 `instructions/common.md` 的 Phased Delivery Overlay：spec 定義每個 phase 的範圍與 exit check，tickets 歸屬到 phase；要逐 phase 落地時用 `implement` 逐張處理該 phase 的 tickets，每個 phase 自己的 branch 與 PR，`implement-spec` 維持 upstream 的整份 spec 一條 integration branch。`design` 則依自己的 skill 規則直接沿用 spec 的 phases。

`design` 把已確立的決策、spec 與工作拆分整理成可獨立閱讀、不露出 ticket 的固定格式 Design Doc，只整理不重新設計；規則見 `skills/design/SKILL.md`。Implementation 仍依 spec 和確認過的工作規劃。

`report` 僅在使用者明確呼叫 `$report` 時執行：把討論完的結果依要求做成 HTML 報告。樣式與檢視模式由 `skills/report/templates/` 裡選定的範本決定，內容只放這次要求需要的。新增範本只要放進一個 HTML 檔，開頭註解寫明版型、模式與驗證方式。

`cleanup` 也僅在使用者明確呼叫 `$cleanup` 時執行：檢查 `.scratch` 工作單位後提出 dry-run 清單，每項刪除或搬移都要另外確認。

`app-store-release` 由 agent 自行觸發：app 首次上架、還沒有 fastlane，或使用 fastlane 和 App Store Connect API 出問題時使用。之後的改版照各專案在首次上架時寫下的 `docs/release.md`。新專案從 `skills/app-store-release/templates/` 複製 fastlane 設定，API key 與審查聯絡人放在每台電腦一份、repo 之外的 `~/.appstoreconnect/asc.env`。能力表分辨哪些能用 API key 完成、哪些要 Apple ID 或網頁。範本改動後跑 `skills/app-store-release/tests/templates_test.rb`；它需要 Ruby 與 `ASC_OPENAPI_SPEC`（指向 Apple 的 OpenAPI 規格檔），不在 `./agent-skills verify` 與 CI 的範圍內，跑法見 `skills/app-store-release/template-maintenance.md`。支援與隱私權頁面的放法也在這裡。

Repository current-state inspection 沒有獨立 skill；各 workflow 直接依需要讀 code/tests。Design Doc 沒有 maintenance mode：來源變動後用 `design` clean room 重新生成；小幅修正直接編輯文件。

`prototype`、`tdd`、`wayfinder` 直接使用 upstream 版本；Apple/legacy/architecture-specific 差異由 `instructions/common.md` 補充，不維護 local fork。

Side paths:

- hard bug / flake / perf regression → diagnosing-bugs
- architecture health survey → improve-codebase-architecture
- huge route-invisible effort → wayfinder
- external technical fact → research
- runnable design / runtime / UI uncertainty → prototype
- test-first behavior work → tdd
- stateful learning → teach
- explanation did not land → wait-what
- GitHub/GitLab issue or external PR/MR intake → triage
- PR/MR reviewer summary → pr
- human-only provisioning / credentials / dashboard → wizard
- knowledge only another person has → to-questionnaire
- coding-session retrospective → retro

GitHub、GitLab、local files 可以依專案分別設定；不同 repository 的 tracker / credentials / workflow 不混用。

## Temp artifact overrides

Matt upstream 的 artifact 位置原則上不改，只把兩種容易找不到的暫存輸出導到 `<repo-root>/.scratch/artifacts/` 底下：`handoff/`、`architecture/`（`improve-codebase-architecture` 的報告）；`research` 依 upstream 沿用專案既有慣例；完整規則見 `instructions/common.md` 的 Temp Artifact Overlay。Local `report` 輸出到 `.scratch/artifacts/report/`；`design` 沒有專案 convention 時寫在選定計畫的根目錄（常見是 `.scratch/<plan>/`）。

`.scratch/artifacts/*` 視為 non-canonical working state，不自動修改 tracked `.gitignore`、也不預設 commit。

## Skill sources

Local skills：

~~~text
skills/design/
skills/cleanup/
skills/report/
skills/app-store-release/
~~~

Upstream skills：

~~~text
upstream/mattpocock-skills/
~~~

實際曝光哪些 upstream skills 由 `skills-manifest.json` 控制。Installer 會把 local + manifest-selected upstream skills 合併成一個 catalog；名稱衝突會直接失敗，不做隱式 override。

## Command-line interface

日常只需要三個指令：

~~~text
./agent-skills install
./agent-skills update
./agent-skills verify
~~~

- **install**：第一次安裝或修復目前 checkout 宣告的 environment。
- **update**：更新本 repo、同步已鎖定的 Matt submodule 版本、reconcile installation 並驗證；不自動升級 Matt、不 Commit／Push。
- **verify**：唯讀檢查 upstream pin、installer tests、symlinks / manifest，不初始化或修復檔案。

`test`、`upstream` 不屬於公開 CLI；底層 Python commands 保留供 installer 開發與 troubleshooting。

## New device installation

需要 Git、Python 3.10+，並且能連到 GitHub。

~~~sh
git clone --recurse-submodules https://github.com/iceboxi/agent-skills.git ~/Documents/agent-skills
cd ~/Documents/agent-skills
./agent-skills install
~~~

若 clone 時沒有帶 `--recurse-submodules`，`install` 會自行初始化 parent repo pin 指定的 upstream revision。

Installer 使用 symlink，不複製 skill files：

~~~text
~/.agents/skills/<name>     # Codex and Cursor
~/.claude/skills/<name>     # Claude Code
~/.gemini/config/skills/<name> # Antigravity
~/.codex/AGENTS.md
~/.claude/CLAUDE.md
~/.gemini/GEMINI.md           # Antigravity global rules
~~~

`install` 會先跑 tests，再 reconcile，並用同一組 `--home` / `--tools` 驗證剛套用的連結。從舊版升級時，同一 repo 管理的 symlink 可自動 retarget；已移除的 managed skill link 會被清理；skill 刪除後只因 `.DS_Store` 等 ignore 檔案而留下的目錄，不算 local skill。舊路徑 `~/.codex/skills`、`~/.cursor/skills`、`~/.gemini/antigravity-cli/skills` 列為 retired root：其中指向本 repo 的 symlink 會在 `install` / `update` 時清理（即使該 skill 名稱仍在 manifest），`verify` 只報告殘留。第三方 symlink、一般檔案及目錄不會刪除；遇到非本 repo 管理的同名項目會停止安裝。

**安裝路徑取捨：** 預設 Codex 與本機 Cursor 共用 `~/.agents/skills`，Claude Code 使用 `~/.claude/skills`，Antigravity 使用 `~/.gemini/config/skills`。Cursor 可能會同時掃描 `~/.claude/skills`；是否去重取決於 CLI 版本，這個策略不保證 Cursor 完全不會重複發現。另外，Cursor Cloud Agents 的個人 Skills 同步可能需要 `~/.cursor/skills`；本預設不涵蓋此情境。遷移前使用 `./agent-skills install --dry-run` 檢查清理計畫。

Antigravity 使用相同的 `SKILL.md` catalog 與 symlink 管理，安裝到 `~/.gemini/config/skills`；全域 instructions symlink 到 `~/.gemini/GEMINI.md`（Antigravity 的全域 rules 檔）。

想只看 installation plan：

~~~sh
./agent-skills install --dry-run
~~~

## Tool detection

`install` / `update` / `verify` 預設只處理「這台電腦有安裝」的工具，沒偵測到的工具不建立任何目錄或連結：

| Tool | 偵測條件（任一成立） | Skills | 全域 instructions |
| --- | --- | --- | --- |
| codex | `~/.codex` 存在，或 `codex` 在 PATH | `~/.agents/skills` | `~/.codex/AGENTS.md` |
| claude | `~/.claude` 存在，或 `claude` 在 PATH | `~/.claude/skills` | `~/.claude/CLAUDE.md` |
| antigravity | `agy` 在 PATH（不看 `~/.gemini`，因為舊 Gemini CLI 也會留下它） | `~/.gemini/config/skills` | `~/.gemini/GEMINI.md` |
| cursor | `~/.cursor` 存在，或 `cursor` 在 PATH | `~/.agents/skills`（與 Codex 共用） | 無 |

PATH 檢查只在安裝到真實 `$HOME` 時使用（`--home` 指定其他目錄時只看標記目錄，所以 antigravity 需用 `--tools antigravity` 指定）。每次執行都會印出 `Tools:` 與 `Skipped:`，可以分辨「沒裝所以跳過」與「偵測失敗」。

```
./agent-skills install --tools all            # 不偵測，全部安裝
./agent-skills install --tools claude,codex   # 只裝指定工具
```

已偵測過、之後才移除的工具，既有連結不會被刪除或重建；repo 已移除的 skill 連結仍會被清理。

**不要直接編輯全域 instructions**：`~/.codex/AGENTS.md`、`~/.claude/CLAUDE.md`、`~/.gemini/GEMINI.md` 都是指向 `instructions/common.md` 的 symlink，從工具內（例如 `/memory` 或 rules 設定）編輯會寫進本 repo，導致 `update` 因 working tree 有變更而停止。要改規則請改 `instructions/common.md` 後 commit。

## Normal update

平常不要再手動記 `git pull`、submodule、test、verify：

~~~sh
cd ~/Documents/agent-skills
./agent-skills update
~~~

`update` 會：

1. 確認 tracked working tree 沒有未提交修改。
2. `git pull --ff-only` 更新本 repo。
3. checkout parent repo 已信任的 Matt submodule pin。
4. 驗證 Matt checkout 與 Repository pin 一致。
5. 執行 tests → reconcile installation → verify。

日常 update 不會檢查 Matt 最新版本、不變更 upstream pin，也不自動 Commit / Push。Matt 新版本由維護者另外評估，確認後再透過 Git 更新並發布 pin。

## Upgrading the upstream pin

`.github/workflows/check-matt-upstream.yml` 每週比對 pin 與 Matt `main`，有新版本時開一個 issue（已開的會更新），不會自動升級。評估後要升級時：

~~~sh
python3 update_upstream.py            # 只比對版本
python3 update_upstream.py --update   # checkout 最新 main，並驗證 manifest 選用的 skills
git add upstream/mattpocock-skills
git commit
./agent-skills install
~~~

`install` / `verify` 以 HEAD 記錄的 pin 為準，所以要先 commit 再執行。新增或移除的 upstream skill 另外改 `skills-manifest.json`。

`.github/workflows/installer-tests.yml` 在 push 到 `main` 與相關檔案的 PR 上執行 installer tests。

## Health check

環境看起來不對時：

~~~sh
./agent-skills verify
~~~

它唯讀檢查 Matt submodule pin、執行 installer/unit tests，並驗證實際安裝環境。一般使用者不需要分辨底層的 `test` / `verify`。

底層 troubleshooting：

~~~sh
python3 -m unittest discover -s tests -v
python3 install.py --dry-run
python3 install.py --verify
~~~

## Adding or removing upstream skills

不要複製 upstream skill。編輯 `skills-manifest.json` 的 `upstream.skills`，然後：

~~~sh
./agent-skills install --dry-run
./agent-skills install
~~~

## Adoption / conflicts

預設遇到一般檔案、一般目錄或非本 repo 管理的同名 symlink 就停止，不 force overwrite。

完全相同的既有 skill / global instruction 可明確採用：

~~~sh
./agent-skills install --adopt-identical --dry-run
./agent-skills install --adopt-identical
~~~

既有 global instructions 若完整文字已包含在 `instructions/common.md`：

~~~sh
./agent-skills install --adopt-instructions --dry-run
./agent-skills install --adopt-instructions
~~~

採用前的原檔會備份到 `~/.local/share/agent-skills/backups/`。

## Local skill contract

只有真正由本 repo 維護的 local skill 需要：

~~~text
skills/<name>/SKILL.md
skills/<name>/agents/openai.yaml
~~~

Installer 會驗證 local metadata。Upstream skill 使用 Matt 自己的 `SKILL.md` invocation metadata，不要求我們額外包一份 `agents/openai.yaml`。

手動呼叫限定（`cleanup`、`design`、`report`）必須兩邊同時設定，installer 會驗證兩者一致：

```
SKILL.md frontmatter          disable-model-invocation: true      # Claude Code
agents/openai.yaml            policy.allow_implicit_invocation: false   # Codex
```

## Project bootstrap and trackers

Matt 的 `setup-matt-pocock-skills` 也會被安裝。它目前支援 GitHub、GitLab、local files 或其他 tracker convention。這些是 project-local configuration，不寫回本 agent-skills repo。

例如：

- NovelReader：可以使用 GitHub issue / PR workflow。
- MobileApp：可以使用 GitLab 或 local-file workflow。

兩個 project 的設定彼此獨立。

## Ownership summary

~~~text
Upstream generic engineering discipline
    → mattpocock/skills submodule

Our local skills (design / cleanup / report / app-store-release)
    → skills/

Our lightweight behavioral differences
    → instructions/common.md

Which upstream skills are active
    → skills-manifest.json

Which upstream revision is trusted
    → Git submodule gitlink

Project-specific build/ownership/tracker rules
    → each project's AGENTS.md / repository docs
~~~
