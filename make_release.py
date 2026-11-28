#!/usr/bin/env python3
"""
make_release.py - Regenerates the xdelta release package from source inputs.

This script:
1. Runs bake_tu.py to produce the TU-baked xex (default_tuonly.xex)
2. Generates xdelta patches for all changed files
3. Creates manifest.txt with relpath|src_sha1|dst_sha1 for each patch

Inputs (must exist at these paths relative to project root):
- ../Strike_Witches_Shirogane_no_Tsubasa/default.xex (disc original)
- ../title_update/TU_11KC1UJ_0000004000000.0000000000081 (title update)
- ../Strike_Witches_Shirogane_no_Tsubasa_EN/ (English patched data)
- ../deploy/test8/ (test8 overlay)
- ../deploy/test8b/ (test8b overlay)
- work/out/xex12/default_en.xex (final tested xex)

Outputs in release/:
- bake_tu.py (already exists)
- patches/default.xex.xdelta (src default_tuonly.xex -> xex12)
- patches/media/data/.../*.xdelta (for each changed data file)
- manifest.txt (one line per patch: relpath|src_sha1|dst_sha1)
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


def run_cmd(cmd, cwd=None):
    print(f"  $ {' '.join(cmd)}")
    sys.stdout.flush()
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"    ERROR: {result.stderr}")
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")
    if result.stdout:
        print(f"    {result.stdout.strip()}")
    return result


def main():
    # Paths relative to project root (which is 2 levels up from release/)
    project_root = os.path.dirname(os.path.dirname(BASE_DIR))
    release_dir = BASE_DIR
    
    disc_xex = os.path.join(project_root, 'Strike_Witches_Shirogane_no_Tsubasa', 'default.xex')
    tu_pkg = os.path.join(project_root, 'title_update', 'TU_11KC1UJ_0000004000000.0000000000081')
    en_root = os.path.join(project_root, 'Strike_Witches_Shirogane_no_Tsubasa_EN')
    test8_root = os.path.join(project_root, 'deploy', 'test8')
    test8b_root = os.path.join(project_root, 'deploy', 'test8b')
    final_xex = os.path.join(project_root, 'work', 'out', 'xex12', 'default_en.xex')
    
    # Output paths
    tu_baked_xex = os.path.join(release_dir, '..', 'out', 'release14', 'default_tuonly.xex')
    patches_dir = os.path.join(release_dir, 'patches')
    manifest_path = os.path.join(release_dir, 'manifest.txt')
    xdelta_exe = os.path.join(project_root, 'xdeltaUI', 'xdelta.exe')
    
    os.makedirs(os.path.dirname(tu_baked_xex), exist_ok=True)
    os.makedirs(patches_dir, exist_ok=True)
    
    # Verify inputs
    for p, label in [
        (disc_xex, "disc default.xex"),
        (tu_pkg, "title update"),
        (en_root, "English data root"),
        (test8_root, "test8 overlay"),
        (test8b_root, "test8b overlay"),
        (final_xex, "final xex"),
        (xdelta_exe, "xdelta.exe"),
    ]:
        if not os.path.exists(p):
            print(f"ERROR: missing {label}: {p}")
            return 1
    
    # Step 1: Bake TU
    print("=== Step 1: Bake TU ===")
    run_cmd([sys.executable, os.path.join(release_dir, 'bake_tu.py'), disc_xex, tu_pkg, tu_baked_xex])
    
    # Step 2: Collect all files and find changes
    print("\n=== Step 2: Scan for changed files ===")
    
    def collect_files(root):
        files = {}
        for dirpath, dirnames, filenames in os.walk(root):
            for f in filenames:
                full = os.path.join(dirpath, f)
                rel = os.path.relpath(full, root).replace('\\', '/')
                files[rel] = file_sha1(full)
        return files
    
    orig_files = collect_files(os.path.join(project_root, 'Strike_Witches_Shirogane_no_Tsubasa'))
    en_files = collect_files(en_root)
    test8_files = collect_files(test8_root)
    test8b_files = collect_files(test8b_root)
    
    # Build final tree (EN + test8 + test8b overlay)
    final_files = {}
    final_files.update(en_files)
    final_files.update(test8_files)
    final_files.update(test8b_files)
    
    # Special handling for default.xex - source is TU-baked, target is final_xex
    tu_baked_sha1 = file_sha1(tu_baked_xex)
    final_xex_sha1 = file_sha1(final_xex)
    
    # Find changed files
    changed = []
    
    # default.xex
    if tu_baked_sha1 != final_xex_sha1:
        changed.append(('default.xex', tu_baked_sha1, final_xex_sha1))
    
    # Media/data files
    missing_sources = []
    for rel, dst_hash in final_files.items():
        if rel == 'default.xex':
            continue
        src_hash = orig_files.get(rel)
        if src_hash is None:
            missing_sources.append(rel)
        elif src_hash != dst_hash:
            changed.append((rel, src_hash, dst_hash))
    
    if missing_sources:
        print(f"ERROR: {len(missing_sources)} files in final tree have NO disc original (source-less patches not allowed):")
        for rel in missing_sources:
            print(f"  {rel}")
        return 1
    
    changed.sort(key=lambda x: x[0])
    print(f"Found {len(changed)} changed files")
    
    # Step 3: Delete stale files in patches/
    print("\n=== Step 3: Clean stale patches ===")
    for root, dirs, files in os.walk(patches_dir):
        for f in files:
            full = os.path.join(root, f)
            os.remove(full)
    print(f"  Cleared {patches_dir}")
    
    # Step 4: Generate xdelta patches
    print("\n=== Step 4: Generate xdelta patches ===")
    
    # Source file for default.xex is the TU-baked xex; for others it's the disc original
    # Destination: default.xex is final_xex; others from final tree (test8b > test8 > EN)
    
    for rel, src_hash, dst_hash in changed:
        if rel == 'default.xex':
            src_file = tu_baked_xex
            dst_file = final_xex
        else:
            # src: disc original
            src_file = os.path.join(project_root, 'Strike_Witches_Shirogane_no_Tsubasa', rel)
            # dst: test8b overlay > test8 > EN (later wins)
            if rel in test8b_files:
                dst_file = os.path.join(test8b_root, rel)
            elif rel in test8_files:
                dst_file = os.path.join(test8_root, rel)
            else:
                dst_file = os.path.join(en_root, rel)
        
        patch_file = os.path.join(patches_dir, rel + '.xdelta')
        
        os.makedirs(os.path.dirname(patch_file), exist_ok=True)
        
        print(f"  Generating patch for {rel}")
        sys.stdout.flush()
        run_cmd([
            xdelta_exe, '-e', '-9',
            '-s', src_file,
            dst_file,
            patch_file
        ])
    
    # Step 5: Write manifest.txt
    print("\n=== Step 5: Write manifest.txt ===")
    with open(manifest_path, 'w') as f:
        for rel, src_hash, dst_hash in changed:
            f.write(f'{rel}|{src_hash}|{dst_hash}\n')
    print(f"  Wrote {len(changed)} entries to manifest.txt")
    
    # Summary
    total_patch_size = sum(os.path.getsize(os.path.join(patches_dir, rel + '.xdelta')) for rel, _, _ in changed)
    print(f"\n=== Summary ===")
    print(f"Changed files: {len(changed)}")
    print(f"Total patch size: {total_patch_size:,} bytes ({total_patch_size/1024/1024:.2f} MB)")
    print(f"Patches in: {patches_dir}")
    print(f"Manifest: {manifest_path}")
    
    return 0


if __name__ == '__main__':
    sys.exit(main())