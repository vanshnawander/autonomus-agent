"""Validate a private server inventory and run policy-bounded SSH experiments.

Passwords are read internally and passed to ``sshpass`` through a pipe. They are
never printed, placed in the SSH command line, or returned by inspection APIs.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
_FORBIDDEN = re.compile(
    r"(?:^|\s)(?:sudo|su|shutdown|reboot|mkfs|mount|umount|docker\s+system\s+prune|"
    r"git\s+push|rm\s+-[A-Za-z]*r|rm\s+-[A-Za-z]*f)(?:\s|$)|(?:^|\s)(?:dd)(?:\s|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Server:
    name: str
    host: str
    user: str
    server_type: str
    port: int
    password: str | None
    identity_file: str | None
    workdir: str
    max_runtime_minutes: int
    max_nodes: int
    allowed_command_prefixes: tuple[str, ...]
    notes: str
    enabled: bool
    allow_sync: bool = False


def _expect_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def load_inventory(path: Path) -> dict[str, Server]:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise ValueError(f"server inventory not found: {resolved}")
    if resolved.stat().st_mode & 0o777 != 0o600:
        raise ValueError("server inventory must have permissions 0600 (not group/world accessible)")
    try:
        raw = json.loads(resolved.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"server inventory is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"server inventory cannot be read: {exc}") from exc
    records = raw.get("servers") if isinstance(raw, dict) else None
    if not isinstance(records, list) or not records:
        raise ValueError("server inventory must contain a non-empty 'servers' array")
    servers: dict[str, Server] = {}
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            raise ValueError(f"servers[{index}] must be an object")
        name = _expect_text(item.get("name"), f"servers[{index}].name")
        if not _NAME_RE.fullmatch(name) or name in servers:
            raise ValueError(f"invalid or duplicate server name: {name!r}")
        restrictions = item.get("restrictions") or {}
        if not isinstance(restrictions, dict):
            raise ValueError(f"servers[{index}].restrictions must be an object")
        prefixes = restrictions.get("allowed_command_prefixes") or []
        if not isinstance(prefixes, list) or not prefixes or not all(isinstance(v, str) and v.strip() for v in prefixes):
            raise ValueError(f"servers[{index}] requires non-empty allowed_command_prefixes")
        password = item.get("password")
        for prefix in prefixes:
            try:
                prefix_argv = tuple(shlex.split(prefix))
            except ValueError as exc:
                raise ValueError(f"invalid allowed command prefix: {prefix!r}") from exc
            executable = Path(prefix_argv[0]).name if prefix_argv else ""
            is_python = re.fullmatch(r"python(?:\d+(?:\.\d+)*)?", executable)
            unsafe = (
                not prefix_argv or not executable
                or executable in {"bash", "sh", "zsh", "dash", "env", "node", "perl", "ruby"}
                or (is_python and (
                    len(prefix_argv) < 2
                    or (prefix_argv[1].startswith("-") and not (
                        prefix_argv[1] == "-m" and len(prefix_argv) >= 3
                        and not prefix_argv[2].startswith("-")
                    ))
                ))
            )
            if unsafe:
                raise ValueError(f"allowed command prefix is too broad: {prefix!r}")
            if re.search(r"[;&|`$<>]", prefix):
                raise ValueError(f"allowed command prefix contains shell syntax: {prefix!r}")
        identity = item.get("identity_file")
        if not password and not identity:
            raise ValueError(f"server {name!r} requires password or identity_file")
        if password is not None and (
            not isinstance(password, str) or not password
            or any(c in password for c in ("\n", "\r", "\0"))
            or len(password.encode("utf-8")) > 1024
        ):
            raise ValueError("password must be a non-empty single-line string of at most 1024 bytes")
        if type(item.get("enabled", True)) is not bool:
            raise ValueError("enabled must be a JSON boolean")
        if type(item.get("port", 22)) is not int:
            raise ValueError("port must be an integer")
        port = item.get("port", 22)
        if not 1 <= port <= 65535:
            raise ValueError(f"server {name!r} has invalid port")
        identity_path = Path(str(identity)).expanduser().resolve() if identity else None
        if identity_path is not None:
            if not identity_path.is_file():
                raise ValueError(f"identity file for server {name!r} does not exist")
            if identity_path.stat().st_mode & 0o077:
                raise ValueError(f"identity file for server {name!r} must have permissions 0600")
        workdir = _expect_text(restrictions.get("workdir"), f"servers[{index}].restrictions.workdir")
        if not workdir.startswith("/") or ".." in Path(workdir).parts:
            raise ValueError(f"server {name!r} requires an absolute, traversal-free workdir")
        if type(restrictions.get("max_runtime_minutes", 60)) is not int:
            raise ValueError("max_runtime_minutes must be an integer")
        max_runtime = restrictions.get("max_runtime_minutes", 60)
        if not 1 <= max_runtime <= 1440:
            raise ValueError(f"server {name!r} max_runtime_minutes must be between 1 and 1440")
        if type(restrictions.get("max_nodes", 1)) is not int:
            raise ValueError("max_nodes must be an integer")
        max_nodes = restrictions.get("max_nodes", 1)
        if not 1 <= max_nodes <= 4:
            raise ValueError(f"server {name!r} max_nodes must be between 1 and 4")

        host = _expect_text(item.get("host"), "host")
        user = _expect_text(item.get("user"), "user")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:%_-]*", host):
            raise ValueError("invalid SSH host")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", user):
            raise ValueError("invalid SSH user")
        servers[name] = Server(
            name=name,
            host=host,
            user=user,
            server_type=_expect_text(item.get("type"), f"servers[{index}].type"),
            port=port,
            password=str(password) if password else None,
            identity_file=str(identity_path) if identity_path else None,
            workdir=workdir,
            max_runtime_minutes=max_runtime,
            max_nodes=max_nodes,
            allowed_command_prefixes=tuple(v.strip() for v in prefixes),
            notes=str(restrictions.get("notes", "")),
            enabled=bool(item.get("enabled", True)),
            allow_sync=restrictions.get("allow_sync", False) is True,
        )
    return servers


def redacted_inventory(path: Path) -> list[dict[str, Any]]:
    return [
        {
            "name": server.name,
            "host": server.host,
            "user": server.user,
            "type": server.server_type,
            "port": server.port,
            "auth": "identity_file" if server.identity_file else "password",
            "workdir": server.workdir,
            "max_runtime_minutes": server.max_runtime_minutes,
            "max_nodes": server.max_nodes,
            "allowed_command_prefixes": list(server.allowed_command_prefixes),
            "notes": server.notes,
            "enabled": server.enabled,
            "allow_sync": server.allow_sync,
        }
        for server in load_inventory(path).values()
    ]


def _validate_remote_command(server: Server, command: list[str]) -> str:
    if not command:
        raise ValueError("a remote command is required after --")
    joined = shlex.join(command)
    if not server.enabled:
        raise ValueError(f"server {server.name!r} is disabled")
    if _FORBIDDEN.search(joined) or "\n" in joined or "\r" in joined:
        raise ValueError("remote command violates the immutable safety policy")
    allowed = False
    for prefix in server.allowed_command_prefixes:
        try:
            prefix_argv = shlex.split(prefix)
        except ValueError as exc:
            raise ValueError(f"invalid allowed command prefix: {prefix!r}") from exc
        if command[: len(prefix_argv)] == prefix_argv:
            allowed = True
            break
    if not allowed:
        raise ValueError("remote command is not permitted by allowed_command_prefixes")
    return joined


def run_remote(path: Path, server_name: str, command: list[str]) -> int:
    servers = load_inventory(path)
    if server_name not in servers:
        raise ValueError(f"unknown server: {server_name!r}")
    server = servers[server_name]
    remote = _validate_remote_command(server, command)
    ssh = [
        "ssh", "-T", "-p", str(server.port), "-o",
        "BatchMode=yes" if server.identity_file else "BatchMode=no",
        "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=15",
    ]
    # GNU timeout runs on the server, so an SSH disconnect cannot remove the
    # runtime deadline. It also signals the command process group.
    timeout_seconds = server.max_runtime_minutes * 60
    remote_script = (
        f"cd {shlex.quote(server.workdir)} && exec timeout --signal=TERM "
        f"--kill-after=10s {timeout_seconds}s {remote}"
    )
    pass_read: int | None = None
    pass_write: int | None = None
    if server.identity_file:
        ssh += ["-i", server.identity_file]
    elif server.password is not None:
        sshpass = shutil.which("sshpass")
        if sshpass:
            pass_read, pass_write = os.pipe()
            ssh = [sshpass, "-d", str(pass_read), *ssh]
        else:
            # pexpect fallback keeps the password out of argv, environment, and logs.
            # The secret is sent only after OpenSSH emits its password prompt.
            try:
                import pexpect  # type: ignore
            except ImportError as exc:
                raise RuntimeError(
                    "password authentication requires sshpass or pexpect; prefer an SSH key"
                ) from exc
            full_ssh = [*ssh, f"{server.user}@{server.host}", remote_script]
            child = pexpect.spawn(full_ssh[0], full_ssh[1:], encoding="utf-8", timeout=30)
            child.logfile_read = sys.stdout
            try:
                match = child.expect([r"(?i)password:\s*$", pexpect.EOF, pexpect.TIMEOUT])
                if match != 0:
                    raise RuntimeError("SSH ended before requesting a password")
                child.sendline(server.password or "")
                child.expect(pexpect.EOF, timeout=server.max_runtime_minutes * 60 + 45)
                child.close()
                return int(child.exitstatus if child.exitstatus is not None else 1)
            finally:
                if child.isalive():
                    child.close(force=True)
    ssh += [f"{server.user}@{server.host}", remote_script]
    proc: subprocess.Popen[bytes] | None = None
    try:
        proc = subprocess.Popen(ssh, pass_fds=(() if pass_read is None else (pass_read,)))
        if pass_read is not None and pass_write is not None:
            os.close(pass_read)
            pass_read = None
            os.write(pass_write, (server.password or "").encode("utf-8") + b"\n")
            os.close(pass_write)
            pass_write = None
        return proc.wait(timeout=timeout_seconds + 45)
    except subprocess.TimeoutExpired:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        print(f"remote command exceeded {server.max_runtime_minutes} minute limit", file=sys.stderr)
        return 124
    finally:
        for fd in (pass_read, pass_write):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass


# Never copied to a server, whatever the caller passes.
_SYNC_ALWAYS_EXCLUDE = (
    ".env", ".env.*", "servers.json", "servers*.json", "*.pem", "*.key",
    "id_rsa*", "id_ed25519*", "id_ecdsa*", ".ssh/", ".git/",
)


def _validate_remote_relpath(value: str) -> str:
    """Return a workdir-relative path; "" or "." means the workdir itself."""
    rel = (value or "").strip().strip("/")
    if rel in ("", "."):
        return ""
    parts = Path(rel).parts
    if (
        rel.startswith("-") or ".." in parts or "." in parts or any(p.startswith("-") for p in parts)
        or re.search(r"[\s;&|`$<>*?\\'\"]", rel)
    ):
        raise ValueError(f"remote path must be a plain path relative to the workdir: {value!r}")
    return rel


def _ssh_transport(server: Server) -> str:
    opts = [
        "ssh", "-T", "-p", str(server.port),
        "-o", "BatchMode=yes" if server.identity_file else "BatchMode=no",
        "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=15",
    ]
    if server.identity_file:
        opts += ["-i", server.identity_file]
    return shlex.join(opts)


def _run_authenticated(server: Server, argv: list[str], timeout_seconds: int) -> int:
    """Run a local command that opens one SSH connection, supplying the password safely."""
    if server.identity_file or server.password is None:
        try:
            return subprocess.run(argv, timeout=timeout_seconds, check=False).returncode
        except subprocess.TimeoutExpired:
            print(f"transfer exceeded {timeout_seconds // 60} minutes", file=sys.stderr)
            return 124
    sshpass = shutil.which("sshpass")
    if sshpass:
        read_fd, write_fd = os.pipe()
        try:
            proc = subprocess.Popen([sshpass, "-d", str(read_fd), *argv], pass_fds=(read_fd,))
            os.close(read_fd)
            read_fd = -1
            os.write(write_fd, server.password.encode("utf-8") + b"\n")
            os.close(write_fd)
            write_fd = -1
            try:
                return proc.wait(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                return 124
        finally:
            for fd in (read_fd, write_fd):
                if fd >= 0:
                    os.close(fd)
    import pexpect  # type: ignore

    child = pexpect.spawn(argv[0], argv[1:], encoding="utf-8", timeout=60)
    child.logfile_read = sys.stdout
    try:
        if child.expect([r"(?i)password:\s*$", pexpect.EOF, pexpect.TIMEOUT]) != 0:
            raise RuntimeError("transfer ended before SSH requested a password")
        child.sendline(server.password)
        child.expect(pexpect.EOF, timeout=timeout_seconds)
        child.close()
        return int(child.exitstatus if child.exitstatus is not None else 1)
    finally:
        if child.isalive():
            child.close(force=True)


def local_path_is_dir(local: str) -> bool:
    return Path(local).expanduser().is_dir()


def sync(path: Path, server_name: str, direction: str, local: str, remote: str,
         excludes: list[str], delete: bool = False, dry_run: bool = False) -> int:
    """rsync between a local path and a path inside the server's workdir."""
    servers = load_inventory(path)
    if server_name not in servers:
        raise ValueError(f"unknown server: {server_name!r}")
    server = servers[server_name]
    if not server.enabled:
        raise ValueError(f"server {server.name!r} is disabled")
    if not server.allow_sync:
        raise ValueError(f"server {server.name!r} does not allow file sync (set restrictions.allow_sync)")
    if shutil.which("rsync") is None:
        raise RuntimeError("rsync is not installed locally")
    rel = _validate_remote_relpath(remote)
    remote_dir = server.workdir.rstrip("/") + (f"/{rel}" if rel else "")
    # A trailing slash pushes directory contents into the target, never a nested copy.
    remote_spec = f"{server.user}@{server.host}:{remote_dir}/" if direction == "push" and local_path_is_dir(local) else f"{server.user}@{server.host}:{remote_dir}"
    local_path = Path(local).expanduser()
    argv = ["rsync", "-a", "--partial", "--info=stats1,progress2", "-e", _ssh_transport(server)]
    if direction == "push":
        if not local_path.exists():
            raise ValueError(f"local path does not exist: {local_path}")
        # The workdir itself may not exist yet; create parents on the far side.
        argv += ["--mkpath"]
        for pattern in (*_SYNC_ALWAYS_EXCLUDE, *excludes):
            argv += ["--exclude", pattern]
    else:
        for pattern in excludes:
            argv += ["--exclude", pattern]
    if delete:
        argv.append("--delete")
    if dry_run:
        argv.append("--dry-run")
    src_local = str(local_path) + ("/" if local_path.is_dir() and direction == "push" else "")
    argv += [src_local, remote_spec] if direction == "push" else [remote_spec, str(local_path)]
    return _run_authenticated(server, argv, server.max_runtime_minutes * 60 + 45)


def push_tar(path: Path, server_name: str, base: str, members: list[str], remote_file: str) -> int:
    """Stream `tar -C base members` into one file inside the workdir.

    Many small files are slow to create on a network filesystem; one sequentially
    written archive is fast. The archive appears under its final name only after
    the stream completes, so a partial upload never looks complete.
    """
    servers = load_inventory(path)
    if server_name not in servers:
        raise ValueError(f"unknown server: {server_name!r}")
    server = servers[server_name]
    if not server.enabled or not server.allow_sync:
        raise ValueError(f"server {server.name!r} does not allow file sync (set restrictions.allow_sync)")
    rel = _validate_remote_relpath(remote_file)
    if not rel or not rel.endswith(".tar"):
        raise ValueError("remote archive must be a workdir-relative path ending in .tar")
    base_path = Path(base).expanduser().resolve()
    safe_members = []
    for member in members:
        member_path = (base_path / member).resolve()
        if base_path not in member_path.parents and member_path != base_path:
            raise ValueError(f"tar member escapes the base directory: {member!r}")
        if not member_path.exists():
            raise ValueError(f"tar member does not exist: {member!r}")
        safe_members.append(str(member_path.relative_to(base_path)))
    if not safe_members:
        raise ValueError("no tar members given")
    target = f"{server.workdir.rstrip('/')}/{rel}"
    parent = target.rsplit("/", 1)[0]
    remote = (f"mkdir -p {shlex.quote(parent)} && cat > {shlex.quote(target + '.partial')} "
              f"&& mv {shlex.quote(target + '.partial')} {shlex.quote(target)}")
    ssh = shlex.split(_ssh_transport(server)) + [f"{server.user}@{server.host}", remote]
    excludes = [f"--exclude={pattern}" for pattern in _SYNC_ALWAYS_EXCLUDE]
    tar = subprocess.Popen(["tar", "-cf", "-", *excludes, "-C", str(base_path), "--", *safe_members],
                           stdout=subprocess.PIPE)
    sshpass = shutil.which("sshpass")
    timeout_seconds = server.max_runtime_minutes * 60 + 45
    read_fd = write_fd = -1
    try:
        if server.identity_file or server.password is None:
            proc = subprocess.Popen(ssh, stdin=tar.stdout)
        elif sshpass:
            read_fd, write_fd = os.pipe()
            proc = subprocess.Popen([sshpass, "-d", str(read_fd), *ssh], stdin=tar.stdout, pass_fds=(read_fd,))
            os.close(read_fd)
            read_fd = -1
            os.write(write_fd, server.password.encode("utf-8") + b"\n")
            os.close(write_fd)
            write_fd = -1
        else:
            raise RuntimeError("streaming archives with password auth requires sshpass")
        tar.stdout.close()
        code = proc.wait(timeout=timeout_seconds)
        tar_code = tar.wait(timeout=60)
        return code or tar_code
    except subprocess.TimeoutExpired:
        proc.kill()
        tar.kill()
        return 124
    finally:
        for fd in (read_fd, write_fd):
            if fd >= 0:
                os.close(fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect or use the private experiment server inventory")
    parser.add_argument("--file", default=os.environ.get("DEVIN_ORCH_SERVERS_FILE", "servers.json"))
    subparsers = parser.add_subparsers(dest="action", required=True)
    subparsers.add_parser("inspect", help="print redacted server capabilities")
    run_parser = subparsers.add_parser("run", help="run one policy-bounded SSH command")
    run_parser.add_argument("server")
    run_parser.add_argument("command", nargs=argparse.REMAINDER)
    for name, help_text in (("push", "copy a local file/dir into the server workdir"),
                            ("pull", "copy a workdir path into a local directory (rsync semantics: "
                                     "pulling 'results' into ./x creates ./x/results)")):
        sp = subparsers.add_parser(name, help=help_text)
        sp.add_argument("server")
        sp.add_argument("local", help="local source (push) or destination (pull)")
        sp.add_argument("remote", help="path relative to the server workdir")
        sp.add_argument("--exclude", action="append", default=[], help="rsync exclude pattern")
        sp.add_argument("--delete", action="store_true", help="mirror deletions")
        sp.add_argument("--dry-run", action="store_true")
    tp = subparsers.add_parser("push-tar", help="stream local files into one .tar inside the workdir")
    tp.add_argument("server")
    tp.add_argument("base", help="local directory the members are relative to")
    tp.add_argument("remote_file", help="workdir-relative archive path ending in .tar")
    tp.add_argument("members", nargs="+", help="paths relative to base (use --members-from for long lists)")
    args = parser.parse_args(argv)
    path = Path(args.file)
    try:
        if args.action == "inspect":
            print(json.dumps({"servers": redacted_inventory(path)}, indent=2))
            return 0
        if args.action == "push-tar":
            members = list(args.members)
            if len(members) == 1 and members[0].startswith("@"):
                members = [m for m in Path(members[0][1:]).read_text().splitlines() if m.strip()]
            return push_tar(path, args.server, args.base, members, args.remote_file)
        if args.action in ("push", "pull"):
            return sync(path, args.server, args.action, args.local, args.remote,
                        args.exclude, delete=args.delete, dry_run=args.dry_run)
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        return run_remote(path, args.server, command)
    except Exception as exc:
        print(f"server inventory error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
