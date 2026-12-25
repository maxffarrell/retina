#!/usr/bin/env bash
# What GitHub checks on every pull request. It needs no graphics card, so it runs on any x86-64 Linux with
# clang, lld, curl, git and xz:
#
#   bash .github/checks.sh                    everything
#   bash .github/checks.sh shaders            one part: shaders, tests or programs
#   bash .github/checks.sh programs 2 3       the second third of the programs
#
# It never renders. Whether the picture is right is checked on a real card: see CONTRIBUTING.md.
set -euo pipefail
cd "$(dirname "$0")/.."
[ "$(uname -sm)" = "Linux x86_64" ] || { echo "This needs x86-64 Linux. On Windows use ./shaders.ps1, ./t.ps1 and ./c.ps1"; exit 2; }

# Blood changes from one version to the next, so both versions are fixed. To move to another one, change the
# number and the checksum published next to the download.
BLOOD=0.0.23
BLOOD_SHA=22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a
SDK=1.4.370.0
SDK_SHA=bb620dd5874ca198e07aebaff9a5824af6dc15074927dc93c43dc525bf42fdc4

TOOLS="$PWD/.tools/linux"
export PATH="$TOOLS/blood-$BLOOD:$TOOLS/vulkan-$SDK:$PATH"

# Downloads to a file, insists if the network fails, and stops if the content is not what we expect.
fetch() {
  curl --fail --silent --show-error --location --proto '=https' --connect-timeout 20 --speed-limit 50000 --speed-time 30 \
    --retry 6 --retry-all-errors --retry-delay 5 --output "$3" "$1"
  echo "$2  $3" | sha256sum --check --quiet
}

get_vulkan() {
  local to="$TOOLS/vulkan-$SDK" tmp
  [ ! -d "$to" ] || return 0
  mkdir -p "$TOOLS"; tmp=$(mktemp -d "$TOOLS/tmp.XXXX")
  echo "Downloading Vulkan SDK $SDK"
  fetch "https://sdk.lunarg.com/sdk/download/$SDK/linux/vulkansdk-linux-x86_64-$SDK.tar.xz" "$SDK_SHA" "$tmp/sdk.tar.xz"
  # Three programs out of the whole SDK. They come first in the file, so tar stops early.
  mkdir "$tmp/bin"
  tar --extract --xz --file "$tmp/sdk.tar.xz" --directory "$tmp/bin" --strip-components=3 --occurrence=1 \
    "$SDK"/x86_64/bin/{glslang,spirv-opt,spirv-val}
  mv "$tmp/bin" "$to"; rm -r "$tmp"
}

get_blood() {
  local to="$TOOLS/blood-$BLOOD" tmp
  if [ ! -d "$to" ]; then
    mkdir -p "$TOOLS"; tmp=$(mktemp -d "$TOOLS/tmp.XXXX")
    echo "Downloading Blood $BLOOD"
    fetch "https://github.com/anomalyco/blood/releases/download/v$BLOOD/blood-$BLOOD-linux-x86_64.tar.gz" "$BLOOD_SHA" "$tmp/blood.tar.gz"
    mkdir "$tmp/blood"
    tar --extract --file "$tmp/blood.tar.gz" --directory "$tmp/blood"
    mv "$tmp/blood" "$to"; rm -r "$tmp"
  fi
  # The two Blood packages Retina uses, at the version in package.lock.
  blood pkg fetch
}

# One GPU program, with the same options as shaders.ps1. The path tracer goes without spirv-opt: it breaks the
# version with reordering.
compile_shader() {
  local to="$OUT/$1.spv" source=$2; shift 2
  glslang --quiet -V -g0 --target-env vulkan1.3 -Ishaders "$@" -o "$to" "shaders/$source.comp" || return 1
  if [ "$source" != trazador ]; then spirv-opt -O "$to" -o "$to" || return 1; fi
  spirv-val --target-env vulkan1.3 --scalar-block-layout "$to"
}
shader() { if compile_shader "$@"; then echo "ok   $1"; else echo "BAD  $1"; bad=1; fi; }

shaders() {
  get_vulkan
  local file name bad=0
  OUT=$(mktemp -d)
  for file in shaders/*.comp; do name=$(basename "$file" .comp); shader "$name" "$name"; done
  # The path tracer again, for the ray tracing pipeline, without and with reordering.
  shader trazador_rayos trazador -S rgen -DRAYOS
  shader trazador_ser trazador -S rgen -DRAYOS -DSER
  # And the programs that also read the lights of Blender.
  shader trazador_luces trazador -DLUCES_BLENDER
  shader trazador_rayos_luces trazador -DLUCES_BLENDER -S rgen -DRAYOS
  shader trazador_ser_luces trazador -DLUCES_BLENDER -S rgen -DRAYOS -DSER
  shader fotones_luces fotones -DLUCES_BLENDER
  shader movimiento_luces movimiento -DLUCES_BLENDER
  rm -r "$OUT"
  return $bad
}

tests() {
  get_blood
  # Reads all of src in seconds, also what no test uses.
  blood --all-errors --color never check
  blood --color never test
}

# Everything with a main: the films, the benchmark and the programs that check the picture on a real card. They go one
# at a time, because Blood does not like two builds in the same folder. "programs 2 3" is the second third.
programs() {
  get_blood
  local part=${1:-1} parts=${2:-1} files file name i bad=0
  mapfile -t files < <(grep -rlE '^pub fn main\b' src --include='*.blood' | sort)
  [ ${#files[@]} -gt 0 ] || { echo "No programs found in src"; return 1; }
  mkdir -p salida
  for ((i = part - 1; i < ${#files[@]}; i += parts)); do
    file=${files[i]}; name=${file#src/}; name=${name%.blood}; name=${name//\//.}
    blood --all-errors --color never build "$name.main" -o "salida/$name" || { echo "BAD  $name"; bad=1; }
  done
  return $bad
}

case "${1:-all}" in
  all) shaders; tests; programs ;;
  shaders | tests | programs | get_vulkan | get_blood) "$@" ;;
  key)   # names the caches on GitHub: they change when the tools do
    case "$2" in
      vulkan) echo "vulkan-$SDK" ;;
      blood) echo "blood-$BLOOD-$(sha256sum package.lock | cut -c1-12)" ;;
    esac ;;
  *) sed -n '2,9s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
