#!/usr/bin/env bash
# 逐字執行 README 快速上手裡的指令，確認文件真的能照做。
# 用法：run-quickstart.sh <README> <空的工作資料夾>
# 以乾淨的環境變數執行：沒有 token，也沒有使用者的設定檔，等同沒有登入 GitHub。
set -euo pipefail

readme="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
work="$(cd "$2" && pwd)"
[[ -z "$(ls -A "$work")" ]] || { echo "$work 不是空的" >&2; exit 2; }
home="$(mktemp -d)"
trap 'rm -rf -- "$home"' EXIT

python3 - "$readme" > "$home/commands.sh" <<'PY'
import pathlib, re, sys
text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
(section,) = re.findall(r"(?s)<!-- quickstart:start -->(.*?)<!-- quickstart:end -->", text)
blocks = re.findall(r"(?ms)^```bash\n(.*?)^```$", section)
assert len(blocks) == 5, f"預期 5 個程式碼區塊，實際 {len(blocks)} 個"
print("".join(blocks), end="")
PY
git --version; python3 --version; gh --version | head -1

cd "$work"
env -i HOME="$home" PATH="$PATH" LANG=C.UTF-8 bash -xeo pipefail "$home/commands.sh" 2>&1 | tee "$home/output"

# 指令都成功還不夠，也要確認結果符合 README 的說明
grep -qx "exit code: 1" "$home/output"
grep -q "^全部通過" "$home/output"
test -s rag-inject-scan/reports/report.md
test -s rag-inject-scan/reports/report.json
test "$(rag-inject-scan/.venv/bin/rag-inject-scan --version)" = 0.3.0
echo "快速上手的指令全部符合預期"
