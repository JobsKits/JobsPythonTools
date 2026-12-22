"""只核对和更新 Jobs 托管的个人密钥。Created by Jobs on 2026年12月20日，星期日."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .core import EMAIL, PUBLIC_KEY, SetupError, read_public_key
from .existing_public import _metadata, _read_text, managed_names


class SetupCanceled(Exception):
    """用户拒绝本次配置，保留界面原有结果。"""


@dataclass
class KeyReview:
    details: dict[str, str] | None
    choice: str = 'cancel'


def _failed(code):
    return SetupError('email_sync_failed', detail='E_SSH_' + code)


# Windows 的 chmod 只管理只读位。先收紧暂存目录，再独立保护可能由 ssh-keygen 重建的私钥。
_WINDOWS_PRIVATE_ACL = r"""
$ErrorActionPreference = 'Stop'
$path = $env:JOBS_SSH_STAGED_PATH
$item = Get-Item -LiteralPath $path -Force
if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'reparse' }
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$inherit = [Security.AccessControl.InheritanceFlags]::None
if ($item.PSIsContainer) {
    $acl = [Security.AccessControl.DirectorySecurity]::new()
    $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
} else {
    $acl = [Security.AccessControl.FileSecurity]::new()
}
$acl.SetOwner($sid)
$acl.SetAccessRuleProtection($true, $false)
$acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
    $sid, 'FullControl', $inherit, 'None', 'Allow'))
Set-Acl -LiteralPath $path -AclObject $acl
$check = Get-Acl -LiteralPath $path
$rules = $check.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])
if (-not $check.AreAccessRulesProtected -or
    $check.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $sid.Value -or
    $rules.Count -ne 1 -or $rules[0].IdentityReference.Value -ne $sid.Value -or
    $rules[0].AccessControlType -ne 'Allow' -or $rules[0].InheritanceFlags -ne $inherit -or
    $rules[0].FileSystemRights -ne [Security.AccessControl.FileSystemRights]::FullControl) {
    throw 'acl'
}
'JOBS_PRIVATE_ACL_OK'
"""


def protect_staged(engine, path, *, directory=False):
    info = _metadata(path, directory=directory)
    if info is None or (not directory and info.st_nlink != 1):
        raise _failed('STAGE_PATH')
    if engine.platform != 'win32':
        path.chmod(0o700 if directory else 0o600)
        return
    root = Path(engine.environment.get('SystemRoot', r'C:\Windows'))
    powershell = root / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    options = ['-NoProfile', '-NonInteractive', '-Command', _WINDOWS_PRIVATE_ACL]
    result = engine.runner([str(powershell), *options], timeout=20,
                           environment=dict(engine.environment, JOBS_SSH_STAGED_PATH=str(path)))
    current = _metadata(path, directory=directory)
    if (result.returncode or result.stdout.strip() != 'JOBS_PRIVATE_ACL_OK'
            or current is None or not os.path.samestat(info, current)):
        raise _failed('PRIVATE_ACL')


def _stamp(path):
    info = _metadata(path)
    if info is None:
        raise _failed('KEY_CHANGED')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink


def _comments_match(comment, email):
    return comment == email


def _display(comment):
    # 提示框只显示邮箱，其他自定义备注或不可打印的内容不进入界面和日志。
    return comment if comment and comment.isprintable() and len(comment) <= 254 and EMAIL.fullmatch(comment) else '—'


@dataclass(frozen=True)
class KeyPair:
    key: Path
    identity: str
    fingerprint: str
    public: str
    private: str
    stamps: tuple

    @property
    def paths(self):
        return self.key, self.key.with_suffix('.pub')

    def check_current(self):
        if tuple(map(_stamp, self.paths)) != self.stamps:
            raise _failed('KEY_CHANGED')


def _inspect(engine, key, algorithm):
    public = key.with_suffix('.pub')
    if _metadata(key) is None or _metadata(public) is None:
        return None
    stamps = _stamp(key), _stamp(public)
    text = _read_text(public, 32768)
    if text is None or not PUBLIC_KEY.fullmatch(text):
        raise _failed('PUBLIC_KEY')
    kind, blob, *comment = text.strip().split(' ', 2)
    if kind != 'ssh-' + algorithm:
        return None
    fingerprint = engine.command('ssh-keygen', '-lf', str(public))
    parts = fingerprint.stdout.split()
    if fingerprint.returncode or len(parts) < 2 or not parts[1].startswith('SHA256:'):
        raise _failed('FINGERPRINT')
    if algorithm == 'rsa' and parts[0] != '4096':
        return None
    # OpenSSH 的 -y 同时给出公钥身份和私钥内嵌备注，绝不读取私钥正文到界面。
    derived = engine.command('ssh-keygen', '-y', '-P', '', '-f', str(key))
    fields = derived.stdout.strip().split(None, 2)
    if derived.returncode or fields[:2] != [kind, blob]:
        raise _failed('KEY_PAIR')
    pair = KeyPair(key, kind + ' ' + blob, parts[1], comment[0] if comment else '',
                   fields[2] if len(fields) == 3 else '', stamps)
    pair.check_current()
    return pair


def _agent_comments(engine):
    try:
        result = engine.command('ssh-add', '-L', timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode not in (0, 1):
        return None
    comments = {}
    for line in result.stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 2:
            comments[' '.join(parts[:2])] = parts[2] if len(parts) == 3 else ''
    return comments


def agent_matches(engine, key):
    fields = read_public_key(key).split(None, 2)
    comments = _agent_comments(engine)
    identity = ' '.join(fields[:2])
    return (comments is not None and identity in comments and len(fields) == 3
            and _comments_match(comments[identity], fields[2]))


def _select(engine, algorithm, email):
    fallback = partial = problem = None
    prefix = f'id_{algorithm}_personal'
    for name in managed_names(engine.folder, engine.preferred_name, algorithm, email):
        if not name.startswith(prefix) and not (algorithm == 'ed25519' and name == 'id_rsa_personal'):
            continue
        try:
            pair = _inspect(engine, engine.folder / name, algorithm)
        except SetupError as error:
            problem = error
            continue
        if pair is None:
            continue
        matches = [_comments_match(item, email) for item in (pair.public, pair.private)]
        if all(matches):
            return pair
        if any(matches) and partial is None:
            partial = pair
        fallback = fallback or pair
    if partial is None and fallback is None and problem:
        raise problem
    return partial or fallback


def choose_key(engine, email, algorithm):
    """新建仅允许在没有候选或明确选择保留旧密钥时执行。"""
    pair = _select(engine, algorithm, email)
    agent = _agent_comments(engine) if pair else None
    current = agent.get(pair.identity) if agent is not None else None
    details = None
    if pair and any(not _comments_match(value, email) for value in (pair.public, pair.private, current)
                    if value is not None):
        details = dict(name=pair.key.name, fingerprint=pair.fingerprint, public=_display(pair.public),
                       private=_display(pair.private), agent=_display(current), email=email)
    review = KeyReview(details)
    if engine.review is not None:
        engine.review(review)
    elif details is None:
        review.choice = 'continue'
    if review.choice not in (('sync', 'new') if details else ('continue',)):
        raise SetupCanceled()
    engine.ensure_folder()
    if pair is None or review.choice == 'new':
        return None
    pair.check_current()
    if review.choice == 'sync':
        _sync(engine, pair, algorithm, email, current)
    return pair.key


def _targets(pair, platform):
    """Windows 仅同步已成对硬链接到目标的 Sourcetree 别名。"""
    groups = [[path] for path in pair.paths]
    if platform == 'win32' and any(stamp[-1] > 1 for stamp in pair.stamps):
        for path in pair.key.parent.iterdir():
            if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,38}-GitHub', path.name):
                continue
            aliases = path, path.with_suffix('.pub')
            if all(_metadata(alias) and alias.samefile(source) for alias, source in zip(aliases, pair.paths)):
                for group, alias in zip(groups, aliases):
                    group.append(alias)
    if any(len(group) != stamp[-1] for group, stamp in zip(groups, pair.stamps)):
        raise _failed('UNKNOWN_HARDLINK')
    return groups


def _verify(engine, key, algorithm, original, email):
    candidate = _inspect(engine, key, algorithm)
    if (not candidate or candidate.identity != original.identity or candidate.fingerprint != original.fingerprint
            or candidate.public != email or candidate.private != email):
        raise _failed('KEY_VERIFY')


def _stage(engine, pair, algorithm, email, work):
    staged = work / 'key'
    groups = _targets(pair, engine.platform)
    pair.check_current()
    # 先在同一文件系统的私有目录中改备注，完整验证后才替换目标。
    protect_staged(engine, work, directory=True)
    with pair.key.open('rb') as source, staged.open('xb') as target:
        shutil.copyfileobj(source, target)
    if engine.platform != 'win32':
        staged.chmod(0o600)
    if pair.private != email:
        changed = engine.command('ssh-keygen', '-c', '-P', '', '-C', email, '-f', str(staged))
        if changed.returncode:
            raise _failed('COMMENT_UPDATE')
    protect_staged(engine, staged)
    public = staged.with_suffix('.pub')
    public.write_bytes(f'{pair.identity} {email}\n'.encode())
    public.chmod(0o644)
    _verify(engine, staged, algorithm, pair, email)
    pair.check_current()
    replacements = []
    for group, source, comment, stamp in zip(groups, (staged, public), (pair.private, pair.public), pair.stamps):
        if comment == email:
            continue
        for target in group:
            index = len(replacements)
            backup, replacement = work / f'old-{index}', work / f'new-{index}'
            os.link(target, backup)
            if _stamp(backup)[:-1] != stamp[:-1]:
                raise _failed('KEY_CHANGED')
            os.link(source, replacement)
            replacements.append((target, backup, replacement, stamp))
    return replacements


def _sync(engine, pair, algorithm, email, original_agent):
    work = None
    applied = []
    keep = loaded = False
    try:
        if not all(_comments_match(value, email) for value in (pair.private, pair.public)):
            work = Path(tempfile.mkdtemp(prefix='.jobs-email-', dir=engine.folder))
            for target, backup, replacement, old in _stage(engine, pair, algorithm, email, work):
                if _stamp(target)[:-1] != old[:-1] or _stamp(backup)[:-1] != old[:-1]:
                    raise _failed('KEY_CHANGED')
                stamp = _stamp(replacement)
                os.replace(replacement, target)
                applied.append((target, backup, stamp))
            _verify(engine, pair.key, algorithm, pair, email)
        else:
            pair.check_current()
        # ssh-add 以公钥身份更新同一条记录，无需删除其他已加载身份。
        if _agent_comments(engine) is None:
            if original_agent is not None:
                raise _failed('AGENT_UNAVAILABLE')
            engine.report('agent_unavailable')
        else:
            loaded = engine.command('ssh-add', str(pair.key), timeout=15).returncode == 0
            if not loaded or not agent_matches(engine, pair.key):
                raise _failed('AGENT_VERIFY')
            engine._agent_synced = True
    except Exception as error:
        for target, backup, stamp in reversed(applied):
            try:
                if _stamp(target)[:-1] != stamp[:-1]:
                    raise _failed('KEY_CHANGED')
                os.replace(backup, target)
            except (OSError, SetupError):
                keep = True
        if keep:
            raise SetupError('email_recovery_failed', path=str(work)) from error
        if loaded and original_agent == pair.private and applied:
            # 如果载入后回读失败，尝试恢复此前已载入的同一把密钥。
            try:
                if any(_stamp(path)[:-1] != old[:-1] for path, old in zip(pair.paths, pair.stamps)):
                    raise _failed('KEY_CHANGED')
                engine.command('ssh-add', str(pair.key), timeout=15)
            except (OSError, SetupError, subprocess.SubprocessError):
                engine.report('agent_unavailable')
        if isinstance(error, SetupError):
            raise
        raise _failed('EMAIL_SYNC') from error
    finally:
        if work is not None and not keep:
            shutil.rmtree(work)
    engine.report('email_synced')
    if engine._agent_synced:
        engine.report('agent_loaded')
