# build.py | JobsScreenCapture
# Created by Jobs on 2026年12月10日，星期四.
"""在本机打包 Jobs Screen Capture，验证产物并更新交付入口。"""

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
    # Terminal.app 保留原配色，避免 OSC 探测影响按键和 ANSI 文本样式。
    if [ "${TERM_PROGRAM:-}" = Apple_Terminal ]; then
        exec "$@"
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

import sys

# JOBS_INPUT_CHOICE_STYLE_BEGIN
# 仅渲染终端提示选项；输入、默认值、EOF 和取消继续由原调用负责。
import os as _jobs_prompt_os
import re as _jobs_prompt_re
import sys as _jobs_prompt_sys


"""Inlineable native Python URL display helpers; no I/O or environment mutation."""
import re as _jobs_url_re


# 只提取展示副本中的URL；查询、编码和配对括号保持原文。
def jobs_url_ranges(text):
    pattern = r'''[A-Za-z][A-Za-z0-9+.-]*://[^\s<>"'\x1b]+'''
    punctuation = '，。；：！？、（）【】《》「」『』“”‘’'
    result = []
    offset = 0
    while True:
        match = _jobs_url_re.search(pattern, text[offset:])
        if match is None:
            return result
        start = offset + match.start()
        url = match.group()
        for mark in punctuation:
            at = url.find(mark)
            if at >= 0:
                url = url[:at]
        while url:
            last = url[-1]
            unmatched = any(last == close and url.count(close) > url.count(opening)
                            for opening, close in (('(', ')'), ('[', ']'), ('{', '}')))
            if last in '.,;:!?' or unmatched:
                url = url[:-1]
            else:
                break
        result.append((start, start + len(url)))
        offset = start + len(url)



# 只给展示字符串着色，ANSI单独映射到可见字符，原上下文样式按顺序恢复。
def jobs_url_render(text, color=False):
    control = _jobs_url_re.compile(r'\x1b\][^\x1b\x07]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]')
    sgr = _jobs_url_re.compile(r'\x1b\[[0-9;:]*m')
    value = control.sub(lambda match: match.group() if color and sgr.fullmatch(match.group()) else '', str(text))
    if not color:
        return value
    styles, pieces, length, offset = {}, [], 0, 0
    for match in sgr.finditer(value):
        part = value[offset:match.start()]
        pieces.append(part)
        length += len(part)
        styles[length] = styles.get(length, '') + match.group()
        offset = match.end()
    pieces.append(value[offset:])
    visible = ''.join(pieces)
    ranges = jobs_url_ranges(visible)
    starts = {start for start, _ in ranges}
    ends = {end - 1 for _, end in ranges}
    active, output, in_url = '', [], False
    for index in range(len(visible) + 1):
        if index in styles:
            tokens = styles[index]
            output.append(tokens)
            for match in sgr.finditer(tokens):
                token = match.group()
                fields = token[2:-1].split(';')
                reset, item = token == '\x1b[m', 0
                while item < len(fields):
                    field = fields[item]
                    if field == '0':
                        reset = True
                    if field in ('38', '48', '58') and item + 1 < len(fields):
                        mode = fields[item + 1]
                        item += 4 if mode == '2' else 2 if mode == '5' else 0
                    item += 1
                if reset:
                    active = ''
                active += token
            if in_url:
                output.append('\x1b[32;4m')
        if index == len(visible):
            break
        if index in starts:
            output.append('\x1b[32;4m')
            in_url = True
        output.append(visible[index])
        if index in ends:
            output.extend(('\x1b[0m', active))
            in_url = False
    return ''.join(output)


def jobs_prompt_render(text, stream=None, question=False, *, tone=None):
    """根据终端能力显示完整输入提示，普通输出保留 URL 样式。"""
    stream = _jobs_prompt_sys.stdout if stream is None else stream
    plain = jobs_url_render(text, color=False)
    environment = _jobs_prompt_os.environ
    if ('NO_COLOR' in environment or (not environment.get('TERM') and _jobs_prompt_os.name != 'nt') or
            environment.get('TERM') == 'dumb' or environment.get('PLAIN_OUTPUT') == '1' or
            environment.get('IS_SOURCETREE_RUNTIME') == '1' or
            any(key.upper().startswith(('SOURCETREE', 'SOURCE_TREE')) for key in environment) or
            not _jobs_prompt_sys.stdin.isatty() or not stream.isatty()):
        return plain
    if _jobs_prompt_os.name == 'nt':
        import ctypes
        import msvcrt
        mode = ctypes.c_ulong()
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
        if not ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)) or not mode.value & 4:
            return plain
    if question:
        return f'\x1b[1;31m{plain}\x1b[0m' if plain else plain
    if tone:
        code = {'intro': '0;32', 'success': '1;32', 'warning': '1;33',
                'error': '1;31', 'info': '1;34'}[tone]
        lines = []
        for index, line in enumerate(plain.split('\n')):
            color = '1;32' if tone == 'intro' and index == 0 else code
            lines.append(f'\x1b[{color}m{line}\x1b[0m' if line else '')
        text = '\n'.join(lines)
    return jobs_url_render(text, color=True)


# 终端样式只用于本次展示，调用端保留原始日志。
def jobs_prompt_print(*values, sep=' ', end='\n', file=None, flush=False, tone=None):
    stream = _jobs_prompt_sys.stdout if file is None else file
    print(jobs_prompt_render(sep.join(str(value) for value in values), stream, tone=tone), end=end, file=stream, flush=flush)
# JOBS_INPUT_CHOICE_STYLE_END

import argparse
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
from uuid import uuid4
import zipfile

NAME = "JobsScreenCapture"
BUNDLE_ID = "com.jobskits.screencapture"
MAC_SIGNER_ENV = "JOBS_SCREEN_CAPTURE_MAC_SIGNING_IDENTITY"
PROJECT = Path(__file__).absolute().parents[2]
DELIVERY = PROJECT.parent
SPEC = PROJECT / f"{NAME}.spec"
LOG = Path(tempfile.gettempdir()) / f"{NAME}-build.log"
MAC = sys.platform == "darwin"
WINDOWS = sys.platform == "win32"
REQUIREMENTS = [
    ("PySide6-Essentials", "PySide6-Essentials>=6.8,<7", (6, 8), (7, 0)),
    ("PySide6-Addons", "PySide6-Addons>=6.8,<7", (6, 8), (7, 0)),
    ("av", "av>=16,<19", (16, 0), (19, 0)),
    ("PyInstaller", "PyInstaller>=6.19,<7", (6, 19), (7, 0)),
]
if MAC:
    REQUIREMENTS.append(("pyobjc-framework-ScreenCaptureKit", "pyobjc-framework-ScreenCaptureKit>=11,<14", (11, 0), (14, 0)))
elif WINDOWS:
    REQUIREMENTS.append(("PyAudioWPatch", "PyAudioWPatch>=0.2.12.9,<0.3", (0, 2, 12, 9), (0, 3)))
PROBE = r"""
from importlib import metadata
import json
import re
import sys
checks = %r
missing = set()
for name, requirement, minimum, maximum in checks:
    try:
        numbers = re.match(r"\d+(?:\.\d+)+", metadata.version(name))
        version = tuple(map(int, numbers.group().split(".")))
        if not minimum <= version < maximum:
            missing.add(requirement)
    except (metadata.PackageNotFoundError, AttributeError):
        missing.add(requirement)
try:
    from PySide6 import QtWidgets, QtNetwork, QtMultimedia
    QtMultimedia.QScreenCapture
except (ImportError, AttributeError, OSError):
    missing.update(check[1] for check in checks[:2])
try:
    import av
    av.codec.Codec("libx264", "w")
except (ImportError, OSError, ValueError):
    missing.add(checks[2][1])
try:
    if sys.platform == "darwin":
        from ScreenCaptureKit import SCStreamConfiguration
    elif sys.platform == "win32":
        from pyaudiowpatch import PyAudio
except (ImportError, OSError):
    missing.add(checks[-1][1])
print(json.dumps(sorted(missing)))
"""


class Cancelled(RuntimeError):
    """User declined the build or dependency installation."""


def configure_output():
    if WINDOWS:
        for stream in (sys.stdout, sys.stderr):
            if stream is not None and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def describe_build():
    jobs_prompt_print(
        f"Jobs Screen Capture · 双端本机打包\n"
        f"目标：{DELIVERY / 'dist'}\n"
        "MacOS 生成 APP / DMG，WindowsOS 生成 EXE 目录 / ZIP。\n"
        "构建前将清理本工具 dist 内旧产物，只移除指向该目录的本工具旧快捷入口。\n"
        "缺少依赖时会先提示。安装范围为本工具 .venv，健康依赖直接复用。\n"
        "成功后更新第一层快捷入口，打开本次产物目录并启动 APP / EXE。\n"
        f"日志：{LOG}",
        flush=True,
        tone='intro',
    )


def confirm(message):
    if not sys.stdin.isatty():
        raise Cancelled("没有可交互的终端输入，无法确认。")
    prompt = jobs_prompt_render(f"{message}（直接回车继续，输入任意字符取消）", question=True)
    try:
        answer = input(prompt)
    except EOFError as error:
        raise Cancelled("输入已结束。") from error
    if answer:
        raise Cancelled("已取消。")


def run(command, *, cwd=PROJECT, extra_env=None, timeout=None):
    args = list(map(str, command))
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    environment.update(extra_env or {})
    logging.info("执行 %s", subprocess.list2cmdline(args))
    if timeout is not None:
        result = subprocess.run(
            args, cwd=cwd, env=environment, timeout=timeout, check=False, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
        )
        if result.stdout:
            jobs_prompt_print(result.stdout, end="", flush=True)
            logging.info("%s", result.stdout.rstrip())
        result.check_returncode()
        return
    with subprocess.Popen(
        args, cwd=cwd, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    ) as process:
        try:
            for line in process.stdout:
                jobs_prompt_print(line, end="", flush=True)
                logging.info("%s", line.rstrip())
        except KeyboardInterrupt:
            process.terminate()
            raise
        if process.wait() != 0:
            raise subprocess.CalledProcessError(process.returncode, args)


def validate_directories():
    if PROJECT.name != NAME or PROJECT.resolve() != PROJECT or DELIVERY.resolve() != DELIVERY:
        raise RuntimeError(f"构建源目录必须为真实的 {NAME} 工程：{PROJECT}")
    if DELIVERY.parent == DELIVERY or not (PROJECT / "pyproject.toml").is_file():
        raise RuntimeError("工程目录不完整。")
    if not SPEC.is_file() or not (PROJECT / "scripts/launch.py/launch.py").is_file():
        raise RuntimeError("缺少 PyInstaller 配置或启动脚本。")
    dist = DELIVERY / "dist"
    if dist.resolve() != dist or dist.is_symlink() or (dist.exists() and not dist.is_dir()):
        raise RuntimeError(f"拒绝清理或写入异常的 dist：{dist}")
    return dist


@contextmanager
def build_lock():
    # The OS releases this lock when the builder exits or crashes.
    digest = sha256(os.fsencode(str(DELIVERY))).hexdigest()[:24]
    lock = Path(tempfile.gettempdir()) / f"{NAME}-{digest}.lock"
    with lock.open("a+b") as file:
        file.seek(0, os.SEEK_END)
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        try:
            if WINDOWS:
                import msvcrt
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("当前工程另有构建正在运行。") from error
        yield


def check_platform():
    if not (MAC or WINDOWS) or not (3, 11) <= sys.version_info[:2] < (3, 15):
        raise RuntimeError("请在 MacOS 或 WindowsOS 使用 Python 3.11 至 3.14 运行。")
    commands = (
        ("hdiutil", "codesign", "open") if MAC else ("powershell.exe", "explorer.exe")
    )
    for command in commands:
        if shutil.which(command) is None:
            raise RuntimeError(f"缺少构建所需系统命令：{command}")


def check_mac_signer():
    if not MAC:
        return
    signer = os.environ.get(MAC_SIGNER_ENV, "").strip()
    if not signer:
        jobs_prompt_print("本次使用临时签名。若旧录屏授权仍显示开启，重建后需为新成品重新授权。", tone='warning')
        return
    found = subprocess.run(
        ["/usr/bin/security", "find-identity", "-v", "-p", "codesigning"],
        capture_output=True, check=True, text=True,
    )
    identities = re.findall(r'^\s*\d+\)\s+([0-9A-Fa-f]{40})\s+"([^"\n]+)"', found.stdout, re.M)
    matches = [fingerprint for fingerprint, name in identities
               if signer.casefold() == fingerprint.casefold() or signer == name]
    if len(matches) != 1:
        raise RuntimeError(f"{MAC_SIGNER_ENV} 必须唯一匹配钥匙串中的有效代码签名身份，可指定证书指纹。")
    os.environ[MAC_SIGNER_ENV] = matches[0]
    jobs_prompt_print("本次使用明确指定的 MacOS 代码签名身份。", tone='info')


def runtime_ok(python):
    if not python.exists():
        return False
    return subprocess.run(
        [str(python), "-c", "import sys; assert (3,11) <= sys.version_info[:2] < (3,15)"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def missing_dependencies(python):
    result = subprocess.run(
        [str(python), "-c", PROBE % (REQUIREMENTS,)], cwd=PROJECT, capture_output=True,
        encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise RuntimeError(f"构建环境自检失败：{python}\n{result.stderr}")
    return json.loads(result.stdout)


def jobs_package_source(official, mirror, sample, marker):
    """仅读取出口地区，测公共索引后再安装一次，保持原有版本锁和校验。"""
    import time

    def fetch(url, limit):
        try:
            response = subprocess.run(
                ["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                 "--connect-timeout", "2", "--max-time", "4", "--max-filesize", str(limit), url],
                capture_output=True, timeout=6,
            )
        except (OSError, subprocess.TimeoutExpired):
            return b""
        if response.returncode in (130, -2):
            raise KeyboardInterrupt
        return response.stdout if not response.returncode else b""

    region = os.getenv("JOBS_DOWNLOAD_REGION", "").upper()
    if not region:
        trace = fetch("https://www.cloudflare.com/cdn-cgi/trace", 4096)
        codes = [row[4:] for row in trace.splitlines() if row.startswith(b"loc=")]
        region = codes[0].decode("ascii", "replace") if len(codes) == 1 else ""
    if region != "OVERSEAS" and (len(region) != 2 or not region.isascii() or not region.isalpha() or region in ("XX", "T1")):
        region = "unknown"
    best, fastest = "", 0
    for origin in ((mirror, official) if region == "CN" else (official,)):
        start = time.monotonic()
        payload = fetch(origin + sample, 1048576)
        elapsed = max(time.monotonic() - start, 0.001)
        if marker not in payload:
            continue
        speed = len(payload) / elapsed
        if speed > fastest:
            best, fastest = origin, speed
        if speed >= 32768 or (len(payload) < 16384 and elapsed < 1):
            break
    display_source = best or "未取得有效样本，沿用原配置"
    if (best.startswith(("https://", "http://")) and sys.stderr and sys.stderr.isatty()
            and "NO_COLOR" not in os.environ and os.getenv("TERM") not in (None, "", "dumb")
            and os.getenv("PLAIN_OUTPUT") != "1" and os.getenv("IS_SOURCETREE_RUNTIME") != "1"
            and not any(key.upper().startswith(("SOURCETREE", "SOURCE_TREE")) for key in os.environ)):
        display_source = f"\033[34;4m{best}\033[0m"
    print(f"下载出口 {region} · {display_source}", file=sys.stderr)
    return best


def jobs_pip_args(python):
    if any(key in os.environ for key in (
        "PIP_CONFIG_FILE", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_FIND_LINKS", "PIP_NO_INDEX",
        "PIP_PROXY", "PIP_TRUSTED_HOST", "UV_INDEX", "UV_DEFAULT_INDEX", "UV_INDEX_URL", "UV_OFFLINE",
    )):
        return []
    try:
        config = subprocess.run([str(python), "-I", "-B", "-m", "pip", "config", "list"],
                                capture_output=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if config.returncode in (130, -2):
        raise KeyboardInterrupt
    if config.returncode or any(key in config.stdout.lower() for key in (
        b"index-url", b"no-index", b"find-links", b"trusted-host", b"proxy",
    )):
        return []
    index = jobs_package_source("https://pypi.org/simple", "https://pypi.tuna.tsinghua.edu.cn/simple",
                                "/pip/", b".whl")
    return ["--index-url", index + "/"] if index else []


def prepare_python():
    current = Path(sys.executable)
    if not missing_dependencies(current):
        jobs_prompt_print(f"✔ 复用健康构建环境 {current}", tone='success')
        return current

    environment = PROJECT / ".venv"
    if (environment.resolve() != environment or environment.is_symlink()
            or (environment.exists() and not environment.is_dir())):
        raise RuntimeError(f"拒绝修改异常的 .venv：{environment}")
    python = environment / ("Scripts/python.exe" if WINDOWS else "bin/python")
    adequate = runtime_ok(python)
    dependencies = missing_dependencies(python) if adequate else [item[1] for item in REQUIREMENTS]
    if not dependencies:
        jobs_prompt_print(f"✔ 复用本工具 .venv {python}", tone='success')
        return python

    jobs_prompt_print("需要在本工具虚拟环境准备：" + "、".join(dependencies), tone='warning')
    confirm("从当前 pip 配置的软件源安装必需依赖")
    if not adequate:
        backup = None
        if environment.exists():
            backup = PROJECT / f".venv-backup-{uuid4().hex[:10]}"
            environment.rename(backup)
            jobs_prompt_print(f"已备份旧环境至 {backup}", tone='success')
        try:
            run([current, "-m", "venv", environment])
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt):
            if environment.is_dir() and not environment.is_symlink():
                shutil.rmtree(environment)
            if backup is not None:
                backup.rename(environment)
            raise
    pip = subprocess.run([str(python), "-m", "pip", "--version"], capture_output=True)
    if pip.returncode:
        run([python, "-m", "ensurepip"])
    run([python, "-m", "pip", "install", *jobs_pip_args(python), "--disable-pip-version-check", *dependencies])
    remaining = missing_dependencies(python)
    if remaining:
        raise RuntimeError("安装后仍不可用：" + "、".join(remaining))
    return python


def check_app(output):
    if MAC:
        app = output / f"{NAME}.app"
        with (app / "Contents/Info.plist").open("rb") as file:
            info = plistlib.load(file)
        if info.get("LSUIElement") is not True or info.get("CFBundleIdentifier") != BUNDLE_ID:
            raise RuntimeError("APP 的 Bundle ID 或菜单栏应用配置不符。")
        executable = app / f"Contents/MacOS/{NAME}"
        if not os.access(executable, os.X_OK):
            raise RuntimeError(f"APP 主程序不可执行：{executable}")
        run(["codesign", "--verify", "--deep", "--strict", app])
    else:
        app = executable = output / NAME / f"{NAME}.exe"
        if not (executable.parent / "_internal").is_dir():
            raise RuntimeError("EXE 的 _internal 运行目录缺失。")
        with executable.open("rb") as file:
            if file.read(2) != b"MZ":
                raise RuntimeError("生成文件没有 Windows EXE 文件头。")
    if not executable.is_file() or not executable.stat().st_size:
        raise RuntimeError(f"未生成可运行的主程序：{executable}")
    jobs_prompt_print("正在验证冻结应用的图形与 MP4 编解码依赖…", tone='info')
    run([executable, "--self-test"], cwd=output, extra_env={"QT_QPA_PLATFORM": "offscreen"}, timeout=50)
    return app, executable


def pack(output, app, scratch):
    if MAC:
        stage = scratch / "dmg"
        stage.mkdir()
        shutil.copytree(app, stage / app.name, symlinks=True)
        (stage / "Applications").symlink_to("/Applications", target_is_directory=True)
        package = output / f"{NAME}.dmg"
        run(["hdiutil", "create", "-volname", NAME, "-srcfolder", stage, "-format", "UDZO", package])
        run(["hdiutil", "verify", package])
    else:
        package = output / f"{NAME}.zip"
        with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as zipped:
            for path in sorted(app.parent.rglob("*")):
                if path.is_file():
                    zipped.write(path, path.relative_to(output))
        with zipfile.ZipFile(package) as zipped:
            if zipped.testzip() or f"{NAME}/{NAME}.exe" not in zipped.namelist():
                raise RuntimeError("Windows ZIP 完整性校验失败。")
    if not package.is_file() or not package.stat().st_size:
        raise RuntimeError(f"分发包缺失：{package}")
    return package


def open_result(output, app, executable):
    if MAC:
        run(["open", output])
        run(["open", app])
    else:
        subprocess.Popen(["explorer.exe", str(output)])
        subprocess.Popen([str(executable)], cwd=executable.parent)


def build(python):
    sys.path.insert(0, str(PROJECT / "scripts/artifact_shortcuts.py"))
    from artifact_shortcuts import clear_shortcuts, publish_shortcuts

    dist = validate_directories()
    clear_shortcuts(DELIVERY)
    if dist.exists():
        shutil.rmtree(dist)
    output = dist / datetime.now().strftime("%Y.%m.%d %H-%M-%S")
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix=f"{NAME}-build-") as location:
        scratch = Path(location)
        frozen = scratch / "frozen"
        run([
            python, "-m", "PyInstaller", "--noconfirm", "--distpath", frozen,
            "--workpath", scratch / "work", SPEC,
        ])
        product = f"{NAME}.app" if MAC else NAME
        shutil.move(str(frozen / product), output)
        app, executable = check_app(output)
        package = pack(output, app, scratch)
        publish_shortcuts(DELIVERY, [app, package])
    jobs_prompt_print(f"✔ 构建与成品自检通过：{output}", tone='success')
    open_result(output, app, executable)


def main():
    configure_output()
    argparse.ArgumentParser(description=__doc__).parse_args()
    describe_build()
    confirm("确认构建并清理本工具旧产物")
    check_platform()
    validate_directories()
    logging.basicConfig(filename=LOG, encoding="utf-8", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    with build_lock():
        check_mac_signer()
        build(prepare_python())
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Cancelled, KeyboardInterrupt) as error:
        jobs_prompt_print(str(error) or "已取消。", file=sys.stderr, tone='warning')
        raise SystemExit(130) from None
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as error:
        if logging.getLogger().handlers:
            logging.exception("构建停止")
        jobs_prompt_print(f"✖ 构建停止：{error}\n日志：{LOG}", file=sys.stderr, tone='error')
        raise SystemExit(1) from None
