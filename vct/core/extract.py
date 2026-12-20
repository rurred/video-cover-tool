# -*- coding: utf-8 -*-
"""取帧：三级回退，始终只挑真实视频流（排除已内嵌的封面图）。

画面统一走管道（-f image2pipe 输出到 stdout），由 Python 写盘：
安全软件常拦截未签名 ffmpeg.exe 往临时目录写文件，走管道可绕开这一限制。
"""
import os

from .ffmpeg import run_bytes, FFError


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
    if 'i/o error' in low or 'could not open file' in low:
        return ('写不了临时画面文件：多半是 360、卡巴斯基一类的安全软件拦住了 ffmpeg。\n'
                '把本程序所在文件夹加进杀毒软件的「信任 / 白名单」，或者用「以管理员身份运行」再试。')
    if ('permission denied' in low or 'access is denied' in low
            or '拒绝访问' in (text or '')):
        return ('没有读取权限：这个视频可能属于管理员账号，或被安全软件拦住了。\n'
                '把它复制到自己的文件夹里再试，或者用「以管理员身份运行」打开本程序。')
    if 'no such file' in low or 'invalid argument' in low:
        return 'ffmpeg 打不开这个路径，检查文件是否还在、路径里有没有异常字符。'
    if 'moov atom not found' in low or 'invalid data' in low:
        return '这个文件可能没下载完整，或者根本不是标准视频。'
    return ''


def _save(out, data):
    """把字节写到目标文件；失败时给出可读的原因。"""
    try:
        with open(out, 'wb') as fh:
            fh.write(data)
    except OSError as exc:
        return '写不了画面文件 %s：%s' % (os.path.basename(out), exc)
    return ''


def _try_plans(plans, out, timeout):
    """依次尝试，第一个拿到非空画面就写盘。返回 (ok, err_text)。"""
    last = ''
    for args in plans:
        try:
            rc, data, stderr = run_bytes(args, timeout=timeout)
        except FFError as exc:
            last = str(exc)
            continue
        if data:
            problem = _save(out, data)
            if not problem:
                return True, ''
            last = problem
            continue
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
    if _is_jpeg(out):
        codec = ['-c:v', 'mjpeg', '-q:v', str(int(quality))]
    else:
        codec = ['-c:v', 'png']
    stamp = '%.3f' % max(0.0, t)

    def build(fast_seek=True, scaled=True):
        """输入定位（快）/ 输出定位（准）两种取法，缩放参数必须在输出地址之前。"""
        if fast_seek:
            args = ['-ss', stamp, '-i', video]
        else:
            args = ['-i', video, '-ss', stamp]
        args += ['-frames:v', '1', '-an', '-sn', '-map', '0:V:0'] + codec
        if scaled and vf:
            args += ['-vf', vf]
        return args + ['-f', 'image2pipe', '-']

    plans = [build(True, True)]
    if vf:
        plans.append(build(True, False))
    plans.append(build(False, True))
    return _try_plans(plans, out, timeout)


def extract_cover_jpg(video, t, out, quality=2, timeout=180):
    """取一帧存成 jpg，供写回容器使用。"""
    return extract_frame(video, t, out, quality=quality, timeout=timeout)
