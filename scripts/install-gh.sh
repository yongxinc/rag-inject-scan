#!/usr/bin/env bash
# 在 GitHub 的 x64 runner 上，用釘死的 gh 取代內建的版本。版本與雜湊只寫在這裡，升級步驟見 docs/BACKLOG.md。
set -euo pipefail

VERSION=2.108.0
# 取自官方 release 的 gh_<版本>_checksums.txt，linux_amd64.tar.gz 那一行
SHA256=09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e

# 下面下載的是 linux_amd64，其他平台要先停下，不要等到執行 gh 才出錯
platform="$(uname -s) $(uname -m)"
if [[ "$platform" != "Linux x86_64" ]]; then
  echo "install-gh.sh 只支援 Linux x86_64，這裡是 $platform" >&2
  exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
name="gh_${VERSION}_linux_amd64"
curl --fail --silent --show-error --location --proto '=https' --retry 3 \
  --output "$work/gh.tar.gz" "https://github.com/cli/cli/releases/download/v$VERSION/$name.tar.gz"
echo "$SHA256  $work/gh.tar.gz" | sha256sum --check --strict
tar -xzf "$work/gh.tar.gz" -C "$work" "$name/bin/gh"
# release_gate.py 使用固定路徑 /usr/bin/gh，所以直接取代它，避免同一個 job 裡有兩個版本
sudo install -m 0755 "$work/$name/bin/gh" /usr/bin/gh
test "$(command -v gh)" = /usr/bin/gh
gh --version
gh --version | grep -qF "gh version $VERSION "
