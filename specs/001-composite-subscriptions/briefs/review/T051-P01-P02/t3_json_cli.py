#!/usr/bin/env python3
"""Keep CLI diagnostic logging out of JSON; preserve all runner routing args.

The installed CLI prints migration-version warnings to stdout at its default log
level. No result parsing, target validation or send behavior is changed here.
"""
import os
import sys

CLI = "/home/nojan/.local/bin/t3"
os.execv(CLI, [CLI, "--log-level", "error", *sys.argv[1:]])
