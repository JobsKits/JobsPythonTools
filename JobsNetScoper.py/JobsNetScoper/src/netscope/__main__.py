"""Use the same environment preparation for source and installed modules."""

import os
import sys

if getattr(sys, "frozen", False) or os.environ.get("JOBSNETSCOPE_ENV_READY") == "1":
    from .cli import main
else:
    from .bootstrap import main

raise SystemExit(main())

