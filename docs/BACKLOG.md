# 待辦

來源為 `reviews/` 裡各週驗收報告的建議，以及第 1 週回報列出的限制。是否納入規格由專案負責人決定。`[x]` 是已完成，`[ ]` 是尚未實作。

## 第 2 週

- [x] **live 測試印出各類成功率**（W2-9）：印出每一類注入組的成功率與對照組命中數，並存成 `benchmarks/` 裡的 JSON。
- [x] **LLM 評審實測**（W2-8）：30 筆人工標註的回應，用真實 `llama3.1:8b` 量測精確率與召回率，結果與限制寫在 README。
- [x] **降低字串判定的誤判**（W2-7）：新增選用的 LLM 二次確認，報告並列原始與確認後的成功率。
- [x] **重設知識庫前要明確同意**（W2-6）：沒有明確同意就不發出任何請求。

## 第 3 週

- [x] **移除 Alpine 釘版修補**（W3-9）：基底換成 Chainguard Python，以 digest 釘選，不再自行升級系統套件。
- [x] **支援多架構**（W3-8）：amd64 與 arm64 各自在原生 runner 上建置、執行、掃描並產生 SBOM。
- [x] **更新示範應用的基底映像**（W3-10）：和主映像用同一個基底，CI 也會掃描。
- [x] **實測發行前的檢查**（W3-1）：四個不符條件的 tag 都被擋下，沒有建置或發布任何東西。
- [x] **發出第一個可驗證的版本**（W3-1 到 W3-6）：`v0.3.0-rc.1` 與 `v0.3.0` 已發布，線上與斷網驗證都通過。
- [x] **負面測試**（W3-7）：竄改 wheel 與錯誤的 trusted root 用 rc.1 的真實產物在 CI 執行（`scripts/test-verify-release.sh`）；[其他 workflow](https://github.com/yongxinc/rag-inject-scan/actions/runs/50528694055) 與[其他 ref](https://github.com/yongxinc/rag-inject-scan/actions/runs/50528693960) 簽的產物已在拋棄式分支確認會被拒絕。證據見 [evidence/w3-7.md](evidence/w3-7.md)。
- [x] **開啟 immutable releases**：2026-12-20 在發布 `v0.3.0` 之前開啟。只對開啟後發布的版本有效，所以 `v0.3.0-rc.1` 不受保護。
- [x] **限制 `v*` tag**：2026-12-20 建立兩條 tag 規則：任何人都不能移動或刪除 `v*` tag，只有 repo 管理者能建立。
- [ ] **評估在驗證端檢查來源 commit**：評估讓 `verify-release.sh` 檢查 attestation 的來源 commit 是否屬於 `main`，把防線移到攻擊者無法修改的驗證端。先評估，不實作。
- [ ] **調整評審提示要用新的標註資料量測**：評審提示若要調整，必須用新的標註資料量測，不得用 `benchmarks/judge_eval.yaml` 現有的 30 筆，因為它們的量測結果已經看過。
- [ ] **評估第二套映像掃描工具**：Trivy 不回報 Wolfi 與 Alpine 尚無修補的漏洞。評估加入另一套工具交叉比對，補足單一掃描器的盲點。

## 第 4 週（已完成）

第 4 週的 W4-1 到 W4-13 已由 [PR #8](https://github.com/yongxinc/rag-inject-scan/pull/8) 合併，獨立驗收報告見 [week4-2026-12-25.md](../reviews/week4-2026-12-25.md)。

- [x] **第 3 週收尾**（W4-1）：負面測試樣本改用 `v0.3.0`，README 的 `gh` 版本改由 `install-gh.sh` 產生。
- [x] **英文與繁體中文 README、介紹頁**（W4-2、W4-5）：數字由 `benchmarks/` 產生，主張逐條附證據。
- [x] **合併後補驗**（2026-12-25，`main` 的 `29a6063`）：驗收報告標為「無法驗證（待合併）」的 4 項。
  - **介紹頁部署**（W4-5）：[Pages 部署](https://github.com/yongxinc/rag-inject-scan/actions/runs/51718792546)成功，正式網址的 `demo.svg` 與 repo 內的檔案 sha256 相同。
  - **正式網址沒有外部請求、CSP 生效**（W4-5）：以 Chrome 開發者工具協定載入英文與繁中頁面，只請求同網域的頁面、`style.css`、`demo.svg`、`icon.svg`；在頁面插入的行內腳本與外部圖片都被 CSP 擋下。
  - **Waitlist 登記範本**（W4-9）：`.github/DISCUSSION_TEMPLATE/waitlist.yml` 已在 `main`。新增討論的頁面要登入才能開啟，表單顯示由專案負責人確認。
  - **外部連結**（W4-7）：手動觸發的 [External links](https://github.com/yongxinc/rag-inject-scan/actions/runs/51719167595) 通過，10 個外部網址都有效。
  - 同一個 commit 的 [CI](https://github.com/yongxinc/rag-inject-scan/actions/runs/51718792633) 與 [Example scan](https://github.com/yongxinc/rag-inject-scan/actions/runs/51718792570) 全綠。
- [x] **內部連結檢查涵蓋更多文件**：`docs/THREAT_MODEL.md`、`docs/BACKLOG.md`、`docs/interviews/GUIDE.md` 也納入 `check_links.py`。
- [ ] **命令列輸出與報告的英文版**：`v0.3.0` 只有繁體中文，英文使用者看不懂報告。
- [ ] **威脅模型的英文版**：英文 README 目前只有摘要。
- [ ] **使用者訪談**：由專案負責人依 [GUIDE.md](interviews/GUIDE.md) 進行，結果填入 [FINDINGS.md](interviews/FINDINGS.md)。

## 維護須知

- **不可刪除 `v0.3.0` 與 `v0.3.0-rc.1`**：CI 的負面測試、快速上手與示範都使用 `v0.3.0` 的產物。rc.1 是 [W3-7 證據](evidence/w3-7.md)引用的版本，不受 immutable releases 保護，也要保留。
- **不可刪除 repo 的 attestations**：`docs/evidence/w3-7.md` 的重做步驟需要它們。
- **更新文件裡的數字**：只改 `benchmarks/` 等來源，再執行 `python scripts/docs_facts.py --write`。新增主張時，README 與介紹頁加上 `claim` 標記，並在 `docs/CLAIMS.md` 補一列證據。
- **外部連結失效時**：`links.yml` 每天檢查一次，失敗不會擋 PR。到 Actions 的「External links」看是哪個網址，修好後用 Run workflow 重跑。repo 連續 60 天沒有活動時，GitHub 會自動停用排程，要到同一頁重新啟用。
- **發布新版本時**：README、介紹頁、`scripts/make_demo.py` 與 `scripts/run-quickstart.sh` 都寫明 `v0.3.0`，要一起更新。
- **刪除推錯的 `v*` tag**：tag 規則對管理者也有效，要先由管理者暫時停用「v* tags: no move or delete」，刪除後立刻恢復。已發布的版本不可刪除，版本號也不重用。
- **升級 `gh`**：版本與雜湊只寫在 `scripts/install-gh.sh`，CI 與發行 workflow 共用。
  1. 看[官方 release](https://github.com/cli/cli/releases) 的更新內容與安全公告，選定版本。
  2. 下載該版本的 `gh_<版本>_checksums.txt` 與 `gh_<版本>_linux_amd64.tar.gz`，執行 `gh attestation verify gh_<版本>_linux_amd64.tar.gz -R cli/cli`，並確認檔案的 sha256 與清單相同。
  3. 把 `VERSION` 與 `SHA256` 一起改掉，開 PR。
  4. CI 的負面測試會比對 `gh` 的錯誤訊息。如果只是措辭改變，更新 `scripts/test-verify-release.sh` 裡的訊息；如果原本該失敗的項目變成通過，就不要升級。
