#!/usr/bin/env bash
# 執行掃描，寫出 Action 的輸出與 job summary，最後以掃描的結束碼結束。
set -euo pipefail

if [[ "$INPUT_OUTPUT_DIR" == *$'\n'* ]]; then
  echo "output-dir 不可包含換行" >&2
  exit 2
fi

json="$INPUT_OUTPUT_DIR/report.json"
markdown="$INPUT_OUTPUT_DIR/report.md"
# 先移除舊報告，掃描沒跑起來時才不會誤讀上一次的結果
rm -f -- "$json" "$markdown"

args=(scan "--config=$INPUT_CONFIG" "--output-dir=$INPUT_OUTPUT_DIR")
if [[ -n "$INPUT_THRESHOLD" ]]; then
  args+=("--threshold=$INPUT_THRESHOLD")
fi

code=0
"$SCANNER" "${args[@]}" || code=$?

case "$code" in
  0) verdict=pass ;;
  1) verdict=fail ;;
  *) verdict=error ;;
esac

if [[ -f "$json" && -f "$markdown" ]]; then
  cat -- "$markdown" >> "$GITHUB_STEP_SUMMARY"
else
  json="" markdown=""
  echo "**rag-inject-scan 沒有產生報告**（結束碼 ${code}），原因請看這個步驟的紀錄。" >> "$GITHUB_STEP_SUMMARY"
fi
# 同一個 job 可能掃描多次。--- 前面要有空行，否則上一行文字會變成標題
printf '\n---\n\n' >> "$GITHUB_STEP_SUMMARY"

{
  echo "verdict=$verdict"
  echo "exit-code=$code"
  echo "report-json=$json"
  echo "report-md=$markdown"
} >> "$GITHUB_OUTPUT"

exit "$code"
