#!/usr/bin/env python3
"""
bake_tu.py - Extract and apply Title Update to base XEX.

Usage: python bake_tu.py <disc default.xex> <TU file> <out default_tu.xex>

This script is standalone (stdlib only + bundled lib/). It:
1. Verifies SHA-1 of inputs against baked-in values (refuses on mismatch)
2. Extracts default.xexp from the STFS title update package
3. Applies the xexp delta patch to the base xex using xexpatch
4. Writes the resulting TU-baked xex to output

Expected SHA-1 values (from Strike Witches: Shirogane no Tsubasa JP disc + TU):
  Base XEX (disc default.xex):         0976295179d3d8a4efbb6355977824ffc4657f2e
  Title Update (TU_11KC1UJ...):        ee8eefb8bb07dedba09de12998d647b26e9f6c2d
  Output (default_tuonly.xex):         a5a04cb41b373bc924be7f45cf261ac13ed23b2f
"""

import hashlib
import os
import sys

# Use absolute path for __file__ to handle relative paths correctly
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Add release/ to path so we can import from lib.* as a package
sys.path.insert(0, BASE_DIR)

from lib.stfs import Stfs, walk
from lib.xexpatch import apply_patch
from lib.xexbuild import build_xex


EXPECTED_BASE_SHA1 = '0976295179d3d8a4efbb6355977824ffc4657f2e'
EXPECTED_TU_SHA1 = 'ee8eefb8bb07dedba09de12998d647b26e9f6c2d'
EXPECTED_OUTPUT_SHA1 = 'a5a04cb41b373bc924be7f45cf261ac13ed23b2f'


def file_sha1(path):
    with open(path, 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()


def main(argv):
    if len(argv) != 3:
        print("Usage: python bake_tu.py <disc default.xex> <TU file> <out default_tu.xex>")
        return 2

    base_xex_path, tu_path, out_path = argv

    # Verify inputs exist
    for p, label in [(base_xex_path, "base xex"), (tu_path, "title update")]:
        if not os.path.exists(p):
            print(f"ERROR: missing {label}: {p}")
            return 1

    # Verify SHA-1 of base xex
    base_sha1 = file_sha1(base_xex_path)
    if base_sha1 != EXPECTED_BASE_SHA1:
        print(f"ERROR: base xex SHA-1 mismatch")
        print(f"  Expected: {EXPECTED_BASE_SHA1}")
        print(f"  Got:      {base_sha1}")
        print("  This is not the expected Strike Witches JP disc default.xex")
        return 1
    print(f"Base XEX SHA-1 verified: {base_sha1}")

    # Verify SHA-1 of TU
    tu_sha1 = file_sha1(tu_path)
    if tu_sha1 != EXPECTED_TU_SHA1:
        print(f"ERROR: title update SHA-1 mismatch")
        print(f"  Expected: {EXPECTED_TU_SHA1}")
        print(f"  Got:      {tu_sha1}")
        print("  This is not the expected TU (TU_11KC1UJ_0000004000000.0000000000081)")
        return 1
    print(f"Title Update SHA-1 verified: {tu_sha1}")

    # Extract TU
    print("[1] Extracting TU...")
    with Stfs(tu_path) as st:
        root = st.read_tree()
        xexp_data = None
        for ent in walk(root):
            if ent.is_dir:
                continue
            rel = ent.path()
            if rel.lower().endswith('.xexp') or rel.lower() == 'default.xexp':
                print(f"  Found xexp: {rel}")
                xexp_data = st.read_file(ent)
                break
        if xexp_data is None:
            print("ERROR: default.xexp not found in TU")
            return 1

    # Apply patch
    print("[2] Applying xexp patch...")
    base_data = open(base_xex_path, 'rb').read()
    tu_header, tu_image, info = apply_patch(base_data, xexp_data)

    # Build the actual XEX file
    print("[3] Building XEX...")
    final_xex = build_xex(tu_header, tu_image)
    open(out_path, 'wb').write(final_xex)
    print(f"  Wrote {out_path} ({len(final_xex)} bytes)")

    # Verify output SHA-1
    out_sha1 = file_sha1(out_path)
    if out_sha1 != EXPECTED_OUTPUT_SHA1:
        print(f"ERROR: output SHA-1 mismatch")
        print(f"  Expected: {EXPECTED_OUTPUT_SHA1}")
        print(f"  Got:      {out_sha1}")
        # Delete bad output file
        try:
            os.remove(out_path)
        except OSError:
            pass
        return 1
    print(f"Output SHA-1 verified: {out_sha1}")

    print("SUCCESS: TU baked into", out_path)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))