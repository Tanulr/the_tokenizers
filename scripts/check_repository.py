"""Check prospective commit contents without printing credential values."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "provider API key": re.compile(r"sk-(?:ant-|proj-)[0-9A-Za-z_-]{20,}"),
    "GitHub token": re.compile(r"(?:gh[pousr]_[0-9A-Za-z]{30,}|github_pat_[0-9A-Za-z_]{30,})"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
FORBIDDEN = {".venv", "__pycache__", ".data", ".runs", ".cache", "dist", "build"}


def check(staged=False):
    args = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"] if staged else [
        "git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    result = subprocess.run(args, cwd=ROOT, check=True, capture_output=True)
    names = sorted(set(n for n in result.stdout.decode("utf-8").split("\0") if n))
    problems = []
    for name in names:
        path = ROOT / name
        if not path.is_file():
            continue
        if FORBIDDEN.intersection(Path(name).parts) or (path.name.startswith(".env") and path.name != ".env.example"):
            problems.append(f"{name}: local configuration or generated file belongs outside Git")
            continue
        if path.stat().st_size > 50 * 1024 * 1024:
            problems.append(f"{name}: file exceeds this repository's 50 MiB review limit")
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".xlsx", ".zip", ".pdf"}:
            continue
        data = subprocess.run(["git", "show", f":{name}"],cwd=ROOT,capture_output=True,check=True).stdout if staged else path.read_bytes()
        try:
            content = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        for line, text in enumerate(content.splitlines(), 1):
            for kind, pattern in PATTERNS.items():
                if pattern.search(text):
                    problems.append(f"{name}:{line}: possible {kind}; value withheld")
        if path.suffix.lower() in {".json", ".jsonl"}:
            try:
                if path.suffix.lower() == ".jsonl":
                    for text in content.splitlines():
                        if text.strip():
                            json.loads(text)
                else:
                    json.loads(content)
            except json.JSONDecodeError:
                problems.append(f"{name}: invalid JSON")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"Repository content checks passed ({len(names)} files; credential values are never printed).")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="Check the index before committing")
    sys.exit(check(parser.parse_args().staged))
