# -*- coding: utf-8 -*-
"""自动候选帧：一次降采样扫描，按 镜头切换 + 亮度 + 饱和度 打分。

思路：把整片按固定帧率抽成 160px 宽的小图，让 ffmpeg 顺带算出
每帧的场景切换分（scene）、亮度均值（YAVG）和饱和度（SATAVG），
再在 Python 里合成一个 0-1 的分数，最后按时间间隔去重，取前 N 名。
一次扫描即可，长片也能在十几秒内出结果。
"""
import os
import re

from .ffmpeg import run, FFError

FRAME_RE = re.compile(r'pts_time:\s*([0-9.]+)')

# 打分权重：镜头切换最重要，太暗/过曝扣分，灰扑扑的片子给饱和度一点奖励
W_SCENE = 0.55
W_BRIGHT = 0.30
W_SAT = 0.15


def _band(yavg):
    """亮度落在 40-210 之间给满分，越极端越低。"""
    if 40.0 <= yavg <= 210.0:
        return 1.0
    return max(0.0, 1.0 - abs(yavg - 125.0) / 125.0)


def score_of(scene, yavg, satavg):
    s = min(1.0, max(0.0, scene) / 0.2) * W_SCENE
    s += _band(yavg) * W_BRIGHT
    s += min(1.0, max(0.0, satavg) / 40.0) * W_SAT
    return max(0.0, min(1.0, s))


def _parse(text):
    """解析 metadata=print 的输出，返回 [(t, scene, yavg, satavg), ...]。"""
    frames = []
    t = None
    scene = yavg = satavg = 0.0
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('frame:'):
            if t is not None:
                frames.append((t, scene, yavg, satavg))
            match = FRAME_RE.search(line)
            t = float(match.group(1)) if match else None
            scene = yavg = satavg = 0.0
        elif 'lavfi.scene_score=' in line:
            try:
                scene = float(line.split('=', 1)[1])
            except ValueError:
                scene = 0.0
        elif 'lavfi.signalstats.YAVG=' in line:
            try:
                yavg = float(line.split('=', 1)[1])
            except ValueError:
                yavg = 0.0
        elif 'lavfi.signalstats.SATAVG=' in line:
            try:
                satavg = float(line.split('=', 1)[1])
            except ValueError:
                satavg = 0.0
    if t is not None:
        frames.append((t, scene, yavg, satavg))
    return frames


def scan(video, duration, want=6, max_samples=2400, timeout=900):
    """返回按分数降序的候选帧 [{t, score, scene, yavg}, ...]。

    扫描失败时抛 FFError；调用方可退化成均匀采样。
    """
    duration = max(0.1, float(duration))
    fps = 2.0 if duration <= max_samples / 2.0 else max(0.2, max_samples / duration)
    vf = ("fps=%.3f,scale=160:-2,select='gte(scene,0)',"
          "signalstats,metadata=mode=print:file=-" % fps)
    args = ['-nostats', '-i', video, '-map', '0:V:0', '-an', '-sn',
            '-vf', vf, '-f', 'null', '-']
    rc, stdout, stderr = run(args, timeout=timeout)
    text = stdout or stderr
    frames = _parse(text)
    if not frames:
        raise FFError('扫描没有拿到任何帧数据：%s' % (stderr.strip()[-300:] or '原因未知'))

    items = []
    for t, scene, yavg, satavg in frames:
        if t < 0.5 or t > duration - 0.5:
            continue
        items.append({'t': t, 'score': score_of(scene, yavg, satavg),
                      'scene': scene, 'yavg': yavg})
    if not items:
        items = [{'t': duration / 2.0, 'score': 0.0, 'scene': 0.0, 'yavg': 128.0}]

    items.sort(key=lambda d: (-d['score'], d['t']))
    gap = max(1.0, duration / 40.0)      # 相邻候选至少隔开 2.5% 的时长
    picked = []
    for item in items:
        if all(abs(item['t'] - p['t']) >= gap for p in picked):
            picked.append(item)
        if len(picked) >= want:
            break
    picked.sort(key=lambda d: d['t'])
    return picked


def best_t(video, duration, timeout=900):
    """只取一个最佳时间点；扫描失败时退回 40% 处。"""
    try:
        picked = scan(video, duration, want=1, timeout=timeout)
    except FFError:
        return min(max(0.1, duration * 0.4), max(0.1, duration - 0.5))
    return picked[0]['t'] if picked else max(0.1, duration * 0.4)


def even_times(duration, count=6):
    """均匀采样，作为扫描失败时的兜底。"""
    duration = max(0.1, duration)
    return [{'t': duration * (i + 0.5) / count, 'score': 0.0, 'scene': 0.0, 'yavg': 0.0}
            for i in range(count)]
