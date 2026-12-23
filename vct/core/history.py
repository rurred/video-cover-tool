# -*- coding: utf-8 -*-
"""撤销：写封面前把原封面快照下来，随时可以还原成改之前的样子。"""
import hashlib
import json
import os
import time

from ..paths import user_config_dir
from .ffmpeg import run_bytes, FFError
from .probe import probe
from .write import attach_cover_verified, detach_cover, replace_with, _same_dir_temp

INDEX_NAME = 'index.json'


def backup_root():
    return os.path.join(user_config_dir(), 'backups')


def _ensure_root():
    root = backup_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    return root


def _key(video):
    raw = os.path.abspath(video).lower().encode('utf-8')
    return hashlib.sha1(raw).hexdigest()[:16]


def _index_path():
    return os.path.join(_ensure_root(), INDEX_NAME)


def _read_index():
    try:
        with open(_index_path(), 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except (IOError, OSError, ValueError):
        return []


def _write_index(entries):
    tmp = _index_path() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(entries[-500:], fh, ensure_ascii=False, indent=1)
    os.replace(tmp, _index_path())


def _pick_cover_stream(video, out_png, timeout=120):
    """把已内嵌的封面图单独抽出来（不重编码主视频）。"""
    args = ['-i', video, '-map', '0:v', '-map', '-0:V',
            '-frames:v', '1', '-an', '-sn', '-c:v', 'png',
            '-f', 'image2pipe', '-']
    rc, data, err = run_bytes(args, timeout=timeout)
    if not data:
        return False
    try:
        part = out_png + '.part'
        with open(part, 'wb') as fh:
            fh.write(data)
        os.replace(part, out_png)
    except (IOError, OSError):
        return False
    return os.path.getsize(out_png) > 0


def snapshot(video):
    """记录改之前的状态。返回 entry dict；失败返回 None（不阻塞主流程）。"""
    try:
        info = probe(video)
    except FFError:
        return None
    entry = {'video': os.path.abspath(video), 'time': time.time(),
             'duration': info.duration, 'had_cover': info.has_cover,
             'cover_png': ''}
    if info.has_cover:
        root = _ensure_root()
        png = os.path.join(root, '%s_%d.png' % (_key(video), int(time.time())))
        if _pick_cover_stream(video, png):
            entry['cover_png'] = png
    try:
        entries = [e for e in _read_index()
                   if not (e.get('video') == entry['video'])]
        entries.append(entry)
        _write_index(entries)
    except (IOError, OSError):
        return None
    return entry


def last_entry(video):
    target = os.path.abspath(video)
    for entry in reversed(_read_index()):
        if entry.get('video') == target:
            return entry
    return None


def undo(video, timeout=900):
    """把 video 恢复成最近一次备份时的样子。返回 True 表示已还原。"""
    entry = last_entry(video)
    if not entry:
        return False
    video = os.path.abspath(video)
    tmp = _same_dir_temp(video)
    try:
        if entry.get('had_cover') and os.path.isfile(entry.get('cover_png', '')):
            attach_cover_verified(video, entry['cover_png'], tmp, timeout=timeout)
        else:
            detach_cover(video, tmp, timeout=timeout)
        replace_with(video, tmp)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return True
