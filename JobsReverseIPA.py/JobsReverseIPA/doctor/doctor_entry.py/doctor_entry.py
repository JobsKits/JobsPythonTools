from __future__ import annotations

from pathlib import Path

from ipa_reverse_tool.core.environment_doctor import run_doctor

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



def main() -> int:
    output_dir = Path.cwd() / "output" / "diagnostics"
    checks, json_path, md_path = run_doctor(output_dir)
    ok_count = sum(1 for item in checks if item.status == "ok")
    missing_count = len(checks) - ok_count
    jobs_prompt_print(f"环境体检完成：可用 {ok_count} 项，缺失 {missing_count} 项", tone='warning' if missing_count else 'success')
    jobs_prompt_print(f"JSON 报告：{json_path}", tone='info')
    jobs_prompt_print(f"Markdown 报告：{md_path}", tone='info')
    input(jobs_prompt_render("按回车退出...", question=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
