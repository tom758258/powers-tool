"""Verify actual Windows build outputs; not formal acceptance."""
from __future__ import annotations

import argparse
import sys

from release_tool import ROOT, main, version_of

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-layout", action="store_true")
    args = parser.parse_args()
    target = (["--directory", str(ROOT / "release" / version_of())] if args.release_layout
              else ["--bundle", str(ROOT / "dist/desktop/win-unpacked"), "--basic"])
    sys.argv = [sys.argv[0], "smoke", *target, "--work", ".tmp_tests/ci-packaging-smoke"]
    main()
    print("Windows headless packaging smoke passed; not formal release acceptance")
