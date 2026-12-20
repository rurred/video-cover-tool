# -*- coding: utf-8 -*-
"""取帧：三级回退，始终只挑真实视频流（排除已内嵌的封面图）。"""
import os

from .ffmpeg import run, FFError


def _scale_filter(width=0, height=0):
    if width and height:
        return 'scale=%d:%d:force_original_aspect_ratio=decrease' % (width, height)
    if width:
        return 'scale=%d:-2' % width
    return ''


def _is_jpeg(path):
    return path.lower().endswith(('.jpg', '.jpeg'))


def _last_line(text):
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    return lines[-1] if lines else ''


def _hint(text):
    """把 ffmpeg 的英文报错翻译成用户能照着做的建议。"""
    low = (text or '').lower()
    if ('permission denied' in low or 'access is denied' in low
            or '拒绝访问' in (text or '')):
        return ('没有读取权限：这个视频可能属于管理员账号，或被安全软件拦住了。\n'
                '把它复制到自己的文件夹里再试，或者用「以管理员身份运行」打开本程序。')
    if 'no such file' in low or 'invalid argument' in low:
        return 'ffmpeg 打不开这个路径，检查文件是否还在、路径里有没有异常字符。'
    if 'moov atom not found' in low or 'invalid data' in low:
        return '这个文件可能没下载完整，或者根本不是标准视频。'
    return ''


def _try_plans(plans, out, timeout):
    """依次尝试，留下第一个非空输出。返回 (ok, err_text)。"""
    last = ''
    for args in plans:
        if os.path.exists(out):
            try:
                os.remove(out)
            except OSError:
                pass
        try:
            rc, _stdout, stderr = run(args, timeout=timeout)
        except FFError as exc:
            last = str(exc)
            continue
        if os.path.isfile(out) and os.path.getsize(out) > 0:
            return True, ''
        detail = _last_line(stderr)
        if not detail:
            detail = 'ffmpeg 没有输出画面（返回码 %d）' % rc
        last = detail
        extra = _hint(detail)
        if extra:
            last = detail + '\n\n' + extra
    return False, last


def extract_frame(video, t, out, width=0, height=0, quality=2, timeout=180):
    """把 t 秒处的画面写到 out（png/jpg）。

    回退顺序：输入定位+缩放 → 输入定位无缩放 → 输出定位（慢但兼容性最好）。
    """
    vf = _scale_filter(width, height)
    tail = ['-frames:v', '1', '-an', '-sn', '-map', '0:V:0', '-y']
    if _is_jpeg(out):
        tail += ['-q:v', str(int(quality))]
    head = ['-ss', '%.3f' % max(0.0, t), '-i', video]

    plans = [head + tail + (['-vf', vf] if vf else []) + [out]]
    if vf:
        plans.append(head + tail + [out])
    plans.append(['-i', video, '-ss', '%.3f' % max(0.0, t)] + tail
                 + (['-vf', vf] if vf else []) + [out])
    return _try_plans(plans, out, timeout)


def extract_cover_jpg(video, t, out, quality=2, timeout=180):
    """取一帧存成 jpg，供写回容器使用。"""
    return extract_frame(video, t, out, quality=quality, timeout=timeout)
