# Draft issue for https://pendant.sh/issues

**Status (2026-12-21 evening): RESOLVED on this machine.** Root cause was environmental: stale VPN DNS entries in `/etc/resolv.conf` made every external name resolution take ~8 s; network-bound startup work then stacked into the ~16.5 s stall units and the 30 s bridge-timeout cascade. After fixing DNS, a window restart shows **0 loop-stalls** (see Resolution below). Filing upstream is now optional — only as a robustness suggestion (graceful degradation on slow/unreachable DNS), not as a freeze bug report.

**Title:**
VS Code: SDK worker event-loop stalls of 16–65 s on session open (open_handle / session_open_view / session_native_subagents) freeze the UI and fail slash-command list loading with "SDK bridge request timed out"

**occurred_in:** VS Code
**occurred_os:** Linux

**Body (markdown):**

Environment: `vscode-pi` (Pendant) 1.2.0, VS Code 1.151.1, remote vscode-server, Linux x64, node 24.22.3, 6 CPUs.

### What happens

After reloading the window (and when opening a new session), the pendant UI freezes for 15–65 seconds and shows:

> The slash-command list could not be loaded. SDK bridge request timed out.

Composer snapshots and autocomplete queries fail in bursts with the same error. The session usually recovers on its own afterwards (the command list is cached and re-pushed once the runtime is ready).

### Evidence

From `~/.vscode-server/data/User/globalStorage/cdervis.vscode-pi/logs/pendant-log-*.txt` (worker diagnostics), the same pattern repeats across several days (2026-12-18 … 2026-12-21):

```
[10:19:41] slow-command session_open_view ms=16751 outcome=ok
[10:19:41] loop-stall ms=16751 during=open_handle,session_open_view
[10:20:12] failed sdk_extension_composer_snapshot sidebar ms=30005 error="SdkBridgeRequestError[request_timeout]: SDK bridge request timed out."
[10:20:12..27] … 12 more composer_snapshot / autocomplete_query failures, all ms≈30000
[10:20:46] session-opened session=… ms=64759
[10:20:46] loop-stall ms=64657 during=open_handle,session_open_view

[14:48:01] slow-command session_native_subagents ms=16682 outcome=ok
[14:48:01] loop-stall ms=16463 during=session_native_subagents,session_get_commands,extension_composer_snapshot,…
[14:48:50] session-opened session=… ms=48665
[14:48:50] loop-stall ms=48882 during=packages_check_updates,session_prompt,open_handle,session_open_view,mcp_config_read,session_get_commands,…
```

Notes:

- Stall durations look suspiciously constant: ~16.5 s for `open_handle/session_open_view`, and `session_native_subagents` is ~16.68 s **every single time** — this smells like a fixed wait/timeout in the startup path rather than load-dependent work.
- All webview→bridge requests (`session_get_commands`, `extension_composer_snapshot`, `extension_autocomplete_query`, `mcp_config_read`) queue behind the stalled loop and die at the hard 30 s bridge timeout (`l2 = 3e4` in `dist/extension.js`). That is what surfaces as "slash-command list could not be loaded".
- `mcp_config_read` appears in the compound stalls; the workspace has two MCP servers configured (one stdio-via-ssh, one HTTP). SSH itself was measured fast (0.03 s), so the MCP servers are probably not the direct cause, but worth checking whether session open awaits MCP config/init synchronously.

### Impact

- UI freeze of 15–65 s at startup / new session.
- Slash-command list, composer snapshots and autocomplete fail until the loop unstalls.

### What was ruled out (measured on the affected machine, Linux x64, 6 CPUs)

- MCP servers: `initialize` handshake for both configured servers (stdio-via-ssh and HTTP) answers in 0.1–0.5 s; `tools/list` and a tool call also sub-second.
- SSH to the MCP host: 0.03 s (ControlMaster multiplexing already configured).
- Model provider endpoint (custom provider on the LAN host): `/v1/models` in 0.03 s.
- WASM core compilation (`new WebAssembly.Module` on core.wasm, 3.8 MB): 10–19 ms.
- GC events in logs: max 81 ms.
- `npm root -g` (sync call in package runtime): 0.4 s.
- **Controlled reproduction**: forking `dist/pi-sdk-worker.cjs` directly over IPC with the same bootstrap/hello protocol, then `workspace_get_state` → `session_create` (kind: new, same workspace) → `session_get_commands` / `session_native_subagents` snapshot / `session_get_view_state`: **0 loop-stalls, every command answered in milliseconds**. So the stall is not inherent to the startup code path itself — it is environment-dependent (CPU/IO contention at window start? something specific to the full extension-host context?).
- Antivirus (Kaspersky Endpoint Security 12.2, File_Threat_Protection/OAS was the only scanning component running): on this machine `/home/user/.vscode-server` and `/var/www/html` were already excluded from scan scope; `/home/user/.pi` (agent dir: sessions, mcp cache, npm packages) was additionally excluded on 21.12.2026. So AV on-access scanning of the worker's files is unlikely to be the direct cause, though not fully ruled out for the window-start burst.

Note the stall durations are integer multiples of a ~16.5 s unit (16.4–16.8 / 32.4–32.6 / 48.5–48.9 / 64.7 / 98.1), which points to a repeated fixed-duration wait or repeated descheduling rather than one long operation. The stalls coincide with extension activation and with `session_create`/`session_open_view` moments, i.e. exactly when the extension host itself is busiest.

### Suggestion

1. Investigate the ~16.5 s repeated unit in the session-startup path (`open_handle` / `session_open_view` / native-subagents init): is there a fixed wait/timeout, or a sync operation that can be descheduled/blocked under load? Move it off the event loop or shorten it.
2. Bridge callers already have a 30 s timeout, but a stalled loop makes every queued request exceed it; consider making `session_get_commands` etc. resilient (serve from cache immediately while the runtime catches up) — the command list cache (`pendantCommandsCache`) already exists, the failure path just needs to not surface a scary warning when the runtime is merely slow.

Full log files available on request. Installed version at time of report: 1.2.0 (1.3.0 available on marketplace since 2026-12-20).

---

### Update 2026-12-21: still present on 1.3.0

Reproduced on `vscode-pi` **1.3.0** (changelog 2026-12-20 contains no loop-stall fix). Log `pendant-log-2026-12-21T15-36-10-528.txt`, 8 stalls in one window session:

```
[15:36:33] slow-command session_native_subagents ms=16668 outcome=ok
[15:36:33] loop-stall ms=16422 heapUsedMb=47 during=session_native_subagents
[15:38:59] session-opened session=… ms=16662 messages=0        ← 0 messages, still 16.66 s
[15:38:59] loop-stall ms=16553 heapUsedMb=44 during=open_handle,session_open_view
[16:01:31] transcript-load phase=completed ms=16830 messages=29 ← vs ms=56 for 0 messages
[16:01:31] loop-stall ms=16430 heapUsedMb=47 during=none
[16:24:23] loop-stall ms=32530 during=packages_check_updates,session_dispose,open_handle,session_open_view
```

New observations:

- Durations again quantize to the ~16.5 s unit (16.37–16.73, one 32.5 s = two units when dispose+open run together).
- `heapUsedMb` is only 44–54 MB (heap limit ~4 GB) → rules out GC / memory pressure again.
- Stall caught even on `session_open_view` of a session with **0 messages** (16.66 s), so it is not transcript-size dependent; yet `transcript-load` of 29 messages took 16.8 s vs 56 ms for 0 messages — the ~16.5 s unit dominates both.
- `packages_check_updates` runs ~9.5–10 s repeatedly in the background (network-bound, separate issue, but adds to startup contention).
- Window reload cycle logged cleanly: `host_shutdown` → `worker_recovery` (fork 24 ms, ready ~1 s) — the worker itself recovers fast; the stall happens in the subsequent command path.

Conclusion: the ~16.5 s fixed-duration synchronous block in the session-startup/subagent path is unchanged in 1.3.0. Evidence logs available on request.

---

### Update 2026-12-21 (evening): reproduced again on 1.3.0, three 30 s bridge timeouts at window start

Log `pendant-log-2026-12-21T16-49-02-998.txt` (fresh window):

```
[16:49:06] session-opened session=… ms=1596                ← first session fast
[16:49:22] slow-command session_native_subagents ms=16714 outcome=ok
[16:49:23] loop-stall ms=16492 during=session_native_subagents,…
[16:49:56] failed sdk_extension_composer_snapshot sidebar ms=30002 error="SdkBridgeRequestError[request_timeout]: SDK bridge request timed out."
[16:49:56] failed sdk_extension_tools_expanded sidebar ms=30028 error=… same …
[16:49:56] handled getSessionStats sidebar ms=30002
[16:50:14] session-opened session=… ms=48703               ← second session open 48.7 s
[16:50:14] loop-stall ms=48493 during=open_handle,session_open_view
```

User-visible result: “The new session started, but the session history could not be refreshed. SDK bridge request timed out.” — the queued requests die exactly at the 30 s bridge timeout (30002–30028 ms), three failures in a burst. Same pattern as the 14:47 window (three `mcpConfigRequest` at ms≈30003) and as the `/mcp` command run after window start (15:38:43 → 16.6 s stall on session open). Clearing caches/old sessions does not help: sessions are small (~4.5 MB total), the stall reproduces on 0-message sessions, and the pattern is identical across 1.1.0 → 1.3.0.

### Environment finding (2026-12-21): stale VPN DNS entries in /etc/resolv.conf — fixed

Measured on the affected machine:

- `/etc/resolv.conf` listed `10.0.48.2` / `10.0.48.4` first. These are **not** the machine's DNS: they are entries written by the `ctsd` VPN client (journal 2026-12-14 03:02: `ctsd: ConfiguringNetwork => VpnConnectionUp`, tun0 up; the same 10.0.48.x block also appears in the older `/etc/resolv.conf.backup` / `.orig`). The correct DNS for this LAN is `192.168.10.107` (also what netplan/networkd configures for `enp1s0`; systemd-resolved knows it).
- The 10.0.48.x servers consistently **do not respond** (`dig` 3/3 timeouts), so glibc wasted ~8 s on them before reaching the `127.0.0.53` stub: every external `getaddrinfo`/`dns.lookup` took **≈8.0 s** (measured repeatedly; `socket.getaddrinfo` ×3 = 8.01–8.05 s each).
- External TCP was also affected: `curl https://registry.npmjs.org` ≈ 8.2 s; some Cloudflare IPs time out at ~8 s (104.16.11.34) while others connect in 0.05 s (104.16.4.34).
- Consequence for Pendant: `packages_check_updates` ≈ 9.5–10 s per run in the background, catalog search has a 15 s timeout — extra startup contention on top of the ~16.5 s stalls.

**Fixed 2026-12-21** (backup: `/etc/resolv.conf.bak-20261221`): `/etc/resolv.conf` rewritten to `nameserver 192.168.10.107` + `nameserver 127.0.0.53`. After the fix: `getent hosts` 8.0 s → **0.05 s**, `dns.lookup` ×3 ≈ 53 ms, `curl https://registry.npmjs.org` ≈ 8.2 s → **0.5 s**. Caveat: `ctsd` may rewrite the file again on a VPN reconnect — if the 8 s symptom returns, check `/etc/resolv.conf` first.

Also fixed locally while investigating: `~/.pi/agent/lsp.json` pointed pyright at a removed nvm path (`v22.23.1`; actual is `v22.23.3`) — updated.

---

### Resolution (2026-12-21 evening): DNS fix eliminated the stalls — root cause confirmed

After the `/etc/resolv.conf` fix, Boris restarted the VS Code window. Log `pendant-log-2026-12-21T17-30-24-262.txt` (fresh window, same 1.3.0):

```
loop-stall entries:                     0        (was: 16.5 s + 48.5 s per window, every start)
session_native_subagents:  751 ms                 (was: ~16 680 ms every single time)
session_open_view:         1 538 / 677 / 696 ms  (was: up to 48 703 ms)
```

Corrected causal chain:

1. `ctsd` (VPN client) wrote dead DNS servers `10.0.48.2/10.0.48.4` into `/etc/resolv.conf` ahead of the working ones → every external `getaddrinfo`/`dns.lookup` took ≈8.0 s.
2. Pendant's window-start path issues network-bound work (package update checks to registry.npmjs.org ≈9.5–10 s each, catalog search with 15 s timeout, …). With DNS dead, these hung ~8 s each and stacked: the "~16.5 s unit" is ≈2 × 8.2 s of blocked network waits, and the compound stalls (32.5 / 48.5 / 64.6 / 98.1 s) are integer multiples — matching the quantization observed in the logs.
3. The queued webview→bridge requests (`session_get_commands`, composer snapshots, autocomplete, `mcp_config_read`, history refresh) died at the hard 30 s bridge timeout → "SDK bridge request timed out" bursts (three at 30002–30028 ms in the 16:49 window; three `mcpConfigRequest` at ≈30003 ms in the 14:47 window).

This also explains the earlier controlled reproduction (forked worker over IPC: 0 stalls, everything in milliseconds): that test never made the real external registry/catalog calls, so it could not reproduce the stall. The note in the DNS section above that "the 16.5 s unit is not explained by network activity" is superseded: the network calls were in flight but invisible to the stall detector's `activities` list, which only tracks bridge/webview commands, not internal fetches.

Remaining upstream-worthy point (optional, robustness only): on a machine with slow/unreachable DNS, session startup and the command/composer UI should degrade gracefully (serve cached command list, non-blocking package update checks, clearer error than a scary "bridge timed out" warning) instead of cascading into 30 s timeouts.
