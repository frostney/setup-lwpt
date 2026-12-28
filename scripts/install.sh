#!/usr/bin/env bash
set -euo pipefail

fail() {
  printf 'setup-lwpt: %s\n' "$*" >&2
  exit 1
}

version=${INPUT_VERSION:-}
target=${INPUT_WINDOWS_TARGET:-}
fpc_root=${INPUT_WINDOWS_FPC_ROOT:-}
[[ $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
  fail 'version must be an exact MAJOR.MINOR.PATCH release'

name=lwpt
extension=tar.gz
if [[ $RUNNER_OS = Windows ]]; then
  case $RUNNER_ARCH in
    X64) target=${target:-x86_64-win64} ;;
    X86) target=${target:-i386-win32} ;;
    *) fail "unsupported Windows runner architecture: $RUNNER_ARCH" ;;
  esac
  if [[ -n $fpc_root ]]; then
    [[ $fpc_root =~ ^[a-zA-Z]:[\\/] && $fpc_root != *[$'\r\n;']* ]] ||
      fail 'windows-fpc-root must be an absolute Windows drive path without semicolons or newlines'
  fi
  name=lwpt.exe
  extension=zip
  case $target:$RUNNER_ARCH in
    i386-win32:X86|i386-win32:X64) platform=windows-x86; compiler=fpc.exe ;;
    x86_64-win64:X64) platform=windows-x64; compiler=ppcrossx64.exe ;;
    *) fail "unsupported Windows target for $RUNNER_ARCH: $target" ;;
  esac
else
  [[ -z $target && -z $fpc_root ]] || fail 'Windows inputs require a Windows runner'
  case $RUNNER_OS:$RUNNER_ARCH in
    Linux:X64) platform=linux-x64 ;;
    Linux:ARM64) platform=linux-arm64 ;;
    macOS:X64) platform=macos-x64 ;;
    macOS:ARM64) platform=macos-arm64 ;;
    *) fail "unsupported runner: $RUNNER_OS $RUNNER_ARCH" ;;
  esac
fi

# All writes to runner command files happen after the checks below.
temp=$RUNNER_TEMP
if [[ $RUNNER_OS = Windows ]]; then temp=$(cygpath -u "$temp"); fi
work=$(mktemp -d "$temp/setup-lwpt.XXXXXXXX")
bin=$work/bin
mkdir "$bin"
base=lwpt-$version-$platform
archive=$base.$extension
url=https://github.com/frostney/lwpt/releases/download/$version
download() {
  # --retry alone gives up on a transfer that breaks off (curl's exits 18 and 56)
  curl -fsSL --retry 3 --retry-all-errors --connect-timeout 20 --max-time 180 -o "$2" "$url/$1"
}

download "lwpt-$version-checksums.txt" "$work/checksums"
expected=$(awk -v file="$archive" '
  { sub(/\r$/, "") }
  $NF == file { count++; if (NF == 2) digest = $1 }
  END { if (count != 1) exit 1; print digest }
' "$work/checksums") || fail "expected exactly one checksum for $archive"
[[ $expected =~ ^[a-f0-9]{64}$ ]] || fail "invalid SHA-256 for $archive"

download "$archive" "$work/archive"
if command -v sha256sum >/dev/null; then
  actual=$(sha256sum < "$work/archive")
else
  actual=$(shasum -a 256 < "$work/archive")
fi
[[ ${actual%% *} = "$expected" ]] || fail "checksum mismatch for $archive"

member=$base/$name
extractor=tar
if [[ $RUNNER_OS = Windows ]]; then
  # Use the OS libarchive build. Git Bash may supply GNU tar (no ZIP)
  # and does not guarantee a separate unzip command.
  windows_home=$(cygpath -u "${SYSTEMROOT:-${SystemRoot:-C:/Windows}}")
  extractor=$windows_home/System32/tar.exe
  [[ -x $extractor ]] || fail "missing $extractor"
fi
"$extractor" -tf "$work/archive" | tr -d '\r' > "$work/members"
[[ $(grep -Fxc "$member" "$work/members") = 1 ]] || fail "expected one $member"
"$extractor" -xf "$work/archive" -C "$work" "$member"
mv "$work/$member" "$bin/$name"
chmod +x "$bin/$name"
reported=$("$bin/$name" --version) ||
  fail "version check failed for $archive (exit $?)"
[[ ${reported%$'\r'} = "lwpt $version" ]] || fail "expected lwpt $version, got $reported"

configure_windows_fpc() {
  local root host tool instant unit path paths=''
  root=$(cygpath -u "$fpc_root")
  host=$root/bin/i386-win32
  tool=$host/$compiler
  instant=$host/instantfpc.exe
  [[ -f $host/fpc.exe ]] || fail "missing $host/fpc.exe"
  [[ -f $instant ]] || fail "missing $instant"
  if [[ $compiler != fpc.exe && ! -f $tool ]]; then fail "missing $tool"; fi
  # Host tools stay 32-bit. A Win64 job must never pick up Win32 PPUs.
  for unit in rtl rtl-objpas rtl-generics rtl-extra fcl-base fcl-process fcl-json fcl-net fcl-web paszlib hash; do
    path=$root/units/$target/$unit
    [[ -d $path ]] || fail "missing $target unit directory: $path"
    path=$(cygpath -w "$path")
    paths=${paths:+$paths;}$path
  done
  host=$(cygpath -w "$host")
  tool=$(cygpath -w "$tool")
  instant=$(cygpath -w "$instant")
  printf 'LWPT_FPC=%s\nLWPT_INSTANTFPC=%s\nLWPT_FPC_UNIT_PATHS=%s\n' \
    "$tool" "$instant" "$paths" >> "$GITHUB_ENV"
  printf '%s\n' "$host" >> "$GITHUB_PATH"
}

if [[ $RUNNER_OS = Windows ]]; then bin=$(cygpath -w "$bin"); fi
if [[ -n $fpc_root ]]; then configure_windows_fpc; fi
printf '%s\n' "$bin" >> "$GITHUB_PATH"
printf 'Installed lwpt %s (%s)\n' "$version" "$platform"
