"""Portable/native entry: prepare source runtimes before opening the GUI."""

import os
import sys

if getattr(sys, "frozen", False) or os.environ.get("JOBSNETSCOPE_ENV_READY") == "1":
    from netscope.cli import main
else:
    from netscope.bootstrap import main

raise SystemExit(main())

