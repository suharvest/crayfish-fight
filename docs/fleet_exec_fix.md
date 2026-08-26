# fleet exec 参数拼接与 --detach 后台化修复

仓库：`~/project/pty_router`（bin `fleet` / `rpty`，Rust 原生 + Python fallback）
分支：`fix/exec-quoting`（基于 `main` @ `9da7b3b`，未 push、未 install）

## 1. 改动摘要（file:line 为修复后位置）

### Rust 原生后端 `src/fleet_native.rs`

| 位置 | 改动 |
|---|---|
| `src/fleet_native.rs:103`、`:1982` | `ExecArgs` 新增 `shell: bool`，解析新 flag `--shell` |
| `src/fleet_native.rs:3765` | 新增常量 `REMOTE_ENV_PREFIX`（原先散落在两处 ssh_exec 里的 `export PATH=...` 前缀） |
| `src/fleet_native.rs:3777` | 新增纯函数 `join_exec_command(tokens, literal, shell)`：混合拼接规则 |
| `src/fleet_native.rs:3796` | 新增纯函数 `wrap_remote_command(command, sudo, raw, windows)`：统一 `bash -c '<单参数>'` 包装 |
| `src/fleet_native.rs:3814` | 新增 `build_remote_command(...)`（join + wrap 组合，供测试） |
| `src/fleet_native.rs:3832` | 新增 `has_trailing_ampersand(command)` |
| `src/fleet_native.rs:614` | `exec()` 改用 `join_exec_command`；结尾 `&` 时在 stderr 输出一行 warning（json 模式同样写入 stderr，不污染 stdout JSON） |
| `src/fleet_native.rs:2754`、`:3349` | unix（ssh2）与 windows（russh）两条 `ssh_exec` 的包装逻辑都换成 `wrap_remote_command`，不再裸拼字符串 |
| `src/fleet_native.rs:1011` | `exec_detach()` 改用 `join_exec_command` |
| `src/fleet_native.rs:1065` | `--detach` 非 sudo 分支补齐 `trap '' HUP; setsid sh -c 'exec </dev/null; nohup ... & echo $! > pid'`，log/pid 路径不变 |
| `src/fleet_native.rs:4203` | 新增 `#[cfg(test)] mod exec_cmd_tests`，13 个用例 |

### Python fallback 后端 `fleet_backend/fleet.py`

| 位置 | 改动 |
|---|---|
| `fleet_backend/fleet.py:150-196` | 新增 `REMOTE_ENV_PREFIX`、`join_exec_command`、`wrap_remote_command`、`build_remote_command`、`has_trailing_ampersand`，与 Rust 一一对应 |
| `fleet_backend/fleet.py:221` | sudo 分支包装改用 `wrap_remote_command(command, sudo=True)` |
| `fleet_backend/fleet.py:275` | 非 sudo / raw / windows 分支包装改用 `wrap_remote_command(...)` |
| `fleet_backend/fleet.py:986` | `cmd_exec` 拼接改用 `join_exec_command`，并加结尾 `&` warning |
| `fleet_backend/fleet.py:1071` | `--detach` 非 sudo 分支补 `trap '' HUP; setsid sh -c ...`，log/pid 路径不变 |
| `fleet_backend/fleet.py:2198` | argparse 新增 `--shell` |
| `fleet_backend/fleet.py:923` | 原来的「`-c` 但没加 `--literal` → 引号会被破坏」warning 改为只在 `--shell` 下触发（新默认规则已经能正确处理 `bash -c '...'`） |
| `fleet_backend/test_exec_cmd.py` | 新增 12 个 pytest 用例 |

### 文档

`README.md`（新增 "Exec Quoting Rules" 一节 + 命令清单补 `--shell`）、`AGENTS.md`（Fleet Rules 补三条）、`skills/agentfleet/SKILL.md`、`~/.claude/skills/fleet/SKILL.md`（「⚠️ `--sudo` 与引号」整节重写为新规则，保留一句话说明旧坑已修）。

## 2. 新旧规则对照

### 拼接（`--` 之后的 token → 远端命令字符串）

| 场景 | 旧行为 | 新行为 |
|---|---|---|
| 1 个 token，如 `-- "ls \| wc -l"` | `join(" ")` → shell 片段 | 不变：shell 片段 |
| ≥2 token，如 `-- grep -E "a\|b" f` | `join(" ")` → `grep -E a\|b f`，远端 shell 再解析，管道生效 | `shlex_join` → `grep -E 'a\|b' f`，argv 保真 |
| ≥2 token 含 `#` `;`，如 `-- echo 'a#b;c'` | `echo a#b;c` → `#` 起注释、`;` 断句 | `echo 'a#b;c'` |
| `--literal` | `shlex_join` | 不变 |
| 旧的 `join(" ")` 行为 | 默认 | 需显式 `--shell` |
| `--raw` | 原样 | 不变 |

优先级：`--literal` > `--shell` > 默认混合。

### 包装（命令字符串 → 实际下发给 SSH 的字符串）

| 模式 | 旧 | 新 |
|---|---|---|
| 普通 | `export PATH=...; {command}`（裸拼进登录 shell） | `bash -c '<export PATH=...; command 整串>'` |
| `--sudo` | `sudo -S -p '' env ... {command}`（只有第一个 `;` 之前在 root） | `sudo -S -p '' env ... bash -c '<command 整串>'` |
| `--raw` / Windows | 原样 | 不变 |

### `--detach`

| 分支 | 旧 | 新 |
|---|---|---|
| `--sudo` | `trap '' HUP; setsid sh -c 'exec </dev/null; nohup <script> ... &'` | 不变 |
| 非 sudo | `nohup sh -c <quoted> >> log 2>&1 & echo $! > pid`（无 setsid、stdin 未脱离） | `trap '' HUP; setsid sh -c 'exec </dev/null; nohup sh -c <quoted> >> log 2>&1 & echo $! > pid'` |

log/pid 路径均保持 `/tmp/fleet-jobs/<job>.log` / `.pid`。

### 新增提示

普通 `exec` 的命令去掉尾部空白后以 `&` 结尾（且不是 `&&`）时，stderr 输出一行
`warning: trailing '&' will be killed when the SSH channel closes; use --detach`，不阻断执行。

## 3. 兼容性影响

- **会变的**：`--` 后 ≥2 个 token 且依赖「token 拼接后由远端 shell 再解析」的调用。例如
  `fleet exec dev -- ls /tmp \| wc -l`（管道作为独立 token）旧版能跑，新版会把 `|` 当成 `ls` 的字面参数。
  迁移方式：整条命令用引号包成 1 个 token，或加 `--shell`。
- **不变的**：单 token 形式（`-- "cmd | cmd"`）、`--literal`、`--raw`、Windows 分支、
  `--stream`（仍走 Python fallback）、job id / log / pid 路径、`jobs` / `log` / `kill-job` 协议。
- **仓库内部调用不受影响**：`src/fleet.rs:141`、`src/router.rs:257` 都走 `--literal`，语义未变。
- **新依赖**：远端需有 `bash`（此前普通分支依赖登录 shell，sudo 分支依赖 `env`）。目标设备（Jetson / RPi / WSL / spark）均自带 bash；纯 busybox 设备需注意。
- `--sudo` 现在真的整串提权。此前依赖「后半段以普通用户身份跑」的脚本（不太可能存在）会改变行为。

## 4. Commit 列表

```
a50c41c Document the exec quoting rules
0b8790e Apply the same exec quoting and detach fixes to the Python backend
9e5edae Detach non-sudo jobs with setsid and warn on trailing &
9a02faa Quote fleet exec argv instead of joining tokens raw
```

---

# EVIDENCE

## `cargo fmt -- --check`

```
$ cargo fmt -- --check && echo FMT_CLEAN
FMT_CLEAN
```

## `cargo test`（47 passed，其中 exec_cmd_tests 13 个）

```
     Running unittests src/lib.rs (target/debug/deps/pty_router-be88c4ed5db8367e)

running 47 tests
test fleet_native::exec_cmd_tests::multi_token_preserves_hash_and_semicolon ... ok
test fleet_native::exec_cmd_tests::literal_wins_over_shell ... ok
test fleet_native::exec_cmd_tests::build_remote_command_composes_join_and_wrap ... ok
test fleet_native::exec_cmd_tests::multi_token_preserves_nested_quotes_and_spaces ... ok
test fleet_native::exec_cmd_tests::plain_wrap_quotes_the_whole_command ... ok
test fleet_native::exec_cmd_tests::literal_shlex_joins_a_single_token ... ok
test fleet_native::exec_cmd_tests::parse_exec_args_accepts_shell_flag ... ok
test fleet_native::exec_cmd_tests::sudo_wrap_covers_the_entire_command ... ok
test fleet_native::exec_cmd_tests::multi_token_preserves_pipe_inside_an_argument ... ok
test fleet_native::exec_cmd_tests::shell_flag_restores_naive_join ... ok
test fleet_native::exec_cmd_tests::raw_and_windows_are_left_verbatim ... ok
test fleet_native::exec_cmd_tests::trailing_ampersand_detection ... ok
test fleet_native::exec_cmd_tests::single_token_stays_a_shell_snippet ... ok
（其余 34 个既有用例全部 ok，略）

test result: ok. 47 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 5.03s
```

## pytest

```
$ uv run --with pytest --with paramiko pytest fleet_backend/test_exec_cmd.py -v
============================= test session starts ==============================
platform darwin -- Python 3.12.9, pytest-9.1.1, pluggy-1.6.0
rootdir: /Users/harvest/project/pty_router/fleet_backend
configfile: pyproject.toml
collecting ... collected 12 items

fleet_backend/test_exec_cmd.py::test_single_token_stays_a_shell_snippet PASSED [  8%]
fleet_backend/test_exec_cmd.py::test_multi_token_preserves_pipe_inside_an_argument PASSED [ 16%]
fleet_backend/test_exec_cmd.py::test_multi_token_preserves_hash_and_semicolon PASSED [ 25%]
fleet_backend/test_exec_cmd.py::test_multi_token_preserves_nested_quotes_and_spaces PASSED [ 33%]
fleet_backend/test_exec_cmd.py::test_shell_flag_restores_naive_join PASSED [ 41%]
fleet_backend/test_exec_cmd.py::test_literal_wins_over_shell PASSED      [ 50%]
fleet_backend/test_exec_cmd.py::test_literal_shlex_joins_a_single_token PASSED [ 58%]
fleet_backend/test_exec_cmd.py::test_plain_wrap_quotes_the_whole_command PASSED [ 66%]
fleet_backend/test_exec_cmd.py::test_sudo_wrap_covers_the_entire_command PASSED [ 75%]
fleet_backend/test_exec_cmd.py::test_raw_and_windows_are_left_verbatim PASSED [ 83%]
fleet_backend/test_exec_cmd.py::test_build_remote_command_composes_join_and_wrap PASSED [ 91%]
fleet_backend/test_exec_cmd.py::test_trailing_ampersand_detection PASSED [100%]

============================== 12 passed in 0.10s ==============================
```

## 真机验证（设备 `spark`，新二进制 `./target/release/fleet`，未覆盖 `~/.rpty/bin/`）

```
### 1) old binary baseline
$ ~/.rpty/bin/fleet exec spark -- echo 'a#b;c'
Error: [fleet] command failed (exit 127): bash: line 1: c: command not found
a#b
exit=1

### 2) new: echo 'a#b;c'
$ ./target/release/fleet exec spark -- echo 'a#b;c'
a#b;c
exit=0

### 3) new: bash -c 'echo x | tr x y'
$ ./target/release/fleet exec spark -- bash -c 'echo x | tr x y'
y
exit=0

### 4) new: single token "echo p | tr p q"
$ ./target/release/fleet exec spark -- "echo p | tr p q"
q
exit=0

### 5) new: --sudo bash -c 'id -u; id -u'
$ ./target/release/fleet exec --sudo spark -- bash -c 'id -u; id -u'
0
0
exit=0

### 6) new: trailing & warning
$ ./target/release/fleet exec spark -- "echo hi &"
hi
warning: trailing '&' will be killed when the SSH channel closes; use --detach
exit=0
```

对照第 1 条与第 2 条：旧二进制把 `a#b;c` 当成 `echo a#b` + `;` + 命令 `c`，
`#b;c` 之后的 `c` 被当命令执行（exit 127），且 `#` 起注释导致 `b` 丢失；新版原样输出。

`--detach` 验证：

```
$ ./target/release/fleet exec --detach spark -- "sleep 30; echo done"
Job ff8660c8 started on spark
  Log:    /tmp/fleet-jobs/ff8660c8.log
  Status: fleet jobs spark
  Tail:   fleet log spark ff8660c8
  Kill:   fleet kill-job spark ff8660c8

--- t+2s: 进程存活，且已在独立 session（sid == 自身父 setsid 组）---
$ ./target/release/fleet exec spark -- "P=$(cat /tmp/fleet-jobs/ff8660c8.pid); echo pid=$P; ps -o pid=,sid=,stat=,cmd= -p $P"
pid=1098262
1098262 1098261 S    sh -c sleep 30; echo done

--- 等待 32s ---
$ ./target/release/fleet exec --timeout 60 spark -- "sleep 32; echo waited"
waited

--- 作业日志 ---
$ ./target/release/fleet exec spark -- cat /tmp/fleet-jobs/ff8660c8.log
done
```

进程在 SSH 通道关闭后继续存活 30 秒并写出 `done`，log/pid 路径与旧版一致。

## `git log --oneline main..HEAD`

```
a50c41c Document the exec quoting rules
0b8790e Apply the same exec quoting and detach fixes to the Python backend
9e5edae Detach non-sudo jobs with setsid and warn on trailing &
9a02faa Quote fleet exec argv instead of joining tokens raw
```

工作树干净（`git status --short` 无输出）。未 push，未 install，`~/.rpty/bin/` 未改动。
