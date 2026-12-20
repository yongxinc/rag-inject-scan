#!/usr/bin/env bash
# W3-7 (a)(c)：用 v0.3.0-rc.1 的真實產物，在斷網容器裡測試 verify-release.sh。
# 原檔必須通過；竄改過的 wheel 與錯誤的 trusted root 必須失敗，而且失敗的項目要完全符合預期。
set -euo pipefail

TAG=v0.3.0-rc.1
# 釘死樣本：release 的檔案若被換掉，在這裡就會停下
SUMS_SHA256=94cc75277ec20d9c56dd562dacf5253af9df0c3cbd0cdd340cb9e0060c2afd52
WHEEL=rag_inject_scan-0.3.0rc1-py3-none-any.whl
UBUNTU=ubuntu@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18

scripts="$(cd "$(dirname "$0")" && pwd -P)"
# 容器裡使用的 Linux 版 gh。在 macOS 上執行時用 LINUX_GH 指定
linux_gh="${LINUX_GH:-$(command -v gh)}"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/roots"

gh release download "$TAG" --repo yongxinc/rag-inject-scan --dir "$work/original"
python3 - "$work/original/SHA256SUMS" "$SUMS_SHA256" <<'PY'
import hashlib, pathlib, sys
actual = hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest()
sys.exit(None if actual == sys.argv[2] else f"樣本的 SHA256SUMS 不是預期的檔案：{actual}")
PY

# trusted root 由 gh 從 Sigstore 取得，不來自 release。
# 錯誤的 trusted root 有兩份：
#   wrong   格式正確，但不含公開 Sigstore（GitHub 私有 repo 使用的根憑證）
#   forged  自稱 sigstore.dev，但根憑證換成這裡臨時產生的，模擬攻擊者偽造
gh attestation trusted-root > "$work/roots/good.jsonl"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-384 -pkeyopt ec_param_enc:named_curve \
  -nodes -days 3650 -subj "/O=sigstore.dev/CN=sigstore" -keyout /dev/null -out "$work/forged.pem" 2> /dev/null
python3 - "$work/roots" "$work/forged.pem" <<'PY'
import json, pathlib, ssl, sys
from base64 import b64encode
roots = pathlib.Path(sys.argv[1])
lines = (roots / "good.jsonl").read_text().splitlines()
public = ["sigstore.dev" in json.dumps(json.loads(line)["certificateAuthorities"]) for line in lines]
assert sorted(public) == [False, True], f"trusted root 的內容和預期不同：{public}"
(roots / "wrong.jsonl").write_text(lines[public.index(False)] + "\n")
forged = json.loads(lines[public.index(True)])
certificate = b64encode(ssl.PEM_cert_to_DER_cert(pathlib.Path(sys.argv[2]).read_text())).decode()
for authority in forged["certificateAuthorities"]:
    authority["certChain"] = {"certificates": [{"rawBytes": certificate}]}
(roots / "forged.jsonl").write_text(json.dumps(forged) + "\n")
PY

# (a) 翻轉 wheel 中間的一個位元組。第二份連 SHA256SUMS 也一起改成相符
cp -R "$work/original" "$work/tampered"
python3 - "$work/tampered/$WHEEL" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
data = bytearray(path.read_bytes())
data[len(data) // 2] ^= 1
path.write_bytes(data)
PY
cp -R "$work/tampered" "$work/tampered-resealed"
python3 - "$work/original/$WHEEL" "$work/tampered-resealed/$WHEEL" "$work/tampered-resealed/SHA256SUMS" <<'PY'
import hashlib, pathlib, sys
old, new = (hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() for p in sys.argv[1:3])
sums = pathlib.Path(sys.argv[3])
text = sums.read_text()
assert old != new and text.count(old) == 1
sums.write_text(text.replace(old, new))
PY

offline() { # <指令...>
  docker run --rm --network none \
    -v "$work:/work:ro" -v "$scripts:/scripts:ro" -v "$linux_gh:/usr/local/bin/gh:ro" "$UBUNTU" "$@"
}

# 確認容器真的沒有網路，也確認 gh 能執行
offline gh --version
if offline bash -c 'exec 3<> /dev/tcp/1.1.1.1/443'; then
  echo "容器可以連網，這項測試沒有意義" >&2
  exit 1
fi

# 每個失敗的簽章檢查都要帶有預期的錯誤訊息，避免因為別的原因（例如檔案格式壞掉）失敗而誤判
expect() { # <名稱> <資料夾> <trusted root> <預期結束碼> <預期失敗的項目，一行一個> [預期的錯誤訊息]
  local output status=0 failures signatures reasons
  echo "=== $1"
  output="$(offline bash /scripts/verify-release.sh "$TAG" --offline \
    --dir "/work/$2" --trusted-root "/work/roots/$3" 2>&1)" || status=$?
  echo "$output"
  failures="$(sed -n 's/^失敗  //p' <<< "$output")"
  if [[ "$status" != "$4" || "$failures" != "$5" ]]; then
    printf '結果與預期不同：結束碼 %s（預期 %s），預期失敗的項目：\n%s\n' "$status" "$4" "$5" >&2
    exit 1
  fi
  signatures="$(grep -c '證明  ' <<< "$failures")" || signatures=0
  if ((signatures)); then
    reasons="$(grep -cF "$6" <<< "$output")" || reasons=0
    if ((reasons != signatures)); then
      echo "失敗原因與預期不同：$signatures 項簽章檢查失敗，其中 $reasons 項的訊息是「$6」" >&2
      exit 1
    fi
  fi
  echo "--- 符合預期，結束碼 $status"
}

rejected='Error: verifying with issuer "sigstore.dev"'
unknown_issuer='no custom verifier found for issuer "sigstore.dev"'
expect "對照組：原檔與正確的 trusted root" original good.jsonl 0 ""
expect "(a) 竄改 wheel 的一個位元組" tampered good.jsonl 1 "SHA256SUMS 與檔案相符
來源證明  $WHEEL
SBOM 證明  $WHEEL" "$rejected"
expect "(a) 竄改 wheel，並把 SHA256SUMS 改成相符" tampered-resealed good.jsonl 1 "來源證明  $WHEEL
來源證明  SHA256SUMS
SBOM 證明  $WHEEL" "$rejected"
# 14 項簽章檢查全部失敗，只有不靠簽章的雜湊比對會通過
every="$(offline bash /scripts/verify-release.sh "$TAG" --offline --dir /work/original \
  --trusted-root /work/roots/good.jsonl | sed -nE 's/^通過  ((來源|SBOM) ?證明  .*)/\1/p')"
[[ "$(wc -l <<< "$every" | tr -d ' ')" = 14 ]]
expect "(c) 錯誤的 trusted root：不含公開 Sigstore" original wrong.jsonl 1 "$every" "$unknown_issuer"
expect "(c) 錯誤的 trusted root：偽造的 sigstore.dev 根憑證" original forged.jsonl 1 "$every" "$rejected"
echo "W3-7 (a)(c) 全部符合預期"
