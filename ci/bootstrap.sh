#!/usr/bin/env bash
# For a fresh x86-64 Linux worker only. A pinned, third-party bootstrap
# compiler is a trust assumption. It is never bundled with this repository.
set -euo pipefail
dst=${1:?Pass an unused directory to create for this toolchain}
[[ $(uname -s -m) == "Linux x86_64" ]] && grep -qm1 -w avx2 /proc/cpuinfo || {
  echo 'Rattle requires Linux x86-64 with AVX2' >&2; exit 2
}
mkdir "$dst"
dst=$(realpath "$dst")
rev=3237c1496bb7566637d2bacf51c67d8c984d4e56
git init -q "$dst/upstream"
git -C "$dst/upstream" fetch -q --no-tags --depth=1 https://github.com/anthropics/rattle.git "$rev"
git -C "$dst/upstream" -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
[[ $(git -C "$dst/upstream" rev-parse HEAD) == "$rev" ]]
cd "$dst"
mkdir -p bin upstream/rattle/build
download() {
  curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 --max-time 240 -o "$1" "$2"
  printf '%s  %s\n' "$3" "$1" | sha256sum --check
}
download rattle.zst https://github.com/iluebbe/coilback/releases/download/toolchain-3237c14/rattle.zst 8063a43aead660e7a7de169ac775feb2212ac8a9d6e1eb7aaec3eb83858a64c3
zstd -dq rattle.zst -o upstream/rattle/build/rattle
echo 'f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0  upstream/rattle/build/rattle' | sha256sum --check
download bin/bazel https://github.com/bazelbuild/bazelisk/releases/download/v1.31.0/bazelisk-linux-amd64 37c6c243a5a0d2cb6a16a74012c108c47ae9eb5c0455251881e66e7f393a4ce1
chmod +x bin/bazel upstream/rattle/build/rattle
printf 'Rattle source %s\n' "$rev"
