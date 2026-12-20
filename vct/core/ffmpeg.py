# -*- coding: utf-8 -*-
"""ffmpeg 进程封装：统一超时、输出解码与窗口隐藏。"""
import os
import subprocess

from ..paths import FFMPEG
from ..log import log

__all__ = ['FFMPEG', 'FFError', 'run', 'run_bytes', 'ffmpeg_version', 'CREATE_NO_WINDOW']

CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


class FFError(Exception):
    """ffmpeg 调用失败、超时，或产出不合法。"""


def run(args, timeout=180, loglevel='error'):
    """执行 ffmpeg，返回 (returncode, stdout, stderr)。

    只有无法启动或超时才抛 FFError；ffmpeg 自己报错由调用方看 returncode。
    """
    cmd = [FFMPEG, '-hide_banner', '-nostdin', '-loglevel', loglevel] + [str(a) for a in args]
    log('run: ' + ' '.join(cmd))
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, timeout=timeout,
                              creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        log('timeout after %ds' % timeout)
        raise FFError('ffmpeg 执行超时（%d 秒）' % timeout)
    except OSError as exc:
        log('cannot start: %s' % exc)
        raise FFError('无法启动 ffmpeg（%s）：%s' % (FFMPEG, exc))
    out = proc.stdout.decode('utf-8', 'replace')
    err = proc.stderr.decode('utf-8', 'replace')
    detail = ' | '.join(line.strip() for line in (err or out).splitlines() if line.strip())
    log('rc=%d %s' % (proc.returncode, detail[-800:]))
    return proc.returncode, out, err


def run_bytes(args, timeout=180, loglevel='error'):
    """执行 ffmpeg 并拿到原始字节（画面直接走管道，不落临时文件）。"""
    cmd = [FFMPEG, '-hide_banner', '-nostdin', '-loglevel', loglevel] + [str(a) for a in args]
    log('pipe: ' + ' '.join(cmd))
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, timeout=timeout,
                              creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        log('timeout after %ds' % timeout)
        raise FFError('ffmpeg 执行超时（%d 秒）' % timeout)
    except OSError as exc:
        log('cannot start: %s' % exc)
        raise FFError('无法启动 ffmpeg（%s）：%s' % (FFMPEG, exc))
    err = proc.stderr.decode('utf-8', 'replace')
    log('rc=%d %s' % (proc.returncode, ' | '.join(
        line.strip() for line in err.splitlines() if line.strip())[-400:]))
    return proc.returncode, proc.stdout, err


def ffmpeg_version():
    """返回 ffmpeg 版本首行；不可用时返回空字符串。"""
    try:
        rc, out, err = run(['-version'], timeout=20)
    except FFError:
        return ''
    lines = (out or err).splitlines()
    return lines[0].strip() if lines else ''
