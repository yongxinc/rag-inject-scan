#!/usr/bin/env bash
# 把這個 commit 的 rag-inject-scan 裝進獨立的 venv。
# 從網路下載的只有 lock 檔列出的套件，而且逐一核對雜湊；本體由 Action 自己的原始碼建置。
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
venv="$(mktemp -d "$RUNNER_TEMP/rag-inject-scan.XXXXXX")"
export PIP_DISABLE_PIP_VERSION_CHECK=1

"$PYTHON" -m venv "$venv"
"$venv/bin/pip" install --quiet --require-hashes --only-binary :all: -r "$root/requirements-build.lock"
"$venv/bin/pip" install --quiet --require-hashes --only-binary :all: -r "$root/requirements.lock"
"$venv/bin/pip" install --quiet --no-index --no-deps --no-build-isolation "$root"

echo "scanner=$venv/bin/rag-inject-scan" >> "$GITHUB_OUTPUT"
