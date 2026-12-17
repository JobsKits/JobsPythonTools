#!/usr/bin/env python3
"""Homebrew 官方下载、重试和安装门禁回归；全部网络与安装命令均使用隔离替身。"""
# JOBS_TERMINAL_STYLE_GUARD_V1_BEGIN
# 保存与恢复由监督进程负责；导入本模块时不接管终端。
def _jobs_terminal_style_bootstrap_v1():
    import os as _os
    import base64 as _base64
    import json as _json
    import shutil as _shutil
    import subprocess as _subprocess
    import sys as _sys
    import tempfile as _tempfile

    _entry = _os.path.abspath(__file__)
    if _os.environ.get("JOBS_TERMINAL_STYLE_REEXEC") == _entry:
        _os.environ.pop("JOBS_TERMINAL_STYLE_REEXEC", None)
        return
    if (getattr(_sys, "frozen", False) or not _sys.stdin or not _sys.stdout
            or not _sys.stdin.isatty() or not _sys.stdout.isatty()
            or "NO_COLOR" in _os.environ
            or _os.environ.get("PLAIN_OUTPUT") == "1"
            or _os.environ.get("IS_SOURCETREE_RUNTIME") == "1"
            or any(_key.upper().startswith(("SOURCETREE", "SOURCE_TREE"))
                   for _key in _os.environ)):
        return
    if _os.name != "nt" and (_os.environ.get("TERM", "") in ("", "dumb")
                             or _os.environ.get("TMUX") or _os.environ.get("STY")):
        return
    _original = getattr(_sys, "orig_argv", None)
    _module_start = False
    for _argument in list(_original[1:]) if _original else []:
        if _argument == "--" or _os.path.abspath(_argument) == _entry:
            break
        if _argument in ("-c", "-m"):
            _module_start = True
            break
    if _module_start:
        _os.environ.update(NO_COLOR="1", PLAIN_OUTPUT="1", FORCE_COLOR="0", CLICOLOR="0")
        return
    _command = [_sys.executable] + (list(_original[1:]) if _original else list(_sys.argv))
    _environment = _os.environ.copy()
    _environment["JOBS_TERMINAL_STYLE_REEXEC"] = _entry
    _shell_core = r"""# 临时保护当前终端配色，业务进程自行管理原有退出清理。
jobs_terminal_style_run() {
    # 无法可靠保存原色时，沿用脚本已有的纯文本约定。
    jobs_terminal_style_plain() {
        PLAIN_OUTPUT=1
        NO_COLOR=1
        FORCE_COLOR=0
        CLICOLOR=0
        ANSI_COLORS_DISABLED=1
        npm_config_color=false
        export PLAIN_OUTPUT NO_COLOR FORCE_COLOR CLICOLOR ANSI_COLORS_DISABLED npm_config_color
        if "$@"; then
            jobs_style_exit_status=0
        else
            jobs_style_exit_status=$?
        fi
        exit "$jobs_style_exit_status"
    }
    if [ ! -t 0 ] || [ ! -t 1 ] || [ -z "${TERM:-}" ] ||
       [ "${TERM:-}" = dumb ] || [ "${NO_COLOR+x}" = x ] ||
       [ "${PLAIN_OUTPUT:-0}" = 1 ] || [ "${IS_SOURCETREE_RUNTIME:-0}" = 1 ] ||
       env | LC_ALL=C grep -qiE '^(SOURCETREE|SOURCE_TREE)'; then
        if "$@"; then
            jobs_style_exit_status=0
        else
            jobs_style_exit_status=$?
        fi
        exit "$jobs_style_exit_status"
    fi
    if [ -n "${TMUX:-}${STY:-}" ]; then
        jobs_terminal_style_plain "$@"
    fi
    jobs_style_tty=$(tty 2>/dev/null) || jobs_terminal_style_plain "$@"
    if ! ps -o pgid= -o tpgid= -p "$$" 2>/dev/null |
         LC_ALL=C awk 'NF == 2 && $1 == $2 && $1 > 0 { foreground = 1 } END { exit !foreground }'; then
        jobs_terminal_style_plain "$@"
    fi
    case ${JOBS_TERMINAL_STYLE_OWNER:-} in
        ''|*[!0-9]*) ;;
        *)
            if [ "${JOBS_TERMINAL_STYLE_TTY:-}" = "$jobs_style_tty" ] &&
               kill -0 "$JOBS_TERMINAL_STYLE_OWNER" 2>/dev/null; then
                if "$@"; then
                    jobs_style_exit_status=0
                else
                    jobs_style_exit_status=$?
                fi
                exit "$jobs_style_exit_status"
            fi
            ;;
    esac
    jobs_style_stty=$(stty -g 2>/dev/null < /dev/tty) || jobs_terminal_style_plain "$@"
    jobs_style_saved=''
    jobs_style_saved_rows=''
    jobs_style_applied_rows=''
    jobs_style_changed=0
    jobs_style_applied_complete=0
    jobs_style_query_active=0
    jobs_style_recovery=''
    jobs_style_exit_status=0
    jobs_style_esc=$(printf '\033')
    jobs_style_bel=$(printf '\007')
    # 只接受本次请求对应的 RGB 响应；非协议输入使本次探测失败。
    jobs_terminal_style_query() {
        jobs_style_query_key=$1
        printf '\033]%s;?\007' "$jobs_style_query_key" > /dev/tty || return 1
        jobs_style_reply=''
        for jobs_style_attempt in 1 2 3; do
            jobs_style_piece=$(dd bs=256 count=1 2>/dev/null < /dev/tty)
            jobs_style_reply=$jobs_style_reply$jobs_style_piece
            case $jobs_style_reply in
                *"$jobs_style_bel"|*"$jobs_style_esc\\") break ;;
                '') ;;
                "$jobs_style_esc"*) ;;
                *) break ;;
            esac
        done
        case $jobs_style_reply in
            "$jobs_style_esc]$jobs_style_query_key;rgb:"*"$jobs_style_bel")
                jobs_style_rgb=${jobs_style_reply#"$jobs_style_esc]$jobs_style_query_key;rgb:"}
                jobs_style_rgb=${jobs_style_rgb%"$jobs_style_bel"}
                ;;
            "$jobs_style_esc]$jobs_style_query_key;rgb:"*"$jobs_style_esc\\")
                jobs_style_rgb=${jobs_style_reply#"$jobs_style_esc]$jobs_style_query_key;rgb:"}
                jobs_style_rgb=${jobs_style_rgb%"$jobs_style_esc\\"}
                ;;
            *) return 1 ;;
        esac
        jobs_style_normalized=$(printf '%s\n' "$jobs_style_rgb" | LC_ALL=C awk -F/ '
            NF != 3 { exit 1 }
            {
                for (i = 1; i <= 3; i++) {
                    h = tolower($i)
                    if (length(h) < 1 || length(h) > 4 || h ~ /[^0-9a-f]/) exit 1
                    n = 0
                    for (j = 1; j <= length(h); j++) n = n * 16 + index("0123456789abcdef", substr(h, j, 1)) - 1
                    value[i] = int(n * 65535 / (16 ^ length(h) - 1) + 0.5)
                }
                printf "%d/%d/%d", value[1], value[2], value[3]
            }
        ') || return 1
        [ -n "$jobs_style_normalized" ]
    }
    # 查询可用不代表终端允许改色，按目标值核对实际生效结果。
    jobs_terminal_style_accepts_target() {
        jobs_style_requested_hex=''
        case $1 in
            10|12) jobs_style_requested_hex=ffffff ;;
            11) jobs_style_requested_hex=000000 ;;
            '4;'*)
                jobs_style_requested_index=0
                for jobs_style_requested_color in 000000 ff5f56 5fd787 ffd75f 5fafff d787ff 5fd7ff eeeeee 9e9e9e ff8787 87ffaf ffff87 87bfff ffafff afffff ffffff; do
                    if [ "4;$jobs_style_requested_index" = "$1" ]; then
                        jobs_style_requested_hex=$jobs_style_requested_color
                        break
                    fi
                    jobs_style_requested_index=$((jobs_style_requested_index + 1))
                done
                ;;
        esac
        [ -n "$jobs_style_requested_hex" ] || return 1
        printf '%s|%s\n' "$jobs_style_normalized" "$jobs_style_requested_hex" | LC_ALL=C awk -F'|' '
            function hexbyte(h) {
                return (index("0123456789abcdef", substr(h, 1, 1)) - 1) * 16 + index("0123456789abcdef", substr(h, 2, 1)) - 1
            }
            {
                if (split($1, actual, "/") != 3 || length($2) != 6) exit 1
                for (i = 1; i <= 3; i++) {
                    difference = actual[i] - hexbyte(substr($2, i * 2 - 1, 2)) * 257
                    if (difference < -255 || difference > 255) exit 1
                }
            }
        '
    }
    # 检测到后续改色时只恢复仍由本次保护持有的项，保留独立恢复入口。
    jobs_terminal_style_cleanup() {
        jobs_style_result=$1
        trap '' HUP INT TERM
        if [ "$jobs_style_query_active" = 1 ]; then
            stty "$jobs_style_stty" 2>/dev/null < /dev/tty || :
            jobs_style_query_active=0
        fi
        if [ "$jobs_style_changed" = 1 ]; then
            jobs_style_cleanup_ok=0
            jobs_style_conflicts=''
            jobs_style_restore_safe=''
            if [ "$jobs_style_applied_complete" = 1 ]; then
                jobs_style_stty=$(stty -g 2>/dev/null < /dev/tty) || jobs_style_stty=''
                if [ -n "$jobs_style_stty" ] && stty -echo -icanon min 0 time 1 2>/dev/null < /dev/tty; then
                    jobs_style_query_active=1
                    jobs_style_cleanup_ok=1
                    while IFS='|' read -r jobs_style_key jobs_style_expected jobs_style_original; do
                        [ -n "$jobs_style_key" ] || continue
                        if ! jobs_terminal_style_query "$jobs_style_key"; then
                            jobs_style_cleanup_ok=0
                            break
                        fi
                        if [ "$jobs_style_normalized" = "$jobs_style_expected" ]; then
                            jobs_style_restore_safe=$jobs_style_restore_safe$jobs_style_original
                        else
                            jobs_style_conflicts="$jobs_style_conflicts $jobs_style_key"
                        fi
                    done <<JOBS_STYLE_APPLIED
$jobs_style_applied_rows
JOBS_STYLE_APPLIED
                    stty "$jobs_style_stty" 2>/dev/null < /dev/tty || jobs_style_cleanup_ok=0
                    jobs_style_query_active=0
                fi
            fi
            if [ "$jobs_style_cleanup_ok" = 1 ] && printf '%s\033[0m' "$jobs_style_restore_safe" > /dev/tty; then
                if [ -z "$jobs_style_conflicts" ]; then
                    rm -f "$jobs_style_recovery"
                    rmdir "${jobs_style_recovery%/*}" 2>/dev/null || :
                else
                    printf '检测到运行期间的配色变更，已保留这些项：%s\n' "$jobs_style_conflicts" >&2
                    printf '确认要覆盖后续改色时才使用恢复入口：sh "%s"\n' "$jobs_style_recovery" >&2
                    [ "$jobs_style_result" -ne 0 ] || jobs_style_result=1
                fi
            else
                printf '终端配色未能安全自动恢复；确认覆盖当前配色后可运行：sh "%s"\n' "$jobs_style_recovery" >&2
                [ "$jobs_style_result" -ne 0 ] || jobs_style_result=1
            fi
        fi
        if [ "${2:-}" = continue ]; then
            jobs_style_cleanup_status=$jobs_style_result
            return 0
        fi
        exit "$jobs_style_result"
    }
    trap 'jobs_terminal_style_cleanup "$jobs_style_exit_status"' 0
    trap 'jobs_style_exit_status=129; exit 129' HUP
    trap 'jobs_style_exit_status=130; exit 130' INT
    trap 'jobs_style_exit_status=143; exit 143' TERM
    if ! stty -echo -icanon min 0 time 1 2>/dev/null < /dev/tty; then
        jobs_terminal_style_plain "$@"
    fi
    jobs_style_query_active=1
    jobs_style_probe_ok=1
    for jobs_style_key in 10 11 12 '4;0' '4;1' '4;2' '4;3' '4;4' '4;5' '4;6' '4;7' '4;8' '4;9' '4;10' '4;11' '4;12' '4;13' '4;14' '4;15'; do
        if ! jobs_terminal_style_query "$jobs_style_key"; then
            jobs_style_probe_ok=0
            break
        fi
        jobs_style_saved=$jobs_style_saved$jobs_style_reply
        jobs_style_saved_rows="$jobs_style_saved_rows$jobs_style_key|$jobs_style_reply
"
    done
    stty "$jobs_style_stty" 2>/dev/null < /dev/tty || { jobs_style_exit_status=1; exit 1; }
    jobs_style_query_active=0
    if [ "$jobs_style_probe_ok" != 1 ]; then
        printf '%s\n' '终端不支持完整配色保存，或启动时收到其它输入；保留原配色并使用纯文本。' >&2
        jobs_terminal_style_plain "$@"
    fi
    jobs_style_recovery_dir=$(umask 077; mktemp -d "${TMPDIR:-/tmp}/jobs-terminal-style.XXXXXX") || jobs_terminal_style_plain "$@"
    jobs_style_recovery=$jobs_style_recovery_dir/restore.sh
    if ! (umask 077; {
        printf '#!/bin/sh\n'
        printf '[ -t 0 ] && [ "$(tty)" = '\''%s'\'' ] || { printf '\''请在原终端运行恢复入口。\\n'\'' >&2; exit 1; }\n' "$jobs_style_tty"
        printf 'printf '\''本操作会覆盖此终端当前配色。确认恢复脚本启动前的配色，请输入 YES：'\'' >&2\n'
        printf 'IFS= read -r jobs_restore_choice\n[ "$jobs_restore_choice" = YES ] || exit 1\n'
        printf 'printf '\''%%s\\033[0m'\'' '\''%s'\'' > /dev/tty\n' "$jobs_style_saved"
    } > "$jobs_style_recovery"); then
        printf '%s\n' '无法保存终端配色恢复入口；保留原配色并使用纯文本。' >&2
        jobs_terminal_style_plain "$@"
    fi
    printf '正在准备本次终端临时配色；强退后恢复入口：sh "%s"\n' "$jobs_style_recovery" >&2
    jobs_style_changed=1
    printf '\033]10;#ffffff\007\033]11;#000000\007\033]12;#ffffff\007' > /dev/tty
    jobs_style_index=0
    for jobs_style_color in 000000 ff5f56 5fd787 ffd75f 5fafff d787ff 5fd7ff eeeeee 9e9e9e ff8787 87ffaf ffff87 87bfff ffafff afffff ffffff; do
        printf '\033]4;%s;#%s\007' "$jobs_style_index" "$jobs_style_color" > /dev/tty
        jobs_style_index=$((jobs_style_index + 1))
    done
    printf '\033[0m' > /dev/tty
    jobs_style_stty=$(stty -g 2>/dev/null < /dev/tty) || { jobs_style_exit_status=1; exit 1; }
    stty -echo -icanon min 0 time 1 2>/dev/null < /dev/tty || { jobs_style_exit_status=1; exit 1; }
    jobs_style_query_active=1
    jobs_style_probe_ok=1
    jobs_style_targets_ok=1
    while IFS='|' read -r jobs_style_key jobs_style_original; do
        [ -n "$jobs_style_key" ] || continue
        if ! jobs_terminal_style_query "$jobs_style_key"; then
            jobs_style_probe_ok=0
            break
        fi
        jobs_style_applied_rows="$jobs_style_applied_rows$jobs_style_key|$jobs_style_normalized|$jobs_style_original
"
        if ! jobs_terminal_style_accepts_target "$jobs_style_key"; then
            jobs_style_targets_ok=0
        fi
    done <<JOBS_STYLE_ORIGINAL
$jobs_style_saved_rows
JOBS_STYLE_ORIGINAL
    stty "$jobs_style_stty" 2>/dev/null < /dev/tty || { jobs_style_exit_status=1; exit 1; }
    jobs_style_query_active=0
    if [ "$jobs_style_probe_ok" != 1 ]; then
        printf '%s\n' '无法核实本次临时配色，已停止启动业务。' >&2
        jobs_style_exit_status=1
        exit 1
    fi
    jobs_style_applied_complete=1
    if [ "$jobs_style_targets_ok" != 1 ]; then
        jobs_terminal_style_cleanup 0 continue
        jobs_style_changed=0
        if [ "$jobs_style_cleanup_status" != 0 ]; then
            jobs_style_exit_status=1
            exit 1
        fi
        trap 'jobs_style_exit_status=129; exit 129' HUP
        trap 'jobs_style_exit_status=130; exit 130' INT
        trap 'jobs_style_exit_status=143; exit 143' TERM
        printf '%s\n' '终端未接受本次配色，已恢复原配色并使用纯文本。' >&2
        jobs_terminal_style_plain "$@"
    fi
    printf '%s\n' '本次终端已临时使用黑底白字。' >&2
    JOBS_TERMINAL_STYLE_TTY=$jobs_style_tty
    JOBS_TERMINAL_STYLE_OWNER=$$
    export JOBS_TERMINAL_STYLE_TTY JOBS_TERMINAL_STYLE_OWNER
    if "$@"; then
        jobs_style_exit_status=0
    else
        jobs_style_exit_status=$?
    fi
    exit "$jobs_style_exit_status"
}
"""
    _powershell_core = r"""$__jobsTerminalCommand = @($args)
# BEGIN JOBS_TERMINAL_STYLE_V1 - session-only colors; no profile or registry changes.
function New-JobsTerminalStyleState {
    if ($PSVersionTable.PSVersion.Major -lt 5) { return @{ JobsTerminalPlainFallback = $true; Before = @{} } }
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or $Host.Name -ne 'ConsoleHost') { return $null }
    if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected -or [Console]::IsErrorRedirected) { return $null }
    if ((Test-Path Env:NO_COLOR) -or $env:TERM -ieq 'dumb' -or $env:PLAIN_OUTPUT -eq '1') { return $null }
    foreach ($key in [Environment]::GetEnvironmentVariables().Keys) {
        if ([string]$key -match '^(?i:SOURCE_?TREE)') { return $null }
    }
    if (-not ('Jobs.TerminalStyleV1.Native' -as [type])) {
        try {
        Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
namespace Jobs.TerminalStyleV1 {
    public static class Native {
        [StructLayout(LayoutKind.Explicit, Size=20, CharSet=CharSet.Unicode)]
        public struct InputRecord {
            [FieldOffset(0)] public ushort Kind;
            [FieldOffset(4)] public int Down;
            [FieldOffset(8)] public ushort Repeat;
            [FieldOffset(10)] public ushort Key;
            [FieldOffset(12)] public ushort Scan;
            [FieldOffset(14)] public char Character;
            [FieldOffset(16)] public uint Modifiers;
        }
        [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int n);
        [DllImport("kernel32.dll")] static extern IntPtr GetConsoleWindow();
        [DllImport("kernel32.dll")] static extern bool GetConsoleMode(IntPtr h, out uint mode);
        [DllImport("kernel32.dll")] static extern bool SetConsoleMode(IntPtr h, uint mode);
        [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr h, uint milliseconds);
        [DllImport("kernel32.dll")] static extern bool GetNumberOfConsoleInputEvents(IntPtr h, out uint count);
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, ExactSpelling=true)] static extern bool ReadConsoleInputW(IntPtr h, [Out] InputRecord[] records, uint count, out uint read);
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, ExactSpelling=true)] static extern bool WriteConsoleInputW(IntPtr h, InputRecord[] records, uint count, out uint written);
        const string OwnerName = "JOBS_TERMINAL_STYLE_WINDOWS_OWNER";
        static readonly string[] Keys = { "10", "11", "4;0", "4;1", "4;2", "4;3", "4;4", "4;5", "4;6", "4;7", "4;8", "4;9", "4;10", "4;11", "4;12", "4;13", "4;14", "4;15" };
        static readonly string[] Hex = { "000000", "ff5f56", "5fd787", "ffd75f", "5fafff", "d787ff", "5fd7ff", "eeeeee", "9e9e9e", "ff8787", "87ffaf", "ffff87", "87bfff", "ffafff", "afffff", "ffffff" };
        static readonly Regex Reply = new Regex("\\x1b\\](?<key>10|11|4;[0-9]{1,2});(?<rgb>rgb:[0-9a-f]{1,4}/[0-9a-f]{1,4}/[0-9a-f]{1,4})(?:\\x07|\\x1b\\\\)", RegexOptions.IgnoreCase);
        public sealed class State {
            public IntPtr Input, Output;
            public uint OutputMode;
            public ConsoleColor Foreground, Background;
            public Dictionary<string,string> Original, Applied;
            public string Owner, PreviousOwner, Recovery;
            public bool Active, ModeChanged, Fallback;
            public Dictionary<string,string> EnvironmentBefore = new Dictionary<string,string>();
        }
        static string Escape(string key, string value) { return "\x1b]" + key + ";" + value + "\x07"; }
        static string Rgb(string hex) { return "rgb:" + hex.Substring(0,2) + "/" + hex.Substring(2,2) + "/" + hex.Substring(4,2); }
        static string Normal(string rgb) {
            string[] parts = rgb.Substring(4).Split('/');
            for (int n=0; n<3; n++) {
                int maximum = (1 << (4 * parts[n].Length)) - 1;
                int value = Convert.ToInt32(parts[n],16);
                parts[n] = ((value * 65535L + maximum/2) / maximum).ToString("x4");
            }
            return String.Join("/",parts);
        }
        // Preserve unrelated key/window records instead of consuming user input during color queries.
        static Dictionary<string,string> Query(State state) {
            uint pending;
            if (!GetNumberOfConsoleInputEvents(state.Input,out pending) || pending != 0) { return null; }
            StringBuilder commands = new StringBuilder();
            foreach (string key in Keys) { commands.Append(Escape(key,"?")); }
            Console.Write(commands.ToString());
            List<InputRecord> records = new List<InputRecord>();
            List<int> characterIndices = new List<int>();
            StringBuilder text = new StringBuilder();
            Dictionary<string,string> result = new Dictionary<string,string>();
            Stopwatch timer = Stopwatch.StartNew();
            try {
                while (timer.ElapsedMilliseconds < 600) {
                    if (result.Count == Keys.Length && GetNumberOfConsoleInputEvents(state.Input,out pending) && pending == 0) { break; }
                    if (WaitForSingleObject(state.Input,20) != 0) { continue; }
                    InputRecord[] item = new InputRecord[1]; uint read;
                    if (!ReadConsoleInputW(state.Input,item,1,out read) || read != 1) { break; }
                    int index = -1;
                    if (item[0].Kind == 1 && item[0].Character != '\0') {
                        if (item[0].Down != 0) { index = text.Length; text.Append(item[0].Character); }
                        else if (text.Length != 0 && text[text.Length-1] == item[0].Character) { index = text.Length-1; }
                    }
                    records.Add(item[0]); characterIndices.Add(index);
                    foreach (Match match in Reply.Matches(text.ToString())) {
                        string key = match.Groups["key"].Value;
                        if (Array.IndexOf(Keys,key) >= 0) { result[key] = match.Groups["rgb"].Value; }
                    }
                }
            } finally {
                bool[] used = new bool[text.Length];
                foreach (Match match in Reply.Matches(text.ToString())) {
                    for (int n=match.Index; n<match.Index+match.Length; n++) { used[n] = true; }
                }
                List<InputRecord> replay = new List<InputRecord>();
                for (int n=0; n<records.Count; n++) {
                    int index = characterIndices[n];
                    if (index < 0 || !used[index]) { replay.Add(records[n]); }
                }
                if (replay.Count != 0) {
                    uint written;
                    if (!WriteConsoleInputW(state.Input,replay.ToArray(),(uint)replay.Count,out written) || written != replay.Count) {
                        Console.Error.WriteLine("[Jobs] Could not replay terminal input; color protection is unavailable.");
                        result.Clear();
                    }
                }
            }
            return result.Count == Keys.Length ? result : null;
        }
        static void Plain(State state) {
            foreach (string key in new string[] { "NO_COLOR", "PLAIN_OUTPUT", "FORCE_COLOR", "CLICOLOR", "ANSI_COLORS_DISABLED" }) {
                state.EnvironmentBefore[key] = Environment.GetEnvironmentVariable(key);
                Environment.SetEnvironmentVariable(key, key == "FORCE_COLOR" || key == "CLICOLOR" ? "0" : "1");
            }
            state.Fallback = true;
        }
        public static void Enter(State state) {
            try {
                state.Input = GetStdHandle(-10); state.Output = GetStdHandle(-11);
                uint inputMode;
                if (!GetConsoleMode(state.Input,out inputMode) || !GetConsoleMode(state.Output,out state.OutputMode)) { Plain(state); return; }
                IntPtr window = GetConsoleWindow();
                if (window == IntPtr.Zero) { Plain(state); return; }
                string identity = window.ToInt64().ToString("x");
                state.PreviousOwner = Environment.GetEnvironmentVariable(OwnerName);
                if (!String.IsNullOrEmpty(state.PreviousOwner)) {
                    string[] owner = state.PreviousOwner.Split(':');
                    int pid; long started;
                    if (owner.Length == 3 && owner[0] == identity && Int32.TryParse(owner[1],out pid) && Int64.TryParse(owner[2],out started)) {
                        try { if (Process.GetProcessById(pid).StartTime.ToUniversalTime().Ticks == started) { return; } } catch {}
                    }
                }
                state.Foreground = Console.ForegroundColor; state.Background = Console.BackgroundColor;
                if ((state.OutputMode & 4) == 0) {
                    if (!SetConsoleMode(state.Output,state.OutputMode | 4)) { Plain(state); return; }
                    state.ModeChanged = true;
                }
                state.Original = Query(state);
                if (state.Original == null) { Restore(state); Plain(state); return; }
                state.Applied = new Dictionary<string,string>();
                state.Applied["10"] = "rgb:ff/ff/ff"; state.Applied["11"] = "rgb:00/00/00";
                for (int n=0; n<16; n++) { state.Applied["4;"+n] = Rgb(Hex[n]); }
                StringBuilder restore = new StringBuilder();
                foreach (string key in Keys) { restore.Append(Escape(key,state.Original[key])); }
                string encoded = Convert.ToBase64String(Encoding.UTF8.GetBytes(restore.ToString()));
                state.Recovery = Path.Combine(Path.GetTempPath(),"JobsTerminalStyle-"+Process.GetCurrentProcess().Id+"-"+Guid.NewGuid().ToString("N")+".ps1");
                string manual = "# Restore only the session colors saved by this Jobs script.\r\n"+
                    "if ([Console]::IsOutputRedirected) { throw 'Run in the original console.' }\r\n"+
                    "Add-Type -Namespace Jobs -Name RecoveryConsole -MemberDefinition '[System.Runtime.InteropServices.DllImport(\"kernel32.dll\")] public static extern System.IntPtr GetStdHandle(int n); [System.Runtime.InteropServices.DllImport(\"kernel32.dll\")] public static extern bool GetConsoleMode(System.IntPtr h, out uint m); [System.Runtime.InteropServices.DllImport(\"kernel32.dll\")] public static extern bool SetConsoleMode(System.IntPtr h, uint m);'\r\n"+
                    "$h = [Jobs.RecoveryConsole]::GetStdHandle(-11); [uint32]$m = 0\r\n"+
                    "if (-not [Jobs.RecoveryConsole]::GetConsoleMode($h, [ref]$m)) { throw 'Run in the original console.' }\r\n"+
                    "try {\r\nif (-not [Jobs.RecoveryConsole]::SetConsoleMode($h, ($m -bor 4))) { throw 'Cannot enable terminal recovery.' }\r\n"+
                    "[Console]::Write([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"+encoded+"')))\r\n"+
                    "[Console]::ForegroundColor = [ConsoleColor]"+((int)state.Foreground)+"\r\n"+
                    "[Console]::BackgroundColor = [ConsoleColor]"+((int)state.Background)+"\r\n"+
                    "[Console]::Write([string][char]27 + '[39;49m')\r\n"+
                    "} finally { [void][Jobs.RecoveryConsole]::SetConsoleMode($h, $m) }\r\n";
                File.WriteAllText(state.Recovery,manual,new UTF8Encoding(false));
                state.Owner = identity+":"+Process.GetCurrentProcess().Id+":"+Process.GetCurrentProcess().StartTime.ToUniversalTime().Ticks;
                Environment.SetEnvironmentVariable(OwnerName,state.Owner);
                state.Active = true;
                foreach (string key in Keys) { Console.Write(Escape(key,state.Applied[key])); }
                Console.ForegroundColor = ConsoleColor.White; Console.BackgroundColor = ConsoleColor.Black;
                Dictionary<string,string> check = Query(state);
                foreach (string key in Keys) {
                    if (check == null || Normal(check[key]) != Normal(state.Applied[key])) { Restore(state); Plain(state); return; }
                }
            } catch (Exception error) {
                Restore(state); Plain(state);
                Console.Error.WriteLine("[Jobs] Terminal style unavailable: " + error.Message);
            }
        }
        public static void Restore(State state) {
            if (state == null) { return; }
            try {
                if (state.Active) {
                    Dictionary<string,string> current = Query(state);
                    bool complete = current != null;
                    if (current != null) {
                        bool restoreForeground = Console.ForegroundColor == ConsoleColor.White && Normal(current["10"]) == Normal(state.Applied["10"]) && Normal(current["4;15"]) == Normal(state.Applied["4;15"]);
                        bool restoreBackground = Console.BackgroundColor == ConsoleColor.Black && Normal(current["11"]) == Normal(state.Applied["11"]) && Normal(current["4;0"]) == Normal(state.Applied["4;0"]);
                        foreach (string key in Keys) {
                            if (Normal(current[key]) == Normal(state.Applied[key])) { Console.Write(Escape(key,state.Original[key])); }
                            else if (Normal(current[key]) != Normal(state.Original[key])) {
                                complete = false; Console.Error.WriteLine("[Jobs] Kept a concurrent color change: " + key);
                            }
                        }
                        if (restoreForeground) { Console.ForegroundColor = state.Foreground; Console.Write("\x1b[39m"); }
                        if (restoreBackground) { Console.BackgroundColor = state.Background; Console.Write("\x1b[49m"); }
                    }
                    if (complete) {
                        Dictionary<string,string> check = Query(state);
                        foreach (string key in Keys) { if (check == null || Normal(check[key]) != Normal(state.Original[key])) { complete = false; } }
                    }
                    if (complete) { File.Delete(state.Recovery); }
                    else { Console.Error.WriteLine("[Jobs] Color restore needs review. Manual recovery: powershell -NoProfile -File \""+state.Recovery+"\""); }
                }
            } catch (Exception error) {
                Console.Error.WriteLine("[Jobs] Color restore failed: "+error.Message+"; recovery: "+state.Recovery);
            } finally {
                if (state.Owner != null && Environment.GetEnvironmentVariable(OwnerName) == state.Owner) { Environment.SetEnvironmentVariable(OwnerName,state.PreviousOwner); }
                state.Active = false;
                uint currentMode;
                if (state.ModeChanged && GetConsoleMode(state.Output,out currentMode) && currentMode == (state.OutputMode | 4)) { SetConsoleMode(state.Output,state.OutputMode); }
                state.ModeChanged = false;
                if (state.Fallback) {
                    foreach (KeyValuePair<string,string> pair in state.EnvironmentBefore) {
                        string applied = pair.Key == "FORCE_COLOR" || pair.Key == "CLICOLOR" ? "0" : "1";
                        if (Environment.GetEnvironmentVariable(pair.Key) == applied) { Environment.SetEnvironmentVariable(pair.Key,pair.Value); }
                    }
                    state.Fallback = false;
                }
            }
        }
    }
}
'@
        } catch {
            [Console]::Error.WriteLine('[Jobs] Terminal style setup failed; using plain output: ' + $_.Exception.Message)
            return @{ JobsTerminalPlainFallback = $true; Before = @{} }
        }
    }
    return New-Object Jobs.TerminalStyleV1.Native+State
}
# Guard setup is optional; failure keeps business behavior and the user's original terminal settings.
function Start-JobsTerminalStyle {
    param($State)
    if ($State -is [Collections.IDictionary] -and $State.Contains('JobsTerminalPlainFallback')) {
        foreach ($key in @('NO_COLOR', 'PLAIN_OUTPUT', 'FORCE_COLOR', 'CLICOLOR', 'ANSI_COLORS_DISABLED')) {
            $State.Before[$key] = [Environment]::GetEnvironmentVariable($key)
            [Environment]::SetEnvironmentVariable($key, $(if (@('FORCE_COLOR', 'CLICOLOR') -contains $key) { '0' } else { '1' }))
        }
        return
    }
    if ($null -ne $State) { [Jobs.TerminalStyleV1.Native]::Enter($State) }
}
# A finally block also runs for script exit and Ctrl+C; direct .NET calls avoid stopped pipelines.
function Stop-JobsTerminalStyle {
    param($State)
    if ($State -is [Collections.IDictionary] -and $State.Contains('JobsTerminalPlainFallback')) {
        foreach ($key in $State.Before.Keys) {
            $applied = if (@('FORCE_COLOR', 'CLICOLOR') -contains $key) { '0' } else { '1' }
            if ([Environment]::GetEnvironmentVariable($key) -ceq $applied) { [Environment]::SetEnvironmentVariable($key, $State.Before[$key]) }
        }
        return
    }
    if ($null -ne $State) { [Jobs.TerminalStyleV1.Native]::Restore($State) }
}
# END JOBS_TERMINAL_STYLE_V1

$__jobsTerminalStyleState = $null
$__jobsTerminalExitCode = 0
try {
    $__jobsTerminalStyleState = New-JobsTerminalStyleState
    Start-JobsTerminalStyle $__jobsTerminalStyleState
    if ($null -eq $__jobsTerminalCommand -or $__jobsTerminalCommand.Count -eq 0) { throw 'A program is required.' }
    $__jobsTerminalProgram = $__jobsTerminalCommand[0]
    $__jobsTerminalArguments = @()
    if ($__jobsTerminalCommand.Count -gt 1) { $__jobsTerminalArguments = @($__jobsTerminalCommand[1..($__jobsTerminalCommand.Count-1)]) }
    $LASTEXITCODE = 0
    & $__jobsTerminalProgram @__jobsTerminalArguments
    $__jobsTerminalCommandSucceeded = $?
    $__jobsTerminalExitCode = $LASTEXITCODE
    if (-not $__jobsTerminalCommandSucceeded -and $__jobsTerminalExitCode -eq 0) { $__jobsTerminalExitCode = 1 }
} finally {
    Stop-JobsTerminalStyle $__jobsTerminalStyleState
}
exit $__jobsTerminalExitCode
"""
    _interrupted = False
    # 等监督进程完成恢复后再退出，避免 Ctrl+C 提前关闭控制终端。
    def _wait(_arguments):
        nonlocal _interrupted
        _process = _subprocess.Popen(_arguments, env=_environment)
        while True:
            try:
                return _process.wait()
            except KeyboardInterrupt:
                _interrupted = True
                continue
    try:
        if _os.name == "nt":
            _powershell = _shutil.which("powershell.exe") or _shutil.which("pwsh.exe")
            if not _powershell:
                _os.environ.update(NO_COLOR="1", PLAIN_OUTPUT="1", FORCE_COLOR="0", CLICOLOR="0")
                return
            with _tempfile.TemporaryDirectory(prefix="jobs-terminal-style-") as _directory:
                _wrapper = _os.path.join(_directory, "guard.ps1")
                with open(_wrapper, "w", encoding="utf-8-sig", newline="\n") as _file:
                    _file.write(_powershell_core)
                # 原参数经 JSON 交给原生 Python 数组，避开旧 Windows PowerShell 的参数重解析。
                _environment["JOBS_TERMINAL_STYLE_PYTHON_COMMAND"] = _json.dumps(_command, ensure_ascii=False)
                _receipt = _os.path.join(_directory, "started")
                _environment["JOBS_TERMINAL_STYLE_PYTHON_RECEIPT"] = _receipt
                _bridge_source = """import json, os, subprocess, sys
command = json.loads(os.environ.pop('JOBS_TERMINAL_STYLE_PYTHON_COMMAND'))
with open(os.environ.pop('JOBS_TERMINAL_STYLE_PYTHON_RECEIPT'), 'wb') as receipt:
    receipt.write(b'started')
process = subprocess.Popen(command)
while True:
    try:
        result = process.wait()
        break
    except KeyboardInterrupt:
        continue
sys.exit(result if result >= 0 else 128 - result)
"""
                _bridge = "exec(__import__('base64').b64decode('" + _base64.b64encode(_bridge_source.encode()).decode() + "'))"
                _result = _wait([_powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
                                 "-File", _wrapper, _sys.executable, "-c", _bridge])
                if not _os.path.exists(_receipt) and not _interrupted and _result not in (129, 130, 143, -1073741510, 0xC000013A):
                    _os.environ.update(NO_COLOR="1", PLAIN_OUTPUT="1", FORCE_COLOR="0", CLICOLOR="0")
                    print("终端配色保护未能启动，保持原配色并使用纯文本。", file=_sys.stderr)
                    return
        else:
            _result = _wait(["/bin/sh", "-c", _shell_core + '\njobs_terminal_style_run "$@"\n',
                             "jobs-terminal-style", *_command])
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except OSError:
        _os.environ.update(NO_COLOR="1", PLAIN_OUTPUT="1", FORCE_COLOR="0", CLICOLOR="0")
        print("终端配色保护未能启动，保持原配色并使用纯文本。", file=_sys.stderr)
        return
    if _result in (-1073741510, 0xC000013A):
        raise SystemExit(130)
    raise SystemExit(_result if _result >= 0 else 128 - _result)


if __name__ == "__main__":
    _jobs_terminal_style_bootstrap_v1()
# JOBS_TERMINAL_STYLE_GUARD_V1_END

import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

_fixture_file = Path(__file__).resolve().parents[1] / 'test_embedded_homebrew.py' / 'test_embedded_homebrew.py'
_brew_fixture = SimpleNamespace(**runpy.run_path(str(_fixture_file)))


RAW_URL = 'https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh'
API_URL = 'https://api.github.com/repos/Homebrew/install/contents/install.sh?ref=HEAD'
RELEASE_URL = 'https://api.github.com/repos/Homebrew/brew/releases/latest'


@unittest.skipUnless(
    Path(_brew_fixture.ZSH).exists() and _brew_fixture.pty and os.name == 'posix',
    'Requires zsh and POSIX PTY.',
)
class HomebrewDownloadTests(unittest.TestCase):
    # 只复用夹具与执行工具，避免继承 TestCase 后重复发现已有用例。
    _write_executable = staticmethod(_brew_fixture.BrewChoiceTests._write_executable)
    tearDown = _brew_fixture.BrewChoiceTests.tearDown
    run_pipe = _brew_fixture.BrewChoiceTests.run_pipe
    run_tty = _brew_fixture.BrewChoiceTests.run_tty
    calls = _brew_fixture.BrewChoiceTests.calls
    install_existing = _brew_fixture.BrewChoiceTests.install_existing

    def setUp(self):
        _brew_fixture.BrewChoiceTests.setUp(self)
        self.destination = self.root / 'downloaded installer.sh'
        self.env['LOG_FILE'] = str(self.root / 'build.log')
        self._write_executable(self.mockbin / 'sleep', r'''#!/bin/zsh
print -r -- "sleep:$*" >> "$MOCK_LOG"
''')
        self._write_executable(self.mockbin / 'curl', _brew_fixture.REGIONAL_CURL + r'''
print -r -- "curl-args:$*" >> "$MOCK_LOG"
destination=''
source_url=''
write_out=0
while (( $# )); do
  case "$1" in
    -o) destination="$2"; shift 2 ;;
    -w|--write-out) write_out=1; shift 2 ;;
    https://*) source_url="$1"; shift ;;
    *) shift ;;
  esac
done
case "$source_url" in
  https://mirrors.ustc.edu.cn/misc/brew-install.sh)
    kind=mirror
    codes_string="${MOCK_MIRROR_CODES:-0}"
    http_string=200
    payload="${MOCK_MIRROR_BODY:-$MOCK_INSTALLER}"
    ;;
  */install/HEAD/install.sh)
    kind=raw
    codes_string="${MOCK_RAW_CODES:-0}"
    http_string="${MOCK_RAW_HTTP:-200}"
    payload="${MOCK_RAW_BODY:-$MOCK_INSTALLER}"
    ;;
  */install/contents/install.sh\?ref=HEAD)
    kind=api
    codes_string="${MOCK_API_CODES:-0}"
    http_string="${MOCK_API_HTTP:-200}"
    payload="${MOCK_API_BODY:-$MOCK_INSTALLER}"
    ;;
  */releases/latest)
    kind=release
    codes_string="${MOCK_RELEASE_CODES:-0}"
    http_string="${MOCK_RELEASE_HTTP:-200}"
    payload=''
    ;;
  *) print -u2 -r -- "Unexpected URL: $source_url"; exit 97 ;;
esac
counter_file="$MOCK_ROOT/curl-$kind.count"
index=0
[[ ! -f "$counter_file" ]] || index="$(< "$counter_file")"
(( index += 1 ))
print -r -- "$index" > "$counter_file"
codes=(${=codes_string})
http_codes=(${=http_string})
result="${codes[$index]:-${codes[-1]}}"
http_code="${http_codes[$index]:-${http_codes[-1]}}"
previous=absent
[[ ! -e "$destination" ]] || previous=present
if [[ -f "$destination" && "$(< "$destination")" == PARTIAL_DOWNLOAD ]]; then
  previous=partial
fi
print -r -- "curl:$kind:$index:previous=$previous" >> "$MOCK_LOG"
if (( result != 0 )); then
  print -r -- PARTIAL_DOWNLOAD > "$destination"
  print -u2 -r -- "curl: ($result) fake failure for $kind"
elif [[ "$kind" == release ]]; then
  print -r -- '{"tag_name":"7.0.9"}' > "$destination"
else
  cp "$payload" "$destination" || exit 98
fi
(( ! write_out )) || printf '%s' "$http_code"
exit "$result"
''')

    def download(self, env=None, urls=(RAW_URL,)):
        arguments = ' '.join(repr(url) for url in urls)
        return self.run_pipe(
            f'jobs_brew_download_file {str(self.destination)!r} 测试下载 {arguments}', env,
        )

    def reset_calls(self):
        self.log.write_text('')
        for counter in [*self.root.glob('curl-*.count'), *self.root.glob('git-fetch.count')]:
            counter.unlink()
        Path(self.env['LOG_FILE']).unlink(missing_ok=True)

    def curl_calls(self, kind):
        return [line for line in self.calls().splitlines() if line.startswith(f'curl:{kind}:')]

    def assert_no_installation(self):
        self.assertNotIn('installer:', self.calls())
        self.assertNotIn('SUDO_TRAP', self.calls())
        self.assertNotIn('git:', self.calls())
        self.assertFalse((self.home / '.local/homebrew').exists())
        self.assertFalse((self.home / '.zprofile').exists())
        self.assertFalse((self.root / 'system').exists())
        self.assertEqual(list(self.root.glob('jobs-homebrew-install.*')), [])
        self.assertEqual(list(self.root.glob('jobs-installer.*')), [])

    def test_transient_curl_errors_continue_beyond_old_limit_until_success(self):
        for curl_code in (5, 6, 7, 18, 28, 35, 52, 55, 56):
            with self.subTest(curl_code=curl_code):
                self.reset_calls()
                result = self.download({'MOCK_RAW_CODES': ' '.join([str(curl_code)] * 4 + ['0']),
                                        'MOCK_RAW_HTTP': '000 000 000 000 200'})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(len(self.curl_calls('raw')), 5)
                self.assertEqual(self.calls().count('sleep:1\n'), 4)
                self.assertNotIn('previous=partial', self.calls())
                self.assertEqual(self.destination.read_bytes(), self.installer.read_bytes())
                self.assertIn(f'curl: ({curl_code})', Path(self.env['LOG_FILE']).read_text())
                self.assert_no_installation()

    def test_retryable_http_statuses_continue_until_success(self):
        for http_code in (408, 429, 500, 502, 503, 599):
            with self.subTest(http_code=http_code):
                self.reset_calls()
                result = self.download({'MOCK_RAW_CODES': '22 22 22 22 0',
                                        'MOCK_RAW_HTTP': ' '.join([str(http_code)] * 4 + ['200'])})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(len(self.curl_calls('raw')), 5)
                self.assertEqual(self.calls().count('sleep:1\n'), 4)
                self.assertEqual(self.destination.read_bytes(), self.installer.read_bytes())

    def test_nonretryable_http_statuses_stop_after_one_attempt(self):
        for http_code in (400, 401, 403, 404):
            with self.subTest(http_code=http_code):
                self.reset_calls()
                result = self.download({'MOCK_RAW_CODES': '22', 'MOCK_RAW_HTTP': str(http_code)})
                self.assertEqual(result.returncode, 22, result.stdout + result.stderr)
                self.assertEqual(len(self.curl_calls('raw')), 1)
                self.assertNotIn('sleep:', self.calls())
                self.assertFalse(self.destination.exists())

    def test_certificate_failure_is_not_retried_but_can_use_next_official_url(self):
        result = self.download(
            {'MOCK_RAW_CODES': '60', 'MOCK_API_CODES': '60'}, urls=(RAW_URL, API_URL),
        )
        self.assertEqual(result.returncode, 60, result.stdout + result.stderr)
        self.assertEqual(len(self.curl_calls('raw')), 1)
        self.assertEqual(len(self.curl_calls('api')), 1)
        self.assertNotIn('sleep:', self.calls())
        self.assertFalse(self.destination.exists())
        self.assert_no_installation()

    def test_success_after_retry_replaces_partial_file_and_limits_curl_time(self):
        result = self.download({'MOCK_RAW_CODES': '35 0', 'MOCK_RAW_HTTP': '000 200'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.destination.read_bytes(), self.installer.read_bytes())
        self.assertEqual(len(self.curl_calls('raw')), 2)
        self.assertIn('curl:raw:2:previous=absent', self.calls())
        self.assertNotIn('curl:api:', self.calls())
        arguments = [line for line in self.calls().splitlines() if line.startswith('curl-args:')]
        self.assertEqual(len(arguments), 2)
        for line in arguments:
            self.assertTrue(line.startswith('curl-args:-q -fsSL '), line)
            self.assertIn('--proto =https --proto-redir =https', line)
            self.assertIn('--connect-timeout 10 --max-time 30', line)
            self.assertIn('--write-out %{http_code}', line)
            self.assertNotIn('--insecure', line)
            self.assertNotIn('--retry', line)

    def test_raw_failure_uses_official_api_then_executes_installer_once(self):
        code, output = self.run_tty(
            'jobs_brew_install_or_exit; print -r -- BUSINESS_REACHED', b'YES\n',
            {'MOCK_RAW_CODES': '35', 'MOCK_RAW_HTTP': '000'},
        )
        self.assertEqual(code, 0, output)
        self.assertIn('BUSINESS_REACHED', output)
        self.assertEqual(len(self.curl_calls('raw')), 1)
        self.assertEqual(len(self.curl_calls('mirror')), 0)
        self.assertEqual(len(self.curl_calls('api')), 1)
        self.assertEqual(self.calls().count('installer:'), 1)
        arguments = [line for line in self.calls().splitlines() if line.startswith('curl-args:')]
        self.assertIn(RAW_URL, arguments[0])
        self.assertNotIn('Accept:', arguments[0])
        self.assertIn('--speed-limit 8192 --speed-time 6', arguments[0])
        self.assertEqual(len(arguments), 2)
        self.assertIn(API_URL, arguments[1])
        self.assertIn('-H Accept: application/vnd.github.raw+json', arguments[1])
        self.assertNotIn('git:', self.calls())
        self.assertNotIn('SUDO_TRAP', self.calls())
        self.assertFalse((self.home / '.local/homebrew').exists())
        self.assertEqual(list(self.root.glob('jobs-homebrew-install.*')), [])
        self.assertEqual(list(self.root.glob('jobs-installer.*')), [])

    def test_unknown_location_uses_only_official_installer_endpoints(self):
        result = self.run_pipe('jobs_brew_install_system', {'MOCK_LOCATION': 'XX', 'MOCK_RAW_CODES': '35'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.curl_calls('raw')), 1)
        self.assertEqual(len(self.curl_calls('api')), 1)
        self.assertEqual(len(self.curl_calls('mirror')), 0)

    def test_cn_installer_is_verified_before_execution(self):
        result = self.run_pipe('jobs_brew_install_system', {'MOCK_LOCATION': 'CN'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(self.calls().index('curl:mirror:'), self.calls().index('curl:api:'))
        self.assertNotIn('curl:raw:', self.calls())
        self.assertIn('已通过官方内容核对', result.stderr)
        self.assertEqual(self.calls().count('installer:'), 1)

    def test_different_mirror_body_never_runs(self):
        body = self.root / 'mirror.sh'
        body.write_text('#!/bin/bash\nprintf SHOULD_NOT_RUN >> "$MOCK_LOG"\n')
        result = self.run_pipe('jobs_brew_install_system', {'MOCK_LOCATION': 'CN', 'MOCK_MIRROR_BODY': str(body)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('已通过官方内容核对', result.stderr)
        self.assertNotIn('SHOULD_NOT_RUN', self.calls())
        self.assertEqual(self.calls().count('installer:'), 1)

    def test_cancel_mirror_stops_before_official_fallback(self):
        result = self.run_pipe('jobs_brew_install_system', {'MOCK_LOCATION': 'CN', 'MOCK_MIRROR_CODES': '130'})
        self.assertEqual(result.returncode, 130, result.stderr)
        self.assertEqual(len(self.curl_calls('mirror')), 1)
        self.assertNotIn('curl:api:', self.calls())
        self.assertNotIn('curl:raw:', self.calls())
        self.assert_no_installation()

    @unittest.skipUnless(Path('/usr/bin/jq').is_file(), '标签校验需要 jq')
    def test_cn_user_git_fetch_pins_official_revision_and_preserves_origin(self):
        code, output = self.run_tty('jobs_brew_install_or_exit', env={'MOCK_LOCATION': 'CN'})
        self.assertEqual(code, 0, output)
        self.assertIn('curl:ref', self.calls())
        self.assertIn('remote add origin https://github.com/Homebrew/brew.git', self.calls())
        self.assertIn('https://mirrors.tuna.tsinghua.edu.cn/git/homebrew/brew.git ' + 'a' * 40, self.calls())
        self.assertNotIn('SUDO_TRAP', self.calls())

    def test_outage_continues_then_cancel_preserves_code_and_cleans_temporary_file(self):
        result = self.run_pipe(
            'jobs_brew_install_system',
            {'MOCK_RAW_CODES': '35 35 35 35 35 130', 'MOCK_API_CODES': '35',
             'MOCK_RAW_HTTP': '000', 'MOCK_API_HTTP': '000'},
        )
        self.assertEqual(result.returncode, 130, result.stdout + result.stderr)
        # 区域入口已用两次 raw 和一次 API，随后原下载器完整重试一轮再取消。
        self.assertEqual(len(self.curl_calls('raw')), 6)
        self.assertEqual(len(self.curl_calls('api')), 4)
        self.assertIn('系统目录安装器下载失败（curl 退出码 130）', result.stderr)
        self.assert_no_installation()

    def test_outage_cancellation_stops_outer_business_without_user_fallback(self):
        code, output = self.run_tty(
            'jobs_brew_install_or_exit; print -r -- BUSINESS_REACHED', b'YES\n',
            {'MOCK_RAW_CODES': '35 35 35 35 35 130', 'MOCK_API_CODES': '35'},
        )
        self.assertEqual(code, 130, output)
        self.assertIn('curl 退出码 \x1b[1;31m130\x1b[0m', output)
        self.assertNotIn('BUSINESS_REACHED', output)
        self.assert_no_installation()

    def test_invalid_api_bodies_never_execute_and_clean_temporary_file(self):
        payloads = {
            'json': '{"message":"API rate limit exceeded"}\n',
            'html': '<html><body>Service unavailable</body></html>\n',
            'empty': '',
            'shebang': '#!/bin/sh\nprintf "SHOULD_NOT_RUN\\n" >> "$MOCK_LOG"\n',
            'syntax': '#!/bin/bash\nprintf "SHOULD_NOT_RUN\\n" >> "$MOCK_LOG"\nif\n',
        }
        for name, payload in payloads.items():
            with self.subTest(payload=name):
                self.reset_calls()
                body = self.root / f'{name}.response'
                body.write_text(payload)
                code, output = self.run_tty(
                    'jobs_brew_install_or_exit; print -r -- BUSINESS_REACHED', b'YES\n',
                    {'MOCK_RAW_CODES': '60', 'MOCK_API_BODY': str(body)},
                )
                self.assertEqual(code, 1, output)
                self.assertEqual(len(self.curl_calls('raw')), 1)
                self.assertEqual(len(self.curl_calls('api')), 1)
                self.assertIn('内容校验失败', output)
                self.assertNotIn('BUSINESS_REACHED', output)
                self.assertNotIn('SHOULD_NOT_RUN', self.calls())
                self.assert_no_installation()

    def test_invalid_successful_raw_response_stops_without_api_or_execution(self):
        for payload in ('', '#!/bin/bash\nprintf "SHOULD_NOT_RUN\\n" >> "$MOCK_LOG"\nif\n'):
            with self.subTest(empty=not payload):
                self.reset_calls()
                body = self.root / 'raw-invalid.response'
                body.write_text(payload)
                result = self.run_pipe('jobs_brew_install_system', {'MOCK_RAW_BODY': str(body)})
                self.assertEqual(result.returncode, 65, result.stdout + result.stderr)
                self.assertEqual(len(self.curl_calls('raw')), 1)
                self.assertEqual(len(self.curl_calls('api')), 0)
                self.assertEqual(len(self.curl_calls('mirror')), 0)
                self.assertNotIn('SHOULD_NOT_RUN', self.calls())
                self.assert_no_installation()

    def test_installer_failure_is_not_retried_or_confused_with_download_failure(self):
        code, output = self.run_tty(
            'jobs_brew_install_or_exit; print -r -- BUSINESS_REACHED', b'YES\n',
            {'MOCK_INSTALL_FAIL': '1'},
        )
        self.assertEqual(code, 1, output)
        self.assertEqual(len(self.curl_calls('raw')), 1)
        self.assertEqual(len(self.curl_calls('api')), 0)
        self.assertEqual(self.calls().count('installer:'), 1)
        self.assertIn('系统目录安装失败（退出码 \x1b[1;31m23\x1b[0m）', output)
        self.assertNotIn('下载失败', output)
        self.assertNotIn('BUSINESS_REACHED', output)
        self.assertNotIn('git:', self.calls())
        self.assertFalse((self.home / '.local/homebrew').exists())
        self.assertFalse((self.home / '.zprofile').exists())
        self.assertEqual(list(self.root.glob('jobs-homebrew-install.*')), [])
        self.assertEqual(list(self.root.glob('jobs-installer.*')), [])

    def test_user_release_continues_until_cancel_without_unrelated_sources(self):
        code, output = self.run_tty(
            'jobs_brew_install_or_exit; print -r -- BUSINESS_REACHED', b'\n',
            {'MOCK_RELEASE_CODES': '35 35 35 130', 'MOCK_RELEASE_HTTP': '000'},
        )
        self.assertEqual(code, 130, output)
        self.assertEqual(len(self.curl_calls('release')), 4)
        self.assertNotIn('curl:raw:', self.calls())
        self.assertNotIn('curl:api:', self.calls())
        self.assertNotIn(' clone ', self.calls())
        self.assertNotIn('installer:', self.calls())
        self.assertNotIn('SUDO_TRAP', self.calls())
        self.assertNotIn('BUSINESS_REACHED', output)
        self.assertFalse((self.home / '.local/homebrew').exists())
        self.assertFalse((self.home / '.zprofile').exists())
        self.assertEqual(list((self.home / '.local').glob('.jobs-homebrew.*')), [])

    def test_user_release_can_retry_then_install_without_sudo(self):
        code, output = self.run_tty(
            'jobs_brew_install_or_exit; print -r -- BUSINESS_REACHED', b'\n',
            {'MOCK_RELEASE_CODES': '28 0', 'MOCK_RELEASE_HTTP': '000 200'},
        )
        self.assertEqual(code, 0, output)
        self.assertIn('BUSINESS_REACHED', output)
        self.assertEqual(len(self.curl_calls('release')), 2)
        self.assertIn(RELEASE_URL, self.calls())
        self.assertNotIn('Accept:', self.calls())
        self.assertNotIn('curl:raw:', self.calls())
        self.assertNotIn('curl:api:', self.calls())
        self.assertIn('git:NO_SUDO=1:', self.calls())
        self.assertIn('brew:config:NO_SUDO=1', self.calls())
        self.assertNotIn('installer:', self.calls())
        self.assertNotIn('SUDO_TRAP', self.calls())
        self.assertEqual(list((self.home / '.local').glob('.jobs-homebrew.*')), [])

    def test_signal_exit_codes_stop_without_retry_or_next_url(self):
        for curl_code in (130, 143):
            with self.subTest(curl_code=curl_code):
                self.reset_calls()
                result = self.download({'MOCK_RAW_CODES': str(curl_code)}, urls=(RAW_URL, API_URL))
                self.assertEqual(result.returncode, curl_code, result.stdout + result.stderr)
                self.assertEqual(len(self.curl_calls('raw')), 1)
                self.assertEqual(len(self.curl_calls('api')), 0)
                self.assertNotIn('sleep:', self.calls())
                self.assertFalse(self.destination.exists())
                self.assert_no_installation()

    def test_noninteractive_and_dry_run_keep_installation_gates(self):
        for env in ({}, {'IS_SOURCETREE_RUNTIME': '1'}, {'DRY_RUN': '1'}):
            with self.subTest(env=env):
                self.reset_calls()
                result = self.run_pipe('jobs_brew_install_or_exit; print BUSINESS_REACHED', env)
                if env.get('DRY_RUN') == '1':
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                else:
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn('BUSINESS_REACHED', result.stdout)
                self.assertNotIn('curl:', self.calls())
                self.assert_no_installation()

    def test_existing_healthy_brew_skips_all_downloads(self):
        existing = self.install_existing()
        result = self.run_pipe(
            'jobs_brew_install_or_exit; print BUSINESS_REACHED',
            {'JOBS_HOMEBREW_BIN': str(existing / 'bin/brew')},
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('BUSINESS_REACHED', result.stdout)
        self.assertNotIn('curl:', self.calls())
        self.assert_no_installation()


    def test_cancellation_during_backoff_stops_immediately(self):
        self._write_executable(self.mockbin / 'sleep', '#!/bin/zsh\nexit 130\n')
        result = self.download({'MOCK_RAW_CODES': '35'})
        self.assertEqual(result.returncode, 130, result.stdout + result.stderr)
        self.assertEqual(len(self.curl_calls('raw')), 1)
        self.assert_no_installation()

    def test_fatal_source_is_not_repeated_in_later_rounds(self):
        result = self.download({'MOCK_RAW_CODES': '60', 'MOCK_API_CODES': '35 35 35 35 0'},
                               urls=(RAW_URL, API_URL))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.curl_calls('raw')), 1)
        self.assertEqual(len(self.curl_calls('api')), 5)
        self.assert_no_installation()



    def test_user_git_fetch_recovers_after_old_limit_and_installs_once(self):
        code, output = self.run_tty(
            'jobs_brew_install_or_exit; print BUSINESS_REACHED', b'\n',
            {'MOCK_FETCH_CODES': '128 128 128 128 0'},
        )
        self.assertEqual(code, 0, output)
        self.assertEqual((self.root / 'git-fetch.count').read_text().strip(), '5')
        self.assertNotIn('mirrors.', self.calls())
        self.assertNotIn('curl:ref', self.calls())
        self.assertEqual(self.calls().count(':init --quiet '), 1)
        self.assertEqual(self.calls().count(' checkout -b stable'), 1)
        self.assertEqual(output.count('BUSINESS_REACHED'), 1)
        self.assertEqual(len(self.curl_calls('release')), 1)
        self.assertIn('保留本轮已收对象', output)
        self.assertIn('Connection reset by peer', Path(self.env['LOG_FILE']).read_text())
        self.assertNotIn('SUDO_TRAP', self.calls())

    def test_user_git_fetch_stops_local_auth_and_version_errors(self):
        for detail in ('Permission denied', 'No space left on device',
                       "couldn't find remote ref refs/tags/7.0.9", 'Authentication failed',
                       'SSL certificate problem'):
            with self.subTest(detail=detail):
                self.reset_calls()
                code, output = self.run_tty(
                    'jobs_brew_install_or_exit; print BUSINESS_REACHED', b'\n',
                    {'MOCK_FETCH_CODES': '128', 'MOCK_FETCH_ERROR': detail},
                )
                self.assertNotEqual(code, 0, output)
                self.assertEqual((self.root / 'git-fetch.count').read_text().strip(), '1')
                self.assertNotIn('sleep:', self.calls())
                self.assertNotIn('BUSINESS_REACHED', output)
                self.assertFalse((self.home / '.local/homebrew').exists())
                self.assertEqual(list((self.home / '.local').glob('.jobs-homebrew.*')), [])

    def test_user_git_fetch_propagates_cancel_without_installation(self):
        for status in (130, 143):
            with self.subTest(status=status):
                self.reset_calls()
                code, output = self.run_tty(
                    'jobs_brew_install_or_exit; print BUSINESS_REACHED', b'\n',
                    {'MOCK_FETCH_CODES': str(status)},
                )
                self.assertEqual(code, status, output)
                self.assertEqual((self.root / 'git-fetch.count').read_text().strip(), '1')
                self.assertNotIn('sleep:', self.calls())
                self.assertNotIn('BUSINESS_REACHED', output)
                self.assertFalse((self.home / '.local/homebrew').exists())

    def test_user_git_fetch_wait_cancellation_stops_before_installation(self):
        self._write_executable(self.mockbin / 'sleep', '#!/bin/zsh\nexit 130\n')
        code, output = self.run_tty(
            'jobs_brew_install_or_exit; print BUSINESS_REACHED', b'\n',
            {'MOCK_FETCH_CODES': '128'},
        )
        self.assertEqual(code, 130, output)
        self.assertEqual((self.root / 'git-fetch.count').read_text().strip(), '1')
        self.assertNotIn('BUSINESS_REACHED', output)
        self.assertFalse((self.home / '.local/homebrew').exists())

if __name__ == '__main__':
    unittest.main()
