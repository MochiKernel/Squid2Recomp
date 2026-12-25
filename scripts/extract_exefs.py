#!/usr/bin/env python3
"""Take only the program files (exefs) of the Switch 2 title out of a .nup dump. The dump is opened read-only.

    python3 -I -B scripts/extract_exefs.py <kit folder> <dump.nup> <output folder>      (scripts/build.py runs this)
"""
import os
import sys

kit, dump, out = sys.argv[1:4]
sys.path.insert(0, os.path.join(kit, "src", "nx2"))
import nup  # noqa: E402

package = nup.Nup(dump)
# Switch 2 title IDs start with 04, Switch 1 ones with 01.
switch2 = [t for t in package.titles if t["id"] >> 56 == 0x04]
if len(switch2) != 1:
    sys.exit("this dump does not hold exactly one Switch 2 title")
nup.extract(package, switch2[0], out, only="exefs")
