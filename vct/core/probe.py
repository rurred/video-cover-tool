# -*- coding: utf-8 -*-
"""读取视频时长与流构成（含 attached_pic 封面识别）。"""
import os
import re
import subprocess

from .ffmpeg import FFMPEG, FFError, CREATE_NO_WINDOW

DURATION_RE = re.compile(r'Duration:\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)')


class Info(object):
    """时长与流统计。covers > 0 表示文件已内嵌封面图。"""

    __slots__ = ('path', 'duration', 'videos', 'audios', 'subs', 'covers')

    def __init__(self, path, duration, videos, audios, subs, covers):
        self.path = path
        self.duration = duration
        self.videos = videos      # 真实视频流数量（不含封面）
        self.audios = audios
        self.subs = subs
        self.covers = covers

    @property
    def has_cover(self):
        return self.covers > 0

    def __repr__(self):
        return '<Info %s %.3fs video=%d audio=%d sub=%d cover=%d>' % (
            os.path.basename(self.path), self.duration, self.videos,
            self.audios, self.subs, self.covers)


def probe(path, timeout=60):
    """解析 ffmpeg 的输入信息；不可读或没有视频流时抛 FFError。"""
    if not os.path.isfile(path):
        raise FFError('文件不存在：%s' % path)
    try:
        proc = subprocess.run([FFMPEG, '-hide_banner', '-nostdin', '-i', path],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL,
                              timeout=timeout, creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise FFError('读取视频信息超时：%s' % os.path.basename(path))
    except OSError as exc:
        raise FFError('无法启动 ffmpeg：%s' % exc)
    text = proc.stderr.decode('utf-8', 'replace')
    if 'Invalid data found' in text or 'No such file' in text:
        raise FFError('不是 ffmpeg 能识别的视频文件')
    match = DURATION_RE.search(text)
    if not match:
        low = text.lower()
        if 'permission denied' in low or 'access is denied' in low:
            raise FFError('没有读取权限，ffmpeg 打不开这个视频\n\n'
                          '它可能属于管理员账号，或被安全软件拦住了。\n'
                          '把它复制到自己的文件夹里再试，或者用「以管理员身份运行」打开本程序。')
        raise FFError('取不到视频时长，无法处理：%s'
                      % (text.strip().splitlines()[-1] if text.strip() else 'ffmpeg 没有输出信息'))
    duration = (int(match.group(1)) * 3600
                + int(match.group(2)) * 60
                + float(match.group(3)))
    covers = text.count('attached pic')
    videos = max(0, text.count('Video:') - covers)
    if videos == 0:
        raise FFError('文件里没有视频流')
    return Info(path=path, duration=duration, videos=videos,
                audios=text.count('Audio:'), subs=text.count('Subtitle:'),
                covers=covers)
