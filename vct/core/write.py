# -*- coding: utf-8 -*-
"""写封面 / 剥离封面：无损重封装（-c copy），不重新编码画面。"""
import os
import shutil
import tempfile

from .ffmpeg import run, FFError
from .probe import probe

# QuickTime 的 muxer 会静默丢弃 attached_pic，提前拦下比写坏文件好
KNOWN_BAD = ('.mov',)


def _same_dir_temp(target):
    """在目标同目录建一个不会被 muxer 猜错的临时文件名。"""
    folder = os.path.dirname(os.path.abspath(target)) or '.'
    fd, tmp = tempfile.mkstemp(prefix='.vct_', suffix=os.path.splitext(target)[1], dir=folder)
    os.close(fd)
    os.remove(tmp)
    return tmp


def attach_cover(video, cover_path, out_path, timeout=900):
    """把 cover_path 作为 attached_pic 写进 out_path，其余流原样复制。"""
    ext = os.path.splitext(out_path)[1].lower()
    if ext in KNOWN_BAD:
        raise FFError('.mov 容器不支持内嵌封面，请先转成 .mp4')
    args = ['-y', '-i', video, '-i', cover_path,
            '-map', '0:V:0', '-map', '0:a?', '-map', '0:s?', '-map', '1',
            '-c', 'copy', '-disposition:v:1', 'attached_pic', out_path]
    rc, out, err = run(args, timeout=timeout)
    if rc != 0 or not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
        raise FFError((err or out or 'ffmpeg 写封面失败').strip()[-500:])
    return out_path


def attach_cover_verified(video, cover_path, out_path, timeout=900):
    """写封面并校验：恰好 1 条封面，且总时长与原片一致。"""
    before = probe(video)
    attach_cover(video, cover_path, out_path, timeout=timeout)
    after = probe(out_path)
    if after.covers < 1:
        raise FFError('写回后没有检测到封面，容器可能不支持（如 .mov）')
    if after.covers > 1:
        raise FFError('写回后出现多条封面流，源文件可能已损坏')
    if abs(after.duration - before.duration) > 1.5:
        raise FFError('写回后时长异常（%.2fs → %.2fs）'
                      % (before.duration, after.duration))
    return after


def detach_cover(video, out_path, timeout=900):
    """剥掉所有封面流，只保留真实视频 / 音频 / 字幕。"""
    args = ['-y', '-i', video, '-map', '0:V:0', '-map', '0:a?', '-map', '0:s?',
            '-c', 'copy', out_path]
    rc, out, err = run(args, timeout=timeout)
    if rc != 0 or not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
        raise FFError((err or out or 'ffmpeg 剥离封面失败').strip()[-500:])


def replace_with(video, new_file, backup_original=None):
    """用 new_file 原子替换 video；backup_original 为路径时先复制一份旧文件。"""
    if backup_original:
        shutil.copy2(video, backup_original)
    os.replace(new_file, video)
    return video


def write_cover(video, cover_path, mode='overwrite', backup=True, timeout=900):
    """写封面主入口。

    mode='overwrite'：覆盖原文件，先写临时文件再原子替换，失败不动原文件；
    mode='copy'：另存为 <名字>_cover<扩展名>。
    backup=True 且覆盖时，保留一份 <名字>.bak（已存在则不覆盖）。
    返回写入后的文件路径。
    """
    video = os.path.abspath(video)
    if mode == 'copy':
        stem, ext = os.path.splitext(video)
        target = stem + '_cover' + ext
        attach_cover_verified(video, cover_path, target, timeout=timeout)
        return target
    tmp = _same_dir_temp(video)
    try:
        attach_cover_verified(video, cover_path, tmp, timeout=timeout)
        bak = None
        if backup and not os.path.exists(video + '.bak'):
            bak = video + '.bak'
        replace_with(video, tmp, backup_original=bak)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return video
