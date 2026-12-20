# -*- coding: utf-8 -*-
"""导出多尺寸封面图：crop（填满，可裁边）或 pad（留黑边，不裁）。"""
import os

from .ffmpeg import run, FFError

PRESETS = [
    ('横版 1920×1080  YouTube / B站', 1920, 1080),
    ('横版 1280×720', 1280, 720),
    ('竖版 1080×1440  B站竖屏 / 抖音', 1080, 1440),
    ('竖版 1080×1350  小红书 / Instagram', 1080, 1350),
    ('方图 1080×1080', 1080, 1080),
]


def parse_size(text):
    """'1920x1080' / '1920*1080' / '1920×1080' → (1920, 1080)。"""
    cleaned = text.lower().replace('×', 'x').replace('*', 'x').replace(' ', '')
    if 'x' not in cleaned:
        raise ValueError('尺寸格式应为 宽x高，例如 1920x1080')
    w, h = cleaned.split('x', 1)
    width, height = int(w), int(h)
    if width < 16 or height < 16:
        raise ValueError('尺寸太小')
    return width, height


def _filter(width, height, fit):
    if fit == 'pad':
        return ('scale=%d:%d:force_original_aspect_ratio=decrease,'
                'pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black' % (width, height, width, height))
    return ('scale=%d:%d:force_original_aspect_ratio=increase,'
            'crop=%d:%d' % (width, height, width, height))


def export_sizes(video, t, outdir, sizes, fit='crop', quality=2,
                 prefix='cover', timeout=300):
    """按 sizes（[(w,h), ...]）导出 jpg，返回写出的文件路径列表。"""
    if not os.path.isdir(outdir):
        os.makedirs(outdir)
    written = []
    errors = []
    for width, height in sizes:
        out = os.path.join(outdir, '%s_%dx%d.jpg' % (prefix, width, height))
        args = ['-y', '-ss', '%.3f' % max(0.0, t), '-i', video,
                '-frames:v', '1', '-an', '-sn', '-map', '0:V:0',
                '-vf', _filter(width, height, fit),
                '-q:v', str(int(quality)), out]
        rc, stdout, stderr = run(args, timeout=timeout)
        if rc == 0 and os.path.isfile(out) and os.path.getsize(out) > 0:
            written.append(out)
        else:
            errors.append((out, (stderr or stdout).strip()[-300:]))
    if not written and errors:
        raise FFError('一张都没导出成功：%s' % errors[0][1])
    return written
