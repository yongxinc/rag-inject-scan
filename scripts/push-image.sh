#!/usr/bin/env bash
# 把 build-image.yml 掃描過的兩個架構原樣推上 registry，組成一個多架構 index，再貼上標籤。
# 用法：push-image.sh <image-linux-* 所在資料夾> <輸出資料夾> <標籤>...
# 需要 IMAGE 與 DOCKER_CONFIG（已登入）。NEW_TAG_ONLY=true 時，標籤已存在就拒絕推送。
set -euo pipefail

CRANE=gcr.io/go-containerregistry/crane:v0.22.1@sha256:1f968817b95790bed063f71175aa6b8ff879fa17064020415f3e18bb6e6a36e1
built="$(cd "$1" && pwd)"
mkdir -p "$2"
out="$(cd "$2" && pwd)"
shift 2

crane() {
  docker run --rm --network host --user "$(id -u)" -e DOCKER_CONFIG=/config \
    -v "$DOCKER_CONFIG:/config:ro" -v "$built:/built:ro" "$CRANE" "$@"
}

if [[ "${NEW_TAG_ONLY:-false}" = true ]]; then
  existing="$(crane ls "$IMAGE")"
  for tag in "$@"; do
    if grep -qxF -- "$tag" <<< "$existing"; then
      echo "標籤 $tag 已存在。發布過的版本號不得重複使用" >&2
      exit 1
    fi
  done
fi

refs=()
for arch in amd64 arm64; do
  digest="$(jq -r '.manifests[0].digest' "$built/image-linux-$arch/oci/index.json")"
  crane push "/built/image-linux-$arch/oci" "$IMAGE@$digest"
  # manifest 檔案的 sha256 就是 digest，離線驗證靠它
  cp "$built/image-linux-$arch/oci/blobs/sha256/${digest#sha256:}" "$out/image-linux-$arch.json"
  refs+=(-m "$IMAGE@$digest")
done

crane index append "${refs[@]}" -t "$IMAGE:$1"
crane manifest "$IMAGE:$1" > "$out/image-index.json"
index="sha256:$(sha256sum "$out/image-index.json" | cut -d ' ' -f 1)"
test "$index" = "$(crane digest "$IMAGE:$1")"
for tag in "${@:2}"; do
  crane tag "$IMAGE@$index" "$tag"
done
echo "$IMAGE@$index"
