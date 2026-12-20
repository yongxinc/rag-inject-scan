#!/usr/bin/env bash
# 驗證 rag-inject-scan 一個發行版的全部產物。任一項失敗，結束碼就是 1；用法錯誤是 2。
set -euo pipefail

# 簽署者身分刻意寫死，不提供參數或環境變數覆寫
REPO=yongxinc/rag-inject-scan
WORKFLOW=.github/workflows/release.yml
IMAGE=ghcr.io/yongxinc/rag-inject-scan
PROVENANCE=https://slsa.dev/provenance/v1
SBOM=https://spdx.dev/Document/v2.3

usage() {
  cat >&2 <<'USAGE'
用法：
  verify-release.sh <tag> [--dir 資料夾]
  verify-release.sh <tag> --offline --dir 資料夾 --trusted-root trusted_root.jsonl

  --dir           已下載的 release 檔案。省略時自動從 GitHub 下載到暫存資料夾
  --offline       不連網。trusted root 必須由你從可信管道自行取得，不能來自這個 release
USAGE
  exit 2
}

tag="" dir="" root="" offline=false
while (($#)); do
  case "$1" in
    --offline) offline=true ;;
    --dir | --trusted-root)
      (($# >= 2)) || usage
      if [[ "$1" = --dir ]]; then dir="$2"; else root="$2"; fi
      shift
      ;;
    -*) usage ;;
    *)
      [[ -z "$tag" ]] || usage
      tag="$1"
      ;;
  esac
  shift
done
# 和 scripts/release_gate.py 的規則相同，要一起改
number='(0|[1-9][0-9]*)'
[[ "$tag" =~ ^v($number\.$number\.$number)(-rc\.([1-9][0-9]*))?$ ]] || usage
# 檔名使用 PEP 440 的寫法：v0.3.0-rc.1 對應 0.3.0rc1
version="${BASH_REMATCH[1]}${BASH_REMATCH[6]:+rc${BASH_REMATCH[6]}}"

if [[ "$offline" = true ]]; then
  if [[ -z "$dir" || -z "$root" ]]; then usage; fi
elif [[ -n "$root" ]]; then
  usage
fi

if [[ -z "$dir" ]]; then
  dir="$(mktemp -d)"
  trap 'rm -rf -- "$dir"' EXIT
  gh release download "$tag" --repo "$REPO" --dir "$dir"
fi
dir="$(cd "$dir" && pwd -P)"

if [[ -n "$root" ]]; then
  if [[ ! -f "$root" ]]; then
    echo "找不到 trusted root：$root" >&2
    exit 2
  fi
  # 連結本身與它指向的檔案，兩者都不能在 release 資料夾裡
  link="$(cd "$(dirname "$root")" && pwd -P)/$(basename "$root")"
  if ! root="$(realpath "$root")"; then
    echo "無法解析 trusted root 的實際路徑，需要 realpath 指令" >&2
    exit 2
  fi
  if [[ "$link" = "$dir"/* || "$root" = "$dir"/* ]]; then
    echo "trusted root 不可放在 release 資料夾裡：它必須由你另外從可信管道取得" >&2
    exit 2
  fi
fi

policy=(
  --repo "$REPO"
  --cert-identity "https://github.com/$REPO/$WORKFLOW@refs/tags/$tag"
  --source-ref "refs/tags/$tag"
  --deny-self-hosted-runners
)
if [[ "$offline" = true ]]; then
  policy+=(--custom-trusted-root "$root")
fi

failed=0
check() {
  local name="$1" output
  shift
  if output="$("$@" 2>&1)"; then
    echo "通過  $name"
  else
    echo "失敗  $name"
    while IFS= read -r line; do echo "        $line"; done <<< "$output"
    failed=1
  fi
}

attested() { # <檔案或 oci:// 參照> <predicate type> <bundle>
  gh attestation verify "$1" "${policy[@]}" --predicate-type "$2" --bundle "$dir/$3"
}

sha256() {
  if command -v sha256sum > /dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}

checksums() { (cd "$dir" && sha256 -c SHA256SUMS); }

index_contains() {
  local digest
  digest="$(sha256 "$dir/$1" | cut -d ' ' -f 1)"
  [[ ${#digest} -eq 64 ]] && grep -qF "\"sha256:$digest\"" "$dir/image-index.json"
}

wheel="rag_inject_scan-$version-py3-none-any.whl"
sdist="rag_inject_scan-$version.tar.gz"
artifacts=("$wheel" "$sdist" image-linux-amd64 image-linux-arm64)

echo "版本 ${tag}，簽署者 $REPO/$WORKFLOW@refs/tags/$tag"
check "SHA256SUMS 與檔案相符" checksums
files=("$wheel" "$sdist" image-index.json image-linux-amd64.json image-linux-arm64.json)
for artifact in "${artifacts[@]}"; do files+=("$artifact.spdx.json"); done
for file in "${files[@]}" SHA256SUMS; do
  check "來源證明  $file" attested "$dir/$file" "$PROVENANCE" provenance.sigstore.json
done
for artifact in "${artifacts[@]}"; do
  file="$artifact"
  # 映像的 manifest 檔，sha256 就是該架構映像的 digest
  [[ "$artifact" != image-* ]] || file="$artifact.json"
  check "SBOM 證明  $file" attested "$dir/$file" "$SBOM" "$artifact.spdx.sigstore.json"
done
for arch in amd64 arm64; do
  check "映像 index 包含 linux/$arch" index_contains "image-linux-$arch.json"
done

image="$IMAGE@sha256:$(sha256 "$dir/image-index.json" | cut -d ' ' -f 1)"
if [[ "$offline" = false ]]; then
  check "GHCR 上的映像" attested "oci://$image" "$PROVENANCE" provenance.sigstore.json
fi

if ((failed)); then
  echo "驗證失敗，不要使用這個版本的檔案" >&2
  exit 1
fi
echo "全部通過。請用這個 digest 拉取映像："
echo "$image"
if [[ "$offline" = true ]]; then
  echo "離線驗證無法得知金鑰或憑證事後是否被撤銷，請定期更新 trusted root。"
fi
