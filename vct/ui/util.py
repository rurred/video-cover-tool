# -*- coding: utf-8 -*-
"""界面公共小工具。"""
import os
import subprocess
import sys


def fmt(t):
    """秒 → MM:SS.s"""
    t = max(0.0, float(t))
    minutes = int(t // 60)
    return '%02d:%04.1f' % (minutes, t - minutes * 60)


def hhmmss(t):
    """秒 → HH:MM:SS"""
    t = max(0.0, float(t))
    return '%02d:%02d:%02d' % (int(t // 3600), int(t % 3600 // 60), int(t % 60))


def human_size(num):
    """字节数 → 可读字符串。"""
    num = float(num)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if num < 1024 or unit == 'GB':
            return '%.1f%s' % (num, unit)
        num /= 1024.0
    return '%.1fGB' % num


def open_in_explorer(path):
    """在系统文件管理器里定位到文件或目录。"""
    try:
        if sys.platform.startswith('win'):
            if os.path.isdir(path):
                subprocess.Popen(['explorer', path])
            else:
                subprocess.Popen(['explorer', '/select,%s' % os.path.normpath(path)])
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', '-R', path])
        else:
            subprocess.Popen(['xdg-open', path if os.path.isdir(path) else os.path.dirname(path)])
        return True
    except OSError:
        return False
