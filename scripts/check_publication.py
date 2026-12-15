#!/usr/bin/env python3
"""Bounded public-source hygiene check; not a comprehensive secret detector."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = {'.gitignore', '.dockerignore', 'Dockerfile', 'README.md', 'LICENSE', 'SECURITY.md'}
TREES = {'app', 'web', 'tests', 'scripts', 'docs', '.github'}
SUFFIXES = {'.py', '.js', '.mjs', '.html', '.css', '.svg', '.webmanifest', '.md', '.json', '.toml', '.yml', '.yaml', '.example', '.txt'}
IGNORED = {'.git', '__pycache__', '.venv', '.pytest_cache', 'node_modules', 'runtime-data', 'data', 'private', 'coverage'}
PATTERNS = [
    ('private-key', re.compile(r'-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----')),
    ('github-token', re.compile(r'\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b')),
    ('cloud-key', re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ('absolute-home', re.compile(r'/(?:home|Users)/[A-Za-z0-9_.-]+/')),
    ('scrypt-value', re.compile(r'scrypt\$[0-9]+\$[0-9]+\$[0-9]+\$[0-9a-f]{20,}')),
]
EMAIL = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')


def allowed(path):
    parts = path.parts
    return ((len(parts) == 1 and path.name in ROOT_FILES)
            or (parts[0] in TREES and path.suffix in SUFFIXES))


def check():
    failures = []
    tracked = []
    if (ROOT / '.git').is_dir():
        output = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, check=True, capture_output=True).stdout
        tracked = [Path(p.decode()) for p in output.split(b'\0') if p]
    for rel in tracked:
        if not allowed(rel) or rel.name in {'catalog.md', 'catalog.json'} or any(x in IGNORED for x in rel.parts):
            failures.append((str(rel), 'forbidden-tracked-path'))
    files = []
    for path in ROOT.rglob('*'):
        rel = path.relative_to(ROOT)
        if any(x in IGNORED for x in rel.parts):
            continue
        if path.is_symlink():
            failures.append((str(rel), 'symlink'))
            continue
        if not path.is_file():
            continue
        if not allowed(rel):
            failures.append((str(rel), 'unexpected-source-path'))
            continue
        if path.stat().st_size > 512 * 1024:
            failures.append((str(rel), 'source-size-limit'))
            continue
        files.append(path)
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeError:
            failures.append((str(rel), 'non-text-source'))
            continue
        for label, pattern in PATTERNS:
            if pattern.search(text):
                failures.append((str(rel), label))
        for match in EMAIL.finditer(text):
            domain = match.group().split('@', 1)[1].lower()
            if not (domain in {'example.com', 'example.org', 'example.net', 'example.invalid'} or domain.endswith('.example')):
                failures.append((str(rel), 'non-example-email'))
    if failures:
        for path, label in sorted(set(failures)):
            print(f'FAIL {path}: {label}')
        return 1
    print(f'Publication hygiene passed: {len(files)} source files; no runtime payload selected.')
    return 0


if __name__ == '__main__':
    sys.exit(check())
