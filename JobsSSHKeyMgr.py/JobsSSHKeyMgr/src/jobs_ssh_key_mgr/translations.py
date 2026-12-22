# translations.py | JobsSSHKeyMgr
# Created by Jobs on 2026年11月4日，星期三.
"""GUI 与业务状态共用的完整语言表，不依赖图形运行时。"""

from __future__ import annotations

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

import locale


LANGUAGE_NAMES = {
    "system": "跟随系统 / System",
    "zh_CN": "简体中文",
    "zh_TW": "繁體中文",
    "bo": "བོད་ཡིག",
    "en": "English",
    "ja": "日本語",
    "fr": "Français",
    "es": "Español",
    "de": "Deutsch",
    "ru": "Русский",
    "ko": "한국어",
}


TR: dict[str, dict[str, str]] = {
    "zh_CN": {
        "title": "Jobs GitHub SSH 配置辅助工具",
        "subtitle": "填写绑定邮箱后自动配置。新密钥使用空口令，已有密钥不覆盖；远端登记需要 GitHub 授权。",
        "email": "绑定邮箱",
        "email_placeholder": "输入绑定邮箱（默认值可编辑）",
        "algorithm": "密钥算法",
        "language": "语言",
        "theme": "主题",
        "system": "跟随系统",
        "light": "白天",
        "dark": "黑夜",
        "generate": "生成并配置",
        "regenerate": "重新生成配置",
        "regenerate_title": "确认重新生成配置",
        "regenerate_prompt": "已存在个人 SSH 密钥。确认按当前邮箱和算法重新生成配置？",
        "regenerate_details": "邮箱：{email}\n算法：{algorithm}\n\n匹配的密钥将复用。邮箱不一致时，可同步备注或生成新密钥。SSH 配置修改前备份，已有 README.md 保持不变。",
        "email_conflict": "个人 SSH 密钥邮箱不一致",
        "email_conflict_details": "密钥：{name}\n指纹：{fingerprint}\n公钥备注：{public}\n私钥备注：{private}\nssh-agent：{agent}\n目标邮箱：{email}\n\n同步只更新备注，指纹保持不变。重新生成会保留原密钥并使用新文件。",
        "sync_email": "同步更新邮箱",
        "new_key": "重新生成密钥（保留原密钥）",
        "email_synced": "已核验密钥指纹未变，邮箱备注已同步。",
        "email_sync_failed": "邮箱同步未完成，已停止，未生成新密钥。{detail}",
        "email_recovery_failed": "未能完成恢复，请保留并检查备份目录 {path}。",
        "cancel": "取消",
        "open_folder": '打开当前系统密钥文件夹',
        "open_github": '打开 GitHub 公钥网页',
        "test_connection": "测试 SSH 连接",
        "testing_connection": "正在使用当前密钥测试 GitHub SSH 连接…",
        "test_connection_hint": "使用已有密钥测试 GitHub SSH 连接；成功后自动补齐 Sourcetree 密钥识别配置。不重新生成密钥、不重写 SSH 连接配置、不向 GitHub 登记公钥。",
        "result": "执行结果",
        "ready": "就绪，请确认邮箱和算法后生成。",
        "busy": "正在配置，请稍候…",
        "invalid_email": "邮箱格式无效，请输入有效的绑定邮箱。",
        "missing_tool": "缺少必需工具：{tool}。请安装并确认可用后重试。",
        "generated": "已生成个人密钥：{path}",
        "ssh_readme_created": "已创建 SSH 目录说明：{path}",
        "ssh_readme_skipped": "SSH 目录 README.md 已存在，本次跳过生成：{path}",
        "ssh_readme_failed": "无法生成 SSH 目录 README.md，本次密钥配置继续；可稍后检查目录权限。诊断：{detail}",
        "public_restored": "已读取现有公钥：{path}。可直接复制；GitHub 认证状态尚未测试，请点击“测试 SSH 连接”确认。",
        "public_restore_failed": "无法恢复现有公钥显示，请检查密钥文件的格式与读取权限；文件未作修改。",
        "reused": "已复用匹配邮箱和算法的密钥：{path}",
        "config_saved": "SSH 配置已指向本次密钥；其它账户配置已保留。",
        "config_backup": "原 SSH 配置已备份：{path}",
        "agent_loaded": "本次密钥已加载到 ssh-agent。",
        "agent_unavailable": "ssh-agent 暂不可用；SSH 仍可通过 IdentityFile 使用私钥。",
        "github_cli_missing": "未检测到 GitHub CLI（gh），公钥尚未自动登记。请安装 gh，或打开 GitHub 公钥网页手动添加。",
        "github_not_logged_in": "GitHub CLI（gh）已安装，但尚未登录 github.com。请运行 gh auth login --hostname github.com，或打开 GitHub 公钥网页手动添加公钥。",
        "github_auth_invalid": "GitHub CLI（gh）已安装，但当前登录凭据被 GitHub 拒绝（HTTP 401）。请重新授权，或打开 GitHub 公钥网页手动添加公钥。",
        "github_auth_forbidden": "GitHub CLI（gh）已安装，但 GitHub 拒绝了授权检查（HTTP 403）。请检查权限或访问限制，或打开 GitHub 公钥网页手动添加公钥。",
        "github_auth_network": "GitHub CLI（gh）已安装，但网络连接异常，暂时无法验证登录状态；这不代表凭据失效。请在网络恢复后重试，或打开 GitHub 公钥网页手动添加公钥。",
        "github_auth_timeout": "GitHub CLI（gh）已安装，但登录状态检查超时。请检查网络后重试，或打开 GitHub 公钥网页手动添加公钥。",
        "github_auth_check_failed": "GitHub CLI（gh）已安装，但无法确定登录状态。诊断：{detail}。请检查 gh 版本和运行环境后重试，或打开 GitHub 公钥网页手动添加公钥。",
        "github_email_mismatch": "已授权 GitHub 账户的已验证邮箱不匹配，未向该账户上传公钥。",
        "github_email_unavailable": "无法核验 GitHub 绑定邮箱，未自动上传公钥。请在官方网页登记。",
        "github_registered": "公钥已登记到 GitHub 账户：{account}",
        "github_register_failed": "GitHub 公钥登记未完成：{detail}",
        "host_keys_ready": "GitHub 官方主机公钥已就绪。",
        "host_keys_failed": "无法准备 GitHub 官方主机公钥：{detail}",
        "auth_success": "本次密钥已通过 GitHub SSH 认证，账户：{account}",
        "auth_failed": "本次密钥尚未通过 GitHub SSH 认证：{detail}",
        "copied": "公钥已复制到剪贴板。",
        "local_complete": "本机配置已完成；GitHub 登记或认证仍需补齐。添加或核对公钥后，请点击“测试 SSH 连接”；认证成功后会自动补齐 Sourcetree 密钥识别配置。",
        "complete": "本机配置和 GitHub SSH 认证已完成。",
        "failed": "配置中止：{detail}",
        "log_path": "日志：{path}",
        "key_path": "私钥：{path}",
        "public_key_path": "公钥：{path}",
        "busy_close": "正在执行配置，请等待完成后退出。",
        "open_failed": "无法打开目标：{detail}",
        "unsupported_algorithm": '不支持所选算法。',
        "ssh_directory_link": 'SSH 目录是符号链接，未自动修改。',
        "ssh_config_link": 'SSH 配置是符号链接，未自动修改。',
        "config_incomplete": 'SSH 托管配置块不完整，原配置已保留。',
        "config_invalid": 'SSH 托管配置块格式无效，原配置已保留。',
        "no_key_filename": '没有可用的个人密钥文件名。',
        "known_hosts_link": 'known_hosts 是符号链接，未自动写入。',
        "host_metadata_invalid": 'GitHub 官方主机密钥数据格式无效。',
        "font_missing": '缺少藏文字体，请安装系统支持的藏文字体：Kailasa / Microsoft Himalaya / Noto Serif Tibetan。',
    },
    "zh_TW": {
        "title": "Jobs GitHub SSH 設定輔助工具",
        "subtitle": "填寫綁定信箱後自動設定。新金鑰使用空密碼，現有金鑰不覆寫；遠端登記需要 GitHub 授權。",
        "email": "綁定信箱",
        "email_placeholder": "輸入綁定信箱（預設值可編輯）",
        "algorithm": "金鑰演算法",
        "language": "語言",
        "theme": "主題",
        "system": "跟隨系統",
        "light": "白天",
        "dark": "黑夜",
        "generate": "產生並設定",
        "regenerate": "重新產生設定",
        "regenerate_title": "確認重新產生設定",
        "regenerate_prompt": "已存在個人 SSH 金鑰。確定要依目前信箱與演算法重新產生設定嗎？",
        "regenerate_details": "信箱：{email}\n演算法：{algorithm}\n\n符合的金鑰會重複使用。信箱不一致時，可同步註解或產生新金鑰。SSH 設定會在修改前備份，現有 README.md 保持不變。",
        "email_conflict": "個人 SSH 金鑰的信箱不一致",
        "email_conflict_details": "金鑰：{name}\n指紋：{fingerprint}\n公鑰註解：{public}\n私鑰註解：{private}\nssh-agent：{agent}\n目標信箱：{email}\n\n同步只會更新註解，指紋保持不變。重新產生金鑰時會保留原金鑰，並使用新檔案。",
        "sync_email": "同步更新信箱",
        "new_key": "重新產生金鑰（保留原金鑰）",
        "email_synced": "已確認金鑰指紋未變，信箱註解已同步。",
        "email_sync_failed": "信箱同步未完成，操作已停止，未產生新金鑰。{detail}",
        "email_recovery_failed": "無法完成還原，請保留並檢查備份資料夾 {path}。",
        "cancel": "取消",
        "open_folder": '開啟目前系統金鑰資料夾',
        "open_github": '開啟 GitHub 公鑰網頁',
        "test_connection": "測試 SSH 連線",
        "testing_connection": "正在使用目前的金鑰測試 GitHub SSH 連線…",
        "test_connection_hint": "使用現有金鑰測試 GitHub SSH 連線；成功後自動補齊 Sourcetree 金鑰識別設定。不重新產生金鑰、不重寫 SSH 連線設定、不向 GitHub 登記公鑰。",
        "result": "執行結果",
        "ready": "準備就緒，請確認信箱與演算法後產生。",
        "busy": "正在設定，請稍候…",
        "invalid_email": "信箱格式無效，請輸入有效的綁定信箱。",
        "missing_tool": "缺少必要工具：{tool}。請安裝並確認可用後重試。",
        "generated": "已產生個人金鑰：{path}",
        "ssh_readme_created": "已建立 SSH 目錄說明：{path}",
        "ssh_readme_skipped": "SSH 目錄 README.md 已存在，本次略過建立：{path}",
        "ssh_readme_failed": "無法建立 SSH 目錄 README.md，本次金鑰設定繼續；可稍後檢查目錄權限。診斷：{detail}",
        "public_restored": "已讀取現有公鑰：{path}。可直接複製；尚未測試 GitHub 驗證狀態，請按「測試 SSH 連線」確認。",
        "public_restore_failed": "無法恢復顯示現有公鑰，請檢查金鑰檔案的格式與讀取權限；檔案未作修改。",
        "reused": "已重用符合信箱與演算法的金鑰：{path}",
        "config_saved": "SSH 設定已指向本次金鑰；其他帳戶設定已保留。",
        "config_backup": "原 SSH 設定已備份：{path}",
        "agent_loaded": "本次金鑰已載入 ssh-agent。",
        "agent_unavailable": "ssh-agent 暫時無法使用；SSH 仍可透過 IdentityFile 使用私鑰。",
        "github_cli_missing": "未偵測到 GitHub CLI（gh），公鑰尚未自動登記。請安裝 gh，或開啟 GitHub 公鑰網頁手動新增。",
        "github_not_logged_in": "GitHub CLI（gh）已安裝，但尚未登入 github.com。請執行 gh auth login --hostname github.com，或開啟 GitHub 公鑰網頁手動新增公鑰。",
        "github_auth_invalid": "GitHub CLI（gh）已安裝，但目前的登入憑證遭 GitHub 拒絕（HTTP 401）。請重新授權，或開啟 GitHub 公鑰網頁手動新增公鑰。",
        "github_auth_forbidden": "GitHub CLI（gh）已安裝，但 GitHub 拒絕了授權檢查（HTTP 403）。請檢查權限或存取限制，或開啟 GitHub 公鑰網頁手動新增公鑰。",
        "github_auth_network": "GitHub CLI（gh）已安裝，但網路連線異常，暫時無法驗證登入狀態；這不代表憑證失效。請在網路恢復後重試，或開啟 GitHub 公鑰網頁手動新增公鑰。",
        "github_auth_timeout": "GitHub CLI（gh）已安裝，但登入狀態檢查逾時。請檢查網路後重試，或開啟 GitHub 公鑰網頁手動新增公鑰。",
        "github_auth_check_failed": "GitHub CLI（gh）已安裝，但無法確定登入狀態。診斷：{detail}。請檢查 gh 版本和執行環境後重試，或開啟 GitHub 公鑰網頁手動新增公鑰。",
        "github_email_mismatch": "已授權 GitHub 帳戶的已驗證信箱不符，未向該帳戶上傳公鑰。",
        "github_email_unavailable": "無法核對 GitHub 綁定信箱，未自動上傳公鑰。請在官方網頁登記。",
        "github_registered": "公鑰已登記至 GitHub 帳戶：{account}",
        "github_register_failed": "GitHub 公鑰登記尚未完成：{detail}",
        "host_keys_ready": "GitHub 官方主機公鑰已準備就緒。",
        "host_keys_failed": "無法準備 GitHub 官方主機公鑰：{detail}",
        "auth_success": "本次金鑰已通過 GitHub SSH 驗證，帳戶：{account}",
        "auth_failed": "本次金鑰尚未通過 GitHub SSH 驗證：{detail}",
        "copied": "公鑰已複製到剪貼簿。",
        "local_complete": "本機設定已完成；GitHub 登記或驗證仍需補齊。新增或核對公鑰後，請按「測試 SSH 連線」；驗證成功後會自動補齊 Sourcetree 金鑰識別設定。",
        "complete": "本機設定與 GitHub SSH 驗證已完成。",
        "failed": "設定中止：{detail}",
        "log_path": "記錄檔：{path}",
        "key_path": "私鑰：{path}",
        "public_key_path": "公鑰：{path}",
        "busy_close": "正在執行設定，請等待完成後結束。",
        "open_failed": "無法開啟目標：{detail}",
        "unsupported_algorithm": '不支援所選演算法。',
        "ssh_directory_link": 'SSH 目錄是符號連結，未自動修改。',
        "ssh_config_link": 'SSH 設定是符號連結，未自動修改。',
        "config_incomplete": 'SSH 受管設定區塊不完整，原設定已保留。',
        "config_invalid": 'SSH 受管設定區塊格式無效，原設定已保留。',
        "no_key_filename": '沒有可用的個人金鑰檔名。',
        "known_hosts_link": 'known_hosts 是符號連結，未自動寫入。',
        "host_metadata_invalid": 'GitHub 官方主機金鑰資料格式無效。',
        "font_missing": '缺少藏文字型，請安裝系統支援的藏文字型：Kailasa / Microsoft Himalaya / Noto Serif Tibetan。',
    },
    "bo": {
        "title": "Jobs GitHub SSH སྒྲིག་འགོད་རོགས་རམ་ལག་ཆ།",
        "subtitle": "སྦྲེལ་ཡོད་པའི་གློག་འཕྲིན་ཁ་བྱང་བཀོད་རྗེས་རང་འགུལ་གྱིས་སྒྲིག་བཀོད་བྱེད། ལྡེ་མིག་གསར་པར་གསང་ཚིག་མེད། ཡོད་ཟིན་པའི་ལྡེ་མིག་མི་བརྗེ། རྒྱང་རིང་ཐོ་འགོད་ལ GitHub དབང་སྤྲོད་དགོས།",
        "email": "སྦྲེལ་ཡོད་གློག་འཕྲིན",
        "email_placeholder": "སྦྲེལ་ཡོད་གློག་འཕྲིན་ཁ་བྱང་འཇུག（སྔོན་སྒྲིག་བཟོ་བཅོས་ཆོག）",
        "algorithm": "ལྡེ་མིག་རྩིས་ཐབས",
        "language": "སྐད་ཡིག",
        "theme": "མདོག་ཉམས",
        "system": "མ་ལག་ལྟར",
        "light": "ཉིན་མོ",
        "dark": "མཚན་མོ",
        "generate": "བཟོ་ཞིང་སྒྲིག་བཀོད",
        "regenerate": "སྒྲིག་བཀོད་བསྐྱར་བཟོ།",
        "regenerate_title": "སྒྲིག་བཀོད་བསྐྱར་བཟོ་གཏན་འཁེལ།",
        "regenerate_prompt": "སྒེར་གྱི SSH ལྡེ་མིག་ཡོད་ཟིན། ད་ལྟའི་གློག་འཕྲིན་ཁ་བྱང་དང་རྩིས་ཐབས་ལྟར་སྒྲིག་བཀོད་བསྐྱར་བཟོ་བྱེད་པར་གཏན་འཁེལ་བྱེད་དམ།",
        "regenerate_details": "གློག་འཕྲིན་ཁ་བྱང་། {email}\nརྩིས་ཐབས། {algorithm}\n\nམཐུན་པའི་ལྡེ་མིག་བསྐྱར་སྤྱོད་བྱེད། གློག་འཕྲིན་ཁ་བྱང་མ་མཐུན་ན་མཆན་གཅིག་མཐུན་བཟོ་བའམ་ལྡེ་མིག་གསར་པ་བཟོ་ཆོག SSH སྒྲིག་བཀོད་མ་བཅོས་གོང་ལ་འདྲ་བཤུས་ཉར་ཚགས་བྱེད། ཡོད་ཟིན་པའི README.md ལ་བཟོ་བཅོས་མི་བྱེད།",
        "email_conflict": "སྒེར་གྱི SSH ལྡེ་མིག་གི་གློག་འཕྲིན་ཁ་བྱང་མི་མཐུན།",
        "email_conflict_details": "ལྡེ་མིག་གི་མིང་། {name}\nམཛུབ་རིས། {fingerprint}\nསྤྱི་ལྡེའི་མཆན། {public}\nསྒེར་ལྡེའི་མཆན། {private}\nssh-agent: {agent}\nདམིགས་པའི་གློག་འཕྲིན་ཁ་བྱང་། {email}\n\nགཅིག་མཐུན་བཟོ་སྐབས་མཆན་ཁོ་ན་བརྗེ་ཞིང་མཛུབ་རིས་མི་འགྱུར། ལྡེ་མིག་གསར་པ་བཟོ་སྐབས་ལྡེ་མིག་རྙིང་པ་ཉར་ཞིང་ཡིག་ཆ་གསར་པ་སྤྱོད།",
        "sync_email": "གློག་འཕྲིན་ཁ་བྱང་གཅིག་མཐུན་བཟོ།",
        "new_key": "ལྡེ་མིག་གསར་བཟོ། ༼རྙིང་པ་ཉར།༽",
        "email_synced": "ལྡེ་མིག་གི་མཛུབ་རིས་མ་འགྱུར་བ་བདེན་དཔང་བྱས་ཤིང་གློག་འཕྲིན་ཁ་བྱང་གི་མཆན་གཅིག་མཐུན་བཟོས་ཟིན།",
        "email_sync_failed": "གློག་འཕྲིན་ཁ་བྱང་གཅིག་མཐུན་བཟོ་མ་ཐུབ་པས་མཚམས་བཞག ལྡེ་མིག་གསར་པ་བཟོས་མེད། {detail}",
        "email_recovery_failed": "སླར་གསོ་མཇུག་སྒྲིལ་མ་ཐུབ། གྲབས་ཉར་ཡིག་སྣོད་ {path} ཉར་ནས་ཞིབ་བཤེར་གནང་རོགས།",
        "cancel": "མེད་པར་བཟོ།",
        "open_folder": 'ད་ལྟའི་མ་ལག་གི་ལྡེ་མིག་ཡིག་སྣོད་ཁ་ཕྱེ',
        "open_github": 'GitHub སྤྱི་ལྡེའི་དྲ་ངོས་ཁ་ཕྱེ',
        "test_connection": "SSH འབྲེལ་མཐུད་ཚོད་ལྟ།",
        "testing_connection": "ད་ལྟའི་ལྡེ་མིག་སྤྱད་ནས GitHub SSH འབྲེལ་མཐུད་ཚོད་ལྟ་བྱེད་བཞིན་ཡོད…",
        "test_connection_hint": "ཡོད་ཟིན་པའི་ལྡེ་མིག་སྤྱད་ནས GitHub SSH འབྲེལ་མཐུད་ཚོད་ལྟ་བྱེད། ལེགས་འགྲུབ་བྱུང་རྗེས Sourcetree གི་ལྡེ་མིག་ངོས་འཛིན་སྒྲིག་བཀོད་རང་འགུལ་གྱིས་ཁ་གསབ་བྱེད། ལྡེ་མིག་བསྐྱར་བཟོ་དང SSH འབྲེལ་མཐུད་སྒྲིག་བཀོད་བསྐྱར་འབྲི་མི་བྱེད། GitHub ནང་སྤྱི་ལྡེ་ཐོ་འགོད་མི་བྱེད།",
        "result": "ལག་བསྟར་འབྲས་བུ",
        "ready": "གྲ་སྒྲིག་ཟིན། གློག་འཕྲིན་དང་རྩིས་ཐབས་གཏན་འཁེལ་རྗེས་ལྡེ་མིག་བཟོ།",
        "busy": "སྒྲིག་བཀོད་བྱེད་བཞིན་ཡོད། ཅུང་ཙམ་སྒུག…",
        "invalid_email": "གློག་འཕྲིན་ཁ་བྱང་གི་རྣམ་གཞག་ནོར་འདུག ནུས་ལྡན་གྱི་ཁ་བྱང་འཇུག",
        "missing_tool": "དགོས་ངེས་ལག་ཆ་མེད། {tool} སྒྲིག་འཇུག་དང་ནུས་པ་གཏན་འཁེལ་རྗེས་ཡང་བསྐྱར་ཚོད་ལྟ་བྱོས།",
        "generated": "སྒེར་གྱི་ལྡེ་མིག་བཟོས་ཟིན། {path}",
        "ssh_readme_created": "SSH དཀར་ཆག་གི་གསལ་བཤད་བཟོས་ཟིན། {path}",
        "ssh_readme_skipped": "SSH དཀར་ཆག་ནང README.md ཡོད་ཟིན་པས་ཐེངས་འདིར་བཟོ་བ་མི་བྱེད། {path}",
        "ssh_readme_failed": "SSH དཀར་ཆག་ནང README.md བཟོ་མ་ཐུབ། ཐེངས་འདིའི་ལྡེ་མིག་སྒྲིག་བཀོད་མུ་མཐུད་བྱེད། རྗེས་སུ་དཀར་ཆག་གི་དབང་ཆ་ཞིབ་བཤེར་བྱོས། བརྟག་དཔྱད། {detail}",
        "public_restored": "ཡོད་ཟིན་པའི་སྤྱི་ལྡེ་བཀླགས་ཟིན། {path} ། ཐད་ཀར་འདྲ་བཤུ་བྱེད་ཆོག །GitHub ར་སྤྲོད་གནས་སྟངས་ད་དུང་ཚོད་ལྟ་མ་བྱས་པས་«SSH འབྲེལ་མཐུད་ཚོད་ལྟ།» མནན་ནས་གཏན་འཁེལ་བྱོས།",
        "public_restore_failed": "ཡོད་ཟིན་པའི་སྤྱི་ལྡེ་སླར་སྟོན་མི་ཐུབ། ལྡེ་མིག་ཡིག་ཆའི་རྣམ་གཞག་དང་ཀློག་དབང་ཞིབ་བཤེར་བྱོས། ཡིག་ཆ་ལ་བཟོ་བཅོས་བྱས་མེད།",
        "reused": "གློག་འཕྲིན་དང་རྩིས་ཐབས་མཐུན་པའི་ལྡེ་མིག་བསྐྱར་སྤྱད་ཟིན། {path}",
        "config_saved": "SSH སྒྲིག་བཀོད་ད་ཐེངས་ཀྱི་ལྡེ་མིག་ལ་སྦྲེལ་ཟིན། རྩིས་ཐོ་གཞན་གྱི་སྒྲིག་བཀོད་ཉར་ཡོད།",
        "config_backup": "སྔར་གྱི SSH སྒྲིག་བཀོད་གྲབས་ཉར་བྱས་ཟིན། {path}",
        "agent_loaded": "ད་ཐེངས་ཀྱི་ལྡེ་མིག ssh-agent ནང་བླུགས་ཟིན།",
        "agent_unavailable": "ssh-agent གནས་སྐབས་སྤྱོད་མི་ཐུབ། SSH ཡིས IdentityFile བརྒྱུད་སྒེར་ལྡེ་སྤྱོད་ཐུབ།",
        "github_cli_missing": "GitHub CLI（gh）མ་རྙེད་པས་སྤྱི་ལྡེ་རང་འགུལ་ཐོ་འགོད་མ་བྱས། gh སྒྲིག་འཇུག་བྱོས། ཡང་ན GitHub སྤྱི་ལྡེའི་དྲ་ངོས་ཁ་ཕྱེ་ནས་ལག་ཐོག་ཁ་སྣོན་བྱོས།",
        "github_not_logged_in": "GitHub CLI（gh）སྒྲིག་འཇུག་བྱས་ཟིན་ཡང github.com ལ་ནང་འཛུལ་མ་བྱས། gh auth login --hostname github.com འཁོར་སྐྱོད་བྱོས། ཡང་ན GitHub སྤྱི་ལྡེའི་དྲ་ངོས་སུ་ལག་ཐོག་ཁ་སྣོན་བྱོས།",
        "github_auth_invalid": "GitHub CLI（gh）སྒྲིག་འཇུག་བྱས་ཟིན་ཡང GitHub གིས་ད་ལྟའི་ནང་འཛུལ་ར་སྤྲོད་ཡིག་ཆ་ངོས་ལེན་མ་བྱས（HTTP 401）། ཡང་བསྐྱར་དབང་སྤྲོད་བྱོས། ཡང་ན GitHub སྤྱི་ལྡེའི་དྲ་ངོས་སུ་ལག་ཐོག་ཁ་སྣོན་བྱོས།",
        "github_auth_forbidden": "GitHub CLI（gh）སྒྲིག་འཇུག་བྱས་ཟིན་ཡང GitHub གིས་དབང་སྤྲོད་ཞིབ་བཤེར་ངོས་ལེན་མ་བྱས（HTTP 403）། དབང་ཆ་དང་འཛུལ་སྤྱོད་ཚད་བཀག་ཞིབ་བཤེར་བྱོས། ཡང་ན GitHub སྤྱི་ལྡེའི་དྲ་ངོས་སུ་ལག་ཐོག་ཁ་སྣོན་བྱོས།",
        "github_auth_network": "GitHub CLI（gh）སྒྲིག་འཇུག་བྱས་ཟིན་ཡང་དྲ་སྦྲེལ་ལ་སྐྱོན་ཡོད་པས་ད་ལྟ་ནང་འཛུལ་གནས་སྟངས་ར་སྤྲོད་མི་ཐུབ། འདིས་ར་སྤྲོད་ཡིག་ཆ་ནུས་མེད་ཡིན་པ་མི་མཚོན། དྲ་སྦྲེལ་སླར་གསོ་བྱས་རྗེས་ཡང་བསྐྱར་ཚོད་ལྟ་བྱོས། ཡང་ན GitHub སྤྱི་ལྡེའི་དྲ་ངོས་སུ་ལག་ཐོག་ཁ་སྣོན་བྱོས།",
        "github_auth_timeout": "GitHub CLI（gh）སྒྲིག་འཇུག་བྱས་ཟིན་ཡང་ནང་འཛུལ་གནས་སྟངས་ཞིབ་བཤེར་གྱི་དུས་ཚོད་ཡོལ་སོང་། དྲ་སྦྲེལ་ཞིབ་བཤེར་བྱས་རྗེས་ཡང་བསྐྱར་ཚོད་ལྟ་བྱོས། ཡང་ན GitHub སྤྱི་ལྡེའི་དྲ་ངོས་སུ་ལག་ཐོག་ཁ་སྣོན་བྱོས།",
        "github_auth_check_failed": "GitHub CLI（gh）སྒྲིག་འཇུག་བྱས་ཟིན་ཡང་ནང་འཛུལ་གནས་སྟངས་གཏན་འཁེལ་མི་ཐུབ། བརྟག་དཔྱད། {detail} ། gh ཐོན་རིམ་དང་འཁོར་སྐྱོད་ཁོར་ཡུག་ཞིབ་བཤེར་བྱས་རྗེས་ཡང་བསྐྱར་ཚོད་ལྟ་བྱོས། ཡང་ན GitHub སྤྱི་ལྡེའི་དྲ་ངོས་སུ་ལག་ཐོག་ཁ་སྣོན་བྱོས།",
        "github_email_mismatch": "དབང་སྤྲད་པའི GitHub རྩིས་ཐོའི་ར་སྤྲོད་ཟིན་པའི་གློག་འཕྲིན་མི་མཐུན་པས་སྤྱི་ལྡེ་ཡར་སྤྲོད་མ་བྱས།",
        "github_email_unavailable": "GitHub གློག་འཕྲིན་ཁ་བྱང་ར་སྤྲོད་མ་ཐུབ་པས་སྤྱི་ལྡེ་རང་འགུལ་ཡར་སྤྲོད་མ་བྱས། གཞུང་ཕྱོགས་དྲ་ངོས་སུ་ཐོ་འགོད་བྱོས།",
        "github_registered": "སྤྱི་ལྡེ GitHub རྩིས་ཐོར་ཐོ་འགོད་བྱས་ཟིན། {account}",
        "github_register_failed": "GitHub སྤྱི་ལྡེའི་ཐོ་འགོད་མ་ཚར། {detail}",
        "host_keys_ready": "GitHub གཞུང་ཕྱོགས་ཀྱི་གཙོ་འཁོར་སྤྱི་ལྡེ་གྲ་སྒྲིག་ཟིན།",
        "host_keys_failed": "GitHub གཞུང་ཕྱོགས་གཙོ་འཁོར་སྤྱི་ལྡེ་གྲ་སྒྲིག་མ་ཐུབ། {detail}",
        "auth_success": "ད་ཐེངས་ཀྱི་ལྡེ་མིག GitHub SSH ར་སྤྲོད་ལས་རྒྱལ་ཟིན། རྩིས་ཐོ། {account}",
        "auth_failed": "ད་ཐེངས་ཀྱི་ལྡེ་མིག GitHub SSH ར་སྤྲོད་ལས་ད་དུང་རྒྱལ་མེད། {detail}",
        "copied": "སྤྱི་ལྡེ་འདྲ་བཤུས་པང་ལ་བཤུས་ཟིན།",
        "local_complete": "རང་འཕྲུལ་སྒྲིག་བཀོད་ཚར་ཟིན། GitHub ཐོ་འགོད་དམ་ར་སྤྲོད་ད་དུང་བྱེད་དགོས། སྤྱི་ལྡེ་ཁ་སྣོན་ནམ་ཞིབ་བཤེར་བྱས་རྗེས་«SSH འབྲེལ་མཐུད་ཚོད་ལྟ།» མནན་རོགས། ར་སྤྲོད་ལེགས་འགྲུབ་བྱུང་རྗེས Sourcetree གི་ལྡེ་མིག་ངོས་འཛིན་སྒྲིག་བཀོད་རང་འགུལ་གྱིས་ཁ་གསབ་བྱེད།",
        "complete": "རང་འཕྲུལ་སྒྲིག་བཀོད་དང GitHub SSH ར་སྤྲོད་ཚར་ཟིན།",
        "failed": "སྒྲིག་བཀོད་མཚམས་བཞག {detail}",
        "log_path": "ཟིན་ཐོ། {path}",
        "key_path": "སྒེར་ལྡེ། {path}",
        "public_key_path": "སྤྱི་ལྡེ། {path}",
        "busy_close": "སྒྲིག་བཀོད་བྱེད་བཞིན་ཡོད། ཚར་རྗེས་ཕྱིར་ཐོན་བྱོས།",
        "open_failed": "དམིགས་ཡུལ་ཁ་ཕྱེ་མ་ཐུབ། {detail}",
        "unsupported_algorithm": 'བདམས་པའི་རྩིས་ཐབས་ལ་རྒྱབ་སྐྱོར་མེད།',
        "ssh_directory_link": 'SSH ཡིག་སྣོད་ནི་མཚོན་རྟགས་སྦྲེལ་མཐུད་ཡིན་པས་རང་འགུལ་བཟོ་བཅོས་མ་བྱས།',
        "ssh_config_link": 'SSH སྒྲིག་བཀོད་ནི་མཚོན་རྟགས་སྦྲེལ་མཐུད་ཡིན་པས་རང་འགུལ་བཟོ་བཅོས་མ་བྱས།',
        "config_incomplete": 'SSH དོ་དམ་སྒྲིག་བཀོད་ཆ་ཚང་མི་འདུག སྔར་གྱི་སྒྲིག་བཀོད་ཉར་ཡོད།',
        "config_invalid": 'SSH དོ་དམ་སྒྲིག་བཀོད་ཀྱི་རྣམ་གཞག་ནོར་འདུག སྔར་གྱི་སྒྲིག་བཀོད་ཉར་ཡོད།',
        "no_key_filename": 'སྒེར་གྱི་ལྡེ་མིག་ཡིག་ཆའི་མིང་སྤྱོད་རུང་བ་མེད།',
        "known_hosts_link": 'known_hosts ནི་མཚོན་རྟགས་སྦྲེལ་མཐུད་ཡིན་པས་རང་འགུལ་འབྲི་བ་མ་བྱས།',
        "host_metadata_invalid": 'GitHub གཞུང་ཕྱོགས་གཙོ་འཁོར་ལྡེ་མིག་གཞི་གྲངས་ཀྱི་རྣམ་གཞག་ནོར་འདུག',
        "font_missing": 'བོད་ཡིག་གི་ཡིག་གཟུགས་མེད། མ་ལག་གིས་རྒྱབ་སྐྱོར་བྱེད་པའི་ཡིག་གཟུགས་སྒྲིག་འཇུག་བྱོས། Kailasa / Microsoft Himalaya / Noto Serif Tibetan',
    },
    "en": {
        "title": "Jobs GitHub SSH Setup Assistant",
        "subtitle": "Enter your linked email to configure SSH automatically. New keys have no passphrase; existing keys are preserved. GitHub authorization is required to register a public key.",
        "email": "Linked email",
        "email_placeholder": "Enter your linked email (the default is editable)",
        "algorithm": "Key algorithm",
        "language": "Language",
        "theme": "Theme",
        "system": "Follow system",
        "light": "Light",
        "dark": "Dark",
        "generate": "Generate and configure",
        "regenerate": "Regenerate configuration",
        "regenerate_title": "Confirm configuration regeneration",
        "regenerate_prompt": "A personal SSH key already exists. Regenerate the configuration using the current email and algorithm?",
        "regenerate_details": "Email: {email}\nAlgorithm: {algorithm}\n\nMatching keys will be reused. If the email differs, you can sync the comments or generate a new key. The SSH configuration is backed up before changes. Any existing README.md is preserved.",
        "email_conflict": "Email mismatch for personal SSH key",
        "email_conflict_details": "Key: {name}\nFingerprint: {fingerprint}\nPublic key comment: {public}\nPrivate key comment: {private}\nssh-agent: {agent}\nTarget email: {email}\n\nSync updates only the comments and keeps the fingerprint unchanged. Generating a new key keeps the original and uses a new file.",
        "sync_email": "Sync email",
        "new_key": "Generate new key (keep original)",
        "email_synced": "Email comments synced. The key fingerprint was verified to be unchanged.",
        "email_sync_failed": "Email sync did not finish. The operation stopped without generating a new key. {detail}",
        "email_recovery_failed": "Recovery did not finish. Keep and check the backup folder at {path}.",
        "cancel": "Cancel",
        "open_folder": 'Open current system key folder',
        "open_github": 'Open GitHub public key page',
        "test_connection": "Test SSH connection",
        "testing_connection": "Testing GitHub SSH connection with the current key…",
        "test_connection_hint": "Tests the GitHub SSH connection with the existing key, then automatically completes Sourcetree key detection setup on success. Does not regenerate keys, rewrite SSH connection settings, or register public keys on GitHub.",
        "result": "Results",
        "ready": "Ready. Check your email and algorithm, then generate.",
        "busy": "Configuring, please wait…",
        "invalid_email": "Invalid email format. Enter a valid linked email address.",
        "missing_tool": "Required tool missing: {tool}. Install it and verify that it works, then retry.",
        "generated": "Personal key generated: {path}",
        "ssh_readme_created": "Created SSH directory documentation: {path}",
        "ssh_readme_skipped": "README.md already exists in the SSH directory; creation skipped: {path}",
        "ssh_readme_failed": "Could not create README.md in the SSH directory. Key setup will continue; check the directory permissions later. Diagnostic: {detail}",
        "public_restored": "Loaded existing public key: {path}. You can copy it now. GitHub authentication has not been tested; click “Test SSH connection” to confirm.",
        "public_restore_failed": "Could not restore the existing public key display. Check the key file format and read permissions; no files were modified.",
        "reused": "Reused a key matching the email and algorithm: {path}",
        "config_saved": "SSH now points to this key. Other account settings were preserved.",
        "config_backup": "Original SSH configuration backed up: {path}",
        "agent_loaded": "This key was loaded into ssh-agent.",
        "agent_unavailable": "ssh-agent is unavailable. SSH can still use the private key through IdentityFile.",
        "github_cli_missing": "GitHub CLI (gh) was not found, so the public key was not registered automatically. Install gh or add the key on the GitHub SSH key page.",
        "github_not_logged_in": "GitHub CLI (gh) is installed, but you are not signed in to github.com. Run gh auth login --hostname github.com or add the public key on the GitHub SSH key page.",
        "github_auth_invalid": "GitHub CLI (gh) is installed, but GitHub rejected the current login credentials (HTTP 401). Authorize again or add the public key on the GitHub SSH key page.",
        "github_auth_forbidden": "GitHub CLI (gh) is installed, but GitHub refused the authorization check (HTTP 403). Check permissions or access restrictions, or add the public key on the GitHub SSH key page.",
        "github_auth_network": "GitHub CLI (gh) is installed, but a network connection error prevented checking the login state. This does not mean the credentials are invalid. Retry when the connection is restored or add the public key on the GitHub SSH key page.",
        "github_auth_timeout": "GitHub CLI (gh) is installed, but the login state check timed out. Check the network and retry, or add the public key on the GitHub SSH key page.",
        "github_auth_check_failed": "GitHub CLI (gh) is installed, but the login state could not be determined. Diagnostic: {detail}. Check the gh version and runtime environment, then retry, or add the public key on the GitHub SSH key page.",
        "github_email_mismatch": "The authorized GitHub account has no matching verified email. No public key was uploaded to that account.",
        "github_email_unavailable": "The linked GitHub email could not be verified. No public key was uploaded automatically. Register it on the official website.",
        "github_registered": "Public key registered with GitHub account: {account}",
        "github_register_failed": "GitHub public key registration is incomplete: {detail}",
        "host_keys_ready": "Official GitHub host keys are ready.",
        "host_keys_failed": "Could not prepare official GitHub host keys: {detail}",
        "auth_success": "This key passed GitHub SSH authentication. Account: {account}",
        "auth_failed": "This key has not passed GitHub SSH authentication: {detail}",
        "copied": "Public key copied to the clipboard.",
        "local_complete": "Local configuration is complete. GitHub registration or authentication still needs attention. Add or check the public key, then click “Test SSH connection”; successful authentication will automatically complete Sourcetree key detection setup.",
        "complete": "Local configuration and GitHub SSH authentication are complete.",
        "failed": "Configuration stopped: {detail}",
        "log_path": "Log: {path}",
        "key_path": "Private key: {path}",
        "public_key_path": "Public key: {path}",
        "busy_close": "Configuration is running. Wait for it to finish before quitting.",
        "open_failed": "Could not open the target: {detail}",
        "unsupported_algorithm": 'The selected algorithm is not supported.',
        "ssh_directory_link": 'The SSH directory is a symbolic link and was not modified automatically.',
        "ssh_config_link": 'The SSH configuration is a symbolic link and was not modified automatically.',
        "config_incomplete": 'The managed SSH configuration block is incomplete. The original configuration was preserved.',
        "config_invalid": 'The managed SSH configuration block is invalid. The original configuration was preserved.',
        "no_key_filename": 'No personal key filename is available.',
        "known_hosts_link": 'known_hosts is a symbolic link and was not written automatically.',
        "host_metadata_invalid": 'The official GitHub host key data has an invalid format.',
        "font_missing": 'A Tibetan font is missing. Install a system-supported Tibetan font: Kailasa / Microsoft Himalaya / Noto Serif Tibetan.',
    },
    "ja": {
        "title": "Jobs GitHub SSH 設定支援ツール",
        "subtitle": "登録メールアドレスを入力すると自動設定します。新しい鍵にはパスフレーズを設定せず、既存の鍵は上書きしません。公開鍵の登録には GitHub の認可が必要です。",
        "email": "登録メールアドレス",
        "email_placeholder": "登録メールアドレスを入力（初期値は変更可能）",
        "algorithm": "鍵のアルゴリズム",
        "language": "言語",
        "theme": "テーマ",
        "system": "システムに従う",
        "light": "ライト",
        "dark": "ダーク",
        "generate": "生成して設定",
        "regenerate": "設定を再生成",
        "regenerate_title": "設定の再生成を確認",
        "regenerate_prompt": "個人用 SSH 鍵が既に存在します。現在のメールアドレスとアルゴリズムで設定を再生成しますか？",
        "regenerate_details": "メールアドレス：{email}\nアルゴリズム：{algorithm}\n\n一致する鍵は再利用します。メールアドレスが異なる場合は、コメントを同期するか、新しい鍵を生成できます。SSH 設定は変更前にバックアップし、既存の README.md は変更しません。",
        "email_conflict": "個人用 SSH 鍵のメールアドレスが一致しません",
        "email_conflict_details": "鍵：{name}\nフィンガープリント：{fingerprint}\n公開鍵のコメント：{public}\n秘密鍵のコメント：{private}\nssh-agent：{agent}\n同期先のメールアドレス：{email}\n\n同期ではコメントのみを更新し、フィンガープリントは変わりません。鍵を再生成すると、元の鍵を残して新しいファイルを使用します。",
        "sync_email": "メールアドレスを同期",
        "new_key": "鍵を再生成（元の鍵を保持）",
        "email_synced": "鍵のフィンガープリントに変更がないことを確認し、メールアドレスのコメントを同期しました。",
        "email_sync_failed": "メールアドレスの同期が完了しなかったため、処理を停止しました。新しい鍵は生成していません。{detail}",
        "email_recovery_failed": "復元を完了できませんでした。バックアップフォルダ {path} を削除せず、内容を確認してください。",
        "cancel": "キャンセル",
        "open_folder": '現在のシステムの鍵フォルダーを開く',
        "open_github": 'GitHub 公開鍵ページを開く',
        "test_connection": "SSH 接続をテスト",
        "testing_connection": "現在の鍵で GitHub への SSH 接続をテストしています…",
        "test_connection_hint": "既存の鍵で GitHub SSH 接続をテストし、成功後に Sourcetree の鍵認識設定を自動で補完します。鍵の再生成、SSH 接続設定の書き換え、GitHub への公開鍵登録は行いません。",
        "result": "実行結果",
        "ready": "準備完了。メールアドレスとアルゴリズムを確認して生成してください。",
        "busy": "設定中です。しばらくお待ちください…",
        "invalid_email": "メールアドレスの形式が正しくありません。有効な登録メールアドレスを入力してください。",
        "missing_tool": "必要なツールがありません：{tool}。インストールして動作を確認してから再試行してください。",
        "generated": "個人用の鍵を生成しました：{path}",
        "ssh_readme_created": "SSH ディレクトリの説明ファイルを作成しました：{path}",
        "ssh_readme_skipped": "SSH ディレクトリに README.md が既に存在するため、作成をスキップしました：{path}",
        "ssh_readme_failed": "SSH ディレクトリに README.md を作成できませんでした。鍵の設定は続行します。後でディレクトリの権限を確認してください。診断：{detail}",
        "public_restored": "既存の公開鍵を読み込みました：{path}。すぐにコピーできます。GitHub 認証はまだテストしていません。「SSH 接続をテスト」をクリックして確認してください。",
        "public_restore_failed": "既存の公開鍵を再表示できませんでした。鍵ファイルの形式と読み取り権限を確認してください。ファイルは変更していません。",
        "reused": "メールアドレスとアルゴリズムが一致する鍵を再利用しました：{path}",
        "config_saved": "SSH は今回の鍵を使用するように設定されました。他のアカウント設定は保持されています。",
        "config_backup": "元の SSH 設定をバックアップしました：{path}",
        "agent_loaded": "今回の鍵を ssh-agent に追加しました。",
        "agent_unavailable": "ssh-agent を利用できません。SSH は IdentityFile を通じて秘密鍵を引き続き使用できます。",
        "github_cli_missing": "GitHub CLI（gh）が見つからないため、公開鍵は自動登録されていません。gh をインストールするか、GitHub の SSH 鍵ページで手動追加してください。",
        "github_not_logged_in": "GitHub CLI（gh）はインストール済みですが、github.com にログインしていません。gh auth login --hostname github.com を実行するか、GitHub の SSH 鍵ページで公開鍵を手動追加してください。",
        "github_auth_invalid": "GitHub CLI（gh）はインストール済みですが、現在のログイン認証情報が GitHub に拒否されました（HTTP 401）。再認可するか、GitHub の SSH 鍵ページで公開鍵を手動追加してください。",
        "github_auth_forbidden": "GitHub CLI（gh）はインストール済みですが、GitHub が認可の確認を拒否しました（HTTP 403）。権限やアクセス制限を確認するか、GitHub の SSH 鍵ページで公開鍵を手動追加してください。",
        "github_auth_network": "GitHub CLI（gh）はインストール済みですが、ネットワーク接続エラーのためログイン状態を確認できません。認証情報が無効とは限りません。接続の復旧後に再試行するか、GitHub の SSH 鍵ページで公開鍵を手動追加してください。",
        "github_auth_timeout": "GitHub CLI（gh）はインストール済みですが、ログイン状態の確認がタイムアウトしました。ネットワークを確認して再試行するか、GitHub の SSH 鍵ページで公開鍵を手動追加してください。",
        "github_auth_check_failed": "GitHub CLI（gh）はインストール済みですが、ログイン状態を判定できません。診断：{detail}。gh のバージョンと実行環境を確認して再試行するか、GitHub の SSH 鍵ページで公開鍵を手動追加してください。",
        "github_email_mismatch": "認可済み GitHub アカウントの確認済みメールアドレスが一致しないため、公開鍵をアップロードしていません。",
        "github_email_unavailable": "GitHub の登録メールアドレスを確認できないため、公開鍵を自動アップロードしていません。公式サイトで登録してください。",
        "github_registered": "GitHub アカウントに公開鍵を登録しました：{account}",
        "github_register_failed": "GitHub への公開鍵登録が完了していません：{detail}",
        "host_keys_ready": "GitHub 公式ホスト鍵の準備ができました。",
        "host_keys_failed": "GitHub 公式ホスト鍵を準備できませんでした：{detail}",
        "auth_success": "今回の鍵で GitHub の SSH 認証に成功しました。アカウント：{account}",
        "auth_failed": "今回の鍵による GitHub の SSH 認証はまだ成功していません：{detail}",
        "copied": "公開鍵をクリップボードにコピーしました。",
        "local_complete": "ローカル設定は完了しました。GitHub への登録または認証を完了してください。公開鍵を追加または確認してから「SSH 接続をテスト」をクリックしてください。認証に成功すると、Sourcetree の鍵認識設定を自動で補完します。",
        "complete": "ローカル設定と GitHub の SSH 認証が完了しました。",
        "failed": "設定を中断しました：{detail}",
        "log_path": "ログ：{path}",
        "key_path": "秘密鍵：{path}",
        "public_key_path": "公開鍵：{path}",
        "busy_close": "設定を実行中です。完了してから終了してください。",
        "open_failed": "対象を開けませんでした：{detail}",
        "unsupported_algorithm": '選択したアルゴリズムはサポートされていません。',
        "ssh_directory_link": 'SSH ディレクトリはシンボリックリンクのため、自動変更していません。',
        "ssh_config_link": 'SSH 設定はシンボリックリンクのため、自動変更していません。',
        "config_incomplete": '管理対象の SSH 設定ブロックが不完全です。元の設定は保持されています。',
        "config_invalid": '管理対象の SSH 設定ブロックの形式が無効です。元の設定は保持されています。',
        "no_key_filename": '使用できる個人用鍵のファイル名がありません。',
        "known_hosts_link": 'known_hosts はシンボリックリンクのため、自動書き込みしていません。',
        "host_metadata_invalid": 'GitHub 公式ホスト鍵データの形式が無効です。',
        "font_missing": 'チベット文字のフォントがありません。システム対応フォントをインストールしてください：Kailasa / Microsoft Himalaya / Noto Serif Tibetan。',
    },
    "fr": {
        "title": "Jobs GitHub SSH — Assistant de configuration",
        "subtitle": "Saisissez votre adresse e-mail associée pour configurer SSH automatiquement. Les nouvelles clés sont sans phrase secrète ; les clés existantes sont conservées. Une autorisation GitHub est requise pour enregistrer la clé publique.",
        "email": "Adresse e-mail associée",
        "email_placeholder": "Saisissez l’adresse e-mail associée (valeur par défaut modifiable)",
        "algorithm": "Algorithme de clé",
        "language": "Langue",
        "theme": "Thème",
        "system": "Suivre le système",
        "light": "Clair",
        "dark": "Sombre",
        "generate": "Générer et configurer",
        "regenerate": "Régénérer la configuration",
        "regenerate_title": "Confirmer la régénération de la configuration",
        "regenerate_prompt": "Une clé SSH personnelle existe déjà. Régénérer la configuration avec l’adresse e-mail et l’algorithme actuels ?",
        "regenerate_details": "E-mail : {email}\nAlgorithme : {algorithm}\n\nLes clés correspondantes seront réutilisées. Si l’adresse e-mail diffère, vous pouvez synchroniser les commentaires ou générer une nouvelle clé. La configuration SSH sera sauvegardée avant toute modification. Le fichier README.md existant sera conservé.",
        "email_conflict": "Adresse e-mail différente pour la clé SSH personnelle",
        "email_conflict_details": "Clé : {name}\nEmpreinte : {fingerprint}\nCommentaire de la clé publique : {public}\nCommentaire de la clé privée : {private}\nssh-agent : {agent}\nAdresse cible : {email}\n\nLa synchronisation met à jour les commentaires sans changer l’empreinte. La nouvelle clé sera enregistrée dans un autre fichier et la clé d’origine sera conservée.",
        "sync_email": "Synchroniser l’e-mail",
        "new_key": "Nouvelle clé (garder l’originale)",
        "email_synced": "Commentaires synchronisés avec l’adresse e-mail. La vérification confirme que l’empreinte de la clé est inchangée.",
        "email_sync_failed": "La synchronisation de l’adresse e-mail a échoué. L’opération a été arrêtée sans générer de nouvelle clé. {detail}",
        "email_recovery_failed": "La restauration a échoué. Conservez et vérifiez le dossier de sauvegarde {path}.",
        "cancel": "Annuler",
        "open_folder": 'Ouvrir le dossier des clés du système actuel',
        "open_github": 'Ouvrir la page des clés publiques GitHub',
        "test_connection": "Tester la connexion SSH",
        "testing_connection": "Test de la connexion SSH à GitHub avec la clé actuelle…",
        "test_connection_hint": "Teste la connexion SSH à GitHub avec la clé existante, puis complète automatiquement les réglages de détection de clé de Sourcetree en cas de succès. Ne régénère pas de clé, ne réécrit pas les réglages de connexion SSH et n’enregistre pas de clé publique sur GitHub.",
        "result": "Résultats",
        "ready": "Prêt. Vérifiez l’adresse e-mail et l’algorithme, puis générez la clé.",
        "busy": "Configuration en cours, veuillez patienter…",
        "invalid_email": "Format d’adresse e-mail invalide. Saisissez une adresse associée valide.",
        "missing_tool": "Outil requis manquant : {tool}. Installez-le et vérifiez son fonctionnement avant de réessayer.",
        "generated": "Clé personnelle générée : {path}",
        "ssh_readme_created": "Documentation du dossier SSH créée : {path}",
        "ssh_readme_skipped": "README.md existe déjà dans le dossier SSH ; création ignorée : {path}",
        "ssh_readme_failed": "Impossible de créer README.md dans le dossier SSH. La configuration de la clé se poursuit ; vérifiez les permissions du dossier ultérieurement. Diagnostic : {detail}",
        "public_restored": "Clé publique existante chargée : {path}. Vous pouvez la copier. L’authentification GitHub n’a pas encore été testée ; cliquez sur « Tester la connexion SSH » pour la vérifier.",
        "public_restore_failed": "Impossible de réafficher la clé publique existante. Vérifiez le format du fichier de clé et les droits de lecture ; aucun fichier n’a été modifié.",
        "reused": "Clé correspondant à l’adresse e-mail et à l’algorithme réutilisée : {path}",
        "config_saved": "SSH utilise désormais cette clé. Les paramètres des autres comptes ont été conservés.",
        "config_backup": "Configuration SSH d’origine sauvegardée : {path}",
        "agent_loaded": "Cette clé a été chargée dans ssh-agent.",
        "agent_unavailable": "ssh-agent est indisponible. SSH peut toujours utiliser la clé privée via IdentityFile.",
        "github_cli_missing": "GitHub CLI (gh) est introuvable ; la clé publique n’a pas été enregistrée automatiquement. Installez gh ou ajoutez-la manuellement sur la page des clés SSH GitHub.",
        "github_not_logged_in": "GitHub CLI (gh) est installé, mais aucune session n’est ouverte sur github.com. Exécutez gh auth login --hostname github.com ou ajoutez la clé publique sur la page des clés SSH GitHub.",
        "github_auth_invalid": "GitHub CLI (gh) est installé, mais GitHub a rejeté les identifiants actuels (HTTP 401). Autorisez de nouveau l’accès ou ajoutez la clé publique sur la page des clés SSH GitHub.",
        "github_auth_forbidden": "GitHub CLI (gh) est installé, mais GitHub a refusé la vérification de l’autorisation (HTTP 403). Vérifiez les droits ou les restrictions d’accès, ou ajoutez la clé publique sur la page des clés SSH GitHub.",
        "github_auth_network": "GitHub CLI (gh) est installé, mais une erreur réseau empêche de vérifier la connexion au compte. Cela ne signifie pas que les identifiants sont invalides. Réessayez après le rétablissement du réseau ou ajoutez la clé publique sur la page des clés SSH GitHub.",
        "github_auth_timeout": "GitHub CLI (gh) est installé, mais la vérification de la connexion au compte a expiré. Vérifiez le réseau et réessayez, ou ajoutez la clé publique sur la page des clés SSH GitHub.",
        "github_auth_check_failed": "GitHub CLI (gh) est installé, mais l’état de connexion au compte reste indéterminé. Diagnostic : {detail}. Vérifiez la version de gh et l’environnement d’exécution, puis réessayez, ou ajoutez la clé publique sur la page des clés SSH GitHub.",
        "github_email_mismatch": "Aucune adresse e-mail vérifiée du compte GitHub autorisé ne correspond. Aucune clé publique n’a été envoyée à ce compte.",
        "github_email_unavailable": "Impossible de vérifier l’adresse e-mail associée à GitHub. La clé publique n’a pas été envoyée automatiquement. Enregistrez-la sur le site officiel.",
        "github_registered": "Clé publique enregistrée pour le compte GitHub : {account}",
        "github_register_failed": "L’enregistrement de la clé publique sur GitHub est incomplet : {detail}",
        "host_keys_ready": "Les clés d’hôte officielles de GitHub sont prêtes.",
        "host_keys_failed": "Impossible de préparer les clés d’hôte officielles de GitHub : {detail}",
        "auth_success": "Authentification SSH GitHub réussie avec cette clé. Compte : {account}",
        "auth_failed": "L’authentification SSH GitHub avec cette clé n’a pas encore réussi : {detail}",
        "copied": "Clé publique copiée dans le presse-papiers.",
        "local_complete": "La configuration locale est terminée. L’enregistrement ou l’authentification GitHub reste à terminer. Ajoutez ou vérifiez la clé publique, puis cliquez sur « Tester la connexion SSH » ; une authentification réussie complétera automatiquement les réglages de détection de clé de Sourcetree.",
        "complete": "La configuration locale et l’authentification SSH GitHub sont terminées.",
        "failed": "Configuration interrompue : {detail}",
        "log_path": "Journal : {path}",
        "key_path": "Clé privée : {path}",
        "public_key_path": "Clé publique : {path}",
        "busy_close": "La configuration est en cours. Attendez qu’elle se termine avant de quitter.",
        "open_failed": "Impossible d’ouvrir la cible : {detail}",
        "unsupported_algorithm": 'L’algorithme sélectionné n’est pas pris en charge.',
        "ssh_directory_link": 'Le dossier SSH est un lien symbolique et n’a pas été modifié automatiquement.',
        "ssh_config_link": 'La configuration SSH est un lien symbolique et n’a pas été modifiée automatiquement.',
        "config_incomplete": 'Le bloc de configuration SSH géré est incomplet. La configuration d’origine a été conservée.',
        "config_invalid": 'Le format du bloc de configuration SSH géré est invalide. La configuration d’origine a été conservée.',
        "no_key_filename": 'Aucun nom de fichier n’est disponible pour la clé personnelle.',
        "known_hosts_link": 'known_hosts est un lien symbolique et n’a pas été modifié automatiquement.',
        "host_metadata_invalid": 'Le format des données officielles des clés d’hôte GitHub est invalide.',
        "font_missing": 'Une police tibétaine est manquante. Installez une police prise en charge par le système : Kailasa / Microsoft Himalaya / Noto Serif Tibetan.',
    },
    "es": {
        "title": "Jobs GitHub SSH — Asistente de configuración",
        "subtitle": "Introduce tu correo vinculado para configurar SSH automáticamente. Las claves nuevas no tienen frase de contraseña; las existentes se conservan. Se requiere autorización de GitHub para registrar la clave pública.",
        "email": "Correo vinculado",
        "email_placeholder": "Introduce el correo vinculado (puedes editar el valor predeterminado)",
        "algorithm": "Algoritmo de clave",
        "language": "Idioma",
        "theme": "Tema",
        "system": "Seguir el sistema",
        "light": "Claro",
        "dark": "Oscuro",
        "generate": "Generar y configurar",
        "regenerate": "Regenerar configuración",
        "regenerate_title": "Confirmar la regeneración de la configuración",
        "regenerate_prompt": "Ya existe una clave SSH personal. ¿Quieres regenerar la configuración con el correo y el algoritmo actuales?",
        "regenerate_details": "Correo: {email}\nAlgoritmo: {algorithm}\n\nSe reutilizarán las claves coincidentes. Si el correo no coincide, puedes sincronizar los comentarios o generar una clave nueva. Se hará una copia de seguridad de la configuración SSH antes de modificarla y se conservará cualquier README.md existente.",
        "email_conflict": "El correo de la clave SSH personal no coincide",
        "email_conflict_details": "Clave: {name}\nHuella digital: {fingerprint}\nComentario de la clave pública: {public}\nComentario de la clave privada: {private}\nssh-agent: {agent}\nCorreo de destino: {email}\n\nLa sincronización solo actualiza los comentarios y mantiene la huella digital. Al generar otra clave, se conserva la original y se usa un archivo nuevo.",
        "sync_email": "Sincronizar correo",
        "new_key": "Nueva clave (conservar original)",
        "email_synced": "Se sincronizaron los comentarios del correo y se comprobó que la huella digital de la clave no ha cambiado.",
        "email_sync_failed": "No se completó la sincronización del correo. Se detuvo la operación sin generar una clave nueva. {detail}",
        "email_recovery_failed": "No se completó la restauración. Conserva y revisa la carpeta de copia de seguridad {path}.",
        "cancel": "Cancelar",
        "open_folder": 'Abrir la carpeta de claves del sistema actual',
        "open_github": 'Abrir la página de claves públicas de GitHub',
        "test_connection": "Probar conexión SSH",
        "testing_connection": "Probando la conexión SSH con GitHub mediante la clave actual…",
        "test_connection_hint": "Prueba la conexión SSH con GitHub usando la clave existente y, si funciona, completa automáticamente la configuración de detección de claves de Sourcetree. No regenera claves, no reescribe la configuración de conexión SSH ni registra claves públicas en GitHub.",
        "result": "Resultados",
        "ready": "Listo. Revisa el correo y el algoritmo antes de generar la clave.",
        "busy": "Configurando, espera…",
        "invalid_email": "El formato del correo no es válido. Introduce una dirección vinculada válida.",
        "missing_tool": "Falta una herramienta necesaria: {tool}. Instálala y comprueba que funcione antes de reintentar.",
        "generated": "Clave personal generada: {path}",
        "ssh_readme_created": "Se creó la documentación de la carpeta SSH: {path}",
        "ssh_readme_skipped": "README.md ya existe en la carpeta SSH; se omitió su creación: {path}",
        "ssh_readme_failed": "No se pudo crear README.md en la carpeta SSH. La configuración de la clave continuará; revisa los permisos de la carpeta más tarde. Diagnóstico: {detail}",
        "public_restored": "Se cargó la clave pública existente: {path}. Ya puedes copiarla. La autenticación de GitHub aún no se ha probado; pulsa «Probar conexión SSH» para comprobarla.",
        "public_restore_failed": "No se pudo volver a mostrar la clave pública existente. Revisa el formato del archivo de clave y los permisos de lectura; no se modificó ningún archivo.",
        "reused": "Se reutilizó una clave con el mismo correo y algoritmo: {path}",
        "config_saved": "SSH utiliza ahora esta clave. Se conservaron los ajustes de las demás cuentas.",
        "config_backup": "Copia de seguridad de la configuración SSH original: {path}",
        "agent_loaded": "Esta clave se cargó en ssh-agent.",
        "agent_unavailable": "ssh-agent no está disponible. SSH aún puede usar la clave privada mediante IdentityFile.",
        "github_cli_missing": "No se encontró GitHub CLI (gh), por lo que la clave pública no se registró automáticamente. Instala gh o añádela manualmente en la página de claves SSH de GitHub.",
        "github_not_logged_in": "GitHub CLI (gh) está instalado, pero no has iniciado sesión en github.com. Ejecuta gh auth login --hostname github.com o añade la clave pública en la página de claves SSH de GitHub.",
        "github_auth_invalid": "GitHub CLI (gh) está instalado, pero GitHub rechazó las credenciales actuales (HTTP 401). Vuelve a autorizar el acceso o añade la clave pública en la página de claves SSH de GitHub.",
        "github_auth_forbidden": "GitHub CLI (gh) está instalado, pero GitHub rechazó la comprobación de autorización (HTTP 403). Revisa los permisos o las restricciones de acceso, o añade la clave pública en la página de claves SSH de GitHub.",
        "github_auth_network": "GitHub CLI (gh) está instalado, pero un error de red impide comprobar la sesión. Esto no significa que las credenciales no sean válidas. Reinténtalo cuando se restablezca la conexión o añade la clave pública en la página de claves SSH de GitHub.",
        "github_auth_timeout": "GitHub CLI (gh) está instalado, pero se agotó el tiempo de comprobación de la sesión. Revisa la red y reinténtalo, o añade la clave pública en la página de claves SSH de GitHub.",
        "github_auth_check_failed": "GitHub CLI (gh) está instalado, pero no se pudo determinar el estado de la sesión. Diagnóstico: {detail}. Revisa la versión de gh y el entorno de ejecución y reinténtalo, o añade la clave pública en la página de claves SSH de GitHub.",
        "github_email_mismatch": "El correo no coincide con ningún correo verificado de la cuenta de GitHub autorizada. No se subió la clave pública a esa cuenta.",
        "github_email_unavailable": "No se pudo verificar el correo vinculado a GitHub. La clave pública no se subió automáticamente. Regístrala en el sitio oficial.",
        "github_registered": "Clave pública registrada en la cuenta de GitHub: {account}",
        "github_register_failed": "El registro de la clave pública en GitHub está incompleto: {detail}",
        "host_keys_ready": "Las claves de host oficiales de GitHub están listas.",
        "host_keys_failed": "No se pudieron preparar las claves de host oficiales de GitHub: {detail}",
        "auth_success": "Esta clave superó la autenticación SSH de GitHub. Cuenta: {account}",
        "auth_failed": "Esta clave aún no ha superado la autenticación SSH de GitHub: {detail}",
        "copied": "Clave pública copiada al portapapeles.",
        "local_complete": "La configuración local está completa. Falta completar el registro o la autenticación de GitHub. Añade o verifica la clave pública y pulsa «Probar conexión SSH»; si la autenticación funciona, se completará automáticamente la configuración de detección de claves de Sourcetree.",
        "complete": "La configuración local y la autenticación SSH de GitHub están completas.",
        "failed": "Configuración detenida: {detail}",
        "log_path": "Registro: {path}",
        "key_path": "Clave privada: {path}",
        "public_key_path": "Clave pública: {path}",
        "busy_close": "La configuración está en curso. Espera a que termine antes de salir.",
        "open_failed": "No se pudo abrir el destino: {detail}",
        "unsupported_algorithm": 'El algoritmo seleccionado no es compatible.',
        "ssh_directory_link": 'La carpeta SSH es un enlace simbólico y no se modificó automáticamente.',
        "ssh_config_link": 'La configuración SSH es un enlace simbólico y no se modificó automáticamente.',
        "config_incomplete": 'El bloque administrado de configuración SSH está incompleto. Se conservó la configuración original.',
        "config_invalid": 'El formato del bloque administrado de configuración SSH no es válido. Se conservó la configuración original.',
        "no_key_filename": 'No hay ningún nombre de archivo disponible para la clave personal.',
        "known_hosts_link": 'known_hosts es un enlace simbólico y no se escribió automáticamente.',
        "host_metadata_invalid": 'Los datos oficiales de las claves de host de GitHub tienen un formato no válido.',
        "font_missing": 'Falta una fuente tibetana. Instala una fuente compatible con el sistema: Kailasa / Microsoft Himalaya / Noto Serif Tibetan.',
    },
    "de": {
        "title": "Jobs GitHub SSH — Konfigurationsassistent",
        "subtitle": "Geben Sie Ihre verknüpfte E-Mail-Adresse ein, um SSH automatisch einzurichten. Neue Schlüssel haben keine Passphrase; vorhandene Schlüssel bleiben erhalten. Zum Registrieren des öffentlichen Schlüssels ist eine GitHub-Autorisierung erforderlich.",
        "email": "Verknüpfte E-Mail-Adresse",
        "email_placeholder": "Verknüpfte E-Mail-Adresse eingeben (Vorgabe ist bearbeitbar)",
        "algorithm": "Schlüsselalgorithmus",
        "language": "Sprache",
        "theme": "Darstellung",
        "system": "Systemeinstellung",
        "light": "Hell",
        "dark": "Dunkel",
        "generate": "Erstellen und einrichten",
        "regenerate": "Konfiguration neu erstellen",
        "regenerate_title": "Neuerstellung der Konfiguration bestätigen",
        "regenerate_prompt": "Ein persönlicher SSH-Schlüssel ist bereits vorhanden. Konfiguration mit der aktuellen E-Mail-Adresse und dem aktuellen Algorithmus neu erstellen?",
        "regenerate_details": "E-Mail: {email}\nAlgorithmus: {algorithm}\n\nPassende Schlüssel werden wiederverwendet. Bei abweichender E-Mail-Adresse können Sie die Kommentare abgleichen oder einen neuen Schlüssel erstellen. Die SSH-Konfiguration wird vor Änderungen gesichert. Eine vorhandene README.md bleibt unverändert.",
        "email_conflict": "Abweichende E-Mail-Adresse beim persönlichen SSH-Schlüssel",
        "email_conflict_details": "Schlüssel: {name}\nFingerabdruck: {fingerprint}\nKommentar des öffentlichen Schlüssels: {public}\nKommentar des privaten Schlüssels: {private}\nssh-agent: {agent}\nZieladresse: {email}\n\nDer Abgleich ändert nur die Kommentare. Der Fingerabdruck bleibt erhalten. Ein neuer Schlüssel wird in einer eigenen Datei gespeichert. Der bisherige Schlüssel bleibt erhalten.",
        "sync_email": "E-Mail abgleichen",
        "new_key": "Neuer Schlüssel (alten behalten)",
        "email_synced": "Die E-Mail-Adresse in den Kommentaren wurde abgeglichen. Die Prüfung hat den unveränderten Fingerabdruck bestätigt.",
        "email_sync_failed": "Abgleich der E-Mail-Adresse abgebrochen. Es wurde kein neuer Schlüssel erstellt. {detail}",
        "email_recovery_failed": "Die Wiederherstellung ist fehlgeschlagen. Behalten und prüfen Sie den Sicherungsordner {path}.",
        "cancel": "Abbrechen",
        "open_folder": 'Schlüsselordner des aktuellen Systems öffnen',
        "open_github": 'GitHub-Seite für öffentliche Schlüssel öffnen',
        "test_connection": "SSH-Verbindung testen",
        "testing_connection": "GitHub-SSH-Verbindung wird mit dem aktuellen Schlüssel getestet…",
        "test_connection_hint": "Testet die GitHub-SSH-Verbindung mit dem vorhandenen Schlüssel und vervollständigt bei Erfolg automatisch die Einrichtung der Schlüsselerkennung von Sourcetree. Erstellt keine neuen Schlüssel, überschreibt keine SSH-Verbindungseinstellungen und registriert keine öffentlichen Schlüssel bei GitHub.",
        "result": "Ergebnisse",
        "ready": "Bereit. Prüfen Sie E-Mail-Adresse und Algorithmus und erstellen Sie dann den Schlüssel.",
        "busy": "Einrichtung läuft, bitte warten…",
        "invalid_email": "Ungültiges E-Mail-Format. Geben Sie eine gültige verknüpfte E-Mail-Adresse ein.",
        "missing_tool": "Erforderliches Werkzeug fehlt: {tool}. Installieren und prüfen Sie es und versuchen Sie es erneut.",
        "generated": "Persönlicher Schlüssel erstellt: {path}",
        "ssh_readme_created": "Dokumentation des SSH-Verzeichnisses erstellt: {path}",
        "ssh_readme_skipped": "README.md ist im SSH-Verzeichnis bereits vorhanden; Erstellung übersprungen: {path}",
        "ssh_readme_failed": "README.md konnte im SSH-Verzeichnis nicht erstellt werden. Die Schlüsseleinrichtung wird fortgesetzt; prüfen Sie später die Verzeichnisberechtigungen. Diagnose: {detail}",
        "public_restored": "Vorhandenen öffentlichen Schlüssel geladen: {path}. Sie können ihn jetzt kopieren. Die GitHub-Authentifizierung wurde noch nicht getestet; klicken Sie zur Prüfung auf „SSH-Verbindung testen“.",
        "public_restore_failed": "Der vorhandene öffentliche Schlüssel konnte nicht erneut angezeigt werden. Prüfen Sie das Dateiformat und die Leseberechtigungen; es wurden keine Dateien geändert.",
        "reused": "Schlüssel mit passender E-Mail-Adresse und passendem Algorithmus wiederverwendet: {path}",
        "config_saved": "SSH verwendet jetzt diesen Schlüssel. Die Einstellungen anderer Konten bleiben erhalten.",
        "config_backup": "Ursprüngliche SSH-Konfiguration gesichert: {path}",
        "agent_loaded": "Dieser Schlüssel wurde in ssh-agent geladen.",
        "agent_unavailable": "ssh-agent ist nicht verfügbar. SSH kann den privaten Schlüssel weiterhin über IdentityFile verwenden.",
        "github_cli_missing": "GitHub CLI (gh) wurde nicht gefunden; der öffentliche Schlüssel wurde daher nicht automatisch registriert. Installieren Sie gh oder fügen Sie ihn auf der GitHub-Seite für SSH-Schlüssel manuell hinzu.",
        "github_not_logged_in": "GitHub CLI (gh) ist installiert, aber es besteht keine Anmeldung bei github.com. Führen Sie gh auth login --hostname github.com aus oder fügen Sie den öffentlichen Schlüssel auf der GitHub-Seite für SSH-Schlüssel hinzu.",
        "github_auth_invalid": "GitHub CLI (gh) ist installiert, aber GitHub hat die aktuellen Anmeldedaten abgelehnt (HTTP 401). Autorisieren Sie den Zugriff erneut oder fügen Sie den öffentlichen Schlüssel auf der GitHub-Seite für SSH-Schlüssel hinzu.",
        "github_auth_forbidden": "GitHub CLI (gh) ist installiert, aber GitHub hat die Autorisierungsprüfung verweigert (HTTP 403). Prüfen Sie Berechtigungen oder Zugriffsbeschränkungen oder fügen Sie den öffentlichen Schlüssel auf der GitHub-Seite für SSH-Schlüssel hinzu.",
        "github_auth_network": "GitHub CLI (gh) ist installiert, aber ein Netzwerkfehler verhindert die Prüfung der Anmeldung. Dies bedeutet nicht, dass die Anmeldedaten ungültig sind. Versuchen Sie es nach Wiederherstellung der Verbindung erneut oder fügen Sie den öffentlichen Schlüssel auf der GitHub-Seite für SSH-Schlüssel hinzu.",
        "github_auth_timeout": "GitHub CLI (gh) ist installiert, aber die Prüfung der Anmeldung hat das Zeitlimit überschritten. Prüfen Sie das Netzwerk und versuchen Sie es erneut oder fügen Sie den öffentlichen Schlüssel auf der GitHub-Seite für SSH-Schlüssel hinzu.",
        "github_auth_check_failed": "GitHub CLI (gh) ist installiert, aber der Anmeldestatus konnte nicht ermittelt werden. Diagnose: {detail}. Prüfen Sie die gh-Version und die Laufzeitumgebung und versuchen Sie es erneut oder fügen Sie den öffentlichen Schlüssel auf der GitHub-Seite für SSH-Schlüssel hinzu.",
        "github_email_mismatch": "Keine bestätigte E-Mail-Adresse des autorisierten GitHub-Kontos stimmt überein. Es wurde kein öffentlicher Schlüssel in dieses Konto hochgeladen.",
        "github_email_unavailable": "Die verknüpfte GitHub-E-Mail-Adresse konnte nicht überprüft werden. Der öffentliche Schlüssel wurde nicht automatisch hochgeladen. Registrieren Sie ihn auf der offiziellen Website.",
        "github_registered": "Öffentlicher Schlüssel für GitHub-Konto registriert: {account}",
        "github_register_failed": "Die Registrierung des öffentlichen Schlüssels bei GitHub ist unvollständig: {detail}",
        "host_keys_ready": "Die offiziellen GitHub-Hostschlüssel sind bereit.",
        "host_keys_failed": "Die offiziellen GitHub-Hostschlüssel konnten nicht vorbereitet werden: {detail}",
        "auth_success": "GitHub-SSH-Authentifizierung mit diesem Schlüssel erfolgreich. Konto: {account}",
        "auth_failed": "Die GitHub-SSH-Authentifizierung mit diesem Schlüssel war noch nicht erfolgreich: {detail}",
        "copied": "Öffentlicher Schlüssel in die Zwischenablage kopiert.",
        "local_complete": "Die lokale Einrichtung ist abgeschlossen. GitHub-Registrierung oder -Authentifizierung ist noch erforderlich. Fügen Sie den öffentlichen Schlüssel hinzu oder prüfen Sie ihn und klicken Sie dann auf „SSH-Verbindung testen“. Bei erfolgreicher Authentifizierung wird die Schlüsselerkennung von Sourcetree automatisch fertig eingerichtet.",
        "complete": "Die lokale Einrichtung und die GitHub-SSH-Authentifizierung sind abgeschlossen.",
        "failed": "Einrichtung angehalten: {detail}",
        "log_path": "Protokoll: {path}",
        "key_path": "Privater Schlüssel: {path}",
        "public_key_path": "Öffentlicher Schlüssel: {path}",
        "busy_close": "Die Einrichtung läuft. Warten Sie vor dem Beenden, bis sie abgeschlossen ist.",
        "open_failed": "Das Ziel konnte nicht geöffnet werden: {detail}",
        "unsupported_algorithm": 'Der ausgewählte Algorithmus wird nicht unterstützt.',
        "ssh_directory_link": 'Der SSH-Ordner ist ein symbolischer Link und wurde nicht automatisch geändert.',
        "ssh_config_link": 'Die SSH-Konfiguration ist ein symbolischer Link und wurde nicht automatisch geändert.',
        "config_incomplete": 'Der verwaltete SSH-Konfigurationsblock ist unvollständig. Die ursprüngliche Konfiguration bleibt erhalten.',
        "config_invalid": 'Der verwaltete SSH-Konfigurationsblock hat ein ungültiges Format. Die ursprüngliche Konfiguration bleibt erhalten.',
        "no_key_filename": 'Es ist kein Dateiname für den persönlichen Schlüssel verfügbar.',
        "known_hosts_link": 'known_hosts ist ein symbolischer Link und wurde nicht automatisch beschrieben.',
        "host_metadata_invalid": 'Die offiziellen GitHub-Hostschlüsseldaten haben ein ungültiges Format.',
        "font_missing": 'Eine tibetische Schriftart fehlt. Installieren Sie eine vom System unterstützte Schriftart: Kailasa / Microsoft Himalaya / Noto Serif Tibetan.',
    },
    "ru": {
        "title": "Jobs GitHub SSH — помощник настройки",
        "subtitle": "Введите привязанный адрес электронной почты для автоматической настройки SSH. Новые ключи создаются без парольной фразы; существующие ключи сохраняются. Для регистрации открытого ключа нужна авторизация GitHub.",
        "email": "Привязанный адрес почты",
        "email_placeholder": "Введите привязанный адрес почты (значение по умолчанию можно изменить)",
        "algorithm": "Алгоритм ключа",
        "language": "Язык",
        "theme": "Тема",
        "system": "Как в системе",
        "light": "Светлая",
        "dark": "Тёмная",
        "generate": "Создать и настроить",
        "regenerate": "Создать конфигурацию заново",
        "regenerate_title": "Подтвердить повторное создание конфигурации",
        "regenerate_prompt": "Личный SSH-ключ уже существует. Создать конфигурацию заново с текущим адресом электронной почты и алгоритмом?",
        "regenerate_details": "Электронная почта: {email}\nАлгоритм: {algorithm}\n\nПодходящие ключи будут использованы повторно. Если адреса не совпадают, можно обновить комментарии или создать новый ключ. Перед изменениями будет сохранена резервная копия конфигурации SSH. Существующий README.md останется без изменений.",
        "email_conflict": "Адрес электронной почты личного SSH-ключа не совпадает",
        "email_conflict_details": "Ключ: {name}\nОтпечаток: {fingerprint}\nКомментарий к открытому ключу: {public}\nКомментарий к закрытому ключу: {private}\nssh-agent: {agent}\nНовый адрес: {email}\n\nСинхронизация обновит только комментарии. Отпечаток останется прежним. Новый ключ будет записан в отдельный файл, а исходный ключ сохранится.",
        "sync_email": "Синхронизировать адрес",
        "new_key": "Новый ключ (сохранить старый)",
        "email_synced": "Адрес в комментариях обновлён. Проверка подтвердила, что отпечаток ключа не изменился.",
        "email_sync_failed": "Синхронизация адреса не завершена. Операция остановлена, новый ключ не создан. {detail}",
        "email_recovery_failed": "Восстановление не завершено. Сохраните и проверьте папку с резервной копией {path}.",
        "cancel": "Отмена",
        "open_folder": 'Открыть папку ключей текущей системы',
        "open_github": 'Открыть страницу открытых ключей GitHub',
        "test_connection": "Проверить SSH-соединение",
        "testing_connection": "Проверка SSH-соединения с GitHub с текущим ключом…",
        "test_connection_hint": "Проверяет SSH-соединение с GitHub с помощью существующего ключа и при успехе автоматически завершает настройку распознавания ключа в Sourcetree. Не создаёт ключи заново, не изменяет настройки SSH-соединения и не регистрирует открытые ключи в GitHub.",
        "result": "Результаты",
        "ready": "Всё готово. Проверьте адрес почты и алгоритм, затем создайте ключ.",
        "busy": "Выполняется настройка, подождите…",
        "invalid_email": "Неверный формат адреса почты. Введите действительный привязанный адрес.",
        "missing_tool": "Не найден необходимый инструмент: {tool}. Установите его, проверьте работоспособность и повторите попытку.",
        "generated": "Личный ключ создан: {path}",
        "ssh_readme_created": "Создано описание каталога SSH: {path}",
        "ssh_readme_skipped": "README.md уже существует в каталоге SSH; создание пропущено: {path}",
        "ssh_readme_failed": "Не удалось создать README.md в каталоге SSH. Настройка ключа продолжится; проверьте права доступа к каталогу позже. Диагностика: {detail}",
        "public_restored": "Загружен существующий открытый ключ: {path}. Его уже можно скопировать. Аутентификация GitHub ещё не проверена; нажмите «Проверить SSH-соединение» для проверки.",
        "public_restore_failed": "Не удалось восстановить отображение существующего открытого ключа. Проверьте формат файла ключа и права на чтение; файлы не изменены.",
        "reused": "Повторно использован ключ с совпадающими адресом почты и алгоритмом: {path}",
        "config_saved": "SSH настроен на использование этого ключа. Настройки других учётных записей сохранены.",
        "config_backup": "Исходная конфигурация SSH сохранена в резервную копию: {path}",
        "agent_loaded": "Этот ключ загружен в ssh-agent.",
        "agent_unavailable": "ssh-agent недоступен. SSH по-прежнему может использовать закрытый ключ через IdentityFile.",
        "github_cli_missing": "GitHub CLI (gh) не найден, поэтому открытый ключ не зарегистрирован автоматически. Установите gh или добавьте ключ вручную на странице SSH-ключей GitHub.",
        "github_not_logged_in": "GitHub CLI (gh) установлен, но вход на github.com не выполнен. Выполните gh auth login --hostname github.com или добавьте открытый ключ на странице SSH-ключей GitHub.",
        "github_auth_invalid": "GitHub CLI (gh) установлен, но GitHub отклонил текущие учётные данные (HTTP 401). Повторите авторизацию или добавьте открытый ключ на странице SSH-ключей GitHub.",
        "github_auth_forbidden": "GitHub CLI (gh) установлен, но GitHub отклонил проверку авторизации (HTTP 403). Проверьте права или ограничения доступа либо добавьте открытый ключ на странице SSH-ключей GitHub.",
        "github_auth_network": "GitHub CLI (gh) установлен, но ошибка сети мешает проверить состояние входа. Это не означает, что учётные данные недействительны. Повторите попытку после восстановления соединения или добавьте открытый ключ на странице SSH-ключей GitHub.",
        "github_auth_timeout": "GitHub CLI (gh) установлен, но время проверки состояния входа истекло. Проверьте сеть и повторите попытку или добавьте открытый ключ на странице SSH-ключей GitHub.",
        "github_auth_check_failed": "GitHub CLI (gh) установлен, но состояние входа определить не удалось. Диагностика: {detail}. Проверьте версию gh и среду выполнения и повторите попытку или добавьте открытый ключ на странице SSH-ключей GitHub.",
        "github_email_mismatch": "Ни один подтверждённый адрес почты авторизованной учётной записи GitHub не совпадает. Открытый ключ не загружен в эту учётную запись.",
        "github_email_unavailable": "Не удалось проверить привязанный адрес почты GitHub. Открытый ключ не загружен автоматически. Зарегистрируйте его на официальном сайте.",
        "github_registered": "Открытый ключ зарегистрирован в учётной записи GitHub: {account}",
        "github_register_failed": "Регистрация открытого ключа в GitHub не завершена: {detail}",
        "host_keys_ready": "Официальные ключи узла GitHub готовы.",
        "host_keys_failed": "Не удалось подготовить официальные ключи узла GitHub: {detail}",
        "auth_success": "Аутентификация SSH GitHub с этим ключом выполнена. Учётная запись: {account}",
        "auth_failed": "Аутентификация SSH GitHub с этим ключом пока не выполнена: {detail}",
        "copied": "Открытый ключ скопирован в буфер обмена.",
        "local_complete": "Локальная настройка завершена. Регистрация или аутентификация GitHub ещё не завершена. Добавьте или проверьте открытый ключ, затем нажмите «Проверить SSH-соединение»; при успешной аутентификации настройка распознавания ключа в Sourcetree завершится автоматически.",
        "complete": "Локальная настройка и аутентификация SSH GitHub завершены.",
        "failed": "Настройка остановлена: {detail}",
        "log_path": "Журнал: {path}",
        "key_path": "Закрытый ключ: {path}",
        "public_key_path": "Открытый ключ: {path}",
        "busy_close": "Настройка выполняется. Дождитесь её завершения перед выходом.",
        "open_failed": "Не удалось открыть объект: {detail}",
        "unsupported_algorithm": 'Выбранный алгоритм не поддерживается.',
        "ssh_directory_link": 'Каталог SSH является символической ссылкой и не был изменён автоматически.',
        "ssh_config_link": 'Конфигурация SSH является символической ссылкой и не была изменена автоматически.',
        "config_incomplete": 'Управляемый блок конфигурации SSH неполон. Исходная конфигурация сохранена.',
        "config_invalid": 'Неверный формат управляемого блока конфигурации SSH. Исходная конфигурация сохранена.',
        "no_key_filename": 'Нет доступного имени файла для личного ключа.',
        "known_hosts_link": 'known_hosts является символической ссылкой; автоматическая запись не выполнена.',
        "host_metadata_invalid": 'Неверный формат официальных данных ключей узла GitHub.',
        "font_missing": 'Отсутствует тибетский шрифт. Установите поддерживаемый системой шрифт: Kailasa / Microsoft Himalaya / Noto Serif Tibetan.',
    },
    "ko": {
        "title": "Jobs GitHub SSH 설정 도우미",
        "subtitle": "연결된 이메일을 입력하면 SSH를 자동으로 설정합니다. 새 키는 암호 없이 생성하며 기존 키는 덮어쓰지 않습니다. 공개 키 등록에는 GitHub 인증이 필요합니다.",
        "email": "연결된 이메일",
        "email_placeholder": "연결된 이메일 입력 (기본값 수정 가능)",
        "algorithm": "키 알고리즘",
        "language": "언어",
        "theme": "테마",
        "system": "시스템 설정 따르기",
        "light": "라이트",
        "dark": "다크",
        "generate": "생성 및 설정",
        "regenerate": "설정 다시 생성",
        "regenerate_title": "설정 다시 생성 확인",
        "regenerate_prompt": "개인 SSH 키가 이미 있습니다. 현재 이메일과 알고리즘으로 설정을 다시 생성할까요?",
        "regenerate_details": "이메일: {email}\n알고리즘: {algorithm}\n\n일치하는 키는 재사용합니다. 이메일이 다르면 주석을 동기화하거나 새 키를 생성할 수 있습니다. SSH 설정은 변경 전에 백업하며 기존 README.md는 그대로 유지합니다.",
        "email_conflict": "개인 SSH 키의 이메일이 일치하지 않습니다",
        "email_conflict_details": "키: {name}\n지문: {fingerprint}\n공개 키 주석: {public}\n비공개 키 주석: {private}\nssh-agent: {agent}\n대상 이메일: {email}\n\n동기화하면 주석만 업데이트되고 지문은 그대로 유지됩니다. 키를 다시 생성하면 기존 키를 보존하고 새 파일을 사용합니다.",
        "sync_email": "이메일 동기화",
        "new_key": "키 다시 생성(기존 키 유지)",
        "email_synced": "키 지문이 변경되지 않았음을 확인하고 이메일 주석을 동기화했습니다.",
        "email_sync_failed": "이메일 동기화를 완료하지 못해 작업을 중지했습니다. 새 키를 생성하지 않았습니다. {detail}",
        "email_recovery_failed": "복원을 완료하지 못했습니다. 백업 폴더 {path}을(를) 보존하고 확인하세요.",
        "cancel": "취소",
        "open_folder": '현재 시스템 키 폴더 열기',
        "open_github": 'GitHub 공개 키 페이지 열기',
        "test_connection": "SSH 연결 테스트",
        "testing_connection": "현재 키로 GitHub SSH 연결을 테스트하는 중…",
        "test_connection_hint": "기존 키로 GitHub SSH 연결을 테스트하고, 성공하면 Sourcetree의 키 인식 설정을 자동으로 완료합니다. 키를 다시 생성하거나 SSH 연결 설정을 덮어쓰거나 GitHub에 공개 키를 등록하지 않습니다.",
        "result": "실행 결과",
        "ready": "준비되었습니다. 이메일과 알고리즘을 확인한 후 키를 생성하세요.",
        "busy": "설정 중입니다. 잠시 기다려 주세요…",
        "invalid_email": "이메일 형식이 올바르지 않습니다. 유효한 연결 이메일 주소를 입력하세요.",
        "missing_tool": "필수 도구가 없습니다: {tool}. 설치하고 작동 여부를 확인한 후 다시 시도하세요.",
        "generated": "개인 키를 생성했습니다: {path}",
        "ssh_readme_created": "SSH 폴더 설명 파일을 만들었습니다: {path}",
        "ssh_readme_skipped": "SSH 폴더에 README.md가 이미 있어 생성을 건너뛰었습니다: {path}",
        "ssh_readme_failed": "SSH 폴더에 README.md를 만들 수 없습니다. 키 설정은 계속 진행됩니다. 나중에 폴더 권한을 확인하세요. 진단: {detail}",
        "public_restored": "기존 공개 키를 불러왔습니다: {path}. 바로 복사할 수 있습니다. GitHub 인증은 아직 테스트하지 않았습니다. “SSH 연결 테스트”를 눌러 확인하세요.",
        "public_restore_failed": "기존 공개 키를 다시 표시할 수 없습니다. 키 파일 형식과 읽기 권한을 확인하세요. 파일은 변경하지 않았습니다.",
        "reused": "이메일과 알고리즘이 일치하는 키를 재사용했습니다: {path}",
        "config_saved": "SSH가 이번 키를 사용하도록 설정되었습니다. 다른 계정의 설정은 유지됩니다.",
        "config_backup": "기존 SSH 설정을 백업했습니다: {path}",
        "agent_loaded": "이번 키를 ssh-agent에 추가했습니다.",
        "agent_unavailable": "ssh-agent를 사용할 수 없습니다. SSH는 IdentityFile을 통해 비공개 키를 계속 사용할 수 있습니다.",
        "github_cli_missing": "GitHub CLI(gh)를 찾을 수 없어 공개 키를 자동 등록하지 못했습니다. gh를 설치하거나 GitHub SSH 키 페이지에서 직접 추가하세요.",
        "github_not_logged_in": "GitHub CLI(gh)는 설치되어 있지만 github.com에 로그인하지 않았습니다. gh auth login --hostname github.com을 실행하거나 GitHub SSH 키 페이지에서 공개 키를 직접 추가하세요.",
        "github_auth_invalid": "GitHub CLI(gh)는 설치되어 있지만 GitHub가 현재 로그인 자격 증명을 거부했습니다(HTTP 401). 다시 권한을 부여하거나 GitHub SSH 키 페이지에서 공개 키를 직접 추가하세요.",
        "github_auth_forbidden": "GitHub CLI(gh)는 설치되어 있지만 GitHub가 권한 확인을 거부했습니다(HTTP 403). 권한 또는 접근 제한을 확인하거나 GitHub SSH 키 페이지에서 공개 키를 직접 추가하세요.",
        "github_auth_network": "GitHub CLI(gh)는 설치되어 있지만 네트워크 연결 오류로 로그인 상태를 확인할 수 없습니다. 자격 증명이 무효라는 뜻은 아닙니다. 연결이 복구되면 다시 시도하거나 GitHub SSH 키 페이지에서 공개 키를 직접 추가하세요.",
        "github_auth_timeout": "GitHub CLI(gh)는 설치되어 있지만 로그인 상태 확인 시간이 초과되었습니다. 네트워크를 확인한 후 다시 시도하거나 GitHub SSH 키 페이지에서 공개 키를 직접 추가하세요.",
        "github_auth_check_failed": "GitHub CLI(gh)는 설치되어 있지만 로그인 상태를 확인하지 못했습니다. 진단: {detail}. gh 버전과 실행 환경을 확인한 후 다시 시도하거나 GitHub SSH 키 페이지에서 공개 키를 직접 추가하세요.",
        "github_email_mismatch": "인증된 GitHub 계정의 확인된 이메일이 일치하지 않아 해당 계정에 공개 키를 업로드하지 않았습니다.",
        "github_email_unavailable": "GitHub에 연결된 이메일을 확인할 수 없어 공개 키를 자동 업로드하지 않았습니다. 공식 웹사이트에서 등록하세요.",
        "github_registered": "GitHub 계정에 공개 키를 등록했습니다: {account}",
        "github_register_failed": "GitHub 공개 키 등록이 완료되지 않았습니다: {detail}",
        "host_keys_ready": "GitHub 공식 호스트 키가 준비되었습니다.",
        "host_keys_failed": "GitHub 공식 호스트 키를 준비하지 못했습니다: {detail}",
        "auth_success": "이번 키로 GitHub SSH 인증에 성공했습니다. 계정: {account}",
        "auth_failed": "이번 키의 GitHub SSH 인증이 아직 완료되지 않았습니다: {detail}",
        "copied": "공개 키를 클립보드에 복사했습니다.",
        "local_complete": "로컬 설정이 완료되었습니다. GitHub 등록 또는 인증은 추가로 완료해야 합니다. 공개 키를 추가하거나 확인한 후 “SSH 연결 테스트”를 누르세요. 인증에 성공하면 Sourcetree의 키 인식 설정을 자동으로 완료합니다.",
        "complete": "로컬 설정과 GitHub SSH 인증이 완료되었습니다.",
        "failed": "설정이 중단되었습니다: {detail}",
        "log_path": "로그: {path}",
        "key_path": "비공개 키: {path}",
        "public_key_path": "공개 키: {path}",
        "busy_close": "설정이 진행 중입니다. 완료된 후 종료하세요.",
        "open_failed": "대상을 열지 못했습니다: {detail}",
        "unsupported_algorithm": '선택한 알고리즘은 지원되지 않습니다.',
        "ssh_directory_link": 'SSH 디렉터리가 심볼릭 링크이므로 자동으로 수정하지 않았습니다.',
        "ssh_config_link": 'SSH 설정이 심볼릭 링크이므로 자동으로 수정하지 않았습니다.',
        "config_incomplete": '관리되는 SSH 설정 블록이 불완전합니다. 기존 설정은 유지됩니다.',
        "config_invalid": '관리되는 SSH 설정 블록 형식이 올바르지 않습니다. 기존 설정은 유지됩니다.',
        "no_key_filename": '사용할 수 있는 개인 키 파일 이름이 없습니다.',
        "known_hosts_link": 'known_hosts가 심볼릭 링크이므로 자동으로 기록하지 않았습니다.',
        "host_metadata_invalid": 'GitHub 공식 호스트 키 데이터 형식이 올바르지 않습니다.',
        "font_missing": '티베트어 글꼴이 없습니다. 시스템에서 지원하는 글꼴을 설치하세요: Kailasa / Microsoft Himalaya / Noto Serif Tibetan.',
    },
}


def resolve_language(locale_name: str | None) -> str:
    """把系统区域标识映射到支持语言，未知区域使用英语。"""
    value = (locale_name or "").strip().replace("-", "_").lower()
    value = value.split(".", 1)[0].split("@", 1)[0]
    if value.startswith("zh"):
        parts = value.split("_")
        return "zh_TW" if "hant" in parts or any(part in {"tw", "hk", "mo"} for part in parts) else "zh_CN"
    if value.startswith(("bo", "tibetan")):
        return "bo"
    prefix = value.split("_", 1)[0].split(".", 1)[0].split("@", 1)[0]
    return prefix if prefix in TR else "en"


def tr(language: str, key: str, **values: object) -> str:
    """按消息键格式化，遗漏消息或参数立即显式报错。"""
    if language == "system":
        language = resolve_language(locale.getlocale()[0])
    elif language not in TR:
        language = resolve_language(language)
    return TR[language][key].format(**values)

# 在发起官方主机密钥请求前展示来源与实际目标。
_HOST_SOURCE = {
    'zh_CN': '主机公钥来源：{source} → {path}',
    'zh_TW': '主機公鑰來源：{source} → {path}',
    'bo': 'ཞབས་ཞུ་འཕྲུལ་ཆས་ཀྱི་སྤྱི་ལྡེའི་འབྱུང་ཁུངས། {source} → {path}',
    'en': 'Host public key source: {source} → {path}',
    'ja': 'ホスト公開鍵の取得元：{source} → {path}',
    'fr': 'Source des clés publiques du serveur : {source} → {path}',
    'es': 'Origen de las claves públicas del servidor: {source} → {path}',
    'de': 'Quelle der öffentlichen Hostschlüssel: {source} → {path}',
    'ru': 'Источник открытых ключей сервера: {source} → {path}',
    'ko': '호스트 공개 키 출처: {source} → {path}',
}
for _language, _message in _HOST_SOURCE.items():
    TR[_language]['host_keys_source'] = _message

# 公钥独立窗口使用同一语言表，既有执行结果不混入其它语言。
_PUBLIC_KEY_MESSAGES = {
    'zh_CN': {
        'public_title': 'SSH 公钥',
        'public_intro': '这里只显示公钥，可反复复制后粘贴到 GitHub，私钥正文不会显示。',
        'public_content': '完整公钥',
        'copy_public': '复制公钥',
        'copy_ready': '点击“复制公钥”后即可粘贴到 GitHub。',
        'copy_success': '公钥已复制，可随时再次复制。',
        'no_public': '本轮尚无可用公钥，请先生成或复用密钥。',
        'public_file_invalid': '公钥文件格式无效，未显示任何私钥内容。',
        'public_unavailable': '无法读取公钥：{detail}',
        'public_empty': '尚无公钥。生成或复用密钥后，完整公钥会显示在这里；这里只显示公钥，不显示私钥正文。',
    },
    'zh_TW': {
        'public_title': 'SSH 公鑰',
        'public_intro': '此處僅顯示公鑰，可重複複製後貼到 GitHub，不會顯示私鑰內容。',
        'public_content': '完整公鑰',
        'copy_public': '複製公鑰',
        'copy_ready': '按一下「複製公鑰」後即可貼到 GitHub。',
        'copy_success': '公鑰已複製，隨時可再次複製。',
        'no_public': '本次尚無可用公鑰，請先產生或重用金鑰。',
        'public_file_invalid': '公鑰檔案格式無效，未顯示任何私鑰內容。',
        'public_unavailable': '無法讀取公鑰：{detail}',
        'public_empty': '尚無公鑰。產生或重用金鑰後，完整公鑰會顯示於此處；此處僅顯示公鑰，不會顯示私鑰內容。',
    },
    'bo': {
        'public_title': 'SSH སྤྱི་ལྡེ',
        'public_intro': 'འདིར་སྤྱི་ལྡེ་ཁོ་ན་སྟོན། ཡང་ཡང་འདྲ་བཤུས་བྱས་ནས GitHub ནང་སྦྱར་ཆོག སྒེར་ལྡེའི་ནང་དོན་མི་སྟོན།',
        'public_content': 'སྤྱི་ལྡེ་ཆ་ཚང',
        'copy_public': 'སྤྱི་ལྡེ་འདྲ་བཤུས',
        'copy_ready': '“སྤྱི་ལྡེ་འདྲ་བཤུས” ལ་མནན་རྗེས GitHub ནང་སྦྱར་ཆོག',
        'copy_success': 'སྤྱི་ལྡེ་འདྲ་བཤུས་བྱས་ཟིན། ནམ་ཡང་བསྐྱར་དུ་འདྲ་བཤུས་བྱེད་ཆོག',
        'no_public': 'ད་ཐེངས་སྤྱོད་རུང་སྤྱི་ལྡེ་ད་དུང་མེད། སྔོན་ལ་ལྡེ་མིག་བཟོ་བའམ་བསྐྱར་སྤྱོད་བྱོས།',
        'public_file_invalid': 'སྤྱི་ལྡེ་ཡིག་ཆའི་རྣམ་གཞག་ནོར་འདུག སྒེར་ལྡེའི་ནང་དོན་ཅི་ཡང་བསྟན་མེད།',
        'public_unavailable': 'སྤྱི་ལྡེ་ཀློག་མ་ཐུབ། {detail}',
        'public_empty': 'ད་དུང་སྤྱི་ལྡེ་མེད། ལྡེ་མིག་བཟོས་པའམ་བསྐྱར་སྤྱད་རྗེས་སྤྱི་ལྡེ་ཆ་ཚང་འདིར་སྟོན། འདིར་སྤྱི་ལྡེ་ཁོ་ན་སྟོན་ཞིང་སྒེར་ལྡེའི་ནང་དོན་མི་སྟོན།',
    },
    'en': {
        'public_title': 'SSH Public Key',
        'public_intro': 'Only the public key is shown here. Copy it as often as needed and paste it into GitHub. Private key contents are never displayed.',
        'public_content': 'Complete public key',
        'copy_public': 'Copy public key',
        'copy_ready': 'Click “Copy public key”, then paste it into GitHub.',
        'copy_success': 'Public key copied. You can copy it again at any time.',
        'no_public': 'No public key is available for this run. Generate or reuse a key first.',
        'public_file_invalid': 'The public key file has an invalid format. No private key contents were displayed.',
        'public_unavailable': 'Could not read the public key: {detail}',
        'public_empty': 'No public key yet. After you generate or reuse a key, the complete public key will appear here. Only public keys are displayed; private key contents are never shown.',
    },
    'ja': {
        'public_title': 'SSH 公開鍵',
        'public_intro': 'ここには公開鍵のみを表示します。何度でもコピーして GitHub に貼り付けられます。秘密鍵の内容は表示しません。',
        'public_content': '公開鍵の全文',
        'copy_public': '公開鍵をコピー',
        'copy_ready': '「公開鍵をコピー」をクリックして GitHub に貼り付けてください。',
        'copy_success': '公開鍵をコピーしました。いつでも再度コピーできます。',
        'no_public': '今回の公開鍵はまだありません。先に鍵を生成するか、既存の鍵を再利用してください。',
        'public_file_invalid': '公開鍵ファイルの形式が無効です。秘密鍵の内容は一切表示していません。',
        'public_unavailable': '公開鍵を読み取れませんでした：{detail}',
        'public_empty': '公開鍵はまだありません。鍵を生成または再利用すると、公開鍵の全文がここに表示されます。公開鍵のみを表示し、秘密鍵の内容は表示しません。',
    },
    'fr': {
        'public_title': 'Clé publique SSH',
        'public_intro': 'Seule la clé publique est affichée ici. Vous pouvez la copier autant de fois que nécessaire et la coller dans GitHub. Le contenu de la clé privée n’est jamais affiché.',
        'public_content': 'Clé publique complète',
        'copy_public': 'Copier la clé publique',
        'copy_ready': 'Cliquez sur « Copier la clé publique », puis collez-la dans GitHub.',
        'copy_success': 'Clé publique copiée. Vous pouvez la copier à nouveau à tout moment.',
        'no_public': 'Aucune clé publique n’est disponible pour cette exécution. Générez ou réutilisez d’abord une clé.',
        'public_file_invalid': 'Le format du fichier de clé publique est invalide. Aucun contenu de clé privée n’a été affiché.',
        'public_unavailable': 'Impossible de lire la clé publique : {detail}',
        'public_empty': 'Aucune clé publique pour le moment. Après la génération ou la réutilisation d’une clé, la clé publique complète s’affichera ici. Seule la clé publique est affichée ; le contenu de la clé privée ne l’est jamais.',
    },
    'es': {
        'public_title': 'Clave pública SSH',
        'public_intro': 'Aquí solo se muestra la clave pública. Puedes copiarla tantas veces como necesites y pegarla en GitHub. El contenido de la clave privada nunca se muestra.',
        'public_content': 'Clave pública completa',
        'copy_public': 'Copiar clave pública',
        'copy_ready': 'Haz clic en «Copiar clave pública» y pégala en GitHub.',
        'copy_success': 'Clave pública copiada. Puedes volver a copiarla en cualquier momento.',
        'no_public': 'No hay ninguna clave pública disponible para esta ejecución. Primero genera o reutiliza una clave.',
        'public_file_invalid': 'El formato del archivo de clave pública no es válido. No se mostró ningún contenido de la clave privada.',
        'public_unavailable': 'No se pudo leer la clave pública: {detail}',
        'public_empty': 'Aún no hay ninguna clave pública. Después de generar o reutilizar una clave, la clave pública completa aparecerá aquí. Solo se muestran claves públicas; el contenido de la clave privada nunca se muestra.',
    },
    'de': {
        'public_title': 'Öffentlicher SSH-Schlüssel',
        'public_intro': 'Hier wird nur der öffentliche Schlüssel angezeigt. Sie können ihn beliebig oft kopieren und in GitHub einfügen. Der Inhalt des privaten Schlüssels wird niemals angezeigt.',
        'public_content': 'Vollständiger öffentlicher Schlüssel',
        'copy_public': 'Öffentlichen Schlüssel kopieren',
        'copy_ready': 'Klicken Sie auf „Öffentlichen Schlüssel kopieren“ und fügen Sie ihn in GitHub ein.',
        'copy_success': 'Öffentlicher Schlüssel kopiert. Sie können ihn jederzeit erneut kopieren.',
        'no_public': 'Für diesen Durchlauf ist kein öffentlicher Schlüssel verfügbar. Erstellen Sie zuerst einen Schlüssel oder verwenden Sie einen vorhandenen erneut.',
        'public_file_invalid': 'Die Datei des öffentlichen Schlüssels hat ein ungültiges Format. Es wurde kein Inhalt des privaten Schlüssels angezeigt.',
        'public_unavailable': 'Der öffentliche Schlüssel konnte nicht gelesen werden: {detail}',
        'public_empty': 'Noch kein öffentlicher Schlüssel vorhanden. Nach dem Erstellen oder Wiederverwenden eines Schlüssels wird hier der vollständige öffentliche Schlüssel angezeigt. Der Inhalt des privaten Schlüssels wird niemals angezeigt.',
    },
    'ru': {
        'public_title': 'Открытый ключ SSH',
        'public_intro': 'Здесь отображается только открытый ключ. Его можно копировать повторно и вставлять в GitHub. Содержимое закрытого ключа никогда не отображается.',
        'public_content': 'Полный открытый ключ',
        'copy_public': 'Копировать открытый ключ',
        'copy_ready': 'Нажмите «Копировать открытый ключ», затем вставьте его в GitHub.',
        'copy_success': 'Открытый ключ скопирован. Его можно скопировать снова в любой момент.',
        'no_public': 'Для этого запуска открытый ключ пока недоступен. Сначала создайте ключ или используйте существующий.',
        'public_file_invalid': 'Неверный формат файла открытого ключа. Содержимое закрытого ключа не отображалось.',
        'public_unavailable': 'Не удалось прочитать открытый ключ: {detail}',
        'public_empty': 'Открытого ключа пока нет. После создания или повторного использования ключа здесь появится полный открытый ключ. Отображается только открытый ключ; содержимое закрытого ключа никогда не показывается.',
    },
    'ko': {
        'public_title': 'SSH 공개 키',
        'public_intro': '여기에는 공개 키만 표시됩니다. 필요할 때마다 복사하여 GitHub에 붙여넣을 수 있습니다. 비공개 키 내용은 표시하지 않습니다.',
        'public_content': '공개 키 전체',
        'copy_public': '공개 키 복사',
        'copy_ready': '“공개 키 복사”를 클릭한 다음 GitHub에 붙여넣으세요.',
        'copy_success': '공개 키를 복사했습니다. 언제든지 다시 복사할 수 있습니다.',
        'no_public': '이번 실행에서 사용할 수 있는 공개 키가 아직 없습니다. 먼저 키를 생성하거나 기존 키를 재사용하세요.',
        'public_file_invalid': '공개 키 파일 형식이 올바르지 않습니다. 비공개 키 내용은 표시하지 않았습니다.',
        'public_unavailable': '공개 키를 읽지 못했습니다: {detail}',
        'public_empty': '아직 공개 키가 없습니다. 키를 생성하거나 재사용하면 여기에 공개 키 전체가 표시됩니다. 공개 키만 표시하며 비공개 키 내용은 표시하지 않습니다.',
    },
}
for _language, _messages in _PUBLIC_KEY_MESSAGES.items():
    TR[_language].update(_messages)

# 算法说明与 Token 网页入口跟随当前界面语言。
_ALGORITHM_MESSAGES = {
    'zh_CN': {
        'algorithm_ed25519': 'ED25519（推荐）',
        'algorithm_ed25519_description': 'ED25519 是现代算法，密钥更小、签名快，优先推荐使用。',
        'algorithm_rsa_description': 'RSA 4096 主要兼容不支持 ED25519 的旧系统；4096 位不代表必然比 ED25519 更安全。',
        'open_tokens': '打开 GitHub Token 配置网页',
    },
    'zh_TW': {
        'algorithm_ed25519': 'ED25519（推薦）',
        'algorithm_ed25519_description': 'ED25519 是現代演算法，金鑰較小、簽章速度快，建議優先使用。',
        'algorithm_rsa_description': 'RSA 4096 主要用於相容不支援 ED25519 的舊系統；4096 位元不代表一定比 ED25519 更安全。',
        'open_tokens': '開啟 GitHub Token 設定網頁',
    },
    'bo': {
        'algorithm_ed25519': 'ED25519（འོས་སྦྱོར）',
        'algorithm_ed25519_description': 'ED25519 ནི་དེང་རབས་ཀྱི་རྩིས་ཐབས་ཤིག་ཡིན། ལྡེ་མིག་ཆུང་ཞིང་མིང་རྟགས་འགོད་པ་མགྱོགས་པས་སྔོན་ལ་སྤྱོད་པར་འོས་སྦྱོར་བྱེད།',
        'algorithm_rsa_description': 'RSA 4096 ནི་གཙོ་བོ ED25519 ལ་རྒྱབ་སྐྱོར་མེད་པའི་མ་ལག་རྙིང་པ་དང་མཐུན་པའི་ཆེད་དུ་སྤྱོད། 4096 bit ཡིན་པས ED25519 ལས་ངེས་པར་དུ་བདེ་འཇགས་ཆེ་བ་མཚོན་གྱི་མེད།',
        'open_tokens': 'GitHub Token སྒྲིག་བཀོད་དྲ་ངོས་ཁ་ཕྱེ',
    },
    'en': {
        'algorithm_ed25519': 'ED25519 (recommended)',
        'algorithm_ed25519_description': 'ED25519 is a modern algorithm with smaller keys and fast signing. It is the recommended first choice.',
        'algorithm_rsa_description': 'RSA 4096 is mainly for compatibility with older systems that do not support ED25519. A 4096-bit key is not necessarily more secure than ED25519.',
        'open_tokens': 'Open GitHub Token settings page',
    },
    'ja': {
        'algorithm_ed25519': 'ED25519（推奨）',
        'algorithm_ed25519_description': 'ED25519 は現代的なアルゴリズムです。鍵が小さく署名も高速なため、優先して使用することを推奨します。',
        'algorithm_rsa_description': 'RSA 4096 は主に ED25519 に対応しない古いシステムとの互換性のために使用します。4096 ビットだからといって、ED25519 より安全とは限りません。',
        'open_tokens': 'GitHub トークン設定ページを開く',
    },
    'fr': {
        'algorithm_ed25519': 'ED25519 (recommandé)',
        'algorithm_ed25519_description': 'ED25519 est un algorithme moderne, avec des clés plus petites et une signature rapide. Il est recommandé en premier choix.',
        'algorithm_rsa_description': 'RSA 4096 sert surtout à assurer la compatibilité avec les anciens systèmes qui ne prennent pas en charge ED25519. Une clé de 4096 bits n’est pas nécessairement plus sûre qu’ED25519.',
        'open_tokens': 'Ouvrir les paramètres des jetons GitHub',
    },
    'es': {
        'algorithm_ed25519': 'ED25519 (recomendado)',
        'algorithm_ed25519_description': 'ED25519 es un algoritmo moderno con claves más pequeñas y firmas rápidas. Se recomienda como primera opción.',
        'algorithm_rsa_description': 'RSA 4096 se usa principalmente para compatibilidad con sistemas antiguos que no admiten ED25519. Una clave de 4096 bits no es necesariamente más segura que ED25519.',
        'open_tokens': 'Abrir la configuración de tokens de GitHub',
    },
    'de': {
        'algorithm_ed25519': 'ED25519 (empfohlen)',
        'algorithm_ed25519_description': 'ED25519 ist ein moderner Algorithmus mit kleineren Schlüsseln und schneller Signaturerstellung. Er wird als erste Wahl empfohlen.',
        'algorithm_rsa_description': 'RSA 4096 dient vor allem der Kompatibilität mit älteren Systemen, die ED25519 nicht unterstützen. Ein 4096-Bit-Schlüssel ist nicht zwangsläufig sicherer als ED25519.',
        'open_tokens': 'GitHub-Token-Einstellungen öffnen',
    },
    'ru': {
        'algorithm_ed25519': 'ED25519 (рекомендуется)',
        'algorithm_ed25519_description': 'ED25519 — современный алгоритм с небольшими ключами и быстрым созданием подписей. Рекомендуется выбирать его в первую очередь.',
        'algorithm_rsa_description': 'RSA 4096 используется главным образом для совместимости со старыми системами, которые не поддерживают ED25519. Ключ длиной 4096 бит не обязательно безопаснее ED25519.',
        'open_tokens': 'Открыть страницу настройки токенов GitHub',
    },
    'ko': {
        'algorithm_ed25519': 'ED25519 (권장)',
        'algorithm_ed25519_description': 'ED25519는 키 크기가 작고 서명이 빠른 현대적인 알고리즘입니다. 우선 사용을 권장합니다.',
        'algorithm_rsa_description': 'RSA 4096은 주로 ED25519를 지원하지 않는 구형 시스템과의 호환성을 위해 사용합니다. 4096비트 키가 ED25519보다 반드시 더 안전한 것은 아닙니다.',
        'open_tokens': 'GitHub 토큰 설정 페이지 열기',
    },
}
for _language, _messages in _ALGORITHM_MESSAGES.items():
    TR[_language].update(_messages)

# Sourcetree 本地别名结果与实际 SSH 认证状态分别说明。
_SOURCETREE_MESSAGES = {
    'zh_CN': {
        'sourcetree_linked': '已为通过认证的 GitHub 账号 {account} 建立 Sourcetree 密钥别名；Sourcetree 账户用户名也应填写 {account}。',
        'sourcetree_conflict': 'Sourcetree 密钥别名与已有文件冲突，已保留原文件：{path}。SSH 认证仍然成功；请核对 Sourcetree 账户用户名为 {account}。',
        'sourcetree_link_failed': '无法创建 Sourcetree 密钥别名：{detail}。SSH 认证仍然成功；Sourcetree 账户用户名应为 {account}。',
    },
    'zh_TW': {
        'sourcetree_linked': '已為通過驗證的 GitHub 帳號 {account} 建立 Sourcetree 金鑰別名；Sourcetree 帳戶使用者名稱也應填寫 {account}。',
        'sourcetree_conflict': 'Sourcetree 金鑰別名與現有檔案衝突，已保留原檔案：{path}。SSH 驗證仍然成功；請確認 Sourcetree 帳戶使用者名稱為 {account}。',
        'sourcetree_link_failed': '無法建立 Sourcetree 金鑰別名：{detail}。SSH 驗證仍然成功；Sourcetree 帳戶使用者名稱應為 {account}。',
    },
    'bo': {
        'sourcetree_linked': 'ར་སྤྲོད་ཟིན་པའི GitHub རྩིས་ཐོ {account} ལ Sourcetree ལྡེ་མིག་གི་མིང་གཞན་བཟོས་ཟིན། Sourcetree རྩིས་ཐོའི་སྤྱོད་མཁན་མིང་ཡང {account} འགོད་དགོས།',
        'sourcetree_conflict': 'Sourcetree ལྡེ་མིག་གི་མིང་གཞན་དང་ཡོད་ཟིན་པའི་ཡིག་ཆ་འགལ་བས་སྔར་གྱི་ཡིག་ཆ་ཉར་ཡོད། {path} SSH ར་སྤྲོད་ད་དུང་ལེགས་འགྲུབ་ཡིན། Sourcetree རྩིས་ཐོའི་སྤྱོད་མཁན་མིང {account} ཡིན་པ་གཏན་འཁེལ་བྱོས།',
        'sourcetree_link_failed': 'Sourcetree ལྡེ་མིག་གི་མིང་གཞན་བཟོ་མ་ཐུབ། {detail} SSH ར་སྤྲོད་ད་དུང་ལེགས་འགྲུབ་ཡིན། Sourcetree རྩིས་ཐོའི་སྤྱོད་མཁན་མིང {account} ཡིན་དགོས།',
    },
    'en': {
        'sourcetree_linked': 'Created a Sourcetree key alias for the authenticated GitHub account {account}. The Sourcetree account username should also be {account}.',
        'sourcetree_conflict': 'The Sourcetree key alias conflicts with an existing file, which was preserved: {path}. SSH authentication still succeeded. Check that the Sourcetree account username is {account}.',
        'sourcetree_link_failed': 'Could not create the Sourcetree key alias: {detail}. SSH authentication still succeeded. The Sourcetree account username should be {account}.',
    },
    'ja': {
        'sourcetree_linked': '認証済み GitHub アカウント {account} 用の Sourcetree 鍵エイリアスを作成しました。Sourcetree アカウントのユーザー名も {account} にしてください。',
        'sourcetree_conflict': 'Sourcetree 鍵エイリアスが既存ファイルと競合するため、元のファイルを保持しました：{path}。SSH 認証自体は成功しています。Sourcetree アカウントのユーザー名が {account} であることを確認してください。',
        'sourcetree_link_failed': 'Sourcetree 鍵エイリアスを作成できませんでした：{detail}。SSH 認証自体は成功しています。Sourcetree アカウントのユーザー名は {account} にしてください。',
    },
    'fr': {
        'sourcetree_linked': 'Un alias de clé Sourcetree a été créé pour le compte GitHub authentifié {account}. Le nom d’utilisateur du compte Sourcetree doit également être {account}.',
        'sourcetree_conflict': 'L’alias de clé Sourcetree entre en conflit avec un fichier existant, qui a été conservé : {path}. L’authentification SSH a toutefois réussi. Vérifiez que le nom d’utilisateur du compte Sourcetree est {account}.',
        'sourcetree_link_failed': 'Impossible de créer l’alias de clé Sourcetree : {detail}. L’authentification SSH a toutefois réussi. Le nom d’utilisateur du compte Sourcetree doit être {account}.',
    },
    'es': {
        'sourcetree_linked': 'Se creó un alias de clave de Sourcetree para la cuenta de GitHub autenticada {account}. El nombre de usuario de la cuenta de Sourcetree también debe ser {account}.',
        'sourcetree_conflict': 'El alias de clave de Sourcetree entra en conflicto con un archivo existente, que se conservó: {path}. La autenticación SSH sí se completó correctamente. Comprueba que el nombre de usuario de la cuenta de Sourcetree sea {account}.',
        'sourcetree_link_failed': 'No se pudo crear el alias de clave de Sourcetree: {detail}. La autenticación SSH sí se completó correctamente. El nombre de usuario de la cuenta de Sourcetree debe ser {account}.',
    },
    'de': {
        'sourcetree_linked': 'Ein Sourcetree-Schlüsselalias wurde für das authentifizierte GitHub-Konto {account} erstellt. Der Benutzername des Sourcetree-Kontos sollte ebenfalls {account} sein.',
        'sourcetree_conflict': 'Der Sourcetree-Schlüsselalias steht im Konflikt mit einer vorhandenen Datei. Diese wurde beibehalten: {path}. Die SSH-Authentifizierung war dennoch erfolgreich. Prüfen Sie, ob der Benutzername des Sourcetree-Kontos {account} ist.',
        'sourcetree_link_failed': 'Der Sourcetree-Schlüsselalias konnte nicht erstellt werden: {detail}. Die SSH-Authentifizierung war dennoch erfolgreich. Der Benutzername des Sourcetree-Kontos sollte {account} sein.',
    },
    'ru': {
        'sourcetree_linked': 'Создан псевдоним ключа Sourcetree для аутентифицированной учётной записи GitHub {account}. Имя пользователя учётной записи Sourcetree также должно быть {account}.',
        'sourcetree_conflict': 'Псевдоним ключа Sourcetree конфликтует с существующим файлом, который был сохранён: {path}. При этом аутентификация SSH выполнена успешно. Убедитесь, что имя пользователя учётной записи Sourcetree — {account}.',
        'sourcetree_link_failed': 'Не удалось создать псевдоним ключа Sourcetree: {detail}. При этом аутентификация SSH выполнена успешно. Имя пользователя учётной записи Sourcetree должно быть {account}.',
    },
    'ko': {
        'sourcetree_linked': 'SSH 인증에 성공한 GitHub 계정 {account}의 Sourcetree 키 별칭을 만들었습니다. Sourcetree 계정의 사용자 이름도 {account}이어야 합니다.',
        'sourcetree_conflict': 'Sourcetree 키 별칭이 기존 파일과 충돌하여 원본 파일을 유지했습니다: {path}. SSH 인증 자체는 성공했습니다. Sourcetree 계정의 사용자 이름이 {account}인지 확인하세요.',
        'sourcetree_link_failed': 'Sourcetree 키 별칭을 만들지 못했습니다: {detail}. SSH 인증 자체는 성공했습니다. Sourcetree 계정의 사용자 이름은 {account}이어야 합니다.',
    },
}
for _language, _messages in _SOURCETREE_MESSAGES.items():
    TR[_language].update(_messages)
