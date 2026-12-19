#!/usr/bin/env bash
# 確認映像裡的 Python 次版本沒有隨著基底 digest 更新而無聲改變。
# 用法：check-image-python.sh <映像> [映像內的 python 路徑]
set -euo pipefail

EXPECTED=3.15

actual="$(docker run --rm --entrypoint "${2:-python}" "$1" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
if [[ "$actual" != "$EXPECTED" ]]; then
  echo "映像 $1 的 Python 是 ${actual}，預期是 ${EXPECTED}" >&2
  exit 1
fi
echo "映像 $1 的 Python 是 ${actual}，符合預期"
