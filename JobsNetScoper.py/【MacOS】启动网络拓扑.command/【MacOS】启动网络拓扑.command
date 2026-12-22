#!/bin/zsh
set -u

# Capture the command-file path before zsh changes $0 to a function name.
typeset -r JOBSNETSCOPE_ENTRY_FILE="${0:A}"

# Resolve resources relative to this complete extracted project.
initialize_paths() {
  SCRIPT_DIR="${JOBSNETSCOPE_ENTRY_FILE:h}"
  JOBSNETSCOPE_ROOT="${SCRIPT_DIR:h}"
  if [[ ! -f "$JOBSNETSCOPE_ROOT/JobsNetScoper/src/netscope/bootstrap.py" ]]; then
    print -u2 -- "找不到启动模块，请核对以下实际路径："
    print -u2 -- "入口脚本：$JOBSNETSCOPE_ENTRY_FILE"
    print -u2 -- "工程目录：$JOBSNETSCOPE_ROOT"
    print -u2 -- "缺少文件：$JOBSNETSCOPE_ROOT/JobsNetScoper/src/netscope/bootstrap.py"
    print -u2 -- "请保留 JobsNetScoper.py 工程的完整目录结构。"
    return 1
  fi
  JOBSNETSCOPE_NATIVE_HELPER="$JOBSNETSCOPE_ROOT/bootstrap/native-posix.sh/native-posix.sh"
  if [[ ! -f "$JOBSNETSCOPE_NATIVE_HELPER" ]]; then
    print -u2 -- "缺少原生环境引导模块：$JOBSNETSCOPE_NATIVE_HELPER；请完整解压工程。"
    return 1
  fi
  source "$JOBSNETSCOPE_NATIVE_HELPER"
  export PYTHONPATH="$JOBSNETSCOPE_ROOT/JobsNetScoper/src${PYTHONPATH:+:$PYTHONPATH}"
}

# A 3.15 interpreter can run the manager; only a completely missing Python uses native repair.
find_python() {
  jobsnetscope_find_python || jobsnetscope_install_python
}

# A successful GUI bootstrap ends this launcher after the new window is ready.
run_application() {
  "$PYTHON_BIN" -m netscope.bootstrap "$@"
}

# Pause only a failed interactive launcher; never close other Terminal windows.
show_failure() {
  if [[ -t 0 ]]; then
    if [[ -t 0 && -t 1 && -n "${TERM:-}" && "$TERM" != dumb && -z "${NO_COLOR+x}" &&
          "${PLAIN_OUTPUT:-0}" != 1 && "${JOBS_PLAIN_OUTPUT:-0}" != 1 && "${IS_SOURCETREE_RUNTIME:-0}" != 1 ]] &&
       ! /usr/bin/env | LC_ALL=C /usr/bin/grep -iE '^(SOURCETREE|SOURCE_TREE)' >/dev/null; then
      printf '\033[1;31m%s\033[0m' '启动/构建未完成，按回车关闭本入口：'
    else
      printf '%s' '启动/构建未完成，按回车关闭本入口：'
    fi
    IFS= read -r answer || true
  fi
  return 1
}

main() {
  initialize_paths || return $?  # Locate source and resources.
  case "${1:-gui}" in
    gui|--foreground) jobsnetscope_check_macos || return $? ;;
  esac
  find_python || return $?       # Reuse a bootstrap Python, or explicitly repair its absence.
  run_application "$@"          # Prepare missing dependencies or start this build.
}

main "$@"
result=$?
if (( result != 0 )); then
  show_failure
fi
exit "$result"
