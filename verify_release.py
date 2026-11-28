#!/usr/bin/env python3
"""
verify_release.py - Verify the release package by applying it to a copy of the disc
original and comparing with the final tested tree.

Copies only default.xex + manifest files from disc into out/release14/check/,
runs apply.py on it, then compares those files with the final tree.
Must print "ALL MATCH" with the file count.
"""

import hashlib
import os
import shutil
import subprocess
import sys

# Use absolute path for __file__ to handle relative paths correctly
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def file_sha1(path):
    with open(path, 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()


def collect_files(root):
    files = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for f in filenames:
            full = os.path.join(dirpath, f)
            rel = os.path.relpath(full, root).replace('\\', '/')
            files[rel] = file_sha1(full)
    return files


def main():
    # Paths relative to project root
    project_root = os.path.dirname(os.path.dirname(BASE_DIR))
    release_dir = BASE_DIR
    
    disc_root = os.path.join(project_root, 'Strike_Witches_Shirogane_no_Tsubasa')
    en_root = os.path.join(project_root, 'Strike_Witches_Shirogane_no_Tsubasa_EN')
    test8_root = os.path.join(project_root, 'deploy', 'test8')
    test8b_root = os.path.join(project_root, 'deploy', 'test8b')
    final_xex = os.path.join(project_root, 'work', 'out', 'xex12', 'default_en.xex')
    
    # TU file (project's title update)
    tu_pkg = os.path.join(project_root, 'title_update', 'TU_11KC1UJ_0000004000000.0000000000081')
    
    # xdelta path (project's xdeltaUI)
    xdelta_exe = os.path.join(project_root, 'xdeltaUI', 'xdelta.exe')
    
    # Verification work directory
    check_dir = os.path.join(project_root, 'work', 'out', 'release14', 'check')
    
    # Read manifest to know which files to copy
    manifest_path = os.path.join(release_dir, 'manifest.txt')
    if not os.path.exists(manifest_path):
        print(f"ERROR: manifest.txt not found at {manifest_path}")
        return 1
    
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
    
    # Clean check directory and its backup sibling
    if os.path.exists(check_dir):
        shutil.rmtree(check_dir)
    os.makedirs(check_dir)
    
    # Also remove backup directory if present (from a previous failed run)
    backup_dir = check_dir + '_backup'
    if os.path.exists(backup_dir):
        shutil.rmtree(backup_dir)
    
    # Copy only default.xex + manifest files from disc
    print("=== Copying required files from disc ===")
    for rel, src_sha1, dst_sha1 in manifest_entries:
        src_file = os.path.join(disc_root, rel)
        dst_file = os.path.join(check_dir, rel)
        
        if not os.path.exists(src_file):
            print(f"ERROR: Source file not found on disc: {rel}")
            return 1
        
        os.makedirs(os.path.dirname(dst_file), exist_ok=True)
        shutil.copy2(src_file, dst_file)
        
        # Verify SHA-1 matches expected (for default.xex, the manifest src_sha1 is for
        # the TU-baked xex, not the disc original, so skip that check)
        if rel != 'default.xex':
            actual_sha1 = file_sha1(src_file)
            if actual_sha1 != src_sha1:
                print(f"ERROR: Disc file SHA-1 mismatch for {rel}")
                print(f"  Expected: {src_sha1}")
                print(f"  Got:      {actual_sha1}")
                return 1
        
        print(f"  Copied: {rel}")
    
    # Run apply.py on the check directory
    print("\n=== Running apply.py on check directory ===")
    apply_py = os.path.join(release_dir, 'apply.py')
    result = subprocess.run([
        sys.executable, apply_py, check_dir, tu_pkg, '--xdelta', xdelta_exe
    ], capture_output=True, text=True, cwd=release_dir)
    
    print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    
    if result.returncode != 0:
        print("ERROR: apply.py failed")
        return 1
    
    # Build final tree (EN + test8 + test8b overlay)
    print("\n=== Building final tree for comparison ===")
    en_files = collect_files(en_root)
    test8_files = collect_files(test8_root)
    test8b_files = collect_files(test8b_root)
    
    final_files = {}
    final_files.update(en_files)
    final_files.update(test8_files)
    final_files.update(test8b_files)
    
    # Replace default.xex with final tested xex
    final_files['default.xex'] = file_sha1(final_xex)
    
    # Compare
    print("\n=== Comparing patched files with final tree ===")
    all_match = True
    checked = 0
    
    for rel, src_sha1, dst_sha1 in manifest_entries:
        patched_file = os.path.join(check_dir, rel)
        
        if not os.path.exists(patched_file):
            print(f"ERROR: Patched file missing: {rel}")
            all_match = False
            continue
        
        actual_sha1 = file_sha1(patched_file)
        expected_sha1 = final_files.get(rel)
        
        if expected_sha1 is None:
            print(f"ERROR: {rel} not in final tree")
            all_match = False
            continue
        
        if actual_sha1 != expected_sha1:
            print(f"MISMATCH: {rel}")
            print(f"  Expected: {expected_sha1}")
            print(f"  Got:      {actual_sha1}")
            all_match = False
        else:
            checked += 1
    
    # Summary
    print(f"\n=== Verification Result ===")
    if all_match:
        print(f"ALL MATCH ({checked} files)")
        return 0
    else:
        print(f"FAILED: Some files did not match")
        return 1


if __name__ == '__main__':
    sys.exit(main())