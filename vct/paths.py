# -*- coding: utf-8 -*-
"""ffmpeg 与用户目录的定位。"""
import os
import shutil
import sys

_REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def repo_dir():
    """程序所在目录（打包成 exe 后是 exe 所在目录）。"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return _REPO_DIR


def user_config_dir():
    """%APPDATA%\\VCT（Windows）或 ~/.config/vct。"""
    if os.name == 'nt':
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'VCT')
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, 'vct')


def find_ffmpeg(name='ffmpeg'):
    """按 环境变量 VCT_FFMPEG → 程序目录 → bin/ → PATH 的顺序查找。"""
    exe = name + ('.exe' if os.name == 'nt' else '')
    env = os.environ.get('VCT_FFMPEG', '').strip()
    if env:
        if os.path.isfile(env):
            return env
        if os.path.isfile(os.path.join(env, exe)):
            return os.path.join(env, exe)
    base = repo_dir()
    for cand in (os.path.join(base, exe), os.path.join(base, 'bin', exe)):
        if os.path.isfile(cand):
            return cand
    return shutil.which(name) or exe


FFMPEG = find_ffmpeg('ffmpeg')
FFPROBE = find_ffmpeg('ffprobe')
