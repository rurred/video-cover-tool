# -*- coding: utf-8 -*-
"""批量处理：整个文件夹按同一套规则挑帧、写封面，并给出逐条结果。"""
import csv
import os
import tempfile

from . import candidates
from .extract import extract_cover_jpg
from .ffmpeg import FFError
from .history import snapshot
from ..log import log
from .probe import probe
from .write import write_cover

VIDEO_EXTS = ('.mp4', '.mkv', '.m4v', '.mov', '.avi', '.flv',
              '.wmv', '.webm', '.ts', '.mpg', '.mpeg', '.3gp')


def collect(folder=None, files=None, recursive=True, exts=VIDEO_EXTS):
    """收集要处理的视频；folder 与 files 可以同时给，结果去重。"""
    found = []
    if files:
        for path in files:
            if os.path.isfile(path):
                found.append(os.path.abspath(path))
    if folder and os.path.isdir(folder):
        if recursive:
            walker = ((root, names) for root, _, names in os.walk(folder))
        else:
            walker = [(folder, [n for n in os.listdir(folder)
                                if os.path.isfile(os.path.join(folder, n))])]
        for root, names in walker:
            for name in sorted(names):
                if name.lower().endswith(exts):
                    found.append(os.path.abspath(os.path.join(root, name)))
    seen, unique = set(), []
    for path in found:
        key = path.lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def pick_time(video, info, rule, value, want_auto=1):
    """按规则算封面时间点。rule: fixed(秒) / percent(0-1) / auto(自动挑)。"""
    duration = max(0.1, info.duration)
    if rule == 'fixed':
        t = float(value)
    elif rule == 'percent':
        ratio = float(value)
        if ratio > 1.0:
            ratio = ratio / 100.0
        t = duration * ratio
    else:
        return candidates.best_t(video, duration)
    return min(max(0.1, t), max(0.1, duration - 0.5))


def process_one(video, rule='fixed', value=300.0, mode='overwrite',
                backup=True, tmpdir=None, timeout=900):
    """处理单个视频，返回结果 dict（ok / t / error / target）。"""
    result = {'path': video, 'ok': False, 't': 0.0, 'error': '', 'target': ''}
    try:
        info = probe(video)
        t = pick_time(video, info, rule, value)
        result['t'] = t
    except FFError as exc:
        log('probe failed: %s -> %s' % (video, exc))
        result['error'] = str(exc)
        return result

    own_tmp = None
    try:
        if tmpdir is None:
            own_tmp = tempfile.mkdtemp(prefix='vct_')
            tmpdir = own_tmp
        cover = os.path.join(tmpdir, 'cover_%d.jpg' % (abs(hash(video)) % 100000))
        ok, err = extract_cover_jpg(video, t, cover, timeout=timeout)
        if not ok:
            log('extract failed: %s @%.1fs -> %s' % (video, t, err))
            result['error'] = '取帧失败：%s' % err
            return result
        if backup:
            snapshot(video)              # 失败也不影响写封面
        target = write_cover(video, cover, mode=mode, backup=backup, timeout=timeout)
        result['ok'] = True
        result['target'] = target
        log('cover ok: %s @%.1fs' % (video, t))
    except FFError as exc:
        log('write failed: %s -> %s' % (video, exc))
        result['error'] = str(exc)
    finally:
        if own_tmp:
            for name in os.listdir(own_tmp):
                try:
                    os.remove(os.path.join(own_tmp, name))
                except OSError:
                    pass
            try:
                os.rmdir(own_tmp)
            except OSError:
                pass
    return result


def run_batch(files, rule='fixed', value=300.0, mode='overwrite', backup=True,
              on_start=None, on_done=None, should_stop=None, timeout=900):
    """逐个处理，返回结果列表。on_start(i, total, path) / on_done(i, total, result)。"""
    results = []
    total = len(files)
    tmpdir = tempfile.mkdtemp(prefix='vct_batch_')
    try:
        for index, video in enumerate(files):
            if should_stop and should_stop():
                log('batch stopped by user at %d/%d' % (index, total))
                break
            log('batch %d/%d start: %s' % (index + 1, total, video))
            if on_start:
                on_start(index, total, video)
            result = process_one(video, rule=rule, value=value, mode=mode,
                                 backup=backup, tmpdir=tmpdir, timeout=timeout)
            results.append(result)
            log('batch %d/%d done: ok=%s' % (index + 1, total, result['ok']))
            if on_done:
                on_done(index, total, result)
    finally:
        for name in os.listdir(tmpdir):
            try:
                os.remove(os.path.join(tmpdir, name))
            except OSError:
                pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
    return results


def write_report(results, path):
    """导出台账 CSV（UTF-8 BOM，Excel 直接打开不乱码）。"""
    with open(path, 'w', encoding='utf-8-sig', newline='') as fh:
        writer = csv.writer(fh)
        writer.writerow(['文件', '状态', '封面时间(秒)', '输出文件', '错误'])
        for item in results:
            writer.writerow([item['path'], '成功' if item['ok'] else '失败',
                             '%.2f' % item['t'], item.get('target', ''),
                             item.get('error', '')])
    return path
