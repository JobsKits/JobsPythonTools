#!/usr/bin/env python3
"""JobsNetScoper GUI launcher. Keep this file beside the JobsNetScoper package."""

from pathlib import Path
import sys


def main() -> int:
    """Resolve the bundled source independently of the current working directory."""
    source = Path(__file__).resolve().parent / "JobsNetScoper" / "src"
    if not (source / "netscope" / "bootstrap.py").is_file():
        print("缺少 JobsNetScoper/src。请完整解压程序包后运行 JobsNetScoper.py。", file=sys.stderr)
        return 1
    sys.path.insert(0, str(source))
    from netscope.bootstrap import main as start
    return start()


if __name__ == "__main__":
    raise SystemExit(main())
