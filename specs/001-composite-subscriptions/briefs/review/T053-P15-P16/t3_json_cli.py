#!/usr/bin/env python3
"""Keep CLI diagnostic logging out of JSON; preserve all runner routing args."""
import os
import sys

CLI = "/home/nojan/.local/bin/t3"
os.execv(CLI, [CLI, "--log-level", "error", *sys.argv[1:]])
