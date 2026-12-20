#!/usr/bin/env bash
# 產生 release 頁面的說明。用法：release-notes.sh <release 資料夾>
# 需要 GITHUB_REF_NAME、GITHUB_REPOSITORY、IMAGE。
set -euo pipefail

cd "$1"
digest() { sha256sum "$1" | cut -d ' ' -f 1; }

cat <<NOTES
## 映像

\`\`\`
$IMAGE:$GITHUB_REF_NAME
$IMAGE@sha256:$(digest image-index.json)
\`\`\`

| 層 | digest |
| --- | --- |
| 多架構 index（請用這個拉取） | \`sha256:$(digest image-index.json)\` |
| linux/amd64 | \`sha256:$(digest image-linux-amd64.json)\` |
| linux/arm64 | \`sha256:$(digest image-linux-arm64.json)\` |

## 檔案

| 檔案 | sha256 |
| --- | --- |
NOTES
for file in *; do
  echo "| \`$file\` | \`$(digest "$file")\` |"
done
cat <<NOTES

## 驗證

使用前請先驗證，線上與離線的做法見 [README](https://github.com/$GITHUB_REPOSITORY/blob/$GITHUB_REF_NAME/README.zh-TW.md#驗證發行版)：

\`\`\`bash
scripts/verify-release.sh $GITHUB_REF_NAME
\`\`\`
NOTES
