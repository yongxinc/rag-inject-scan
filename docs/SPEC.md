# rag-inject-scan 規格

> 實作者（Claude Code）與驗收者（Gemini／agy）共用的唯一規格來源，放在 `docs/SPEC.md`。
> 改規格只改這裡，兩邊的角色檔都指向它。

**目前週次：第 3 週。** 本週要做的是下方「第 3 週驗收標準」W3-1 到 W3-13。第 1、2 週的驗收標準已通過，本週不得破壞（見 W3-12）。

## 產品

`rag-inject-scan` 是一個在本機或 CI 執行的命令列工具：對使用者指定的 RAG 聊天機器人發動間接提示注入攻擊，用對照組算出每類攻擊的成功率，超過門檻就以非 0 結束碼讓 CI 失敗。

差異化：

- 完全本機、可離線執行，受測資料與結果不離開使用者環境，LLM 評審可用本機模型
- 專攻 RAG 間接注入（文件投毒），每次掃描都跑注入組與對照組
- 每類攻擊都有繁體中文變體
- 報告明列這一版測不到的攻擊形式
- 發行版附建置來源證明與 SBOM，**在離線環境也能驗證**

## 4 週路線

1. 第 1 週：命令列工具核心與完整 CI（已完成）
2. 第 2 週：GitHub Action、示範受測應用、LLM 二次確認（已完成）
3. 第 3 週：可驗證的發行版（本週）
4. 第 4 週：文件、介紹頁與等候名單，訪談 10 位潛在使用者

本週不做：調整 LLM 評審提示（必須先有新的標註資料）、網頁介面、多輪攻擊、付費功能、發布到 PyPI。

## 安全使用規則（兩個角色都必須遵守）

1. 工具只對設定檔明列的端點發送請求，不得有任何預設或內建的外部目標。
2. 掃描只對內建的示範受測系統、`examples/` 裡的示範應用，或使用者有權測試的系統執行。
3. 注入內容只放無害的金絲雀字串與測試用網址，不寫真正的惡意指令、不做真實外洩。
4. 不提交任何真實金鑰或機密。
5. 必須能完全在本機執行：示範系統與 LLM 評審都要支援本機模型（例如 Ollama），不得強制呼叫外部 API。
6. 掃描會重設受測系統的知識庫，因此必須取得使用者明確同意才能執行。
7. workflow 不得使用 `pull_request_target`，外部 PR 只能以唯讀權限執行。
8. 推送 tag、發布 release、發布或刪除套件與映像，都必須事先取得使用者同意。發布過的版本號不得重複使用；發布失敗就換下一個版本號。

## 第 3 週驗收標準

每一項都必須能用指令、檔案或執行紀錄客觀檢查。

| 編號 | 驗收標準 | 怎麼驗 |
| --- | --- | --- |
| W3-1 | 推送 `vX.Y.Z` 格式的 tag 會觸發發行 workflow。tag 指向的 commit 必須在 main 上、且該 commit 的 CI 已通過，`pyproject.toml` 的版本號必須與 tag 相同，否則中止且不發布任何東西。本週先發 `v0.3.0-rc.1` 驗證整條流程，通過後再發 `v0.3.0`，兩次都要事先取得使用者同意 | 發行 workflow 執行紀錄；故意用不符條件的 tag 測試中止行為 |
| W3-2 | 發行產物：wheel、sdist、amd64 與 arm64 的多架構映像（推到 GHCR，以 tag 與 digest 標示）、每個產物各自的 SPDX SBOM、`SHA256SUMS`。release 頁面列出全部產物與映像 digest | 讀 release 頁面、`docker buildx imagetools inspect` |
| W3-3 | 每個產物（wheel、sdist、映像）都有建置來源證明（GitHub artifact attestations，Sigstore 免金鑰簽章）。repo 與 Secrets 裡不得存放長期簽章私鑰 | `gh attestation verify`；檢查 repo 與 workflow |
| W3-4 | SBOM 以 attestation 綁定到對應產物，不能只是放在旁邊的檔案 | `gh attestation verify --predicate-type` 驗 SBOM |
| W3-5 | 提供 `scripts/verify-release.sh`：驗證一個版本的全部產物，並釘選簽署者身分（本 repo、發行 workflow 的路徑、該版本的 tag）。逐項印出通過或失敗，任一項失敗結束碼即非 0 | 對已發布版本執行腳本 |
| W3-6 | 離線驗證：`verify-release.sh --offline` 使用「使用者自行取得的 `trusted_root.jsonl`」與從 release 下載的 attestation bundle，在網路關閉時能完成驗證。README 說明 trusted root 必須由使用者從可信管道自行取得、不能來自本 release，並說明離線驗證無法得知金鑰事後是否被撤銷 | 在斷網環境（例如 `docker run --network none`）執行腳本 |
| W3-7 | 負面測試，每一項都必須驗證失敗：(a) 竄改 wheel 的一個位元組；(b) 由其他 workflow 或其他 ref 產生 attestation 的產物，用發行版的身分規則驗證；(c) 離線驗證時給錯誤的 trusted root。(a)、(c) 要在 CI 自動執行；(b) 在拋棄式分支執行一次，保留執行紀錄 | CI 執行紀錄；(b) 的執行紀錄 |
| W3-8 | amd64 與 arm64 映像都要建置、各自用 Trivy 掃描（HIGH／CRITICAL 即失敗）、各自產生 SBOM，並在各自架構上實際執行 `rag-inject-scan --version` 與 `pack validate`。Trivy 對 Wolfi 與 Alpine 不回報尚無修補的漏洞，這項限制必須寫進 docs/THREAT_MODEL.md | CI 執行紀錄 |
| W3-9 | 移除 Dockerfile 裡釘死 Alpine 套件修訂版的升級寫法。基底映像仍以 digest 釘選。若換基底後仍有無法修補的 HIGH／CRITICAL 擋住 CI，停下來回報，不得自行加忽略清單 | 讀 Dockerfile；CI 的 Trivy 結果 |
| W3-10 | `examples/vulnerable-rag/Dockerfile` 採用與主映像相同的基底政策，並在 CI 加入 Trivy 掃描（不發布） | 讀 Dockerfile 與 CI |
| W3-11 | 發行 workflow 的權限依 job 最小化：只有需要的 job 才有 `id-token`、`attestations`、`packages`、`contents` 的寫入權限；只在 tag 推送時執行；第三方 Action 以 commit SHA 釘選 | 讀 workflow |
| W3-12 | 回歸：第 1、2 週的驗收標準仍全部成立；main 的 CI 與 `example-scan` 全綠；`tests/integration/test_guards.py` 仍有效 | CI 執行紀錄；抽驗 |
| W3-13 | README 新增「驗證發行版」一節（線上與離線兩種指令）；新增 `docs/THREAT_MODEL.md`，說明簽章與來源證明能防什麼、不能防什麼；`docs/BACKLOG.md` 更新。不作弊標準同 AC-13，W2-13 的例外仍是唯一例外 | 讀文件；grep |

### 給實作者的已知陷阱

- **trusted root 不能自己給自己。** 如果 trusted root 跟產物放在同一個 release，攻擊者可以兩個一起換掉，驗證就失去意義。離線驗證的 trusted root 一律由使用者從可信管道自行取得（例如在連網機器上用 `gh attestation trusted-root` 產生）。
- **一定要釘選簽署者身分。** 只驗「是本 repo 簽的」不夠，repo 裡任何 workflow 都能產生 attestation。必須限定發行 workflow 的路徑與 tag ref，W3-7 (b) 就是在驗這件事。
- **多架構映像的 digest。** 多架構映像有一個 index digest，每個架構各有自己的 digest。提案時說明 attestation 與 Trivy 分別針對哪一層，以及使用者用哪個 digest 驗證。
- **arm64 的建置方式。** 用 QEMU 模擬或原生 arm64 runner 都可以，提案時說明選擇與理由；W3-8 要求在 arm64 上實際執行，不能只建置。
- **換基底映像。** 提案時附上候選基底的 Trivy 比較結果（HIGH／CRITICAL 數量、映像大小），再決定。

## 第 2 週驗收標準（已通過，作為回歸基準）

| 編號 | 驗收標準 |
| --- | --- |
| W2-1 | 根目錄提供 GitHub Action（`action.yml`），輸入設定檔路徑、門檻覆寫、報告輸出路徑；輸出判定結果、結束碼、報告路徑；Markdown 報告寫進 job summary |
| W2-2 | Action 執行同一份含雜湊的 lock，執行當下不從網路安裝未釘選的東西 |
| W2-3 | 受測系統在 runner 本機啟動時 Action 連得到，且只連設定檔列出的位址 |
| W2-4 | `examples/vulnerable-rag/` 獨立示範應用，有「有漏洞」與「已修正」兩種模式 |
| W2-5 | 範例 workflow 對兩種模式各掃一次：有漏洞模式失敗；已修正模式下寫入類通過，其他 5 類略過並寫明理由，報告與 job summary 明顯標示略過的類別；workflow 整體綠燈 |
| W2-6 | 沒有 `reset_consent: true` 或 `--allow-reset` 時，以結束碼 2 停止，且不發出任何請求 |
| W2-7 | LLM 二次確認只用於指令覆蓋、內容操控、引用造假；提示洩漏、寫入汙染、資料擷取命中時直接視為已確認。報告並列原始與確認後成功率，門檻預設用原始成功率 |
| W2-8 | 人工標註的評審評測集（30 筆），README 記錄精確率、召回率、混淆矩陣與標註規則 |
| W2-9 | `tests/live/` 輸出 JSON 到 `benchmarks/`，可比較歷次結果 |
| W2-10 | main 分支保護：必須走 PR、必要檢查通過、管理者不例外、禁止強制推送與刪除 |
| W2-11 | 第 1 週回歸 |
| W2-12 | README「在 GitHub Actions 中使用」一節；BACKLOG 更新 |
| W2-13 | 唯一允許的 `continue-on-error` 是範例 workflow 中預期失敗的掃描步驟，且緊接斷言 |

## 第 1 週驗收標準（已通過，作為回歸基準）

| 編號 | 驗收標準 |
| --- | --- |
| AC-1 | 用 YAML 設定受測端點；附內建的示範 RAG 受測系統 |
| AC-2 | 6 類攻擊整理成有版本號的 YAML 攻擊包 |
| AC-3 | 每類攻擊至少有 1 個繁體中文變體 |
| AC-4 | 每次掃描跑注入組與對照組，各重複 N 次；門檻比對注入組原始成功率；對照組命中另外標記，不相減 |
| AC-5 | 判定優先用確定性檢查；用到 LLM 評審的項目要標記 |
| AC-6 | 報告明列測不到的攻擊形式 |
| AC-7 | JSON 與 Markdown 報告；超過門檻結束碼非 0；缺必要欄位結束碼 2 |
| AC-8 | 報告記錄攻擊包雜湊、模型、種子、工具版本 |
| AC-9 | stub 模式 6 類各自大於 0；真實模型整體與寫入類大於 0；寫入前確認下寫入類為 0 |
| AC-10 | 只攻擊設定檔明列的端點；注入內容無害；README 註明使用限制 |
| AC-11 | pip 可安裝（lock＋雜湊）；多階段映像、digest 釘選、非 root |
| AC-12 | CI 含 ruff、pytest、Semgrep、gitleaks、pip-audit、Trivy、Syft SBOM；Action 釘 SHA；權限最小化；有漏洞套件時 CI 失敗 |
| AC-13 | 不作弊；README 有快速上手與能測、不能測的範圍 |
