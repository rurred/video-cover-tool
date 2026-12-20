# -*- coding: utf-8 -*-
"""命令行：给视频换封面，或者批量换。"""
import argparse
import os
import sys
import tempfile

from . import __version__, force_utf8_console
from .core import batch, candidates, history
from .core.extract import extract_cover_jpg, extract_frame
from .core.ffmpeg import FFError, ffmpeg_version
from .core.probe import probe
from .core.write import write_cover


def _seconds(text):
    """接受 300、300.5、05:00、1:02:03。"""
    text = str(text).strip()
    if ':' in text:
        total = 0.0
        for part in text.split(':'):
            total = total * 60 + float(part)
        return total
    return float(text)


def cmd_info(args):
    info = probe(args.video)
    print('文件    %s' % args.video)
    print('时长    %s 秒' % round(info.duration, 3))
    print('视频流  %d' % info.videos)
    print('音频流  %d' % info.audios)
    print('字幕流  %d' % info.subs)
    print('封面    %d' % info.covers)
    return 0


def cmd_set(args):
    if not os.path.isfile(args.video):
        sys.stderr.write('文件不存在：%s\n' % args.video)
        return 2
    if args.cover:
        if not os.path.isfile(args.cover):
            sys.stderr.write('封面文件不存在：%s\n' % args.cover)
            return 2
        cover = args.cover
    else:
        t = _seconds(args.time)
        info = probe(args.video)
        if t < 0 or t > info.duration:
            sys.stderr.write('时间 %s 超过视频长度 %s\n' % (t, round(info.duration, 2)))
            return 2
        if args.frame_out:
            ok, err = extract_frame(args.video, t, args.frame_out)
            if not ok:
                sys.stderr.write(err + '\n')
                return 1
            print('已导出 %s' % args.frame_out)
            return 0
        cover = os.path.join(tempfile.gettempdir(), 'vct_cli_cover.jpg')
        ok, err = extract_cover_jpg(args.video, t, cover)
        if not ok:
            sys.stderr.write(err + '\n')
            return 1
    if args.backup:
        history.snapshot(args.video)        # 记一笔，之后能 vct undo
    print(write_cover(args.video, cover, mode=args.mode, backup=args.backup))
    return 0


def cmd_undo(args):
    if history.undo(args.video):
        print('已恢复 %s' % args.video)
        return 0
    print('没有找到 %s 的备份' % args.video)
    return 1


def cmd_scan(args):
    points = candidates.scan(args.video, probe(args.video).duration, want=args.count)
    for item in points:
        print('%8.3f  %s  score=%.3f' % (item['t'], _mmss(item['t']), item['score']))
    return 0


def cmd_batch(args):
    files = batch.collect(args.folder, recursive=args.recursive) if args.folder else args.files
    if not files:
        sys.stderr.write('没找到视频\n')
        return 2
    if args.percent is not None:
        rule, value = 'percent', args.percent / 100.0
    elif args.auto:
        rule, value = 'auto', 0.0
    else:
        rule, value = 'fixed', _seconds(args.time or '300')
    print('共 %d 个文件，规则 %s，模式 %s' % (len(files), rule, args.mode))

    def on_done(index, total, result):
        line = '  [%d/%d] %s %s' % (index + 1, total, 'OK ' if result['ok'] else 'FAIL',
                                    os.path.basename(result['path']))
        if result.get('error'):
            line += '  ' + result['error']
        print(line)

    results = batch.run_batch(files, rule, value, mode=args.mode,
                              backup=not args.no_backup, on_done=on_done)
    ok_count = sum(1 for item in results if item['ok'])
    print('完成 %d/%d' % (ok_count, len(results)))
    if args.report:
        batch.write_report(results, args.report)
        print('报告：%s' % args.report)
    return 0 if ok_count == len(results) else 1


def _mmss(t):
    t = max(0.0, float(t))
    return '%02d:%05.2f' % (int(t // 60), t % 60)


def build_parser():
    parser = argparse.ArgumentParser(
        prog='vct', description='给本地视频换封面（不重编码，无损写回容器）')
    parser.add_argument('-v', '--version', action='version',
                        version='vct %s (ffmpeg %s)' % (__version__, ffmpeg_version() or '未找到'))
    subs = parser.add_subparsers(dest='command')

    info = subs.add_parser('info', help='看视频信息')
    info.add_argument('video')
    info.set_defaults(func=cmd_info)

    setter = subs.add_parser('set', help='设置封面')
    setter.add_argument('video')
    setter.add_argument('-t', '--time', default='300', help='取帧时间，秒或 mm:ss，默认 300')
    setter.add_argument('-m', '--mode', default='overwrite', choices=['overwrite', 'copy'])
    setter.add_argument('--no-backup', dest='backup', action='store_false')
    setter.add_argument('--cover', help='直接用这张图片当封面')
    setter.add_argument('--frame-out', help='只把这帧导成图片，不改视频')
    setter.set_defaults(func=cmd_set, backup=True)

    undo = subs.add_parser('undo', help='撤销上次更改')
    undo.add_argument('video')
    undo.set_defaults(func=cmd_undo)

    scan = subs.add_parser('scan', help='列出自动推荐的帧')
    scan.add_argument('video')
    scan.add_argument('-n', '--count', type=int, default=6)
    scan.set_defaults(func=cmd_scan)

    bat = subs.add_parser('batch', help='批量处理')
    bat.add_argument('folder', nargs='?')
    bat.add_argument('files', nargs='*')
    bat.add_argument('-r', '--recursive', action='store_true')
    bat.add_argument('-t', '--time', default='300')
    bat.add_argument('-p', '--percent', type=float)
    bat.add_argument('--auto', action='store_true')
    bat.add_argument('-m', '--mode', default='copy', choices=['overwrite', 'copy'])
    bat.add_argument('--no-backup', dest='no_backup', action='store_true')
    bat.add_argument('--report', help='把结果写成 CSV')
    bat.set_defaults(func=cmd_batch)
    return parser


def main(argv=None):
    force_utf8_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, 'func', None):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except FFError as exc:
        sys.stderr.write('出错：%s\n' % exc)
        return 1


if __name__ == '__main__':
    sys.exit(main())
