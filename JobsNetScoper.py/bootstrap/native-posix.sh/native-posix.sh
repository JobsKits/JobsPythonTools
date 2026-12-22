#!/bin/sh
# Shared native functions for the shipped macOS and Linux entry scripts.
# This file is sourced; it never changes the caller's PATH or shell profile.

JOBSNETSCOPE_UV_RELEASES=https://github.com/astral-sh/uv/releases

# Called only when formatting a diagnostic for stderr. Keep machine output plain.
jobsnetscope_exit_value() {
  if [ -t 2 ] && [ "${TERM:-dumb}" != dumb ] && [ -z "${NO_COLOR+x}" ] &&
     [ "${PLAIN_OUTPUT:-0}" != 1 ] && [ "${IS_SOURCETREE_RUNTIME:-0}" != 1 ] &&
     ! env | LC_ALL=C grep -iE '^(SOURCETREE|SOURCE_TREE)' >/dev/null; then
    case "$1" in
      0) printf '\033[1;32m%s\033[0m' "$1" ;;
      *) printf '\033[1;31m%s\033[0m' "$1" ;;
    esac
  else
    printf '%s' "$1"
  fi
}
jobsnetscope_native_note() {
  printf '%s\n' "$*" >&2
}
# Derive the same application cache used by the Python environment manager.
jobsnetscope_cache_root() {
  case "$(uname -s)" in
    Darwin) jobs_cache_base="$HOME/Library/Caches" ;;
    Linux)
      case "${XDG_CACHE_HOME:-}" in
        /*) jobs_cache_base="$XDG_CACHE_HOME" ;;
        *) jobs_cache_base="$HOME/.cache" ;;
      esac ;;
    *) jobsnetscope_native_note '此入口只支持 macOS / Linux。'; return 1 ;;
  esac
  jobs_cache_legacy="$jobs_cache_base/JobsNetScope" # legacy identity
  if [ ! -e "$jobs_cache_base/JobsNetScoper" ] && [ -d "$jobs_cache_legacy" ]; then
    printf '%s\n' "$jobs_cache_legacy"
  else
    printf '%s\n' "$jobs_cache_base/JobsNetScoper"
  fi
}
# Reject an unsupported macOS release before offering an impossible GUI repair.
jobsnetscope_check_macos() {
  [ "$(uname -s)" = Darwin ] || return 0
  jobs_os_version=$(sw_vers -productVersion 2>/dev/null) || {
    jobsnetscope_native_note '无法读取 macOS 版本。GUI 需要 macOS 13 或更新版本。'; return 1;
  }
  jobs_os_major=${jobs_os_version%%.*}
  case "$jobs_os_major" in ''|*[!0-9]*) jobsnetscope_native_note "无法识别 macOS 版本：$jobs_os_version"; return 1 ;; esac
  if [ "$jobs_os_major" -lt 13 ]; then
    jobsnetscope_native_note "当前 macOS $jobs_os_version 不满足 Qt 6.10.3 的 macOS 13+ 要求；不会尝试下载依赖或修改系统。"
    return 1
  fi
}
# Accept any interpreter capable of running the standard-library environment manager.
jobsnetscope_try_python() {
  [ -n "$1" ] && [ -x "$1" ] || return 1
  # Apple's uninstalled developer-tools shim must not open an unsolicited installer.
  if [ "$1" = /usr/bin/python3 ] && [ "$(uname -s)" = Darwin ]; then
    xcode-select -p >/dev/null 2>&1 || return 1
  fi
  "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' >/dev/null 2>&1 || return 1
  PYTHON_BIN=$1
  return 0
}
# Search PATH, standard Mac locations and this application's already installed runtime.
jobsnetscope_find_python() {
  if [ -n "${ZSH_VERSION:-}" ]; then setopt local_options no_nomatch; fi
  for jobs_name in python3 python python3.13 python3.14 python3.12 python3.11 python3.10 python3.15; do
    jobs_candidate=$(command -v "$jobs_name" 2>/dev/null || true)
    if jobsnetscope_try_python "$jobs_candidate"; then return 0; fi
  done
  if [ "$(uname -s)" = Darwin ]; then
    for jobs_candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/3.15/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/3.14/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/3.10/bin/python3; do
      if jobsnetscope_try_python "$jobs_candidate"; then return 0; fi
    done
  fi
  jobs_cached_root=$(jobsnetscope_cache_root) || return 1
  for jobs_candidate in "$jobs_cached_root"/Python/*/bin/python3 \
      "$jobs_cached_root"/Python/*/bin/python3.13 "$jobs_cached_root"/Python/*/bin/python; do
    if jobsnetscope_try_python "$jobs_candidate"; then return 0; fi
  done
  return 1
}
# Map only known OS/CPU combinations to official uv release artifacts.
jobsnetscope_uv_target() {
  jobs_os=$(uname -s)
  jobs_arch=$(uname -m)
  case "$jobs_arch" in arm64|aarch64) jobs_arch=aarch64 ;; x86_64|amd64) jobs_arch=x86_64 ;; *) jobsnetscope_native_note "自动引导暂不支持 CPU：$jobs_arch"; return 1 ;; esac
  case "$jobs_os" in
    Darwin) printf '%s-apple-darwin\n' "$jobs_arch" ;;
    Linux)
      jobs_libc=gnu
      if command -v ldd >/dev/null 2>&1; then
        case "$(ldd --version 2>&1 || true)" in *musl*) jobs_libc=musl ;; esac
      fi
      printf '%s-unknown-linux-%s\n' "$jobs_arch" "$jobs_libc" ;;
    *) jobsnetscope_native_note "自动引导不支持系统：$jobs_os"; return 1 ;;
  esac
}
# Require a deliberate empty answer; redirected input, EOF and whitespace cancel.
jobsnetscope_confirm_native_install() {
  jobsnetscope_native_note '没有找到可启动环境体检的 Python 3.10+。'
  jobsnetscope_native_note '将下载 uv、兼容 Python 和本次所需 Python 依赖，仅用于 JobsNetScoper。'
  jobsnetscope_native_note "uv 优先复用健康版本，缺失时查询官方稳定发布；Python：3.13；目录：$1"
  jobsnetscope_native_note "uv 来源：$JOBSNETSCOPE_UV_RELEASES/latest"
  jobsnetscope_native_note 'Python 来源：uv 内置的 python-build-standalone 发布清单。'
  jobsnetscope_native_note '不会使用 sudo、安装 Homebrew、替换系统 Python、修改 PATH / Shell 配置或安装抓包驱动。'
  if [ ! -t 0 ]; then
    jobsnetscope_native_note '没有交互终端，不能确认安装。请在终端中重新运行此入口。'
    return 2
  fi
  if [ -t 0 ] && [ -t 2 ] && [ -n "${TERM:-}" ] && [ "${TERM:-}" != dumb ] && [ "${NO_COLOR+x}" != x ] &&
     [ "${PLAIN_OUTPUT:-0}" != 1 ] && [ "${IS_SOURCETREE_RUNTIME:-0}" != 1 ] &&
     ! env | LC_ALL=C grep -iE '^(SOURCETREE|SOURCE_TREE)' >/dev/null; then
    printf '\033[1;31m%s\033[0m' '准备上述应用环境？直接回车安装 / 任意字符后回车取消：' >&2
  else
    printf '%s' '准备上述应用环境？直接回车安装 / 任意字符后回车取消：' >&2
  fi
  IFS= read -r jobs_install_answer || { jobsnetscope_native_note '输入已结束，安装取消。'; return 2; }
  [ -z "$jobs_install_answer" ] || { jobsnetscope_native_note '安装已取消；没有下载或修改环境。'; return 2; }
  export JOBSNETSCOPE_INSTALL_APPROVED=1
}
# Refuse redirected or occupied application-owned installation destinations.
jobsnetscope_validate_cache() {
  for jobs_checked in "$1" "$1/uv" "$1/Python" "$1/Logs" "$1/uv-cache"; do
    if [ -L "$jobs_checked" ] || { [ -e "$jobs_checked" ] && [ ! -d "$jobs_checked" ]; }; then
      jobsnetscope_native_note "缓存路径被文件或链接占用，请保留并检查：$jobs_checked"; return 1
    fi
  done
}
# Return a normalized SHA-256 digest using a native host utility.
jobsnetscope_sha256() {
  if command -v shasum >/dev/null 2>&1; then
    jobs_hash_output=$(shasum -a 256 "$1") || return 1
  elif command -v sha256sum >/dev/null 2>&1; then
    jobs_hash_output=$(sha256sum "$1") || return 1
  else
    jobsnetscope_native_note '缺少 SHA-256 校验工具：需要 shasum 或 sha256sum。不会跳过校验。'; return 1
  fi
  printf '%s\n' "${jobs_hash_output%% *}" | tr '[:upper:]' '[:lower:]'
}
# 只在本轮确需取得 uv 归档时判断出口，地区冲突和断网均按未知处理。
jobsnetscope_uv_region() (
  jobs_region=${JOBS_DOWNLOAD_REGION:-}
  if [ -z "$jobs_region" ]; then
    jobs_trace=$(curl -q -fsS --output - --connect-timeout 2 --max-time 3 --max-filesize 4096 \
      https://www.cloudflare.com/cdn-cgi/trace 2>/dev/null) || {
      jobs_result=$?
      case "$jobs_result" in 129|130|131|137|143) return "$jobs_result" ;; esac
      jobs_trace=''
    }
    jobs_region=$(printf '%s\n' "$jobs_trace" | LC_ALL=C awk '
      /^loc=/ {n++; if ($0 ~ /^loc=[A-Z][A-Z]$/) code=substr($0,5)}
      END {if (n==1) print code}')
  fi
  case "$jobs_region" in
    CN|cn) printf '%s\n' CN ;;
    ''|XX|T1) printf '%s\n' unknown ;;
    [A-Z][A-Z]|overseas|OVERSEAS) printf '%s\n' overseas ;;
    *) printf '%s\n' unknown ;;
  esac
)
# 官方发布目录和摘要只走 GitHub。网络故障时先换 HTTP 版本，再可中断地退避。
jobsnetscope_uv_official() (
  jobs_delay=2
  while :; do
    for jobs_mode in auto http1; do
      jobs_http=--show-error
      [ "$jobs_mode" = auto ] || jobs_http=--http1.1
      jobs_reply=$(curl -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 --connect-timeout 5 \
        --speed-time 8 --speed-limit 1024 --max-time 20 "$jobs_http" "$@") && {
        printf '%s' "$jobs_reply"
        return 0
      }
      jobs_result=$?
      case "$jobs_result" in
        5|6|7|16|18|28|35|52|55|56|92) ;;
        *) return "$jobs_result" ;;
      esac
    done
    printf 'uv 官方请求中断，%s 秒后重试，Ctrl+C 取消。\n' "$jobs_delay" >&2
    sleep "$jobs_delay" || return $?
    [ "$jobs_delay" -ge 16 ] || jobs_delay=$((jobs_delay * 2))
  done
)
# 镜像只接收无认证的公开文件名。校验范围和 gzip 文件头，避免把首页当成下载样本。
jobsnetscope_uv_probe() (
  jobs_sample="$2/sample"
  jobs_metrics=$(curl -q -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 \
    --connect-timeout 3 --max-time 8 --range 0-65535 --max-filesize 65536 \
    --dump-header "$jobs_sample.headers" --output "$jobs_sample" \
    --write-out '%{http_code} %{size_download} %{time_starttransfer} %{speed_download}' "$1") || return $?
  case "$jobs_metrics" in '206 65536 '*) ;; *) return 1 ;; esac
  [ "$(od -An -N2 -tx1 "$jobs_sample" | tr -d ' \n')" = 1f8b ] || return 1
  LC_ALL=C awk '
    /^HTTP\// {ok=0}
    tolower($1)=="content-range:" && $2=="bytes" && $3 ~ /^0-65535\/[0-9]+\r?$/ {
      split($3, limits, "/"); ok=(limits[2]+0 > 65536)
    }
    END {exit !ok}' "$jobs_sample.headers" || return 1
  printf 'uv 样本 64 KiB，%s B/s。\n' "${jobs_metrics##* }" >&2
)
# 摘要已由官方取得。只在本次下载中启用选路，失败文件留在私有临时目录。
jobsnetscope_uv_fetch() (
  jobs_tag=$1
  jobs_file=$2
  jobs_stage=$3
  jobs_sha=$4
  jobs_log=$5
  jobs_delay=2
  jobs_origin="https://github.com/astral-sh/uv/releases/download/$jobs_tag/$jobs_file"
  while :; do
    jobs_region=$(jobsnetscope_uv_region) || return $?
    set -- official http1
    if [ "$jobs_region" = CN ] && [ ! -f "${CURL_HOME:-$HOME}/.curlrc" ] &&
       [ ! -f "${XDG_CONFIG_HOME:-$HOME/.config}/curlrc" ] && [ ! -f "$HOME/.curlrc" ]; then
      set -- mirror "$@"
    fi
    for jobs_route in "$@"; do
      jobs_url=$jobs_origin
      case "$jobs_route" in
        mirror) jobs_url="https://mirrors.sdu.edu.cn/github-release/astral-sh_uv/$jobs_tag/$jobs_file"; jobs_option=-q ;;
        official) jobs_option=--show-error ;;
        http1) jobs_option=--http1.1 ;;
      esac
      printf 'uv: %s %s %s\n' "$jobs_region" "$jobs_route" "$jobs_url" >> "$jobs_log"
      if [ -t 2 ] && [ "${TERM:-dumb}" != dumb ] && [ -z "${NO_COLOR+x}" ] &&
         [ "${PLAIN_OUTPUT:-}" != 1 ] && [ "${IS_SOURCETREE_RUNTIME:-}" != 1 ]; then
        printf 'uv 下载出口 %s · \033[34;4m%s\033[0m (%s)\n' "$jobs_region" "$jobs_url" "$jobs_route" >&2
      else
        printf 'uv 下载出口 %s · %s (%s)\n' "$jobs_region" "$jobs_url" "$jobs_route" >&2
      fi
      jobs_result=0
      if [ "$jobs_route" = mirror ]; then
        jobsnetscope_uv_probe "$jobs_url" "$jobs_stage" || jobs_result=$?
      fi
      if [ "$jobs_result" -eq 0 ]; then
        curl "$jobs_option" --fail --show-error --location --proto '=https' --proto-redir '=https' \
          --tlsv1.2 --connect-timeout 5 --speed-limit 65536 --speed-time 20 --max-filesize 134217728 \
          --output "$jobs_stage/$jobs_file" "$jobs_url" || jobs_result=$?
      fi
      if [ "$jobs_result" -eq 0 ]; then
        jobs_actual=$(jobsnetscope_sha256 "$jobs_stage/$jobs_file") || return 1
        [ "$jobs_actual" != "$jobs_sha" ] || return 0
        printf 'Checksum mismatch: expected %s, actual %s\n' "$jobs_sha" "$jobs_actual" >> "$jobs_log"
        printf 'uv SHA-256 不匹配，未解压或执行。\n' >&2
        [ "$jobs_route" = mirror ] || return 1
        continue
      fi
      printf 'uv %s curl/probe failure: %s\n' "$jobs_route" "$jobs_result" >> "$jobs_log"
      printf 'uv %s 线路请求失败（%s）。\n' "$jobs_route" "$jobs_result" >&2
      case "$jobs_result" in
        23|26|27|126|127|129|130|131|137|143) return "$jobs_result" ;;
        5|6|7|16|18|28|35|52|55|56|92) ;;
        *) [ "$jobs_route" = mirror ] || return "$jobs_result" ;;
      esac
    done
    printf 'uv 线路中断或连续 20 秒低于 64 KiB/s，%s 秒后重测，Ctrl+C 取消。\n' "$jobs_delay" >&2
    sleep "$jobs_delay" || return $?
    [ "$jobs_delay" -ge 16 ] || jobs_delay=$((jobs_delay * 2))
  done
)
# Resolve the upstream latest-release redirect once; all assets use that resolved tag.
jobsnetscope_resolve_uv_release() (
  jobs_ref=$(jobsnetscope_uv_official --output /dev/null --write-out '%{url_effective}' \
    "$JOBSNETSCOPE_UV_RELEASES/latest" 2>> "$1") || return $?
  case "$jobs_ref" in "$JOBSNETSCOPE_UV_RELEASES"/tag/*) jobs_tag=${jobs_ref##*/} ;; *) return 1 ;; esac
  [ "$jobs_ref" = "$JOBSNETSCOPE_UV_RELEASES/tag/$jobs_tag" ] || return 1
  printf '%s\n' "$jobs_tag" | grep -Ex '[0-9]+\.[0-9]+\.[0-9]+'
)
# Verify the archive before extracting only its known uv executable into a private staging directory.
jobsnetscope_install_uv() (
  jobs_uv_root=$1
  jobs_uv_log=$2
  if [ -n "${ZSH_VERSION:-}" ]; then setopt local_options no_nomatch; fi
  for jobs_candidate in "$jobs_uv_root"/uv/*/uv "$(command -v uv 2>/dev/null || true)"; do
    [ -f "$jobs_candidate" ] && [ -x "$jobs_candidate" ] || continue
    case "$jobs_candidate" in "$jobs_uv_root"/*)
      [ ! -L "$jobs_candidate" ] && [ ! -L "${jobs_candidate%/*}" ] || continue ;;
    esac
    jobs_existing=$("$jobs_candidate" --version 2>/dev/null) || continue
    printf '%s\n' "$jobs_existing" | grep -Eq '^uv [0-9]+\.[0-9]+\.[0-9]+([[:space:]]|$)' || continue
    "$jobs_candidate" python install --help 2>/dev/null | grep -F -q -- '--no-bin' || continue
    printf '%s\n' "$jobs_candidate"; return 0
  done
  for jobs_tool in curl tar tr awk od; do
    command -v "$jobs_tool" >/dev/null 2>&1 || { jobsnetscope_native_note "缺少原生工具 ${jobs_tool}；请安装该工具后重试，不会自动运行系统包管理器。"; return 1; }
  done
  if ! command -v shasum >/dev/null 2>&1 && ! command -v sha256sum >/dev/null 2>&1; then
    jobsnetscope_native_note '缺少 shasum / sha256sum，不能安全验证下载。'; return 1
  fi
  jobs_target=$(jobsnetscope_uv_target) || return 1
  jobs_uv_version=$(jobsnetscope_resolve_uv_release "$jobs_uv_log") || {
    jobs_resolve_status=$?
    cat "$jobs_uv_log" >&2
    jobsnetscope_native_note "无法确认 uv 官方稳定版本（退出码 $(jobsnetscope_exit_value "$jobs_resolve_status")）。日志：$jobs_uv_log"
    return "$jobs_resolve_status"
  }
  jobs_uv_release="$JOBSNETSCOPE_UV_RELEASES/download/$jobs_uv_version"
  jobs_uv_directory="$jobs_uv_root/uv/$jobs_uv_version"
  [ ! -L "$jobs_uv_directory" ] && { [ ! -e "$jobs_uv_directory" ] || [ -d "$jobs_uv_directory" ]; } || return 1
  mkdir -p -- "$jobs_uv_directory" || return 1
  jobs_uv_binary="$jobs_uv_directory/uv"
  [ ! -e "$jobs_uv_binary" ] && [ ! -L "$jobs_uv_binary" ] || {
    jobsnetscope_native_note "不能覆盖未通过健康检查的 uv：$jobs_uv_binary"; return 1;
  }
  jobs_archive="uv-$jobs_target.tar.gz"
  jobs_staging=$(mktemp -d "$jobs_uv_root/.native-bootstrap.XXXXXX") || return 1
  trap 'rm -rf -- "$jobs_staging"' 0
  trap 'exit 130' INT
  trap 'exit 143' HUP TERM
  jobsnetscope_uv_official --max-filesize 4096 --output "$jobs_staging/checksum.sha256" \
    "$jobs_uv_release/$jobs_archive.sha256" || return $?
  IFS=' ' read -r jobs_expected jobs_unused < "$jobs_staging/checksum.sha256" || [ -n "${jobs_expected:-}" ] || return 1
  jobs_expected=$(printf '%s' "$jobs_expected" | tr '[:upper:]' '[:lower:]')
  case "$jobs_expected" in ''|*[!a-f0-9]*) jobsnetscope_native_note '发布方 SHA-256 文件格式错误，未执行下载文件。'; return 1 ;; esac
  [ "${#jobs_expected}" -eq 64 ] || { jobsnetscope_native_note '发布方 SHA-256 长度错误，未执行下载文件。'; return 1; }
  printf 'uv release: %s/%s\n' "$jobs_uv_release" "$jobs_archive" >> "$jobs_uv_log"
  jobsnetscope_uv_fetch "$jobs_uv_version" "$jobs_archive" "$jobs_staging" "$jobs_expected" "$jobs_uv_log" || return $?
  # Extract to stdout: unrelated paths, symbolic links and archive traversal entries are never materialized.
  if ! tar -xOf "$jobs_staging/$jobs_archive" "uv-$jobs_target/uv" > "$jobs_staging/uv" 2>> "$jobs_uv_log"; then
    jobsnetscope_native_note "无法读取压缩包内已知 uv 可执行文件。日志：$jobs_uv_log"; return 1
  fi
  [ -s "$jobs_staging/uv" ] || { jobsnetscope_native_note 'uv 解包结果为空，未执行。'; return 1; }
  chmod 700 "$jobs_staging/uv" || return 1
  case "$("$jobs_staging/uv" --version 2>> "$jobs_uv_log" || true)" in
    "uv $jobs_uv_version"|"uv $jobs_uv_version "*) ;;
    *) jobsnetscope_native_note "uv 校验后仍不能运行或版本不符。日志：$jobs_uv_log"; return 1 ;;
  esac
  "$jobs_staging/uv" python install --help 2>> "$jobs_uv_log" | grep -F -q -- '--no-bin' || {
    jobsnetscope_native_note '本轮 uv 不支持私有 Python 安装所需的 --no-bin。'; return 1;
  }
  ln -- "$jobs_staging/uv" "$jobs_uv_binary" || return 1
  printf 'Verified uv %s archive SHA256 %s\n' "$jobs_uv_version" "$jobs_expected" >> "$jobs_uv_log"
  printf '%s\n' "$jobs_uv_binary"
)
# Prepare a private interpreter only after the single explicit repair confirmation.
jobsnetscope_install_python() {
  jobsnetscope_check_macos || return 1
  jobs_install_root=$(jobsnetscope_cache_root) || return 1
  jobsnetscope_validate_cache "$jobs_install_root" || return 1
  jobsnetscope_uv_target >/dev/null || return 1
  jobsnetscope_confirm_native_install "$jobs_install_root" || return $?
  umask 077
  mkdir -p "$jobs_install_root/uv" "$jobs_install_root/Python" "$jobs_install_root/Logs" || {
    jobsnetscope_native_note "无法写入应用缓存：$jobs_install_root"; return 1;
  }
  jobs_native_log="$jobs_install_root/Logs/native-bootstrap-$(date +%Y%m%d-%H%M%S)-$$.log"
  : > "$jobs_native_log" || return 1
  jobsnetscope_native_note "环境修复日志：$jobs_native_log"
  JOBSNETSCOPE_UV=$(jobsnetscope_install_uv "$jobs_install_root" "$jobs_native_log") || return $?
  export JOBSNETSCOPE_UV
  jobsnetscope_native_note "安装独立 Python 3.13 到：$jobs_install_root/Python"
  UV_PYTHON_INSTALL_DIR="$jobs_install_root/Python" "$JOBSNETSCOPE_UV" python install 3.13 \
    --no-bin --install-dir "$jobs_install_root/Python" --cache-dir "$jobs_install_root/uv-cache" --no-config >> "$jobs_native_log" 2>&1
  jobs_python_status=$?
  if [ "$jobs_python_status" -ne 0 ]; then
    cat "$jobs_native_log" >&2
    jobsnetscope_native_note "Python 下载/安装失败（退出码 $(jobsnetscope_exit_value "$jobs_python_status")），日志：$jobs_native_log"
    return "$jobs_python_status"
  fi
  PYTHON_BIN=$(UV_PYTHON_INSTALL_DIR="$jobs_install_root/Python" "$JOBSNETSCOPE_UV" python find 3.13 \
    --managed-python --system --no-project --no-python-downloads --no-config 2>> "$jobs_native_log") || {
    cat "$jobs_native_log" >&2; jobsnetscope_native_note '安装后未找到独立 Python；停止启动。'; return 1;
  }
  case "$PYTHON_BIN" in "$jobs_install_root"/Python/*) ;; *) jobsnetscope_native_note "uv 返回应用缓存之外的解释器：$PYTHON_BIN"; return 1 ;; esac
  if ! "$PYTHON_BIN" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3,13) else 1)' >> "$jobs_native_log" 2>&1; then
    cat "$jobs_native_log" >&2; jobsnetscope_native_note "Python 3.13 复检失败：$PYTHON_BIN"; return 1
  fi
  jobsnetscope_native_note "兼容 Python 已就绪：${PYTHON_BIN}；继续检查本次所需依赖。"
}
