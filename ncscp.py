#!/usr/bin/env python3
"""
ncscp - An interactive SCP/SFTP client inspired by ncftp
Uses local ssh/scp/sftp binaries. No external Python deps required.
"""

import os
import sys
import cmd
import shlex
import subprocess
import readline
import glob
import re
from pathlib import Path


# ─── SSH Config Parser ────────────────────────────────────────────────────────

def parse_ssh_config():
    """Return list of Host entries from ~/.ssh/config (excludes wildcards)."""
    config_path = Path.home() / ".ssh" / "config"
    hosts = []
    if config_path.exists():
        with open(config_path) as f:
            for line in f:
                line = line.strip()
                m = re.match(r'^Host\s+(.+)$', line, re.IGNORECASE)
                if m:
                    name = m.group(1).strip()
                    if '*' not in name and '?' not in name:
                        hosts.append(name)
    return hosts


# ─── Remote helper (runs commands over ssh) ───────────────────────────────────

class RemoteSession:
    def __init__(self, host, user=None, port=None, identity=None):
        self.host = host
        self.user = user
        self.port = port
        self.identity = identity
        self.remote_cwd = None  # None means use server default

        # Resolve default remote cwd
        result = self._ssh("pwd")
        if result.returncode == 0:
            self.remote_cwd = result.stdout.strip()
        else:
            raise ConnectionError(f"Cannot connect to {host}:\n{result.stderr.strip()}")

    # ── Build arg lists ──────────────────────────────────────────────────────

    def _ssh_base(self):
        args = ["ssh", "-o", "BatchMode=yes"]
        if self.port:
            args += ["-p", str(self.port)]
        if self.identity:
            args += ["-i", self.identity]
        dest = f"{self.user}@{self.host}" if self.user else self.host
        args.append(dest)
        return args

    def _scp_base(self):
        args = ["scp", "-O", "-q"]
        if self.port:
            args += ["-P", str(self.port)]
        if self.identity:
            args += ["-i", self.identity]
        return args

    def _remote_prefix(self):
        dest = f"{self.user}@{self.host}" if self.user else self.host
        return dest

    # ── Low-level exec ───────────────────────────────────────────────────────

    def _ssh(self, remote_cmd, capture=True):
        args = self._ssh_base() + [remote_cmd]
        return subprocess.run(
            args,
            capture_output=capture,
            text=True
        )

    def _ssh_in_cwd(self, remote_cmd, capture=True):
        """Run a command with cwd set to current remote directory."""
        if self.remote_cwd:
            full_cmd = f"cd {shlex.quote(self.remote_cwd)} && {remote_cmd}"
        else:
            full_cmd = remote_cmd
        return self._ssh(full_cmd, capture=capture)

    # ── Resolve remote path ──────────────────────────────────────────────────

    def resolve_remote(self, path):
        """Resolve a remote path relative to remote_cwd."""
        if not path or path == ".":
            return self.remote_cwd
        if path.startswith("/") or path.startswith("~"):
            return path
        return self.remote_cwd.rstrip("/") + "/" + path

    # ── Remote operations ────────────────────────────────────────────────────

    def ls(self, path="", long=False):
        target = self.resolve_remote(path) if path else self.remote_cwd
        flags = "-la" if long else "-a"
        result = self._ssh(f"ls {flags} {shlex.quote(target)}")
        if result.returncode == 0:
            print(result.stdout, end="")
        else:
            print(f"ls: {result.stderr.strip()}", file=sys.stderr)

    def cd(self, path):
        target = self.resolve_remote(path)
        result = self._ssh(f"cd {shlex.quote(target)} && pwd")
        if result.returncode == 0:
            self.remote_cwd = result.stdout.strip()
            print(f"Remote directory: {self.remote_cwd}")
        else:
            print(f"cd: {result.stderr.strip()}", file=sys.stderr)

    def pwd(self):
        print(self.remote_cwd)

    def mkdir(self, path):
        target = self.resolve_remote(path)
        result = self._ssh(f"mkdir -p {shlex.quote(target)}")
        if result.returncode != 0:
            print(f"mkdir: {result.stderr.strip()}", file=sys.stderr)

    def rmdir(self, path):
        target = self.resolve_remote(path)
        result = self._ssh(f"rmdir {shlex.quote(target)}")
        if result.returncode != 0:
            print(f"rmdir: {result.stderr.strip()}", file=sys.stderr)

    def rm(self, path, recursive=False):
        target = self.resolve_remote(path)
        flag = "-rf" if recursive else "-f"
        result = self._ssh(f"rm {flag} {shlex.quote(target)}")
        if result.returncode != 0:
            print(f"rm: {result.stderr.strip()}", file=sys.stderr)

    def rename(self, src, dst):
        s = self.resolve_remote(src)
        d = self.resolve_remote(dst)
        result = self._ssh(f"mv {shlex.quote(s)} {shlex.quote(d)}")
        if result.returncode != 0:
            print(f"rename: {result.stderr.strip()}", file=sys.stderr)

    # ── Transfers ────────────────────────────────────────────────────────────

    def get(self, remote_path, local_path=".", recursive=False):
        remote_abs = self.resolve_remote(remote_path)
        dest = f"{self._remote_prefix()}:{remote_abs}"
        args = self._scp_base()
        if recursive:
            args.append("-r")
        args += [dest, local_path]
        result = subprocess.run(args, text=True)
        if result.returncode != 0:
            print(f"get: transfer failed", file=sys.stderr)

    def put(self, local_path, remote_path=".", recursive=False):
        remote_abs = self.resolve_remote(remote_path)
        dest = f"{self._remote_prefix()}:{remote_abs}"
        args = self._scp_base()
        if recursive:
            args.append("-r")
        # Expand local globs
        expanded = glob.glob(local_path)
        if not expanded:
            print(f"put: no local files match '{local_path}'", file=sys.stderr)
            return
        args += expanded + [dest]
        result = subprocess.run(args, text=True)
        if result.returncode != 0:
            print(f"put: transfer failed", file=sys.stderr)

    # ── Tab completion helpers ────────────────────────────────────────────────

    def list_remote_names(self, partial_path=""):
        """Return list of remote names for tab completion."""
        if partial_path and not partial_path.startswith("/") and not partial_path.startswith("~"):
            base_dir = self.remote_cwd
            prefix = partial_path
        elif partial_path:
            base_dir = os.path.dirname(partial_path) or "/"
            prefix = os.path.basename(partial_path)
        else:
            base_dir = self.remote_cwd
            prefix = ""

        cmd_str = f"ls -1a {shlex.quote(base_dir)} 2>/dev/null"
        result = self._ssh(cmd_str)
        if result.returncode != 0:
            return []
        names = [n for n in result.stdout.splitlines() if n not in (".", "..")]
        if prefix:
            names = [n for n in names if n.startswith(prefix)]

        # Return with directory prefix if needed
        if partial_path and ("/" in partial_path):
            dir_part = partial_path.rsplit("/", 1)[0] + "/"
            return [dir_part + n for n in names]
        return names


# ─── Main REPL ────────────────────────────────────────────────────────────────

class NcscpShell(cmd.Cmd):
    intro = (
        "\nncscp - interactive SCP client  (type 'help' for commands)\n"
        "Connect with: open <host>  or  open user@host\n"
    )
    prompt = "ncscp> "

    def __init__(self):
        super().__init__()
        self.session = None
        self.ssh_hosts = parse_ssh_config()
        self._setup_readline()

    def _setup_readline(self):
        readline.set_completer_delims(" \t\n;")
        readline.parse_and_bind("tab: complete")

    # ── Connection ────────────────────────────────────────────────────────────

    def do_open(self, line):
        """open [user@]host [-p port] [-i identity_file]
Connect to a remote host."""
        if not line.strip():
            print("Usage: open [user@]host [-p port] [-i identity_file]")
            return

        args = shlex.split(line)
        host_arg = args[0]
        user = None
        port = None
        identity = None

        if "@" in host_arg:
            user, host = host_arg.split("@", 1)
        else:
            host = host_arg

        i = 1
        while i < len(args):
            if args[i] == "-p" and i + 1 < len(args):
                port = args[i + 1]; i += 2
            elif args[i] == "-i" and i + 1 < len(args):
                identity = args[i + 1]; i += 2
            else:
                i += 1

        if self.session:
            print(f"Already connected to {self.session.host}. Use 'close' first.")
            return

        print(f"Connecting to {host}...")
        try:
            self.session = RemoteSession(host, user=user, port=port, identity=identity)
            self.prompt = f"ncscp [{host}]> "
            print(f"Connected. Remote cwd: {self.session.remote_cwd}")
        except ConnectionError as e:
            print(str(e))
            self.session = None

    def do_close(self, _):
        """close
Disconnect from the current host."""
        if not self.session:
            print("Not connected.")
            return
        print(f"Disconnected from {self.session.host}.")
        self.session = None
        self.prompt = "ncscp> "

    def do_exit(self, _):
        """exit
Exit ncscp."""
        if self.session:
            self.do_close("")
        print("Goodbye.")
        return True

    do_quit = do_exit
    do_bye  = do_exit
    do_EOF  = do_exit

    def _require_session(self):
        if not self.session:
            print("Not connected. Use 'open <host>' first.")
            return False
        return True

    # ── Remote navigation ─────────────────────────────────────────────────────

    def do_ls(self, line):
        """ls [-l] [path]
List remote directory."""
        if not self._require_session(): return
        args = shlex.split(line) if line.strip() else []
        long = "-l" in args
        paths = [a for a in args if not a.startswith("-")]
        self.session.ls(paths[0] if paths else "", long=long)

    def do_dir(self, line):
        """dir [path]
List remote directory (long format)."""
        if not self._require_session(): return
        args = shlex.split(line) if line.strip() else []
        paths = [a for a in args if not a.startswith("-")]
        self.session.ls(paths[0] if paths else "", long=True)

    def do_cd(self, line):
        """cd <path>
Change remote directory."""
        if not self._require_session(): return
        path = line.strip()
        if not path:
            path = "~"
        self.session.cd(path)

    def do_pwd(self, _):
        """pwd
Print remote working directory."""
        if not self._require_session(): return
        self.session.pwd()

    def do_mkdir(self, line):
        """mkdir <path>
Create remote directory."""
        if not self._require_session(): return
        if not line.strip():
            print("Usage: mkdir <path>"); return
        self.session.mkdir(line.strip())

    def do_rmdir(self, line):
        """rmdir <path>
Remove remote directory."""
        if not self._require_session(): return
        if not line.strip():
            print("Usage: rmdir <path>"); return
        self.session.rmdir(line.strip())

    def do_rm(self, line):
        """rm [-r] <path>
Remove remote file or directory."""
        if not self._require_session(): return
        args = shlex.split(line) if line.strip() else []
        recursive = "-r" in args or "-rf" in args
        paths = [a for a in args if not a.startswith("-")]
        if not paths:
            print("Usage: rm [-r] <path>"); return
        self.session.rm(paths[0], recursive=recursive)

    def do_rename(self, line):
        """rename <src> <dst>
Rename/move a remote file."""
        if not self._require_session(): return
        args = shlex.split(line) if line.strip() else []
        if len(args) != 2:
            print("Usage: rename <src> <dst>"); return
        self.session.rename(args[0], args[1])

    # ── Local navigation ──────────────────────────────────────────────────────

    def do_lls(self, line):
        """lls [path]
List local directory."""
        path = line.strip() or "."
        try:
            result = subprocess.run(["ls", "-la", path], text=True)
        except Exception as e:
            print(f"lls: {e}", file=sys.stderr)

    def do_lcd(self, line):
        """lcd <path>
Change local directory."""
        path = line.strip() or str(Path.home())
        try:
            os.chdir(path)
            print(f"Local directory: {os.getcwd()}")
        except Exception as e:
            print(f"lcd: {e}", file=sys.stderr)

    def do_lpwd(self, _):
        """lpwd
Print local working directory."""
        print(os.getcwd())

    def do_lmkdir(self, line):
        """lmkdir <path>
Create local directory."""
        if not line.strip():
            print("Usage: lmkdir <path>"); return
        try:
            os.makedirs(line.strip(), exist_ok=True)
        except Exception as e:
            print(f"lmkdir: {e}", file=sys.stderr)

    # ── Transfers ─────────────────────────────────────────────────────────────

    def do_get(self, line):
        """get [-R] <remote_path> [local_path]
Download file(s) from remote host. Use -R for recursive."""
        if not self._require_session(): return
        args = shlex.split(line) if line.strip() else []
        recursive = "-R" in args or "-r" in args
        paths = [a for a in args if not a.startswith("-")]
        if not paths:
            print("Usage: get [-R] <remote_path> [local_path]"); return
        remote = paths[0]
        local  = paths[1] if len(paths) > 1 else "."
        self.session.get(remote, local, recursive=recursive)

    def do_put(self, line):
        """put [-R] <local_path> [remote_path]
Upload file(s) to remote host. Use -R for recursive."""
        if not self._require_session(): return
        args = shlex.split(line) if line.strip() else []
        recursive = "-R" in args or "-r" in args
        paths = [a for a in args if not a.startswith("-")]
        if not paths:
            print("Usage: put [-R] <local_path> [remote_path]"); return
        local  = paths[0]
        remote = paths[1] if len(paths) > 1 else "."
        self.session.put(local, remote, recursive=recursive)

    def do_mget(self, line):
        """mget [-R] <pattern>
Download multiple files matching a pattern."""
        self.do_get(line)

    def do_mput(self, line):
        """mput [-R] <pattern>
Upload multiple files matching a pattern."""
        self.do_put(line)

    # ── Misc ──────────────────────────────────────────────────────────────────

    def do_version(self, _):
        """version
Show ncscp version."""
        print("ncscp 1.0.0  (python, ssh/scp backend)")

    def do_shell(self, line):
        """! <cmd>
Run a local shell command."""
        if line.strip():
            os.system(line)

    def default(self, line):
        if line.startswith("!"):
            self.do_shell(line[1:])
        else:
            print(f"Unknown command: {line.split()[0]}  (type 'help' for list)")

    # ── Tab completion ────────────────────────────────────────────────────────

    def _complete_remote(self, text, *_):
        if not self.session:
            return []
        try:
            return self.session.list_remote_names(text)
        except Exception:
            return []

    def _complete_local(self, text, *_):
        if not text:
            pattern = "*"
            prefix = ""
        elif text.endswith("/"):
            pattern = text + "*"
            prefix = text
        else:
            pattern = text + "*"
            prefix = ""
        matches = glob.glob(pattern)
        # Append / to directories
        result = []
        for m in matches:
            result.append(m + "/" if os.path.isdir(m) else m)
        return result

    def _complete_hosts(self, text, *_):
        return [h for h in self.ssh_hosts if h.startswith(text)]

    # Wire up completion for each command
    def complete_open(self, text, line, begidx, endidx):
        return self._complete_hosts(text)

    def complete_ls(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_cd(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_get(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_mget(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_rm(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_rmdir(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_mkdir(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_rename(self, text, line, begidx, endidx):
        return self._complete_remote(text)

    def complete_put(self, text, line, begidx, endidx):
        # Second arg is remote, first is local — check position
        args = shlex.split(line[:endidx]) if line[:endidx].strip() else []
        # If we're completing the first positional arg, complete local
        positional = [a for a in args[1:] if not a.startswith("-")]
        if len(positional) <= 1:
            return self._complete_local(text)
        return self._complete_remote(text)

    def complete_mput(self, text, line, begidx, endidx):
        return self.complete_put(text, line, begidx, endidx)

    def complete_lcd(self, text, line, begidx, endidx):
        return self._complete_local(text)

    def complete_lls(self, text, line, begidx, endidx):
        return self._complete_local(text)

    def complete_lmkdir(self, text, line, begidx, endidx):
        return self._complete_local(text)


# ─── Entry point ──────────────────────────────────────────────────────────────

def main():
    shell = NcscpShell()

    # Support: ncscp [user@]host
    if len(sys.argv) > 1:
        shell.do_open(" ".join(sys.argv[1:]))

    try:
        shell.cmdloop()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        shell.do_exit("")


if __name__ == "__main__":
    main()
