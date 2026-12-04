#!/usr/bin/env python3
"""
qad_gitingest.py
----------------
Quick-and-dirty local "gitingest"-style tool. Uses the `tree` CLI to produce
a single markdown digest of a project: directory tree, file tree, and counts.

Requires the `tree` command to be installed on the system.

Usage:
    python qad_gitingest.py <path_to_project> <path_to_generated_md_file>
"""
import os
import sys
import subprocess


def get_script_args():
    if len(sys.argv) < 3:
        print("Usage: python qad_gitingest.py <path_to_project> <path_to_generated_md_file>")
        sys.exit(1)
    dir_path = sys.argv[1]
    md_output_path = sys.argv[2]
    return dir_path, md_output_path


def run_tree(args):
    """Run `tree` with the given args list and return stdout as text."""
    try:
        result = subprocess.run(
            ["tree"] + args, capture_output=True, text=True, check=True
        )
        return result.stdout
    except FileNotFoundError:
        print("Error: `tree` command not found. Install it first "
              "(e.g. `brew install tree` or `apt install tree`).")
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"Error running tree: {e.stderr}")
        sys.exit(1)


def get_dir_and_file_count(dir_path):
    """Parse the summary line tree prints, e.g. '12 directories, 34 files'."""
    output = run_tree([dir_path])
    last_line = output.strip().splitlines()[-1]
    parts = [p.strip() for p in last_line.split(",")]
    dir_count = parts[0] if len(parts) > 0 else "unknown directories"
    file_count = parts[1] if len(parts) > 1 else "unknown files"
    return dir_count, file_count


def get_file_tree(dir_path):
    return run_tree([dir_path, "-f", "--filesfirst"])


def get_dir_tree(dir_path):
    return run_tree([dir_path, "-d"])


def main():
    dir_path, md_output_path = get_script_args()
    dir_path = os.path.abspath(dir_path)
    project_name = os.path.basename(dir_path.rstrip("/")) or dir_path

    dir_count, file_count = get_dir_and_file_count(dir_path)
    dir_tree = get_dir_tree(dir_path)
    file_tree = get_file_tree(dir_path)

    md_content = (
        f"# {project_name}\n\n"
        f"## dir and file count\n"
        f"- {dir_count}\n"
        f"- {file_count}\n\n"
        f"## project trees\n\n"
        f"### dirs only\n"
        f"```\n{dir_tree}```\n\n"
        f"### files only\n"
        f"```\n{file_tree}```\n"
    )

    with open(md_output_path, "w") as f:
        f.write(md_content)

    print(f"Wrote digest to {md_output_path}")


if __name__ == "__main__":
    main()


