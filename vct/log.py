# -*- coding: utf-8 -*-
"""极简日志：把 ffmpeg 调用过程写到 %APPDATA%\\VCT\\vct.log，方便远程排错。"""
import os
import time

from .paths import user_config_dir

MAX_BYTES = 1024 * 1024


def log_path():
    return os.path.join(user_config_dir(), 'vct.log')


def log(message):
    """追加一行日志；任何 IO 问题都静默忽略，绝不影响主流程。"""
    try:
        folder = user_config_dir()
        if not os.path.isdir(folder):
            os.makedirs(folder)
        path = os.path.join(folder, 'vct.log')
        if os.path.isfile(path) and os.path.getsize(path) > MAX_BYTES:
            try:
                os.replace(path, path + '.1')
            except OSError:
                pass
        stamp = time.strftime('%Y-%m-%d %H:%M:%S')
        with open(path, 'a', encoding='utf-8', errors='replace') as handle:
            handle.write('[%s] %s\n' % (stamp, message))
    except Exception:
        pass
