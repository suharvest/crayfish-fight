# fleet exec-quoting 修复：合并与安装记录

日期：2026-08-23
仓库：`~/project/pty_router`
分支：`fix/exec-quoting` → fast-forward 合并到 `main`
合并后 HEAD：`a50c41ca0a4b04017146dba8430fb3216f288209`（"Document the exec quoting rules"）

## 结论

- Mac 本机（`~/.rpty/bin`）与 spark（`/home/harvest/.rpty/bin`）均已更新到含 exec 引号修复的版本，功能验证通过。
- 两处 `devices.json` 均未被安装脚本触碰（md5 安装前后一致）。
- `~/.claude/skills/fleet/SKILL.md` 已经在本次改动之前就写入了新的引号规则（2026-08-23 段落），本次未再改动它；`~/.claude/CLAUDE.md` 未发现直接过时的坑描述，无需改。
- `~/.claude/projects/.../memory/project_fleet_exec_arg_mangling.md` 和多个 `device-gotchas` 文件中仍有描述旧 bug（`fleet exec` 会损坏含 `|`/`#`/`;` 命令、需要 push 脚本绕过）的段落——这些现在过时，但按任务范围本次未编辑，仅在下方列出清单供后续处理。

## 步骤与结果

### 1. 合并

`git status` 干净，`fix/exec-quoting` 领先 `main` 4 个提交，`git checkout main && git merge --ff-only fix/exec-quoting` 直接 fast-forward 成功，未 push。

### 2. install.sh 审查

`scripts/install.sh` 只调用 `"$fleet_bin" doctor --fix --write-shell-profile`，本身不碰 `devices.json`。追到 Rust 侧 `install_bundled_backend()`（`src/cli.rs:897-917`）只会复制 `fleet.py` / `bootstrap.sh` / `pyproject.toml` / `devices.example.json` 这四个文件到 `fleet_backend/`，**从不写 `devices.json`**——确认安全后才继续安装。

### 3. Mac 安装

备份：`~/.rpty/backup-bin-20260823-2104.tar.gz`（6.7MB）。
`./scripts/install.sh` 正常完成（二进制走的是本地已有 release build，未重新触发 cargo build）。

### 4. spark 安装

探测发现 spark 上 `~/project/pty_router` 是普通目录（无 `.git`），但有 `~/.cargo/bin/cargo 1.97.1`。按预案：
- `git archive main | gzip` 打包本地仓库 → `fleet push spark <tar> /home/harvest/project/pty_router.tar.gz`（1.2MB，md5 校验 OK）
- spark 上先备份 `~/.rpty/bin` → `/home/harvest/.rpty/backup-bin-20260823-2105.tar.gz`（17MB）
- 解压 tarball 覆盖到 `~/project/pty_router`（不含 `.cargo`/`target`，未破坏已有构建缓存）
- `fleet exec --detach spark -- bash -c 'cd .../pty_router && export PATH="$HOME/.cargo/bin:$PATH" && sh scripts/install.sh > /tmp/fleet_install_spark.log 2>&1; echo EXIT:$?'`，后台 job，release 编译 3.61s 完成，`EXIT:0`。

## EVIDENCE

### merge 输出

```
Switched to branch 'main'
Your branch is up to date with 'origin/main'.
Updating 9da7b3b..a50c41c
Fast-forward
 .gitignore                     |   3 +
 AGENTS.md                      |   6 +
 README.md                      |  27 ++++-
 fleet_backend/fleet.py         |  74 ++++++++++--
 fleet_backend/test_exec_cmd.py |  80 +++++++++++++
 skills/agentfleet/SKILL.md     |  11 ++
 src/fleet_native.rs            | 251 +++++++++++++++++++++++++++++++++++------
 7 files changed, 402 insertions(+), 50 deletions(-)
 create mode 100644 fleet_backend/test_exec_cmd.py
```

### install.sh 关键行（不碰 devices.json 的证据）

`src/cli.rs:904-915`：
```rust
for name in [
    "fleet.py",
    "bootstrap.sh",
    "pyproject.toml",
    "devices.example.json",
] {
    let src = source.join(name);
    if src.exists() {
        std::fs::copy(&src, dest.join(name))...
```

### Mac 安装 + 验证原始输出

```
$ md5(devices.json) before = 2b41e63de65c9c4fd5f5f24f98ebd92a
$ ./scripts/install.sh
Install dir: /Users/harvest/.rpty/bin
PATH contains install dir: true
Installed base shims:
  /Users/harvest/.rpty/bin/fleet-router
  /Users/harvest/.rpty/bin/fleet
  /Users/harvest/.rpty/bin/rpty
  /Users/harvest/.rpty/bin/bash
  /Users/harvest/.rpty/bin/fleet_backend
Updated shell profile: /Users/harvest/.zshrc
Device inventory:
  /Users/harvest/.rpty/bin/fleet_backend/devices.json
Fleet inventory:
  ok
Agent commands:
  codex: shim installed
  claude: shim installed
  opencode: shim installed
Local Fleet router environment fixed.

$ md5(devices.json) after = 2b41e63de65c9c4fd5f5f24f98ebd92a   # 一致

$ ~/.rpty/bin/fleet exec spark -- echo 'a#b;c'
a#b;c

$ ~/.rpty/bin/fleet exec --sudo spark -- bash -c 'id -u; id -u'
0
0

$ ~/.rpty/bin/fleet list | head -3
NAME       HOST            OWNER     TAGS ...
wsl2-local 100.73.210.80   personal  wsl2, x86_64, dev-host, tailscale, gpu ...
home-win   100.73.210.80   personal  x86_64, windows, desktop, tailscale, gpu ...
```

### spark 侧探测

```
$ fleet exec spark -- bash -c 'ls -la ~/.rpty/bin'
... fleet-router (二进制) 符号链接 fleet/rpty/bash -> fleet-router ...
$ fleet exec spark -- bash -c 'ls -la ~/project/pty_router'  # 无 .git
$ fleet exec spark -- bash -c 'command -v cargo'  # 空（非登录 shell PATH 缺 ~/.cargo/bin）
$ fleet exec spark -- bash -c '~/.cargo/bin/cargo --version'
cargo 1.97.1 (c980f4866 2026-06-30)
```

### spark 安装（tarball + install.sh 后台任务）

```
$ git archive main | gzip > pty_router.tar.gz   # 本地，1291624 bytes
$ fleet push spark pty_router.tar.gz /home/harvest/project/pty_router.tar.gz
... verify: OK (md5: 09772e85ad1c5e1d5e89ca179476c742)
$ fleet exec spark -- bash -c 'tar czf ~/.rpty/backup-bin-... -C ~/.rpty bin'
-rw-rw-r-- 1 harvest harvest 17378043 ... backup-bin-20260823-2105.tar.gz
$ fleet exec spark -- bash -c 'cd .../pty_router && tar xzf pty_router.tar.gz && rm pty_router.tar.gz'
extracted_ok

$ fleet exec --detach spark -- bash -c 'cd .../pty_router && PATH=$HOME/.cargo/bin:$PATH sh scripts/install.sh > log 2>&1; echo EXIT:$?'
Job e9e60960 started on spark

# 轮询日志（Monitor 任务，20s 间隔）：
Compiling agent-fleet v0.1.0 (/home/harvest/project/pty_router)
    Finished `release` profile [optimized] target(s) in 3.61s
rpty doctor: Rust CLI is installed
Installed base shims: fleet-router / fleet / rpty / bash / fleet_backend
Updated shell profile: /home/harvest/.bashrc
Device inventory: /home/harvest/.rpty/bin/fleet_backend/devices.json
Agent commands: codex shim installed, claude shim installed, opencode not found
EXIT:0
```

### spark 侧验证

```
$ fleet exec spark -- bash -c 'md5sum ~/.rpty/bin/fleet_backend/devices.json'
962618247b8a278aebdc0da8a2d941bd  # 安装前后一致（比对了 install 前的同一条命令输出）

$ fleet exec spark -- bash -c '/home/harvest/.rpty/bin/fleet --help | head -15'
fleet-router - unified Fleet + remote PTY router
Usage: ...

$ fleet exec spark -- bash -c '/home/harvest/.rpty/bin/fleet list | head -10'
wsl2-local / home-win / mac-mini / recomputer-r2 / recomputer-desktop / cat-remote / cloud-server / radxa ...

# spark 自身对另一台设备做 exec 引号测试（验证 spark 装的新版同样修复）：
$ fleet exec spark -- bash -c '/home/harvest/.rpty/bin/fleet exec radxa -- echo "a#b;c"'
a#b;c
```

## Skill / CLAUDE.md 审计

- `~/.claude/skills/fleet/SKILL.md`：第 55-81 行已有「`fleet exec` 引号规则（2026-08-23 修复后）」小节，完整覆盖新语义（1 token vs ≥2 token、`--shell`、`--literal`、`--raw`、`--sudo` 整串在 root、`--detach` 替代 `&`）。**本次未改动**，因为内容已是最新。
- `~/.claude/CLAUDE.md`：搜索未发现直接描述旧 bug 的文字；「Dispatch Guardrail Block」引用段（152 行）指向 skill 里的权威版本，无需改。

以下文件仍包含描述**旧 bug**（`fleet exec` 会损坏含 `|`/`#`/`;` 的命令、需要写脚本文件绕过）的段落，属于过时内容，本次未编辑，列出供后续按需更新或归档：

| 文件 | 位置 | 内容摘要 |
|---|---|---|
| `~/.claude/projects/-Users-harvest-project/memory/project_fleet_exec_arg_mangling.md` | 全文 | 描述 2026-08-20/08-23 实测的 `\|`/`#`/`;` 损坏问题及"写脚本文件绕过"的应对方式；现已被本次修复解决 |
| `~/.claude/skills/device-gotchas/references/gotchas-rk3576.md` | 第 495 行标题「`fleet exec <dev> -- sh -c "cd X && Y"` 会被重新拆词」 | 具体描述的拆词行为可能已被新引号规则消除，需要在 rk3576 设备上重新验证再改写 |
| `~/.claude/skills/device-gotchas/references/gotchas-jetson.md` | 第 1631-1642 行 | "含分号、管道或...找不到产物"、建议写脚本绝对路径调用 |
| `~/.claude/skills/device-gotchas/references/gotchas-jetson.md` | 第 107-114 行「`fleet exec` 对长输出不可靠」 | 与本次引号修复是不同问题（长输出丢失，非引号损坏），确认后不必改 |
| `~/.claude/skills/device-gotchas/references/gotchas-rk1828.md` | 第 44 行 | "fleet exec 起任何常驻服务都该用 systemd unit，别 nohup&" —— 这条与 `--detach` 替代 `&` 的新规则一致，方向没错，只是没提新增的 `--detach` 选项，可选更新 |
| `~/.claude/skills/device-gotchas/references/gotchas-rpi-hailo.md` | 第 294-296 行 | sudo 密码相关坑，与引号无关，不需要改 |

建议：这些引用如需精确刷新，应先在对应设备上用新版 `fleet exec` 重跑一次原场景确认行为已变，再改写描述——本次任务范围（Mac + spark 安装）未覆盖 rk3576/jetson/rpi 等设备的复测。

## 未做的事 / 后续

- 未 push 任何仓库分支。
- 未清理 `~/.rpty/state`，未碰 `devices.json`。
- device-gotchas 里的旧坑描述未批量重写，见上表。
- spark 上 `opencode` 未安装（`real=<not found>`），与本次任务无关，未处理。
