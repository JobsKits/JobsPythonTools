#!/bin/sh
set -u

# Locate the complete source tree independently of the current working directory.
initialize_paths() {
  SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || return 1
  JOBSNETSCOPE_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd) || return 1
  if [ ! -f "$JOBSNETSCOPE_ROOT/JobsNetScoper/src/netscope/bootstrap.py" ]; then
    printf '%s\n' '源码不完整，请完整解压 JobsNetScoper.py 并保留目录结构。' >&2
    return 1
  fi
  JOBSNETSCOPE_NATIVE_HELPER="$JOBSNETSCOPE_ROOT/bootstrap/native-posix.sh/native-posix.sh"
  if [ ! -f "$JOBSNETSCOPE_NATIVE_HELPER" ]; then
    printf '%s\n' "缺少原生环境引导模块：$JOBSNETSCOPE_NATIVE_HELPER；请完整解压工程。" >&2
    return 1
  fi
  . "$JOBSNETSCOPE_NATIVE_HELPER" || return 1
  jobsnet_helper_loaded=1
  export PYTHONPATH="$JOBSNETSCOPE_ROOT/JobsNetScoper/src${PYTHONPATH:+:$PYTHONPATH}"
}

# Existing Python, including 3.15, delegates compatibility decisions to the Python manager.
find_python() {
  jobsnetscope_find_python || jobsnetscope_install_python
}

# The bootstrap preserves CLI arguments or opens a detached GUI and checks readiness.
run_application() {
  exec "$PYTHON_BIN" -m netscope.bootstrap "$@"
}

main() {
  initialize_paths || return 1  # Locate sources from the script path.
  find_python || return $?      # Native repair is needed only when no bootstrap Python exists.
  run_application "$@"         # Start GUI or an explicit CLI subcommand.
}

jobsnet_helper_loaded=0
main "$@"
JOBSNETSCOPE_EXIT=$?
if [ "$JOBSNETSCOPE_EXIT" -ne 0 ]; then
  jobsnet_status="$JOBSNETSCOPE_EXIT"
  if [ "$jobsnet_helper_loaded" = 1 ]; then
    jobsnet_status=$(jobsnetscope_exit_value "$JOBSNETSCOPE_EXIT")
  elif [ -t 2 ] && [ "${TERM:-dumb}" != dumb ] && [ -z "${NO_COLOR+x}" ] &&
       [ "${PLAIN_OUTPUT:-0}" != 1 ] && [ "${IS_SOURCETREE_RUNTIME:-0}" != 1 ] &&
       ! env | LC_ALL=C grep -iE '^(SOURCETREE|SOURCE_TREE)' >/dev/null; then
    # 源码缺失时也能标出失败码，此时公共模块还未加载。
    jobsnet_status=$(printf '\033[1;31m%s\033[0m' "$JOBSNETSCOPE_EXIT")
  fi
  printf '%s\n' "启动失败（退出码 ${jobsnet_status}）；请查看上方具体原因和同目录 README.md。" >&2
fi
exit "$JOBSNETSCOPE_EXIT"
