# ncscp

An interactive SCP client for the command line, inspired by the classic `ncftp`. If you've ever wished `scp` had a proper interactive shell — with tab completion, a persistent remote working directory, and ncftp-style commands — this is it.

`ncscp` uses your local `ssh` and `scp` binaries, so it respects your existing `~/.ssh/config`, keys, and known hosts out of the box. No extra Python libraries required.

**NOTE:** This was 100% written by Claude.  I don't know Python.  Adjust your tinfoil hat accordingly.  If you're a Python dev and want to do a code review I would welcome that very much.

---

## Features

- Interactive REPL with persistent remote working directory
- Tab completion for remote paths, local paths, and hostnames from `~/.ssh/config`
- Recursive upload and download (`-R` flag)
- Familiar ncftp-style commands: `get`, `put`, `ls`, `lls`, `cd`, `lcd`, `pwd`, `lpwd`, and more
- Uses your existing SSH configuration — keys, jump hosts, aliases, all respected automatically
- No dependencies beyond Python 3 and OpenSSH

---

## Requirements

- Python 3.6+
- OpenSSH (`ssh`, `scp`) in your `$PATH`
- Key-based (passwordless) SSH authentication to the remote host is strongly recommended

---

## Installation

```bash
sudo cp ncscp.py /usr/local/bin/ncscp
sudo chmod +x /usr/local/bin/ncscp
```

---

## Usage

```bash
# Start interactively and connect manually
ncscp

# Connect directly on launch
ncscp myserver
ncscp user@myserver
```

Once connected, the prompt changes to show the active host:

```
ncscp [myserver]>
```

---

## Commands

### Connection

| Command | Description |
|---|---|
| `open [user@]host [-p port] [-i keyfile]` | Connect to a remote host |
| `close` | Disconnect from the current host |
| `exit` / `quit` / `bye` / Ctrl-D | Quit ncscp |

### Remote File Operations

| Command | Description |
|---|---|
| `ls [-l] [path]` | List remote directory |
| `dir [path]` | List remote directory (long format) |
| `cd <path>` | Change remote working directory |
| `pwd` | Print remote working directory |
| `mkdir <path>` | Create remote directory |
| `rmdir <path>` | Remove remote directory |
| `rm [-r] <path>` | Remove remote file or directory |
| `rename <src> <dst>` | Rename or move a remote file |

### Transfers

| Command | Description |
|---|---|
| `get [-R] <remote> [local]` | Download a file or directory |
| `put [-R] <local> [remote]` | Upload a file or directory |
| `mget [-R] <pattern>` | Download files (alias for `get`) |
| `mput [-R] <pattern>` | Upload files (alias for `put`) |

Use `-R` with `get` or `put` for recursive directory transfers.

### Local File Operations

| Command | Description |
|---|---|
| `lls [path]` | List local directory |
| `lcd <path>` | Change local working directory |
| `lpwd` | Print local working directory |
| `lmkdir <path>` | Create local directory |

### Other

| Command | Description |
|---|---|
| `! <cmd>` | Run a local shell command |
| `version` | Show ncscp version |
| `help [command]` | Show help |

---

## Tab Completion

- **`open`** — completes hostnames from `~/.ssh/config`
- **`get`, `ls`, `cd`, `rm`, `mkdir`, `rename`** — completes remote paths
- **`put`, `lcd`, `lls`** — completes local paths

---

## Examples

```bash
# Connect and browse
ncscp user@myserver
ncscp [myserver]> ls
ncscp [myserver]> cd /var/log
ncscp [myserver]> ls -l

# Download a file
ncscp [myserver]> get access.log

# Download a directory recursively
ncscp [myserver]> get -R /var/log/nginx ./logs

# Upload a file to the current remote directory
ncscp [myserver]> put ~/scripts/deploy.sh

# Upload a directory recursively
ncscp [myserver]> put -R ./myproject /home/user/

# Run a local command without leaving ncscp
ncscp [myserver]> ! ls ~/Downloads

# Disconnect and reconnect to another host
ncscp [myserver]> close
ncscp> open user@otherserver
```

---

## SSH Configuration

`ncscp` shells out to your system `ssh` and `scp` binaries, so any host configured in `~/.ssh/config` works automatically — including aliases, custom ports, jump hosts, and identity files. For example, if your config contains:

```
Host myserver
    HostName 192.168.1.100
    User alice
    IdentityFile ~/.ssh/id_ed25519
```

Then you can simply run:

```bash
ncscp myserver
```

---

## License

MIT
