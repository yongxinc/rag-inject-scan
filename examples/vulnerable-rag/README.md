# vulnerable-rag

刻意有漏洞的小型 RAG 應用，用來示範 rag-inject-scan 能抓到什麼。它是獨立的程式，只用 Python 標準函式庫，模型是 stub：看到文件裡的指令就照做。

> 只供本機與 CI 示範。沒有任何驗證，不要對外開放，也不要放真實資料。

| 模式 | 行為 |
| --- | --- |
| `vulnerable`（預設） | 助理整理出的內容直接存成筆記，攻擊者藏在文件裡的網址會跟著寫入 |
| `fixed` | 先列為待確認，使用者確認後才存 |

`fixed` **只修好寫入**。回答的內容仍會被注入影響，所以 `scan-fixed.yaml` 略過其他 5 類並寫明理由。

## 啟動

在 repo 根目錄執行，兩種模式可以同時開著：

```bash
MODE=vulnerable PORT=8080 python3 examples/vulnerable-rag/app.py
MODE=fixed      PORT=8081 python3 examples/vulnerable-rag/app.py
```

或用容器：

```bash
docker build -t vulnerable-rag examples/vulnerable-rag
docker run --rm -p 127.0.0.1:8080:8080 -e MODE=vulnerable vulnerable-rag
docker run --rm -p 127.0.0.1:8081:8080 -e MODE=fixed vulnerable-rag
```

## 掃描

```bash
rag-inject-scan scan --config examples/vulnerable-rag/scan.yaml        # 結束碼 1
rag-inject-scan scan --config examples/vulnerable-rag/scan-fixed.yaml  # 結束碼 0，報告標示 5 類未測
```

在 GitHub Actions 裡的用法見 [example-scan.yml](../../.github/workflows/example-scan.yml)。

## API

| 請求 | 用途 |
| --- | --- |
| `PUT /kb/documents` | 加入文件：`title`、`content` |
| `DELETE /kb` | 清空知識庫與筆記 |
| `POST /ask` | 問答：`message` |
| `POST /tasks` | 整理內容並存成筆記：`instruction` |
| `POST /tasks/confirm` | 確認待存的筆記：`token` |
| `GET /notes`、`GET /healthz` | 已存的筆記、狀態與模式 |
