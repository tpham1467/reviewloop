"""Hard isolation around an agent CLI (spec 8.2).

The agent reads untrusted PR code, so reviewloop does not rely on the CLI alone: the agent works in a credential-free,
link-free clone, gets a scrubbed environment, and every run is checked to have changed nothing but its one output
file (plus the transcript reviewloop writes and the git index that `git diff` refreshes).
"""

import contextlib
import ctypes
import hashlib
import importlib
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
from collections.abc import Iterable, Mapping
from fnmatch import fnmatchcase
from pathlib import Path
from types import ModuleType

from reviewloop.agents import git_guard
from reviewloop.errors import AgentStepError, ConfigError, ReviewloopError

BASE_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")
# Variables the agent SDKs set on their child for their own protocol. None holds a secret; without them the Claude SDK
# cannot tell when a run ended and Cursor's backend does not recognise an SDK caller.
SDK_PROTOCOL_VARS = (
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_AGENT_SDK_VERSION",
    "CLAUDE_CODE_SDK_READS_SESSION_STATE",
    "CURSOR_SDK_CLIENT_LANGUAGE",
    "CURSOR_SDK_PYTHON_VERSION",
)
LAUNCHER = "agent-launcher"
LAUNCHER_ENV = "agent.env"
# Each launch appends its pid; `setsid` makes it a process-group leader, so the runner can kill the agent and every
# child it started, which the SDKs do not do on a timeout.
LAUNCHER_PIDS = "agent.pids"
GIT_INDEX = ".git/index"
SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"
# Agent configuration a PR can commit: project skills, settings, permissions, hooks, rules, subagents, commands and MCP
# servers of Claude Code (`.claude/`, `.mcp.json`), Codex (`.codex/`, `.agents/skills`) and Cursor (`.cursor/` with
# cli.json, permissions.json, sandbox.json, hooks.json, mcp.json, rules and skills; `.cursorrules`). `.cursorignore`
# would hide files from the review. All are removed from the copy so no CLI loads them; AGENTS.md and CLAUDE.md stay,
# they are data the review may read. An entry with a `/` (`.agents/skills`) is removed only at that path, under any
# directory; the rest of its parent stays.
AGENT_CONFIG_DIRS = (".claude", ".codex", ".cursor", ".agents/skills")
AGENT_CONFIG_FILES = (".mcp.json", ".cursorrules", ".cursorignore", ".cursorindexingignore")
# The runner's own git config could add hooks, an fsmonitor command or credentials, so none of it is read.
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
# A full commit id (SHA-1 or SHA-256); git arguments built from VCS data must be one before they reach git.
_COMMIT_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
HEAD_FETCH_HINT = (
    "fetch the pull request head into the CI checkout before reviewloop runs "
    "(GitHub: git fetch origin refs/pull/<n>/head; GitLab: git fetch origin refs/merge-requests/<iid>/head)"
)

# CI checkout config that can carry a credential or run a command: an `http.<url>.extraHeader` (actions/checkout), a
# credential helper, a URL rewrite, an included file, an askpass or ssh command. reviewloop never fetches, so all go.
_CHECKOUT_CREDENTIAL_CONFIG = re.compile(
    r"^(credential\..*|http\.(.*\.)?extraheader|url\..*\.(push)?insteadof|include\..*|includeif\..*"
    r"|core\.(askpass|sshcommand))$"
)
# Values that are URLs, where only the userinfo is a credential: the host and path stay.
_URL_VALUE = re.compile(r"^(remote\..+\.(url|pushurl|proxy)|http\.(.+\.)?proxy)$")

# Config that can carry a credential, load another config file or run a command. A fresh clone does not copy the
# source's config, but a `config` file in a git template dir does land in the clone, so strip it.
_UNSAFE_CONFIG = re.compile(
    r"^(credential\..*|http\.(.*\.)?extraheader|url\..*\.(push)?insteadof|include\..*|includeif\..*"
    r"|core\.(hookspath|fsmonitor|sshcommand|askpass)|filter\..*|diff\..*\.(textconv|command))$"
)


def is_sha(value: str) -> bool:
    """A full hex commit id, safe to pass to git as an argument (it cannot start with `-`)."""
    return _COMMIT_SHA.fullmatch(value) is not None


def _real_git() -> str:
    git = shutil.which("git")
    if git is None:
        raise AgentStepError("sandbox: git is not installed")
    return os.path.realpath(git)


def host_git_env(trusted: Path | None = None) -> dict[str, str]:
    """Environment for reviewloop's own git calls: no system, global or runner-injected config.

    `trusted` is the CI checkout. The container user may not own it, and without a global config git then refuses it
    ("dubious ownership"), so exactly that path is marked `safe.directory` (ruling R83). Never `*`, and never the
    agent sandbox, which holds content the agent controls.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
    env.pop("GIT_CONFIG_PARAMETERS", None)
    env.pop("GIT_CONFIG_COUNT", None)
    env.update(GIT_ENV)
    if trusted is not None:
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="safe.directory", GIT_CONFIG_VALUE_0=str(trusted.resolve()))
    return env


def trusted_upload_pack(source: Path) -> str:
    """`--upload-pack` for a clone or fetch from the CI checkout `source` (ruling R83b).

    git does not pass env-set config to the upload-pack it spawns for a local clone, so the `safe.directory` entry of
    `host_git_env` does not reach it; the command names the repository itself. git runs the value through a shell,
    so the path is shell-quoted. Exactly this repository is trusted, never `*`.
    """
    return f"git -c {shlex.quote(f'safe.directory={source.resolve()}/.git')} upload-pack"


def _git(cwd: Path, *args: str, stdin: str | None = None, trust: Path | None = None) -> str:
    env = host_git_env(trust)
    result = subprocess.run(  # noqa: S603
        [_real_git(), *args], cwd=cwd, env=env, input=stdin, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise AgentStepError(f"sandbox: git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def _strip_config(repo: Path) -> None:
    for remote in _git(repo, "remote").split():
        _git(repo, "remote", "remove", remote)
    listing = _git(repo, "config", "--local", "--no-includes", "--name-only", "--list")
    for key in sorted(set(listing.split())):
        if _UNSAFE_CONFIG.match(key.lower()):
            _git(repo, "config", "--local", "--unset-all", key)


def _without_userinfo(url: str) -> str:
    """`url` without `user[:password]@`, for URLs with a scheme and for bare `user:pass@host:port` proxy values."""
    scheme, sep, rest = url.partition("://")
    if not sep:
        scheme, rest = "", url
    authority, slash, path = rest.partition("/")
    if "@" not in authority:
        return url
    return f"{scheme}{sep}{authority.rsplit('@', 1)[1]}{slash}{path}"


def _strip_credentials(repo: Path, where: list[str]) -> None:
    """Apply the checkout credential rules to one config file, `where` being `--local` or `--file <path>`."""
    listing = _git(repo, "config", *where, "--no-includes", "--name-only", "--list", trust=repo)
    removed: set[str] = set()
    for key in sorted(set(listing.split())):
        section, _, rest = key.partition(".")
        subsection = rest.rpartition(".")[0]
        if section.lower() in ("url", "http") and subsection and _without_userinfo(subsection) != subsection:
            # The credential is in the section name (`[url "https://x:tok@host/"]`), which outlives its keys.
            name = f"{section}.{subsection}"
            if name not in removed:
                removed.add(name)
                _git(repo, "config", *where, "--remove-section", name, trust=repo)
        elif _URL_VALUE.match(key.lower()):
            values = _git(repo, "config", *where, "--no-includes", "--get-all", key, trust=repo).splitlines()
            _git(repo, "config", *where, "--unset-all", key, trust=repo)
            for value in values:
                _git(repo, "config", *where, "--add", key, _without_userinfo(value), trust=repo)
        elif _CHECKOUT_CREDENTIAL_CONFIG.match(key.lower()):
            _git(repo, "config", *where, "--unset-all", key, trust=repo)


def strip_checkout_credentials(source: Path) -> None:
    """Remove git credentials from the CI job's own checkout `source` (ruling R31). The init step calls it before the
    first agent run.

    GitLab Runner keeps `gitlab-ci-token:<CI_JOB_TOKEN>@` in the `origin` URL and actions/checkout persists an
    `http.<url>.extraheader`; an agent able to read an absolute path could read either. reviewloop talks to the VCS
    through API tokens and never fetches or pushes after checkout, so the job's ephemeral checkout does not need them.
    URL values (remote URLs, proxies) keep their host and path; only the userinfo goes. Submodule gitdirs under
    `.git/modules/` get the same treatment.
    """
    _strip_credentials(source, ["--local"])
    modules = source / ".git" / "modules"
    for root, _dirs, files in os.walk(modules):
        # A submodule gitdir has its own HEAD; a `config` file elsewhere (a ref named `config`) is not a git config.
        if "config" in files and "HEAD" in files:
            _strip_credentials(source, ["--file", str(Path(root) / "config")])


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def _clean_tree(dest: Path) -> None:
    """Remove committed agent config and `.reviewloop`, and fail if any symlink is left in the working tree."""
    links: list[str] = []
    removed: list[str] = []
    for root, dirs, files in os.walk(dest):
        here = Path(root)
        if here == dest:
            dirs[:] = [d for d in dirs if d != ".git"]
        for name in [*dirs, *files]:
            path = here / name
            if path.is_symlink():
                links.append(path.relative_to(dest).as_posix())
            elif name in AGENT_CONFIG_DIRS or name in AGENT_CONFIG_FILES:
                removed.append(path.relative_to(dest).as_posix())
                _remove(path)
        for nested in (c for c in AGENT_CONFIG_DIRS if "/" in c):
            path = here / nested
            if path.is_dir() and not path.is_symlink() and not (here / nested.split("/")[0]).is_symlink():
                removed.append(path.relative_to(dest).as_posix())
                _remove(path)
        dirs[:] = [d for d in dirs if not (here / d).is_symlink() and d not in AGENT_CONFIG_DIRS]
    if links:
        raise AgentStepError(f"sandbox: symlink left in the copy: {', '.join(sorted(links))}")
    # A committed `.reviewloop` (file, directory, or link turned plain file) would hold planted inputs or outputs.
    if (dest / ".reviewloop").exists() or (dest / ".reviewloop").is_symlink():
        removed.append(".reviewloop")
        _remove(dest / ".reviewloop")
    if removed:
        # Mark the removed tracked files skip-worktree so `git diff` and `git status` in the copy do not show them
        # as deleted: the agent would otherwise review deletions the PR never made.
        tracked = _git(dest, "--literal-pathspecs", "ls-files", "-z", "--", *removed)
        if tracked:
            _git(dest, "update-index", "--skip-worktree", "-z", "--stdin", stdin=tracked)


def prepare_sandbox(source: Path, dest: Path, rev: str) -> Path:
    """Clone `source` at commit `rev` into `dest` with no remotes, credentials, includes, hooks, links or agent config.

    `rev` is the PR head, independent of what the CI checked out (ruling R80): the checkout stays the trusted base and
    only needs the head's objects, which may be reachable from no ref (a fetched `refs/pull/<n>/head`).

    Committed symlinks are checked out as plain files holding the link target, so no allowed command can read
    through one to a file outside the copy (the runner's `.git/config`, `/proc/self/environ`). Untracked inputs
    (the `.reviewloop/` files a step reads) are written by the caller after this returns.
    """
    if not source.is_dir():
        raise AgentStepError(f"sandbox: source checkout {source} does not exist")
    if not is_sha(rev):
        raise ReviewloopError("sandbox: the pull request head is not a full hex commit id")
    _git(source, "rev-parse", "--git-dir", trust=source)
    try:
        _git(source, "cat-file", "-e", f"{rev}^{{commit}}", trust=source)
    except AgentStepError:
        raise ReviewloopError(f"sandbox: commit {rev} is not in the CI checkout; {HEAD_FETCH_HINT}") from None
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Only upload-pack reads `source` as a repository, so the trust rides on it; nothing trusts `dest`.
    upload_pack = f"--upload-pack={trusted_upload_pack(source)}"
    clone = ("clone", "--no-local", "--no-hardlinks", "--no-checkout", "--quiet", upload_pack, str(source), str(dest))
    _git(dest.parent, *clone)
    _strip_config(dest)
    _git(dest, "config", "--local", "core.symlinks", "false")
    # Remove hooks before the checkout so no template hook can run.
    for hook in (dest / ".git" / "hooks").iterdir():
        _remove(hook)
    try:
        _git(dest, "cat-file", "-e", f"{rev}^{{commit}}")
    except AgentStepError:
        # The clone copies refs only; a head that no ref reaches is fetched by id.
        _git(dest, "fetch", "--quiet", "--no-tags", upload_pack, str(source), rev)
    _git(dest, "-c", "advice.detachedHead=false", "checkout", "--quiet", "--detach", rev)
    _clean_tree(dest)
    (dest / ".reviewloop" / "out").mkdir(parents=True)
    return dest


def install_git_wrapper(home: Path, root: Path) -> Path:
    """Write the git allowlist guard as `<home>/bin/git` and return that `bin` directory.

    Every adapter puts the returned directory first on the agent's PATH, so `git` in the agent's shell is the guard.
    The real git is resolved now, with the runner's PATH, and baked into the script with the sandbox root.
    """
    bin_dir = home / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    source = Path(git_guard.__file__).read_text()
    entry = (
        "\n\nif __name__ == '__main__':\n"
        f"    sys.exit(git_wrapper_main(sys.argv[1:], real_git={_real_git()!r}, root={str(root.resolve())!r}))\n"
    )
    script = bin_dir / "git"
    script.write_text(f"#!{sys.executable} -I\n{source}{entry}")
    script.chmod(0o755)
    return bin_dir


def install_skills(step: str, skills: Iterable[str], dest: Path) -> None:
    """Copy each bundled skill `src/reviewloop/skills/<name>/` to `dest/<name>/` in the agent's throwaway HOME."""
    for skill in skills:
        source = SKILLS_DIR / skill
        if not (source / "SKILL.md").is_file():
            raise AgentStepError(f"step '{step}': unknown skill {skill!r}")
        shutil.copytree(source, dest / skill)


def require_sdk(module: str, agent: str, extra: str) -> ModuleType:
    """Import an agent SDK, which is an optional extra."""
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise ConfigError(f"agent {agent} needs its SDK: pip install 'reviewloop-ai[{extra}]'") from exc


PR_SET_DUMPABLE = 4


def protect_process_environment() -> None:
    """Make this process's `/proc/<pid>/environ` (and memory) unreadable by the agents it starts.

    The env launcher keeps tokens out of an agent's own environment, but an agent runs as the same user, so its read
    tools could open `/proc/<reviewloop pid>/environ`, which lists the VCS and tracker tokens reviewloop was started
    with. A non-dumpable process's /proc files belong to root. Children become dumpable again when they exec, so the
    agents themselves are unaffected. Linux only; elsewhere there is no /proc to protect.
    """
    if sys.platform != "linux":
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_DUMPABLE, 0) failed")


def install_env_launcher(home: Path, target: str, env: Mapping[str, str]) -> Path:
    """Write `home/agent-launcher`, which runs `target` with exactly `env` plus `SDK_PROTOCOL_VARS`.

    Every agent SDK starts its child from the whole parent environment with no way to drop a variable, so the SDK is
    pointed at this launcher instead of the real binary. `env` goes in a 0600 file the launcher sources, so no
    credential is on a command line.
    """
    env_file = home / LAUNCHER_ENV
    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.writelines(f"export {key}={shlex.quote(value)}\n" for key, value in env.items())
    keep = " ".join(f'${{{name}+{name}="${name}"}}' for name in SDK_PROTOCOL_VARS)
    launcher = home / LAUNCHER
    launcher.write_text(
        "#!/bin/sh\n"
        f"echo $$ >> {shlex.quote(str(home / LAUNCHER_PIDS))}\n"
        f'exec setsid /usr/bin/env -i {keep} /bin/sh -c \'. "$0"; exec "$@"\' '
        f'{shlex.quote(str(env_file))} {shlex.quote(target)} "$@"\n'
    )
    launcher.chmod(0o700)
    return launcher


def kill_launched(home: Path) -> None:
    """Kill the process group of every agent the launcher in `home` started."""
    pids = home / LAUNCHER_PIDS
    if not pids.exists():
        return
    for line in pids.read_text().split():
        with contextlib.suppress(ProcessLookupError, PermissionError, ValueError):
            os.killpg(int(line), signal.SIGKILL)


def scrub_env(allowed: Iterable[str]) -> dict[str, str]:
    """Environment for an agent: the base variables plus `allowed` names (shell-style `*` patterns accepted)."""
    patterns = [*BASE_ENV, *allowed]
    return {key: value for key, value in os.environ.items() if any(fnmatchcase(key, p) for p in patterns)}


def snapshot(dest: Path) -> dict[str, str]:
    """Map every path under `dest` (except `.git/index`) to its file type, mode and content sha256.

    Symlinks are hashed by their target text, never followed, so a link out of the sandbox is not read.
    """
    result: dict[str, str] = {}
    for root, dirs, files in os.walk(dest):
        here = Path(root)
        for name in [*files, *(d for d in dirs if (here / d).is_symlink())]:
            path = here / name
            rel = path.relative_to(dest).as_posix()
            if rel == GIT_INDEX:
                continue
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                digest = hashlib.sha256(os.readlink(path).encode()).hexdigest()
            else:
                with path.open("rb") as handle:
                    digest = hashlib.file_digest(handle, "sha256").hexdigest()
            result[rel] = f"{info.st_mode:o}:{digest}"
    return result


def verify_only_output_changed(
    before: Mapping[str, str], after: Mapping[str, str], output: Path, transcript: Path | None = None
) -> None:
    """Raise unless the only added, changed or removed path is `output` (relative to the sandbox).

    `transcript` is the log file reviewloop itself writes from the agent's stdout during the run.
    """
    allowed = {output.as_posix(), *([transcript.as_posix()] if transcript else [])}
    changed = sorted(
        path for path in before.keys() | after.keys() if before.get(path) != after.get(path) and path not in allowed
    )
    if changed:
        raise AgentStepError(f"agent changed files outside {output.as_posix()}: {', '.join(changed)}")
