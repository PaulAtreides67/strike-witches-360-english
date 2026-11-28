#!/usr/bin/env python3
"""
apply.py - Apply the xdelta release patches to a game folder.

Usage: python apply.py <game folder> <TU file> [--xdelta <path to xdelta3>]

Steps:
1. Bake TU into a temp file (import bake_tu)
2. For every manifest line: check src sha1, run xdelta3 -d -s src patch out, check dst sha1
3. Write result back IN PLACE only after all files decoded fine (decode all to a temp dir first)
4. Keep a backup/ of replaced originals (sibling folder <game folder>_backup)
5. Print a summary
6. Tell the user to disable the TU in Aurora afterwards (TU is baked in)

Look for xdelta3 next to apply.py, then on PATH, else tell user where to get it
(https://github.com/jmacd/xdelta-gpl/releases).
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

# Use absolute path for __file__ to handle relative paths correctly
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Add our bundled lib to path
sys.path.insert(0, os.path.join(BASE_DIR, 'lib'))

from bake_tu import main as bake_tu_main


def file_sha1(path):
    with open(path, 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()


def find_xdelta(xdelta_arg=None):
    """Find xdelta3 executable."""
    # 1. Explicit argument
    if xdelta_arg and os.path.exists(xdelta_arg):
        return xdelta_arg
    
    # 2. Next to apply.py
    local = os.path.join(BASE_DIR, 'xdelta3.exe')
    if os.path.exists(local):
        return local
    
    local = os.path.join(BASE_DIR, 'xdelta3')
    if os.path.exists(local):
        return local
    
    # 3. On PATH
    for name in ('xdelta3.exe', 'xdelta3', 'xdelta.exe', 'xdelta'):
        path = shutil.which(name)
        if path:
            return path
    
    return None


def run_cmd(cmd):
    """Run a command and return (success, stdout, stderr)."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0, result.stdout, result.stderr


def main(argv):
    if len(argv) < 2:
        print("Usage: python apply.py <game folder> <TU file> [--xdelta <path to xdelta3>]")
        return 2
    
    game_folder = os.path.abspath(argv[0])
    tu_pkg = argv[1]
    xdelta_arg = None
    if '--xdelta' in argv:
        idx = argv.index('--xdelta')
        if idx + 1 < len(argv):
            xdelta_arg = argv[idx + 1]
    
    # Verify game folder (use abspath to strip trailing slash)
    game_folder = os.path.abspath(game_folder)
    if not os.path.isdir(game_folder):
        print(f"ERROR: Game folder not found: {game_folder}")
        return 1
    
    disc_xex = os.path.join(game_folder, 'default.xex')
    if not os.path.exists(disc_xex):
        print(f"ERROR: default.xex not found in game folder: {disc_xex}")
        return 1
    
    # Verify TU file
    if not os.path.exists(tu_pkg):
        print(f"ERROR: TU file not found: {tu_pkg}")
        return 1
    
    # Find xdelta3
    xdelta_exe = find_xdelta(xdelta_arg)
    if not xdelta_exe:
        print("ERROR: xdelta3 not found.")
        print("  Looked for: xdelta3.exe, xdelta3, xdelta.exe, xdelta")
        print("  - Next to apply.py")
        print("  - On PATH")
        print("  Download from: https://github.com/jmacd/xdelta-gpl/releases")
        return 1
    print(f"Using xdelta3: {xdelta_exe}")
    
    # Read manifest
    manifest_path = os.path.join(BASE_DIR, 'manifest.txt')
    if not os.path.exists(manifest_path):
        print(f"ERROR: manifest.txt not found at {manifest_path}")
        return 1
    
    patches_dir = os.path.join(BASE_DIR, 'patches')
    if not os.path.isdir(patches_dir):
        print(f"ERROR: patches directory not found at {patches_dir}")
        return 1
    
    # Parse manifest
    manifest_entries = []
    with open(manifest_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split('|')
            if len(parts) != 3:
                print(f"ERROR: Invalid manifest line: {line}")
                return 1
            rel, src_sha1, dst_sha1 = parts
            manifest_entries.append((rel, src_sha1, dst_sha1))
    
    print(f"Manifest entries: {len(manifest_entries)}")
    
    # Check if already patched
    all_already_patched = True
    for rel, src_sha1, dst_sha1 in manifest_entries:
        if rel == 'default.xex':
            # Need to check if TU is already baked - compare disc xex SHA with expected baked SHA
            # But we can't do that without baking TU. Instead check if xex matches dst_sha1
            actual_sha1 = file_sha1(disc_xex)
            if actual_sha1 != dst_sha1:
                all_already_patched = False
                break
        else:
            target_file = os.path.join(game_folder, rel)
            if not os.path.exists(target_file):
                all_already_patched = False
                break
            actual_sha1 = file_sha1(target_file)
            if actual_sha1 != dst_sha1:
                all_already_patched = False
                break
    
    if all_already_patched:
        print("Already patched (all files match destination SHA-1)")
        return 0
    
    # Backup directory (sibling folder, NOT inside game folder)
    backup_dir = game_folder + '_backup'
    if os.path.exists(backup_dir):
        print(f"ERROR: Backup directory already exists: {backup_dir}")
        print("       Remove or rename it before proceeding.")
        return 1
    
    # Create temp directory for baking TU and decoding patches
    with tempfile.TemporaryDirectory() as tmpdir:
        tu_baked_xex = os.path.join(tmpdir, 'default_tuonly.xex')
        
        # Step 1: Bake TU
        print("\n=== Step 1: Baking TU ===")
        result = bake_tu_main([disc_xex, tu_pkg, tu_baked_xex])
        if result != 0:
            print("ERROR: TU baking failed")
            return 1
        
        # Verify TU baked xex SHA-1
        tu_baked_sha1 = file_sha1(tu_baked_xex)
        expected_tu_baked_sha1 = None
        for rel, src_sha1, _ in manifest_entries:
            if rel == 'default.xex':
                expected_tu_baked_sha1 = src_sha1
                break
        if expected_tu_baked_sha1 and tu_baked_sha1 != expected_tu_baked_sha1:
            print(f"ERROR: Baked TU SHA-1 mismatch")
            print(f"  Expected: {expected_tu_baked_sha1}")
            print(f"  Got:      {tu_baked_sha1}")
            return 1
        print(f"  TU baked SHA-1 verified: {tu_baked_sha1}")
        
        # Step 2: Decode all patches to temp directory first
        print("\n=== Step 2: Decoding patches to temp directory ===")
        decoded_files = {}
        
        for rel, src_sha1, dst_sha1 in manifest_entries:
            if rel == 'default.xex':
                src_file = tu_baked_xex
            else:
                src_file = os.path.join(game_folder, rel)
            
            # Verify source SHA-1
            if not os.path.exists(src_file):
                print(f"ERROR: Source file not found: {src_file}")
                return 1
            
            actual_src_sha1 = file_sha1(src_file)
            if actual_src_sha1 != src_sha1:
                print(f"ERROR: Source SHA-1 mismatch for {rel}")
                print(f"  Expected: {src_sha1}")
                print(f"  Got:      {actual_src_sha1}")
                return 1
            
            patch_file = os.path.join(patches_dir, rel + '.xdelta')
            if not os.path.exists(patch_file):
                print(f"ERROR: Patch file not found: {patch_file}")
                return 1
            
            # Decode to temp file
            out_file = os.path.join(tmpdir, rel)
            os.makedirs(os.path.dirname(out_file), exist_ok=True)
            
            print(f"  Decoding {rel}...")
            sys.stdout.flush()
            
            success, stdout, stderr = run_cmd([
                xdelta_exe, '-d',
                '-s', src_file,
                patch_file,
                out_file
            ])
            
            if not success:
                print(f"ERROR: xdelta3 decode failed for {rel}")
                print(f"  {stderr}")
                return 1
            
            # Verify destination SHA-1
            actual_dst_sha1 = file_sha1(out_file)
            if actual_dst_sha1 != dst_sha1:
                print(f"ERROR: Destination SHA-1 mismatch for {rel}")
                print(f"  Expected: {dst_sha1}")
                print(f"  Got:      {actual_dst_sha1}")
                return 1
            
            decoded_files[rel] = out_file
            print(f"    OK: {rel}")
        
        # Step 3: All decoded successfully - create backup directory now
        print(f"\n=== Step 3: Creating backup directory: {backup_dir} ===")
        os.makedirs(backup_dir)
        
        # Step 4: Apply decoded files in place
        print("\n=== Step 4: Applying decoded files in place ===")
        
        for rel, _, _ in manifest_entries:
            src_file = os.path.join(game_folder, rel)
            decoded_file = decoded_files[rel]
            
            # Backup original
            backup_file = os.path.join(backup_dir, rel)
            os.makedirs(os.path.dirname(backup_file), exist_ok=True)
            if os.path.exists(src_file):
                shutil.copy2(src_file, backup_file)
            
            # Write decoded file
            shutil.copy2(decoded_file, src_file)
            print(f"  Applied: {rel}")
        
        # Step 5: Verify all applied files
        print("\n=== Step 5: Verifying applied files ===")
        all_ok = True
        for rel, _, dst_sha1 in manifest_entries:
            applied_file = os.path.join(game_folder, rel)
            actual_sha1 = file_sha1(applied_file)
            if actual_sha1 != dst_sha1:
                print(f"ERROR: Verification failed for {rel}")
                print(f"  Expected: {dst_sha1}")
                print(f"  Got:      {actual_sha1}")
                all_ok = False
            else:
                print(f"  OK: {rel}")
        
        if not all_ok:
            print("\nERROR: Some files failed verification!")
            return 1
        
        # Summary
        print(f"\n=== Summary ===")
        print(f"Successfully patched {len(manifest_entries)} files")
        print(f"Original files backed up to: {backup_dir}")
        print(f"\nIMPORTANT: The Title Update is now baked into default.xex.")
        print(f"           Disable the TU in Aurora/Dashboard to avoid conflicts.")
    
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))