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
  . "$JOBSNETSCOPE_NATIVE_HELPER"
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

main "$@"
JOBSNETSCOPE_EXIT=$?
if [ "$JOBSNETSCOPE_EXIT" -ne 0 ]; then
  printf '%s\n' "启动失败（退出码 $JOBSNETSCOPE_EXIT）；请查看上方具体原因和同目录 README.md。" >&2
fi
exit "$JOBSNETSCOPE_EXIT"
