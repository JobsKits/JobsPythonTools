"""跨平台账户管理窗口。Created by Jobs."""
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
import argparse
from html import escape
from pathlib import Path
import sys
import shutil
import tempfile

from PySide6.QtCore import (QEvent, QLockFile, QSettings, QStandardPaths, Qt, QProcess,
                            QProcessEnvironment, QThread, QTimer, Signal)
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
                               QGraphicsDropShadowEffect,
                               QInputDialog, QMenu, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QStackedWidget,
                               QStyle, QToolButton, QVBoxLayout, QWidget, QHBoxLayout)

from .core import FileSwitcher, SwitchError, Vault, identity
from .platforms import (VSCODE_CLIENT, ClientsRunning, app_processes, close_app,
                        discover_apps, launch, require_stopped)
from .appearance import GLASS, apply_appearance, glass_controls, paint_glass, style_confirmation
from .backdrop import Backdrop
from .preferences import PreferenceCombo, PreferencePopup, add_languages
from .localization import DEFAULT_LANGUAGE, LANGUAGES, translate


PANEL_TITLE = 'ChatGPT（原CodeX）账户切换工具'
INTRO = ('双击账户，自动关闭所选桌面应用、切换账户并重启。\n'
         '首次添加仍需正常授权；切换后需在桌面应用核验账户。')
ACCOUNT_SCOPE = '这个工具只能帮助切换由 Google 账户网页登录的账户。'
THEME_OPTIONS = ('跟随系统', '白天', '黑夜', '液态玻璃')
ENROLLMENT_TIMEOUT_MS = 5 * 60 * 1000


class HelpButton(QToolButton):
    """说明浮在窗口内，不抢焦点，也不受系统工具提示超时限制。"""

    def __init__(self, panel):
        super().__init__(panel)
        self.setText('?')
        self.setFixedSize(21, 21)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setStyleSheet("""
            QToolButton { background: #0969cf; color: white; border: 2px solid transparent;
                          border-radius: 10px; font-size: 15px; font-weight: bold; }
            QToolButton:hover { background: #0054ad; }
            QToolButton:focus { border-color: palette(window-text); }
        """)
        self.popup = QLabel(panel)
        self.popup.hide()
        self.popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.popup.setTextFormat(Qt.TextFormat.RichText)
        self.popup.setWordWrap(True)
        font = panel.font()
        font.setPointSizeF(max(8, panel.font().pointSizeF() - 2))
        font.setBold(False)
        self.popup.setFont(font)
        shadow = QGraphicsDropShadowEffect(self.popup)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 15, 40, 55))
        self.popup.setGraphicsEffect(shadow)
        self.clicked.connect(self.show_help)

    def update_colors(self):
        palette = QApplication.palette()
        self.popup.setStyleSheet(f"""
            QLabel {{ color: {palette.toolTipText().color().name()};
                     background-color: {palette.toolTipBase().color().name()};
                     border: 1px solid {palette.mid().color().name()};
                     border-radius: 9px; padding: 12px 14px; }}
        """)

    def set_help(self, name, body):
        self.popup.hide()
        self.setAccessibleName(name)
        self.setAccessibleDescription(body)
        lines = '<br>'.join(escape(line) for line in body.splitlines())
        self.popup.setText(f'<div style="line-height: 140%">{lines}</div>')

    def show_help(self):
        panel = self.window()
        metrics = self.popup.fontMetrics()
        width = max(metrics.horizontalAdvance(line) for line in self.accessibleDescription().splitlines()) + 40
        width = min(width, 436, panel.width() - 24)
        anchor = self.mapTo(panel, self.rect().center())
        x = max(12, min(anchor.x() - width // 2, panel.width() - width - 12))
        y = anchor.y() + self.height() // 2 + 7
        self.popup.setGeometry(x, y, width, self.popup.heightForWidth(width))
        self.popup.raise_()
        self.popup.show()
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched, event):
        # 跨控件跳转时平台可能省略 Leave，只在浮层可见期间监听。
        kind = event.type()
        if kind == QEvent.Type.Hide and watched is self.popup:
            QApplication.instance().removeEventFilter(self)
        elif kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove):
            if not self.rect().contains(self.mapFromGlobal(event.globalPosition().toPoint())):
                self.popup.hide()
        elif kind == QEvent.Type.WindowDeactivate and watched is self.window():
            self.popup.hide()
        elif kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.popup.hide()
        return False

    def enterEvent(self, event):
        super().enterEvent(event)
        self.show_help()

    def leaveEvent(self, event):
        self.popup.hide()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason):
            self.show_help()

    def focusOutEvent(self, event):
        self.popup.hide()
        super().focusOutEvent(event)


class AccountList(QListWidget):
    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self.itemAt(event.position().toPoint()) is None:
            self.clearSelection()


class SwitchWorker(QThread):
    completed = Signal(str)

    def __init__(self, engine, key, program, parent):
        super().__init__(parent)
        self.engine, self.key, self.program = engine, key, program

    def run(self):
        try:
            if self.engine is not None:
                close_app(self.program)
                self.engine.switch(self.key)
            launch(self.program)
            self.completed.emit('')
        except SwitchError as error:
            self.completed.emit(str(error))
        except Exception:
            message = ('自动切换未完成，请检查所选应用和当前账户。' if self.engine is not None
                       else '启动 Codex 失败，请检查所选桌面应用。')
            self.completed.emit(message)


class Window(QWidget):
    def __init__(self, data_dir: Path, settings=None, *, codex_home_override: Path | None = None):
        super().__init__()
        self.setObjectName('accountPanel')
        self.data_dir = data_dir
        self.vault = None
        self.login_process = None
        self.switch_worker = None
        self.login_temp = None
        self.login_cancelled = None
        self.close_after_enrollment = False
        self.notice = None
        self.settings = settings if settings is not None else QSettings('Jobs', 'CodexAccountSwitcher')
        self.codex_home_override = codex_home_override
        self.language = self.settings.value('language', DEFAULT_LANGUAGE)
        if not isinstance(self.language, str) or self.language not in LANGUAGES:
            self.language = DEFAULT_LANGUAGE
        self.text_widgets = []
        self.login_timer = QTimer(self, singleShot=True)
        self.login_timer.timeout.connect(self.expire_enrollment)
        self.resize(820, 610)
        self.setMinimumSize(650, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        self.heading = QHBoxLayout()
        self.title_row = QHBoxLayout()
        title = self.localize(QLabel(), PANEL_TITLE)
        font = title.font()
        font.setPointSize(font.pointSize() + 6)
        font.setBold(True)
        title.setFont(font)
        self.title_row.addWidget(title)
        self.help_button = HelpButton(self)
        self.title_row.addWidget(self.help_button)
        self.title_row.addStretch()
        self.heading.addLayout(self.title_row)
        self.preferences = QHBoxLayout()
        self.preferences.addStretch()
        self.preference_popup = PreferencePopup(self)
        self.theme = PreferenceCombo(self.preference_popup)
        self.theme.addItems(THEME_OPTIONS)
        try:
            mode = int(self.settings.value('theme', 0))
        except (ValueError, TypeError):
            mode = 0
        self.theme.setCurrentIndex(mode if 0 <= mode < len(THEME_OPTIONS) else 0)
        self.theme.currentIndexChanged.connect(self.apply_theme)
        QApplication.instance().styleHints().colorSchemeChanged.connect(self.system_theme_changed)
        self.language_combo = PreferenceCombo(self.preference_popup)
        add_languages(self.language_combo, LANGUAGES)
        self.language_combo.setCurrentIndex(self.language_combo.findData(self.language))
        self.language_combo.currentIndexChanged.connect(self.change_language)
        for icon, label, combo in (('🌓 ', '主题', self.theme), ('🌐 ', '语言', self.language_combo)):
            caption = self.localize(QLabel(), label, icon)
            caption.setBuddy(combo)
            self.preferences.addWidget(caption)
            combo.setMinimumWidth(112)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            self.preferences.addWidget(combo)
        self.heading.addLayout(self.preferences)
        layout.addLayout(self.heading)
        self.form = form = QFormLayout()
        self.home = QLineEdit(str(self.initial_codex_home()))
        form.addRow(self.localize(QLabel(), 'Codex 数据目录'), self.home)
        self.program = QLineEdit(self.settings.value('program', ''))
        if not self.program.text():
            apps = discover_apps()
            if apps:
                self.program.setText(str(apps[0]))
        program_row = QHBoxLayout()
        program_row.addWidget(self.program)
        program_row.addWidget(self.action_button('选择桌面应用', self.choose_program))
        form.addRow(self.localize(QLabel(), '重启的应用'), program_row)
        candidate = shutil.which('codex') or ''
        if sys.platform == 'darwin':
            resources = Path(self.program.text()) / 'Contents/Resources'
            for relative in ('codex-cli/bin/codex', 'codex-cli/CodexCLI.app/Contents/MacOS/codex', 'codex-cli', 'codex'):
                bundled = resources / relative
                if bundled.is_file():
                    candidate = str(bundled)
                    break
        saved_cli = self.settings.value('cli', candidate)
        self.cli = QLineEdit(saved_cli if saved_cli and Path(saved_cli).is_file() else candidate)
        cli_row = QHBoxLayout()
        cli_row.addWidget(self.cli)
        cli_row.addWidget(self.action_button('选择 CLI 程序', self.choose_cli))
        form.addRow(self.localize(QLabel(), '添加账户用 CLI'), cli_row)
        layout.addLayout(form)
        self.password_protection = self.localize(QCheckBox(), '启用口令保护（可选；关闭后账户库为本地明文）')
        self.password_protection.toggled.connect(self.change_protection)
        layout.addWidget(self.password_protection)
        self.unlock_button = self.action_button('打开 / 解锁账户库', self.unlock)
        layout.addWidget(self.unlock_button)
        self.list = AccountList()
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.account_menu)
        self.list.itemSelectionChanged.connect(self.update_actions)
        self.list.itemDoubleClicked.connect(lambda item: self.execute(lambda: self.switch_item(item)))
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.account_view = QStackedWidget()
        self.account_view.setObjectName('accounts')
        self.account_view.addWidget(self.list)
        self.empty_view = QWidget()
        self.empty_label = QLabel()
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        empty_layout = QVBoxLayout(self.empty_view)
        empty_layout.addStretch(1)
        empty_layout.addWidget(self.empty_label)
        self.reload_button = self.action_button('重新加载', self.unlock)
        self.reload_button.setObjectName('reload')
        empty_layout.addWidget(self.reload_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch(1)
        self.account_view.addWidget(self.empty_view)
        layout.addWidget(self.account_view, 1)
        self.buttons = [
            self.action_button('添加账户（独立浏览器授权）', self.enroll),
            self.action_button('保存当前登录账户', self.capture),
            self.action_button('删除选中账户的本地保存', self.delete),
        ]
        for button in self.buttons:
            layout.addWidget(button)
        self.cancel_button = self.action_button('取消授权', self.cancel_enrollment)
        layout.addWidget(self.cancel_button)
        self.status = QLabel()
        self.status.setObjectName('accountStatus')
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.status)
        self.backdrop = Backdrop(self)
        self.update_actions()
        self.translate_ui()
        self.update_appearance()
        self.execute(self.open_without_password)

    def text(self, source):
        return translate(self.language, source)

    def localize(self, widget, source, prefix=''):
        self.text_widgets.append((widget, source, prefix))
        return widget

    def action_button(self, source, action):
        button = self.localize(QPushButton(), source)
        button.clicked.connect(lambda: self.execute(action))
        return button

    def translate_ui(self):
        self.setWindowTitle('' if sys.platform == 'darwin' else self.text(PANEL_TITLE))
        self.setAccessibleName(self.text(PANEL_TITLE))
        QApplication.setApplicationDisplayName(self.text(PANEL_TITLE))
        self.help_button.set_help(self.text('使用说明'), self.text(INTRO) + '\n' + self.text(ACCOUNT_SCOPE))
        for widget, source, prefix in self.text_widgets:
            widget.setText(prefix + self.text(source))
        for index, source in enumerate(THEME_OPTIONS):
            self.theme.setItemText(index, self.text(source))
        for combo, source in ((self.theme, '主题'), (self.language_combo, '语言')):
            combo.setAccessibleName(self.text(source))
            combo.setToolTip(self.text(source))
        self.list.setToolTip(self.text('双击账户切换。右键可启动 Codex、切换账户或更改备注。'))
        self.layout_heading()
        self.refresh(self.notice)

    def layout_heading(self):
        """窄窗口或长译名时，两个选择器一起移到第二行。"""
        self.title_row.invalidate()
        self.preferences.invalidate()
        width = self.title_row.sizeHint().width() + self.preferences.sizeHint().width()
        margins = self.layout().contentsMargins()
        fits = width + self.heading.spacing() <= self.width() - margins.left() - margins.right()
        direction = QHBoxLayout.Direction
        self.heading.setDirection(direction.LeftToRight if fits else direction.TopToBottom)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.height() < 580
        self.layout().setSpacing(4 if compact else 8)
        self.form.setVerticalSpacing(4 if compact else 8)
        self.layout_heading()
        self.help_button.popup.hide()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            if self.backdrop.decorated:
                paint_glass(painter, self.rect(), self.backdrop.dark, self.backdrop.translucent)
            else:
                painter.fillRect(event.rect(), self.palette().window())

    def style_panel(self, decorated, dark):
        self.setStyleSheet(glass_controls(dark) if decorated else '')
        self.layout_heading()
        self.update()

    def change_language(self):
        self.language = self.language_combo.currentData()
        self.settings.setValue('language', self.language)
        self.translate_ui()

    def prompt_text(self, title, label, echo=QLineEdit.EchoMode.Normal, text=''):
        dialog = QInputDialog(self)
        dialog.setWindowTitle(self.text(title))
        dialog.setLabelText(self.text(label))
        dialog.setTextEchoMode(echo)
        dialog.setTextValue(text)
        dialog.setOkButtonText(self.text('确定'))
        dialog.setCancelButtonText(self.text('取消'))
        accepted = bool(dialog.exec())
        return dialog.textValue() if accepted else '', accepted

    def message(self, title, body, *, confirm=False, red_question=False):
        dialog = QMessageBox(self)
        dialog.setOption(QMessageBox.Option.DontUseNativeDialog)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setWindowTitle(self.text(title))
        dialog.setText(self.text(body))
        if confirm:
            yes = dialog.addButton(self.text('是'), QMessageBox.ButtonRole.YesRole)
            no = dialog.addButton(self.text('否'), QMessageBox.ButtonRole.NoRole)
            style_confirmation(yes, no)
            if red_question:
                size = dialog.style().pixelMetric(QStyle.PixelMetric.PM_MessageBoxIconSize)
                scale = dialog.devicePixelRatioF()
                pixels = round(size * scale)
                icon = QPixmap(pixels, pixels)
                icon.setDevicePixelRatio(scale)
                icon.fill(Qt.GlobalColor.transparent)
                font = dialog.font()
                font.setPixelSize(size)
                font.setBold(True)
                with QPainter(icon) as painter:
                    painter.setFont(font)
                    painter.setPen(QColor('#e53935'))
                    painter.drawText(0, 0, size, size, Qt.AlignmentFlag.AlignCenter, '?')
                dialog.setIconPixmap(icon)
            else:
                dialog.setIcon(QMessageBox.Icon.Question)
            dialog.setDefaultButton(no)
            dialog.setEscapeButton(no)
            dialog.exec()
            return dialog.clickedButton() is yes
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.addButton(self.text('确定'), QMessageBox.ButtonRole.AcceptRole)
        dialog.exec()
        return False

    def execute(self, action):
        """不展示底层异常正文，避免第三方异常包含凭据。"""
        try:
            action()
        except SwitchError as error:
            self.message('操作未完成', str(error))
        except Exception:
            self.message('操作未完成', '操作失败，未输出凭据。请检查当前登录账户，必要时完整退出 Codex 后选择原账户切换。')

    def initial_codex_home(self):
        """恢复用户选择，清理旧版误保存的打包验收目录。"""
        if self.codex_home_override is not None:
            return self.codex_home_override
        saved_home = self.settings.value('codex_home', '', type=str)
        if saved_home:
            path = Path(saved_home).expanduser()
            temporary_roots = {Path(tempfile.gettempdir()).resolve()}
            if sys.platform == 'darwin':
                temporary_roots.add(Path('/tmp').resolve())
            stale_smoke_home = (
                path.name == 'codex'
                and path.parent.name.startswith('codex-switcher-packaged-smoke.')
                and path.is_absolute()
                and not path.parent.exists()
                and not path.parent.is_symlink()
                and path.parent.parent.resolve() in temporary_roots
            )
            if not stale_smoke_home:
                return path
            self.settings.remove('codex_home')
            self.settings.sync()
        return Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser()

    def engine(self):
        if not self.vault:
            raise SwitchError('请先解锁账户库。')
        home = Path(self.home.text()).expanduser().absolute()
        return FileSwitcher(home, self.vault, require_stopped)

    def save_switch_paths(self, home, program):
        """成功后保存正式窗口中的路径，命令行覆盖只在本次启动生效。"""
        if self.codex_home_override is None:
            self.settings.setValue('codex_home', str(home))
            self.settings.setValue('program', str(program))

    def selected_key(self):
        items = self.list.selectedItems()
        if self.vault and len(items) == 1:
            key = items[0].data(Qt.ItemDataRole.UserRole)
            if key in self.vault.data['profiles']:
                return key
        return None

    def selected(self):
        key = self.selected_key()
        if key is None:
            raise SwitchError('请选择账户。')
        return key

    def update_actions(self):
        idle = self.login_process is None and self.switch_worker is None
        ready = self.vault is not None and idle
        self.unlock_button.setEnabled(idle)
        self.reload_button.setEnabled(idle)
        self.password_protection.setEnabled(ready)
        self.buttons[0].setEnabled(ready)
        self.buttons[1].setEnabled(ready)
        self.buttons[2].setEnabled(ready and self.selected_key() is not None)
        self.cancel_button.setVisible(self.login_process is not None)
        self.cancel_button.setEnabled(self.login_process is not None and self.login_cancelled is None)

    def open_without_password(self):
        path = self.data_dir / 'accounts.enc'
        if Vault.needs_password(path):
            self.refresh()
            return
        self.open_vault(path)

    def open_vault(self, path, password=None, notice=None):
        vault = Vault(path, password)
        if not path.exists():
            vault.save()
        self.vault = vault
        self.sync_protection()
        self.refresh(notice)

    def sync_protection(self):
        self.password_protection.blockSignals(True)
        self.password_protection.setChecked(bool(self.vault and self.vault.protected))
        self.password_protection.blockSignals(False)

    def unlock(self):
        if self.login_process:
            raise SwitchError('先完成或取消正在进行的授权。')
        if self.vault:
            self.refresh('账户库已打开，已刷新账户列表。')
            return
        path = self.data_dir / 'accounts.enc'
        if Vault.needs_password(path):
            password, ok = self.prompt_text('解锁账户库', '输入原口令：', QLineEdit.EchoMode.Password)
            if ok:
                self.open_vault(path, password, '账户库已解锁。')
        else:
            self.open_vault(path, notice='账户库已打开，已刷新账户列表。')

    def change_protection(self, enabled):
        def change():
            if self.login_process:
                raise SwitchError('先完成或取消正在进行的授权。')
            if not self.vault:
                raise SwitchError('先打开或解锁账户库。')
            password = None
            if enabled:
                password, ok = self.prompt_text('启用口令保护', '设置口令（至少 12 字符）：', QLineEdit.EchoMode.Password)
                if not ok:
                    return
                again, ok = self.prompt_text('确认口令', '再次输入：', QLineEdit.EchoMode.Password)
                if not ok:
                    return
                if password != again:
                    raise SwitchError('两次口令不一致。')
                if len(password) < 12:
                    raise SwitchError('启用口令保护时，口令至少 12 个字符。')
            self.vault.set_password(password)
            self.refresh()
        try:
            self.execute(change)
        finally:
            self.sync_protection()

    def refresh(self, notice=None, *, selection=None):
        selected = self.selected_key() if selection is None else selection
        self.notice = notice
        scrollbar = self.list.verticalScrollBar()
        position = scrollbar.value()
        self.list.clear()
        home = Path(self.home.text()).expanduser()
        try:
            current_key = identity((home / 'auth.json').read_bytes())['key']
        except (OSError, SwitchError):
            current_key = None
        selected_item = None
        if self.vault:
            for key, profile in self.vault.data['profiles'].items():
                parts = [profile['label'], profile['email']]
                if profile['email'] == '未提供邮箱':
                    parts[1] = self.text('未提供邮箱')
                if current_key == key:
                    parts.append(self.text('当前缓存'))
                item = QListWidgetItem(' · '.join(parts))
                item.setData(Qt.ItemDataRole.UserRole, key)
                self.list.addItem(item)
                if key == selected:
                    selected_item = item
        if selected_item is not None:
            self.list.setCurrentItem(selected_item)
        scrollbar.setValue(position)
        self.account_view.setCurrentWidget(self.list if self.list.count() else self.empty_view)
        empty = '暂无已保存的账户' if self.vault else '账户库尚未打开。'
        self.empty_label.setText(self.text(empty))
        self.render_status()
        self.update_actions()

    def render_status(self):
        if self.login_process:
            message = ('正在取消浏览器授权…' if self.login_cancelled else
                       '正在等待浏览器授权。关闭浏览器后，请在此取消授权再重试。')
            self.status.setText(self.text(message))
            return
        if self.vault:
            messages = [
                self.notice or '账户库已打开。保存前请退出 Codex；双击切换会自动关闭并重启所选桌面应用。',
                '“当前缓存”仅代表本地文件身份，不代表桌面授权成功。',
                '口令保护已开启。' if self.vault.protected else '口令保护未开启：账户库以明文保存。',
            ]
        else:
            messages = ['账户库尚未打开，请点击打开 / 解锁账户库。']
            if self.notice:
                messages.insert(0, self.notice)
        self.status.setText('\n'.join(self.text(message) for message in messages))

    def choose_cli(self):
        path, _ = QFileDialog.getOpenFileName(self, self.text('选择 codex CLI / codex-cli 可执行程序'))
        if path:
            self.cli.setText(path)

    def enroll(self):
        """用独立 CODEX_HOME 授权，不登出正在使用的桌面账户。"""
        if self.login_process:
            raise SwitchError('已有浏览器授权进行中。')
        if self.vault is None:
            raise SwitchError('请先解锁账户库。')
        cli = Path(self.cli.text()).expanduser().absolute()
        if not cli.is_file() or (sys.platform == 'win32' and cli.suffix.lower() != '.exe'):
            raise SwitchError('请选择原生 Codex CLI 可执行程序；Windows 需要 .exe，不能选择 npm 的 .cmd。')
        label, ok = self.prompt_text('添加账户', '账户备注')
        if not ok or not label.strip():
            return
        self.settings.setValue('cli', str(cli))
        self.login_temp = tempfile.TemporaryDirectory(prefix='enroll-', dir=self.data_dir)
        process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('CODEX_HOME', self.login_temp.name)
        for key in ('OPENAI_API_KEY', 'CODEX_API_KEY', 'CODEX_ACCESS_TOKEN'):
            env.remove(key)
        process.setProcessEnvironment(env)
        process.setProgram(str(cli))
        process.setArguments(['login', '-c', 'cli_auth_credentials_store="file"'])
        process.readyReadStandardOutput.connect(lambda: process.readAllStandardOutput())
        process.readyReadStandardError.connect(lambda: process.readAllStandardError())
        process.started.connect(lambda: process.kill() if self.login_cancelled else None)
        process.finished.connect(lambda code, state: self.finish_enrollment(process, label, code, state))
        process.errorOccurred.connect(
            lambda error: self.finish_enrollment(process, label, -1, QProcess.ExitStatus.CrashExit)
            if error == QProcess.ProcessError.FailedToStart else None
        )
        self.login_cancelled = None
        self.login_process = process
        self.render_status()
        self.update_actions()
        self.login_timer.start(ENROLLMENT_TIMEOUT_MS)
        process.start()

    def cancel_enrollment(self):
        self.stop_enrollment('已取消本次浏览器授权，可以重新添加账户。')

    def expire_enrollment(self):
        self.stop_enrollment('浏览器授权超时，可以重新添加账户。')

    def stop_enrollment(self, notice):
        if self.login_process is None or self.login_cancelled:
            return
        self.login_cancelled = notice
        self.login_timer.stop()
        self.render_status()
        self.update_actions()
        self.login_process.kill()

    def finish_enrollment(self, process, label, code, state):
        if self.login_process is not process:
            return
        notice = self.login_cancelled

        def finish():
            nonlocal notice
            try:
                if notice:
                    return
                if code != 0 or state != QProcess.ExitStatus.NormalExit:
                    raise SwitchError('浏览器授权未完成或 CLI 启动失败；当前桌面登录文件未修改。')
                raw = (Path(self.login_temp.name) / 'auth.json').read_bytes()
                self.vault.capture(label, raw)
                notice = '账户已保存。'
            finally:
                self.login_timer.stop()
                self.login_process = None
                self.login_cancelled = None
                try:
                    self.login_temp.cleanup()
                finally:
                    self.login_temp = None
                    process.deleteLater()
                    self.refresh(notice)
                    if self.close_after_enrollment:
                        self.close_after_enrollment = False
                        QTimer.singleShot(0, self.close)
        self.execute(finish)

    def closeEvent(self, event):
        if self.switch_worker:
            event.ignore()
            return
        if self.login_process:
            if not self.login_cancelled and not self.message(
                '取消授权', '浏览器授权仍在进行，取消本次添加并关闭工具？', confirm=True,
            ):
                event.ignore()
                return
            if self.login_process:
                self.close_after_enrollment = True
                self.cancel_enrollment()
                event.ignore()
                return
        event.accept()

    def account_menu(self, position):
        """账户菜单保留切换入口，空白处可刷新缓存。"""
        item = self.list.itemAt(position)
        if self.login_process or self.switch_worker:
            return
        if item is None:
            menu = QMenu(self)
            action = menu.addAction(self.text('刷新缓存状态'))
            action.triggered.connect(lambda checked=False: self.execute(self.refresh))
            menu.exec(self.list.viewport().mapToGlobal(position))
            return
        if self.vault is None:
            return
        self.list.setCurrentItem(item)
        key = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        switch_action = menu.addAction(self.text('切换账户并启动 Codex'))
        switch_action.triggered.connect(lambda checked=False: self.execute(lambda: self.switch_item(item)))
        launch_action = menu.addAction(self.text('启动 Codex'))
        launch_action.triggered.connect(lambda: self.execute(self.launch_current))
        action = menu.addAction(self.text('更改备注'))
        action.triggered.connect(lambda checked=False: self.execute(lambda: self.rename_account(key)))
        menu.addSeparator()
        refresh_action = menu.addAction(self.text('刷新缓存状态'))
        refresh_action.triggered.connect(lambda checked=False: self.execute(self.refresh))
        menu.exec(self.list.viewport().mapToGlobal(position))

    def switch_item(self, item):
        """双击和右键使用同一账户目标及原有切换确认。"""
        if self.login_process:
            raise SwitchError('先完成或取消正在进行的授权。')
        if not self.vault or item.listWidget() is not self.list:
            raise SwitchError('请选择已打开账户库中的账户。')
        self.list.setCurrentItem(item)
        self.switch()

    def rename_account(self, key):
        if self.login_process:
            raise SwitchError('先完成或取消正在进行的授权。')
        if not self.vault or key not in self.vault.data['profiles']:
            raise SwitchError('目标账户不存在或账户库未解锁。')
        old = self.vault.data['profiles'][key]['label']
        label, ok = self.prompt_text('更改备注', '账户备注', text=old)
        if not ok:
            return
        self.vault.rename(key, label)
        self.refresh(selection=key)

    def capture(self):
        label, ok = self.prompt_text('保存当前账户', '账户备注')
        if ok:
            engine = self.engine()
            engine.capture(label)
            self.save_switch_paths(engine.home, self.program.text())
            self.refresh()

    def desktop_program(self):
        program = Path(self.program.text()).expanduser().absolute()
        suffix = '.app' if sys.platform == 'darwin' else '.exe'
        if program.suffix.lower() != suffix or not program.exists():
            raise SwitchError('先选择有效的桌面应用路径。')
        return program

    def launch_current(self):
        program = self.desktop_program()
        self.settings.setValue('program', str(program))
        self.start_desktop_worker(program)

    def recheck_clients(self, clients):
        dialog = QMessageBox(self)
        dialog.setOption(QMessageBox.Option.DontUseNativeDialog)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle(self.text('切换账户'))
        dialog.setText(self.text('以下客户端仍在运行'))
        lines = [f'{name}  (PID {pid})' for pid, name in clients]
        if len(lines) > 6:
            dialog.setDetailedText('\n'.join(lines))
            lines = lines[:6] + ['…']
        lines.extend(['', self.text('请先保存工作并完全退出列出的客户端，再点“重新检查”。')])
        if sys.platform == 'darwin' and any(name == VSCODE_CLIENT for _, name in clients):
            lines.append(self.text('在 Mac 上，切到 VS Code 后按 ⌘Q 退出。'))
        lines.append(self.text('切换器未关闭桌面应用，也未更改登录文件。'))
        dialog.setInformativeText('\n'.join(lines))
        retry = dialog.addButton(self.text('重新检查'), QMessageBox.ButtonRole.AcceptRole)
        cancel = dialog.addButton(self.text('取消'), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        recheck = dialog.clickedButton() is retry
        dialog.deleteLater()
        return recheck

    def switch(self):
        if self.switch_worker or self.login_process:
            raise SwitchError('账户切换正在进行。')
        key = self.selected()
        engine = self.engine()
        while True:
            program = self.desktop_program()
            engine.check_storage()
            who = identity(engine.auth.read_bytes())
            if who['key'] == key:
                raise SwitchError('当前缓存已经是该账户，无需切换。')
            if who['key'] not in self.vault.data['profiles']:
                raise SwitchError('请先保存当前账户。')
            try:
                require_stopped(excluding=app_processes(program))
                break
            except ClientsRunning as error:
                if not self.recheck_clients(error.clients):
                    return
        if self.message('切换账户', '将自动关闭所选 ChatGPT / Codex、保存最新登录态、切换账户并重启。\n'
                        '正在运行的任务会被中断；应用无法正常退出时会清理其残留进程。继续？',
                        confirm=True, red_question=True):
            self.start_desktop_worker(program, engine, key)

    def start_desktop_worker(self, program, engine=None, key=None):
        if self.switch_worker or self.login_process:
            raise SwitchError('请等待当前操作完成。')
        worker = SwitchWorker(engine, key, program, self)
        self.switch_worker = worker
        self.setEnabled(False)
        launching = engine is None
        self.status.setText(self.text('正在启动 Codex…' if launching else
                                      '正在关闭桌面应用、切换账户并重启，请稍候…'))
        failure_title = '启动未完成' if launching else '切换未完成'
        success = '已请求启动 Codex。' if launching else '已切换本地账户并请求启动 Codex。'

        def complete(error):
            if not error and engine is not None:
                self.save_switch_paths(engine.home, program)
            self.setEnabled(True)
            self.refresh(None if error else success)
            if error:
                self.message(failure_title, error)
        worker.completed.connect(complete)
        worker.finished.connect(self.switch_finished)
        worker.start()

    def switch_finished(self):
        worker = self.switch_worker
        self.switch_worker = None
        self.update_actions()
        if worker:
            worker.deleteLater()

    def delete(self):
        key = self.selected()
        if self.message('删除保存', '只删除本工具账户库内的保存，不登出或撤销账户。继续？', confirm=True):
            profiles = self.vault.data['profiles']
            profile = profiles.pop(key)
            try:
                self.vault.save()
            except Exception:
                profiles[key] = profile
                raise
            self.refresh()

    def choose_program(self):
        directory = '/Applications' if sys.platform == 'darwin' else ''
        file_type = '应用 (*.app)' if sys.platform == 'darwin' else '应用 (*.exe)'
        path, _ = QFileDialog.getOpenFileName(self, self.text('选择 Codex 桌面应用'), directory, self.text(file_type))
        if path:
            self.program.setText(path)

    def apply_theme(self):
        self.settings.setValue('theme', self.theme.currentIndex())
        self.update_appearance()

    def update_appearance(self):
        mode = self.theme.currentIndex()
        dark = apply_appearance(mode)
        self.help_button.update_colors()
        self.backdrop.apply(mode == GLASS, dark)

    def system_theme_changed(self):
        if self.theme.currentIndex() in (0, GLASS):
            self.update_appearance()


def main(argv=None):
    parser = argparse.ArgumentParser(description=PANEL_TITLE)
    parser.add_argument('--codex-home', type=Path, help='仅为本次启动指定 Codex 数据目录')
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    home = args.codex_home.expanduser().absolute() if args.codex_home is not None else None
    app = QApplication([sys.argv[0]])
    app.setStyle('Fusion')
    app.setOrganizationName('Jobs')
    app.setApplicationName('CodexAccountSwitcher')
    app.setApplicationDisplayName(PANEL_TITLE)
    data_dir = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    data_dir.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(data_dir / 'instance.lock'))
    if not lock.tryLock(0):
        QMessageBox.warning(None, '已有实例', '账户切换器已经运行。')
        return 1
    window = Window(data_dir, codex_home_override=home)
    window.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
