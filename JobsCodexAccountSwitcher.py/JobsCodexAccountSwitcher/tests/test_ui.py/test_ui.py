"""离屏验证外观和窗口，不写真实账户与偏好。Created by Jobs."""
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
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import unittest
import sys
import time
from unittest.mock import patch
from PySide6.QtCore import QSettings
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication
from jobs_codex_account_switcher.app import Window


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.temp.name)
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_four_modes_persistence_and_disabled_roles(self):
        window = Window(Path(self.temp.name), QSettings(str(Path(self.temp.name) / 'ui.ini'), QSettings.Format.IniFormat))
        self.assertEqual([window.theme.itemText(i) for i in range(window.theme.count())],
                         ['跟随系统', '白天', '黑夜', '液态玻璃'])
        for mode in (1, 2, 0, 3):
            window.theme.setCurrentIndex(mode)
            self.app.processEvents()
            palette = self.app.palette()
            self.assertNotEqual(palette.color(QPalette.ColorRole.Base), palette.color(QPalette.ColorRole.Text))
            self.assertNotEqual(palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text),
                                palette.color(QPalette.ColorRole.Base))
        window.close()
        second = Window(Path(self.temp.name), QSettings(str(Path(self.temp.name) / 'ui.ini'), QSettings.Format.IniFormat))
        self.assertEqual(second.theme.currentIndex(), 3)
        second.close()

    def test_macos_glass_keeps_native_window_buttons_clickable(self):
        """从窗框做命中测试，直接调用按钮动作会绕过遮挡它的原生视图。"""
        if self.app.platformName() != 'cocoa':
            self.skipTest('需要 macOS Cocoa 原生窗框')

        import ctypes as C
        from PySide6.QtTest import QTest
        from jobs_codex_account_switcher.appearance import GLASS

        class Point(C.Structure):
            _fields_ = [('x', C.c_double), ('y', C.c_double)]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prefs = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
            prefs.setValue('theme', GLASS)
            window = Window(root, prefs, codex_home_override=root)
            self.addCleanup(window.close)
            window.show()
            self.assertTrue(QTest.qWaitForWindowExposed(window))
            native = window.backdrop.native
            if not native.allowed():
                self.skipTest('系统辅助功能已关闭玻璃材质')
            self.assertTrue(window.backdrop.translucent)
            send = native.send
            content = int(window.winId())
            ns_window = send(content, 'window')
            for mode, width, height in ((GLASS, 820, 610), (1, 650, 520), (GLASS, 960, 680)):
                window.theme.setCurrentIndex(mode)
                window.resize(width, height)
                # 窗口暴露后，AppKit 还会在下一次绘制时调整标题栏层级。
                QTest.qWait(50)
                frame = send(content, 'superview')
                for index, name in enumerate(('关闭', '最小化', '缩放')):
                    with self.subTest(theme=mode, width=width, button=name):
                        button = send(ns_window, 'standardWindowButton:', C.c_ulong(index))
                        self.assertTrue(button)
                        self.assertTrue(send(button, 'isEnabled', result=C.c_bool))
                        size = send(button, 'intrinsicContentSize', result=Point)
                        center = send(button, 'convertPoint:toView:', Point(size.x / 2, size.y / 2),
                                      C.c_void_p(0), result=Point)
                        hit = send(frame, 'hitTest:', center)
                        self.assertTrue(hit and send(hit, 'isDescendantOf:', C.c_void_p(button),
                                                     result=C.c_bool))

    def test_glass_respects_accessibility_and_color_scheme_without_losing_state(self):
        from PySide6.QtCore import Qt
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prefs = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
            window = Window(root, prefs)
            native = Mock()
            native.update.side_effect = lambda panel, enabled, dark: enabled
            window.backdrop.native = native
            window.home.setText(str(root / 'custom'))
            with patch.object(self.app.styleHints(), 'colorScheme', return_value=Qt.ColorScheme.Light) as scheme:
                window.theme.setCurrentIndex(3)
                self.app.processEvents()
                self.assertTrue(window.backdrop.translucent)
                self.assertIn('QStackedWidget#accounts', window.styleSheet())
                self.assertGreater(window.palette().window().color().lightness(), 128)
                native.allowed.return_value = False
                window.backdrop.refresh()
                self.assertFalse(window.backdrop.translucent)
                self.assertFalse(window.styleSheet())
                scheme.return_value = Qt.ColorScheme.Dark
                window.system_theme_changed()
                self.app.processEvents()
                self.assertLess(window.palette().window().color().lightness(), 128)
                self.assertEqual(prefs.value('theme'), 3)
                self.assertEqual(window.home.text(), str(root / 'custom'))
                window.theme.setCurrentIndex(1)
                window.system_theme_changed()
                self.app.processEvents()
                self.assertGreater(window.palette().window().color().lightness(), 128)
                self.assertFalse(window.backdrop.timer.isActive())
            window.close()

    def test_glass_has_distinct_background_and_day_restores_plain_controls(self):
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            window.show()
            window.backdrop.native = Mock()
            window.backdrop.native.allowed.return_value = True
            window.backdrop.native.update.return_value = False
            for mode in (1, 3, 1):
                window.theme.setCurrentIndex(mode)
                self.app.processEvents()
                image = window.grab().toImage()
                left = image.pixelColor(6, image.height() // 2)
                right = image.pixelColor(image.width() - 6, image.height() // 2)
                if mode == 3:
                    self.assertGreater(abs(left.red() - right.red()) + abs(left.green() - right.green()), 30)
                else:
                    self.assertEqual(left, right)
                    self.assertFalse(window.styleSheet())
            window.close()

    def test_preference_popup_anchor_selection_and_keys(self):
        from PySide6.QtCore import QAbstractAnimation, QPoint, Qt
        from PySide6.QtTest import QTest

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prefs = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
            window = Window(root, prefs)
            window.resize(650, 520)
            window.theme.setCurrentIndex(3)
            window.show()
            self.app.processEvents()
            popup = window.preference_popup
            view = popup.view

            def finish_animation():
                # 直接采样中间帧与末帧，避免依赖本机刷新率或窗口焦点持续时间。
                animation = popup.animation
                self.assertEqual(animation.state(), QAbstractAnimation.State.Running)
                top = popup.y()
                animation.setCurrentTime(animation.duration() // 2)
                self.assertEqual(popup.y(), top)
                self.assertGreater(popup.height(), 0)
                self.assertLess(popup.height(), max(animation.startValue(), animation.endValue()))
                animation.setCurrentTime(animation.duration())
                self.assertEqual(popup.height(), animation.endValue())

            def open_menu(combo):
                QTest.mouseClick(combo, Qt.MouseButton.LeftButton)
                finish_animation()
                self.assertTrue(popup.isVisible())
                self.assertEqual(popup.y(), combo.mapTo(window, QPoint(0, combo.height())).y())
                self.assertTrue(window.rect().contains(popup.geometry()))
                self.assertEqual(view.currentIndex().data(), combo.currentText())

            open_menu(window.theme)
            # 只取选中行内部，验证实际绘制的蓝底和白字，排除圆角与外部留白。
            row = view.visualRect(view.currentIndex()).adjusted(6, 4, -6, -4)
            image = view.viewport().grab(row).toImage()
            pixels = [image.pixelColor(x, y) for y in range(image.height()) for x in range(image.width())]
            self.assertGreater(sum(c.blue() - c.red() > 70 for c in pixels), len(pixels) // 2)
            self.assertGreater(sum(min(c.getRgb()[:3]) > 220 for c in pixels), 8)
            QTest.keyClick(view, Qt.Key.Key_Up)
            self.assertEqual(view.currentIndex().row(), 2)
            QTest.keyClick(view, Qt.Key.Key_Escape)
            finish_animation()
            self.assertTrue(popup.isHidden())
            self.assertEqual(window.theme.currentIndex(), 3)
            self.assertEqual(prefs.value('theme'), 3)

            open_menu(window.theme)
            open_menu(window.language_combo)
            for i in range(view.model().rowCount()):
                icon = view.model().index(i, 0).data(Qt.ItemDataRole.DecorationRole)
                self.assertFalse(icon.pixmap(view.iconSize()).isNull())
            index = view.model().index(window.language_combo.findData('en'), 0)
            QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=view.visualRect(index).center())
            finish_animation()
            self.assertTrue(popup.isHidden())
            self.assertEqual(prefs.value('language'), 'en')
            open_menu(window.theme)
            QTest.keyClick(view, Qt.Key.Key_Up)
            QTest.keyClick(view, Qt.Key.Key_Return)
            finish_animation()
            self.assertTrue(popup.isHidden())
            self.assertEqual(prefs.value('theme'), 2)
            open_menu(window.language_combo)
            QTest.mouseClick(window.home, Qt.MouseButton.LeftButton)
            finish_animation()
            self.assertTrue(popup.isHidden())
            self.assertEqual(prefs.value('language'), 'en')
            window.close()

    def test_help_hover_leave_and_localized_layout(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QEnterEvent
        from jobs_codex_account_switcher.app import PANEL_TITLE, INTRO, ACCOUNT_SCOPE
        from jobs_codex_account_switcher.localization import LANGUAGES, translate

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            window.resize(650, 520)
            window.show()
            button = window.help_button
            popup = button.popup
            self.assertEqual(PANEL_TITLE, 'ChatGPT（原CodeX）账户切换工具')
            self.assertEqual(button.text(), '?')
            self.assertEqual(button.width(), button.height())
            self.assertLess(popup.font().pointSizeF(), window.font().pointSizeF())
            for index, language in enumerate(LANGUAGES):
                window.language_combo.setCurrentIndex(index)
                self.app.processEvents()
                self.assertEqual(self.app.applicationDisplayName(), translate(language, PANEL_TITLE))
                self.assertEqual(window.theme.itemText(3), translate(language, '液态玻璃'))
                self.assertEqual(button.accessibleName(), translate(language, '使用说明'))
                self.assertIn('Google', button.accessibleDescription())
                self.assertEqual(button.accessibleDescription(),
                                 translate(language, INTRO) + '\n' + translate(language, ACCOUNT_SCOPE))
                self.assertFalse(window.title_row.geometry().intersects(window.preferences.geometry()))
                self.assertEqual(window.theme.y(), window.language_combo.y())
                self.assertTrue(popup.isHidden())
                point = button.rect().center()
                self.app.sendEvent(button, QEnterEvent(point, button.mapTo(window, point), button.mapToGlobal(point)))
                self.assertTrue(popup.isVisible())
                self.assertTrue(window.rect().contains(popup.geometry()))
                self.assertGreater(popup.y(), button.geometry().bottom())
                self.app.sendEvent(button, QEvent(QEvent.Type.Leave))
                self.assertTrue(popup.isHidden())
            window.close()

    def test_help_dismisses_when_platform_skips_leave(self):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtTest import QTest

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            window.show()
            for dismiss in (
                lambda: QTest.mouseClick(window.program, Qt.MouseButton.LeftButton),
                lambda: QTest.keyClick(window.program, Qt.Key.Key_Escape),
                lambda: self.app.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate)),
            ):
                window.help_button.click()
                self.assertTrue(window.help_button.popup.isVisible())
                dismiss()
                self.assertTrue(window.help_button.popup.isHidden())
            window.close()

    def test_confirmation_colors_and_cancel_default(self):
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QMessageBox

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            for mode in range(4):
                window.theme.setCurrentIndex(mode)
                observed = {}

                def inspect_dialog():
                    dialog = self.app.activeModalWidget()
                    try:
                        observed['default'] = dialog.defaultButton().text()
                        observed['escape'] = dialog.escapeButton().text()
                        for button in dialog.buttons():
                            image = button.grab().toImage()
                            observed[dialog.buttonRole(button)] = image.pixelColor(image.width() // 6, image.height() // 2)
                    finally:
                        QTest.keyClick(dialog, Qt.Key.Key_Escape)

                QTimer.singleShot(0, inspect_dialog)
                self.assertFalse(window.message('切换账户', '切换账户', confirm=True, red_question=True))
                self.assertEqual(observed['default'], '否')
                self.assertEqual(observed['escape'], '否')
                no = observed[QMessageBox.ButtonRole.NoRole]
                yes = observed[QMessageBox.ButtonRole.YesRole]
                self.assertGreater(no.blue(), no.red())
                self.assertGreater(yes.red(), yes.blue())
            window.close()

    @unittest.skipIf(sys.platform == 'win32', 'Windows 原生 QProcess 授权需在 Windows 本机验收')
    def test_isolated_enrollment_saves_and_cleans_temp(self):
        from test_core import auth
        from jobs_codex_account_switcher.core import Vault
        root = Path(self.temp.name)
        cli = root / 'fake-codex'
        raw = auth('new-account')
        cli.write_text('#!' + sys.executable + '\nimport os,pathlib\npathlib.Path(os.environ["CODEX_HOME"],"auth.json").write_bytes(' + repr(raw) + ')\n')
        cli.chmod(0o700)
        window = Window(root, QSettings(str(root / 'enrollment-ui.ini'), QSettings.Format.IniFormat))
        window.vault = Vault(root / 'enrollment.enc', 'enrollment-pass-123456')
        window.cli.setText(str(cli))
        with patch.object(Window, 'prompt_text', return_value=('新增账户', True)):
            window.enroll()
        deadline = time.monotonic() + 5
        while window.login_process and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertIsNone(window.login_process)
        self.assertIsNone(window.login_temp)
        self.assertEqual(len(window.vault.data['profiles']), 1)
        self.assertFalse(list(root.glob('enroll-*')))
        window.close()

    def test_no_password_default_and_enable_disable(self):
        from jobs_codex_account_switcher.core import Vault
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            settings = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
            with patch.object(Window, 'prompt_text') as prompt:
                window = Window(root, settings)
                prompt.assert_not_called()
            self.assertIsNotNone(window.vault)
            self.assertFalse(window.password_protection.isChecked())
            self.assertEqual([button.isEnabled() for button in window.buttons], [True, True, False])
            with patch.object(Window, 'prompt_text', side_effect=[('ui-password-123456', True), ('ui-password-123456', True)]):
                window.password_protection.setChecked(True)
            self.assertTrue(window.vault.protected)
            window.close()
            locked = Window(root, settings)
            self.assertIsNone(locked.vault)
            with patch.object(Window, 'prompt_text', return_value=('wrong', True)), patch.object(locked, 'message') as message:
                locked.unlock_button.click()
                message.assert_called_once()
            self.assertIsNone(locked.vault)
            self.assertFalse(any(button.isEnabled() for button in locked.buttons))
            with patch.object(Window, 'prompt_text', return_value=('ui-password-123456', True)):
                locked.unlock_button.click()
            self.assertTrue(locked.password_protection.isChecked())
            self.assertIn('账户库已解锁', locked.status.text())
            with patch.object(Window, 'prompt_text') as prompt:
                locked.password_protection.setChecked(False)
                prompt.assert_not_called()
            self.assertFalse(Vault.needs_password(root / 'accounts.enc'))
            locked.close()
            reopened = Window(root, settings)
            self.assertFalse(reopened.vault.protected)
            reopened.close()

    def test_cancel_enabling_restores_checkbox(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            with patch.object(Window, 'prompt_text', return_value=('', False)):
                window.password_protection.setChecked(True)
            self.assertFalse(window.password_protection.isChecked())
            self.assertFalse(window.vault.protected)
            window.close()

    def test_account_window_only_exposes_account_controls(self):
        from PySide6.QtWidgets import QPushButton
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            buttons = [button.text() for button in window.findChildren(QPushButton)]
            self.assertIn('添加账户（独立浏览器授权）', buttons)
            self.assertIn('保存当前登录账户', buttons)
            self.assertFalse(any('Token' in text or '联动' in text for text in buttons))
            self.assertFalse(hasattr(window, 'open_token_widget'))
            window.close()

    def test_rename_updates_selected_account_and_cancel_keeps_label(self):
        from test_core import auth
        from PySide6.QtCore import Qt
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            key = window.vault.capture('原备注', auth('rename-test'))
            window.refresh()
            with patch.object(Window, 'prompt_text', return_value=('新备注', True)):
                window.rename_account(key)
            self.assertEqual(window.list.currentItem().data(Qt.ItemDataRole.UserRole), key)
            self.assertTrue(window.list.currentItem().text().startswith('新备注'))
            with patch.object(Window, 'prompt_text', return_value=('取消备注', False)):
                window.rename_account(key)
            self.assertEqual(window.vault.data['profiles'][key]['label'], '新备注')
            window.close()

    def test_double_click_and_context_menu_switch_target(self):
        from test_core import auth
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QMenu, QPushButton
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            a = window.vault.capture('A', auth('switch-a'))
            b = window.vault.capture('B', auth('switch-b'))
            window.refresh()
            window.show()
            self.app.processEvents()
            first, second = window.list.item(0), window.list.item(1)
            window.list.setCurrentItem(first)
            with patch.object(window, 'switch') as switch:
                window.list.itemDoubleClicked.emit(second)
                switch.assert_called_once()
            self.assertEqual(window.selected(), b)
            window.list.setCurrentItem(first)
            def choose_switch(menu, point):
                self.assertEqual([a.text() for a in menu.actions()], ['切换账户并启动 Codex', '启动 Codex', '更改备注', '', '刷新缓存状态'])
                menu.actions()[0].trigger()
            menu = QMenu(window)
            with patch('jobs_codex_account_switcher.app.QMenu', return_value=menu), patch.object(menu, 'exec', lambda point: choose_switch(menu, point)), patch.object(window, 'switch') as switch:
                window.account_menu(window.list.visualItemRect(second).center())
                switch.assert_called_once()
            self.assertEqual(window.selected(), b)
            self.assertNotIn('切换选中账户并启动 Codex', [button.text() for button in window.findChildren(QPushButton)])
            window.close()

    def test_expired_packaged_smoke_home_is_removed_but_custom_home_is_kept(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            settings = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
            smoke_home = root / 'codex-switcher-packaged-smoke.abcdef' / 'codex'
            fallback = root / 'fallback'
            settings.setValue('codex_home', str(smoke_home))
            with patch.dict(os.environ, CODEX_HOME=str(fallback)), \
                    patch('jobs_codex_account_switcher.app.tempfile.gettempdir', return_value=temp):
                window = Window(root, settings)
                self.assertEqual(window.home.text(), str(fallback))
                self.assertFalse(settings.contains('codex_home'))
                window.close()

                custom_home = root / 'custom'
                settings.setValue('codex_home', str(custom_home))
                reopened = Window(root, settings)
                self.assertEqual(reopened.home.text(), str(custom_home))
                self.assertEqual(settings.value('codex_home'), str(custom_home))
                reopened.close()

    def test_switch_keeps_preference_until_success_and_honors_one_run_override(self):
        from test_core import auth

        for override in (False, True):
            with self.subTest(override=override), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                home = root / 'test-codex'
                home.mkdir()
                auth_file = home / 'auth.json'
                settings = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
                saved_home = str(root / 'saved-codex')
                settings.setValue('codex_home', saved_home)
                window = Window(root, settings, codex_home_override=home if override else None)
                if not override:
                    window.home.setText(str(home))
                program = root / ('Example.app' if sys.platform == 'darwin' else 'Example.exe')
                program.touch()
                window.program.setText(str(program))
                source, target = auth('source'), auth('target')
                window.vault.capture('A', source)
                window.vault.capture('B', target)
                window.refresh()

                with patch.object(window, 'message', return_value=True) as message, \
                        patch('jobs_codex_account_switcher.app.app_processes', return_value=[]), \
                        patch('jobs_codex_account_switcher.app.close_app') as close, \
                        patch('jobs_codex_account_switcher.app.require_stopped'), \
                        patch('jobs_codex_account_switcher.app.launch') as launch:
                    window.list.itemDoubleClicked.emit(window.list.item(1))
                    self.assertIn('没有 auth.json', message.call_args.args[1])
                    close.assert_not_called()
                    self.assertEqual(settings.value('codex_home'), saved_home)
                    message.reset_mock()

                    auth_file.write_bytes(source)
                    window.list.itemDoubleClicked.emit(window.list.item(1))
                    deadline = time.monotonic() + 5
                    while window.switch_worker and time.monotonic() < deadline:
                        self.app.processEvents()
                        time.sleep(0.01)
                    self.assertIsNone(window.switch_worker)
                    message.assert_called_once()
                    close.assert_called_once_with(program.absolute())
                    launch.assert_called_once_with(program.absolute())
                    self.assertEqual(auth_file.read_bytes(), target)
                    self.assertEqual(settings.value('codex_home'), saved_home if override else str(home.absolute()))
                window.close()

    def test_client_block_preserves_desktop_and_selection_then_rechecks_before_confirm(self):
        from test_core import auth
        from jobs_codex_account_switcher.platforms import ClientsRunning

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            program = root / ('Example.app' if sys.platform == 'darwin' else 'Example.exe')
            program.touch()
            source, target = auth('source'), auth('target')
            auth_file = root / 'auth.json'
            auth_file.write_bytes(source)
            settings = QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat)
            window = Window(root, settings, codex_home_override=root)
            window.program.setText(str(program))
            window.vault.capture('A', source)
            key = window.vault.capture('B', target)
            window.refresh()
            blocked = ClientsRunning([(201, 'VS Code · Codex')])
            with (
                patch('jobs_codex_account_switcher.app.app_processes', return_value=[]),
                patch('jobs_codex_account_switcher.app.require_stopped',
                      side_effect=[blocked, blocked, None, None, None]) as check,
                patch.object(window, 'recheck_clients', side_effect=[False, True]) as recheck,
                patch.object(window, 'message', return_value=True) as confirm,
                patch('jobs_codex_account_switcher.app.close_app') as close,
                patch('jobs_codex_account_switcher.app.launch') as launch,
            ):
                window.list.itemDoubleClicked.emit(window.list.item(1))
                recheck.assert_called_once_with(blocked.clients)
                close.assert_not_called()
                launch.assert_not_called()
                confirm.assert_not_called()
                self.assertEqual(window.selected(), key)
                self.assertEqual(auth_file.read_bytes(), source)
                self.assertFalse(settings.contains('program'))
                window.switch()
                deadline = time.monotonic() + 5
                while window.switch_worker and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.01)
                self.assertIsNone(window.switch_worker)
                self.assertEqual(check.call_count, 5)
                self.assertEqual([call.kwargs for call in check.call_args_list[-2:]], [{}, {}])
                confirm.assert_called_once()
                close.assert_called_once_with(program.absolute())
                launch.assert_called_once_with(program.absolute())
                self.assertEqual(auth_file.read_bytes(), target)
            window.close()

    def test_recheck_dialog_localized_and_escape_cancels(self):
        from PySide6.QtCore import QTimer, Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QMessageBox

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            for language, retry, cancel in (('zh-CN', '重新检查', '取消'), ('en', 'Check again', 'Cancel')):
                window.language_combo.setCurrentIndex(window.language_combo.findData(language))
                observed = {}

                def dismiss():
                    dialog = self.app.activeModalWidget()
                    if isinstance(dialog, QMessageBox):
                        observed['buttons'] = {button.text() for button in dialog.buttons()}
                        observed['default'] = dialog.defaultButton().text()
                        observed['message'] = dialog.informativeText()
                        QTest.keyClick(dialog, Qt.Key.Key_Escape)

                QTimer.singleShot(0, dismiss)
                self.assertFalse(window.recheck_clients([(201, 'VS Code · Codex')]))
                self.assertEqual(observed['buttons'], {retry, cancel})
                self.assertEqual(observed['default'], cancel)
                self.assertIn('VS Code · Codex  (PID 201)', observed['message'])
                if sys.platform == 'darwin':
                    self.assertIn('⌘Q', observed['message'])
            window.close()

    def test_blank_menu_refresh_and_many_accounts_scroll(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QMenu, QPushButton
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            window.show()
            self.app.processEvents()
            menu = QMenu(window)
            def choose(point):
                self.assertEqual([action.text() for action in menu.actions()], ['刷新缓存状态'])
                menu.actions()[0].trigger()
            with patch('jobs_codex_account_switcher.app.QMenu', return_value=menu), patch.object(menu, 'exec', choose), patch.object(window, 'refresh') as refresh:
                window.account_menu(QPoint(10, 10))
                refresh.assert_called_once()
            from test_core import auth
            for index in range(100):
                window.vault.capture(f'测试账户 {index}', auth(f'test-scroll-{index}'))
            window.refresh()
            self.app.processEvents()
            bar = window.list.verticalScrollBar()
            self.assertGreater(bar.maximum(), 0)
            window.list.scrollToBottom()
            self.assertEqual(bar.value(), bar.maximum())
            window.list.scrollToTop()
            self.assertEqual(bar.value(), 0)
            buttons = [button.text() for button in window.findChildren(QPushButton)]
            for removed in ('回滚上次切换', '已在桌面核验成功，完成切换', '刷新缓存状态'):
                self.assertNotIn(removed, buttons)
            window.close()

    def test_open_vault_refreshes_and_selection_controls_delete(self):
        from test_core import auth
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        from jobs_codex_account_switcher.core import SwitchError

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            self.assertEqual(window.account_view.currentWidget(), window.empty_view)
            self.assertFalse(window.buttons[2].isEnabled())
            key = window.vault.capture('示例账户', auth('selection-test'))
            window.unlock_button.click()
            self.assertIn('已刷新账户列表', window.status.text())
            self.assertEqual(window.account_view.currentWidget(), window.list)
            self.assertFalse(window.buttons[2].isEnabled())
            window.show()
            self.app.processEvents()
            window.list.setCurrentRow(0)
            self.assertEqual(window.selected(), key)
            self.assertTrue(window.buttons[2].isEnabled())
            window.unlock_button.click()
            self.assertEqual(window.selected(), key)
            QTest.mouseClick(window.list.viewport(), Qt.MouseButton.LeftButton,
                             pos=QPoint(8, window.list.viewport().height() - 5))
            with self.assertRaises(SwitchError):
                window.selected()
            self.assertFalse(window.buttons[2].isEnabled())
            window.close()

    @unittest.skipIf(sys.platform == 'win32', '测试夹具使用 POSIX shebang')
    def test_cancel_timeout_and_retry_enrollment(self):
        from test_core import auth

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cli = root / 'waiting-codex'
            auth_bytes = auth('cancelled-account')
            cli.write_text(
                f'#!{sys.executable}\n'
                'import os, pathlib, time\n'
                f'pathlib.Path(os.environ["CODEX_HOME"], "auth.json").write_bytes({auth_bytes!r})\n'
                'time.sleep(30)\n'
            )
            cli.chmod(0o700)
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            window.vault.capture('已保存账户', auth('existing-account'))
            window.refresh()
            window.list.setCurrentRow(0)
            window.show()
            window.cli.setText(str(cli))
            for cancel, feedback in ((window.cancel_button.click, '已取消本次浏览器授权'),
                                     (window.expire_enrollment, '浏览器授权超时')):
                with patch.object(window, 'prompt_text', return_value=('等待取消', True)):
                    window.buttons[0].click()
                self.assertTrue(window.cancel_button.isVisible())
                self.assertTrue(window.login_process.waitForStarted(5000))
                auth_file = Path(window.login_temp.name) / 'auth.json'
                deadline = time.monotonic() + 5
                while not auth_file.exists() and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.01)
                self.assertTrue(auth_file.exists())
                self.assertTrue(all(not button.isEnabled() for button in window.buttons))
                with patch.object(window, 'message') as message:
                    cancel()
                    deadline = time.monotonic() + 5
                    while window.login_process and time.monotonic() < deadline:
                        self.app.processEvents()
                        time.sleep(0.01)
                    message.assert_not_called()
                self.assertIsNone(window.login_process)
                self.assertFalse(list(root.glob('enroll-*')))
                self.assertEqual(len(window.vault.data['profiles']), 1)
                self.assertFalse(window.cancel_button.isVisible())
                self.assertTrue(all(button.isEnabled() for button in window.buttons))
                self.assertIn(feedback, window.status.text())
            window.close()

    def test_failed_to_start_restores_actions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cli = root / 'broken.exe'
            cli.write_text('This is not an executable.')
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            window.cli.setText(str(cli))
            with patch.object(window, 'prompt_text', return_value=('添加失败', True)), \
                    patch.object(window, 'message') as message:
                window.buttons[0].click()
                deadline = time.monotonic() + 5
                while window.login_process and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.01)
                message.assert_called_once()
            self.assertIsNone(window.login_process)
            self.assertFalse(list(root.glob('enroll-*')))
            self.assertEqual([button.isEnabled() for button in window.buttons], [True, True, False])
            window.close()

    def test_launch_current_does_not_switch_or_replace_files(self):
        from test_core import auth
        from PySide6.QtWidgets import QMenu

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home = root / 'codex'
            home.mkdir()
            auth_file = home / 'auth.json'
            original = auth('current')
            auth_file.write_bytes(original)
            program = root / ('Example.app' if sys.platform == 'darwin' else 'Example.exe')
            program.touch()
            window = Window(root, QSettings(str(root / 'prefs.ini'), QSettings.Format.IniFormat))
            window.home.setText(str(home))
            window.program.setText(str(program))
            window.vault.capture('另一个账户', auth('other'))
            window.refresh()
            window.show()
            self.app.processEvents()
            menu = QMenu(window)
            with patch('jobs_codex_account_switcher.app.QMenu', return_value=menu), \
                    patch.object(menu, 'exec', lambda _: menu.actions()[1].trigger()), \
                    patch('jobs_codex_account_switcher.app.launch') as launch, \
                    patch('jobs_codex_account_switcher.app.close_app') as close:
                window.account_menu(window.list.visualItemRect(window.list.item(0)).center())
                deadline = time.monotonic() + 5
                while window.switch_worker and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.01)
                launch.assert_called_once_with(program)
                close.assert_not_called()
                self.assertIsNone(window.switch_worker)
            self.assertEqual(auth_file.read_bytes(), original)
            window.close()

    def test_language_controls_retranslate_and_persist(self):
        from jobs_codex_account_switcher.app import PANEL_TITLE
        from jobs_codex_account_switcher.localization import LANGUAGES, translate
        from PySide6.QtWidgets import QLabel

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = str(root / 'prefs.ini')
            window = Window(root, QSettings(path, QSettings.Format.IniFormat))
            self.assertEqual(window.language_combo.count(), 10)
            for index, language in enumerate(LANGUAGES):
                window.language_combo.setCurrentIndex(index)
                self.assertIn(translate(language, PANEL_TITLE), [label.text() for label in window.findChildren(QLabel)])
                self.assertEqual(window.buttons[0].text(), translate(language, '添加账户（独立浏览器授权）'))
            if sys.platform == 'darwin':
                self.assertEqual(window.windowTitle(), '')
            window.close()
            reopened = Window(root, QSettings(path, QSettings.Format.IniFormat))
            self.assertEqual(reopened.language_combo.currentData(), window.language_combo.currentData())
            reopened.close()

    def test_visual_preview(self):
        window = Window(Path(self.temp.name), QSettings(str(Path(self.temp.name) / 'ui.ini'), QSettings.Format.IniFormat))
        window.show()
        for mode, name in ((1, 'light'), (2, 'dark'), (3, 'glass')):
            window.theme.setCurrentIndex(mode)
            self.app.processEvents()
            target = os.environ.get('JOBS_UI_PREVIEW')
            if target:
                window.grab().save(str(Path(target) / (name + '.png')))
        window.close()


if __name__ == '__main__':
    unittest.main()
