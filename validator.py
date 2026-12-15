"""Validate authorized, public-safe Rust source replacements. Never publish."""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(os.environ["RUNNER_TEMP"]) / "aicoder-source"
EVIDENCE = ROOT.parent / "aicoder-validation-evidence.json"
URL = "https://github.com/brendonw87-eng/Aicoder.git"
BRANCH = "refs/heads/feature/aicoder-workspace"
ENV = {k: v for k, v in os.environ.items() if k in (
    "PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT"
)}
ENV.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_COUNT="0")

def git(*args, cwd=None):
    return subprocess.check_output(["git", *args], cwd=cwd, env=ENV, text=True).strip()

def require(condition, message):
    if not condition:
        raise SystemExit(message)

def remote_head():
    return git("ls-remote", URL, BRANCH).split()[0]

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

if sys.argv[1:] == ["--verify"]:
    evidence = json.loads(EVIDENCE.read_text())
    require(remote_head() == evidence["base"], "stale base at completion")
    git("add", "-A", cwd=ROOT)
    require(git("write-tree", cwd=ROOT) == evidence["tree"], "tested tree changed")
    print("VALIDATED " + json.dumps(evidence, sort_keys=True))
    sys.exit(0)

require(not sys.argv[1:], "unexpected arguments")
require(os.environ.get("GITHUB_EVENT_NAME") == "push", "push required")
require(os.environ.get("GITHUB_REF") == "refs/heads/main", "trusted branch required")
event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
require(event.get("repository", {}).get("full_name") == "brendonw87-eng/Aicoder-validation",
        "wrong repository")
require(event.get("after") == os.environ["GITHUB_SHA"], "wrong event revision")
require(event.get("before") == git("rev-parse", "HEAD^"), "single commit required")
changed = git("diff", "--name-only", "HEAD^", "HEAD").splitlines()
require(len(changed) == 1 and re.fullmatch(r"requests/[a-f0-9]{32}\.json", changed[0]),
        "exactly one request file must change")
require(git("diff", "--diff-filter=A", "--name-only", "HEAD^", "HEAD") == changed[0],
        "request must be new")
path = pathlib.Path(changed[0])
require(path.is_file() and not path.is_symlink(), "invalid request file")
require(path.stat().st_size <= 2_000_000, "request too large")
raw = path.read_bytes()
request = json.loads(raw)
require(set(request) == {"base", "files"}, "unexpected request fields")
base = request["base"]
require(isinstance(base, str) and re.fullmatch("[a-f0-9]{40}", base), "invalid base")
require(remote_head() == base, "stale base")
files = request["files"]
require(isinstance(files, list) and 1 <= len(files) <= 12, "invalid file count")
git("clone", "--no-checkout", URL, str(ROOT))
git("checkout", "--detach", base, cwd=ROOT)
require(git("rev-parse", "HEAD", cwd=ROOT) == base, "wrong checkout")
seen = set()
for item in files:
    require(set(item) == {"path", "content", "sha256"}, "unexpected file fields")
    name = item["path"]
    require(isinstance(name, str) and (re.fullmatch(r"src/[a-zA-Z0-9_/-]+\.rs", name) or name in ("tests/workspace_history.cjs", "tests/workspace_browser.py", "tests/workspace_native_browser.py", "install.sh", "install.ps1", "README.md")),
            "only Rust source and explicitly named existing workspace regression tests allowed")
    require(all(part not in ("", ".", "..") for part in name.split("/")), "invalid path")
    require(name not in seen, "duplicate file")
    seen.add(name)
    target = ROOT / name
    require(target.is_file() and not target.is_symlink() and target.resolve().is_relative_to(ROOT),
            "not an existing confined source file")
    require(git("ls-files", "--error-unmatch", name, cwd=ROOT) == name, "untracked target")
    require(isinstance(item["content"], str), "invalid replacement content")
    content = item["content"].encode("utf-8")
    require(digest(content) == item["sha256"], "checksum mismatch")
    target.write_bytes(content)
git("add", "-A", cwd=ROOT)
evidence = {"base": base, "tree": git("write-tree", cwd=ROOT),
            "request_sha256": digest(raw),
            "validator_commit": os.environ["GITHUB_SHA"]}
EVIDENCE.write_text(json.dumps(evidence))
print("CANDIDATE " + json.dumps(evidence, sort_keys=True))
