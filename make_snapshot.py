import os, re, sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", ".vite",
             ".pytest_cache", ".ipynb_checkpoints", "coverage", ".vscode", "data"}
TEXT_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".html", ".sql", ".md", ".yml", ".yaml",
            ".json", ".txt", ".ini", ".toml", ".sh", ".cfg", ".mjs", ".example"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}
MAX_FILE = 80_000      # bytes: bade files tree mein dikhengi, par content nahi jayega
PART_SIZE = 150_000    # characters per output file
SECRET = re.compile(r"(?i)((?:secret|api[_-]?key|token|service[_-]?role|password)[\w\-]*\s*[:=]\s*)(\S+)")

def wanted(name):
    low = name.lower()
    if low.startswith("project_snapshot") or low in SKIP_FILES:
        return False
    if low.startswith(".env") and not low.endswith(".example"):
        return False
    if low.startswith("dockerfile") or low in (".dockerignore", ".gitignore"):
        return True
    return os.path.splitext(low)[1] in TEXT_EXT

tree, files = [], []
for dp, dn, fn in os.walk(ROOT):
    dn[:] = sorted(d for d in dn if d not in SKIP_DIRS)
    rel_dir = os.path.relpath(dp, ROOT)
    depth = 0 if rel_dir == "." else rel_dir.count(os.sep) + 1
    if rel_dir != ".":
        tree.append("  " * (depth - 1) + os.path.basename(dp) + "/")
    for f in sorted(fn):
        if not wanted(f):
            continue
        p = os.path.join(dp, f)
        rel = os.path.relpath(p, ROOT).replace("\\", "/")
        big = os.path.getsize(p) > MAX_FILE
        tree.append("  " * depth + f + ("  (too big, content skipped)" if big else ""))
        if not big:
            files.append((rel, p))

parts, cur = [], ["PROJECT TREE\n" + "\n".join(tree) + "\n\n"]
size = len(cur[0])
for rel, p in files:
    with open(p, encoding="utf-8", errors="replace") as fh:
        body = SECRET.sub(r"\1<redacted>", fh.read())
    block = f"\n===== FILE: {rel} =====\n{body}\n"
    if size + len(block) > PART_SIZE and size > 0:
        parts.append("".join(cur)); cur, size = [], 0
    cur.append(block); size += len(block)
parts.append("".join(cur))

for i, text in enumerate(parts, 1):
    name = f"project_snapshot_part{i}.txt"
    with open(os.path.join(ROOT, name), "w", encoding="utf-8") as out:
        out.write(text)
    print(name, len(text) // 1000, "KB")
print("files included:", len(files))