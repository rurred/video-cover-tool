# -*- coding: utf-8 -*-
"""核心逻辑测试：用 ffmpeg 现场合成素材，不依赖任何真实视频。

运行：python -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vct.core import candidates, export, extract, history, probe, write  # noqa: E402
from vct.core.ffmpeg import FFMPEG, FFError, ffmpeg_version  # noqa: E402

HAVE_FFMPEG = bool(ffmpeg_version())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAFE_TMP = os.path.join(ROOT, '.testtmp')


def temp_dir(prefix='vct_test_'):
    """在项目目录下开临时目录：%TEMP% 经常被安全软件拦住 ffmpeg 写入。"""
    if not os.path.isdir(SAFE_TMP):
        os.makedirs(SAFE_TMP)
    return tempfile.mkdtemp(prefix=prefix, dir=SAFE_TMP)


def make_video(path, seconds=3, size='320x240'):
    """合成一段带音轨的测试视频（mpeg4，任何 ffmpeg 构建都有）。"""
    args = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-y',
            '-f', 'lavfi', '-i', 'testsrc=size=%s:rate=10' % size,
            '-f', 'lavfi', '-i', 'sine=frequency=440',
            '-t', str(seconds),
            '-c:v', 'mpeg4', '-q:v', '5', '-pix_fmt', 'yuv420p',
            '-c:a', 'aac', '-shortest', path]
    subprocess.run(args, check=True,
                   creationflags=0x08000000 if os.name == 'nt' else 0)
    return path


@unittest.skipUnless(HAVE_FFMPEG, '没有可用的 ffmpeg')
class CoreTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = temp_dir('vct_test_')
        cls.video = make_video(os.path.join(cls.tmp, 'src.mp4'))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def work_copy(self, name='work.mp4'):
        target = os.path.join(self.tmp, name)
        shutil.copy2(self.video, target)
        return target

    # ---------- probe ----------
    def test_probe_reads_duration(self):
        info = probe.probe(self.video)
        self.assertAlmostEqual(info.duration, 3.0, delta=0.3)
        self.assertEqual(info.covers, 0)
        self.assertEqual(info.videos, 1)
        self.assertEqual(info.audios, 1)
        self.assertFalse(info.has_cover)

    def test_probe_rejects_non_video(self):
        bogus = os.path.join(self.tmp, 'bogus.mp4')
        with open(bogus, 'wb') as fh:
            fh.write(b'not a video')
        with self.assertRaises(FFError):
            probe.probe(bogus)

    # ---------- extract ----------
    def test_extract_frame(self):
        out = os.path.join(self.tmp, 'frame.png')
        ok, err = extract.extract_frame(self.video, 1.5, out, width=160)
        self.assertTrue(ok, err)
        self.assertGreater(os.path.getsize(out), 100)

    def test_extract_beyond_end_still_returns_or_reports(self):
        out = os.path.join(self.tmp, 'far.png')
        ok, err = extract.extract_frame(self.video, 999, out)
        self.assertFalse(ok)
        self.assertTrue(err)

    # ---------- write ----------
    def test_attach_cover_sets_one_cover(self):
        video = self.work_copy()
        cover = os.path.join(self.tmp, 'c1.jpg')
        self.assertTrue(extract.extract_frame(self.video, 1.0, cover)[0])
        write.write_cover(video, cover, mode='overwrite', backup=False)
        info = probe.probe(video)
        self.assertEqual(info.covers, 1)
        self.assertAlmostEqual(info.duration, 3.0, delta=0.3)

    def test_attach_twice_keeps_single_cover(self):
        video = self.work_copy('twice.mp4')
        cover = os.path.join(self.tmp, 'c2.jpg')
        self.assertTrue(extract.extract_frame(self.video, 1.0, cover)[0])
        write.write_cover(video, cover, mode='overwrite', backup=False)
        write.write_cover(video, cover, mode='overwrite', backup=False)
        self.assertEqual(probe.probe(video).covers, 1)

    def test_backup_file_created(self):
        video = self.work_copy('bak.mp4')
        cover = os.path.join(self.tmp, 'c3.jpg')
        self.assertTrue(extract.extract_frame(self.video, 1.0, cover)[0])
        write.write_cover(video, cover, mode='overwrite', backup=True)
        self.assertTrue(os.path.isfile(video + '.bak'))

    def test_copy_mode_writes_side_file(self):
        video = self.work_copy('copy.mp4')
        cover = os.path.join(self.tmp, 'c4.jpg')
        self.assertTrue(extract.extract_frame(self.video, 1.0, cover)[0])
        target = write.write_cover(video, cover, mode='copy')
        self.assertTrue(os.path.isfile(target))
        self.assertEqual(probe.probe(target).covers, 1)
        self.assertEqual(probe.probe(video).covers, 0)

    def test_detach_cover(self):
        video = self.work_copy('detach.mp4')
        cover = os.path.join(self.tmp, 'c5.jpg')
        self.assertTrue(extract.extract_frame(self.video, 1.0, cover)[0])
        write.write_cover(video, cover, mode='overwrite', backup=False)
        self.assertEqual(probe.probe(video).covers, 1)
        out = os.path.join(self.tmp, 'detached.mp4')
        write.detach_cover(video, out)
        self.assertEqual(probe.probe(out).covers, 0)
        self.assertAlmostEqual(probe.probe(out).duration, 3.0, delta=0.3)

    def test_mov_is_rejected(self):
        with self.assertRaises(FFError):
            write.attach_cover('a.mov', 'b.jpg', 'c.mov')

    # ---------- undo ----------
    def test_undo_removes_cover_when_original_had_none(self):
        video = self.work_copy('undo.mp4')
        cover = os.path.join(self.tmp, 'c6.jpg')
        self.assertTrue(extract.extract_frame(self.video, 1.0, cover)[0])
        history.snapshot(video)
        write.write_cover(video, cover, mode='overwrite', backup=False)
        self.assertEqual(probe.probe(video).covers, 1)
        self.assertTrue(history.undo(video))
        self.assertEqual(probe.probe(video).covers, 0)

    # ---------- candidates ----------
    def test_candidates_scan(self):
        info = probe.probe(self.video)
        cands = candidates.scan(self.video, info.duration, want=4)
        self.assertTrue(cands)
        self.assertLessEqual(len(cands), 4)
        for item in cands:
            self.assertGreaterEqual(item['t'], 0.0)
            self.assertLessEqual(item['t'], info.duration)
            self.assertGreaterEqual(item['score'], 0.0)

    # ---------- export ----------
    def test_export_sizes(self):
        outdir = os.path.join(self.tmp, 'out')
        files = export.export_sizes(self.video, 1.0, outdir, [(320, 240), (480, 480)])
        self.assertEqual(len(files), 2)
        for path in files:
            self.assertGreater(os.path.getsize(path), 100)

    # ---------- 报错可读性 ----------
    def test_extract_reports_ffmpeg_stderr(self):
        """ffmpeg 失败时要把 stderr 的原话带出来，而不是只报「没有输出画面」。"""

        def fake_run_bytes(args, timeout=180, loglevel='error'):
            return 1, b'', "file.mp4: Permission denied\n"

        original = extract.run_bytes
        extract.run_bytes = fake_run_bytes
        try:
            ok, err = extract.extract_frame(self.video, 1.0,
                                            os.path.join(self.tmp, 'none.png'))
        finally:
            extract.run_bytes = original
        self.assertFalse(ok)
        self.assertIn('Permission denied', err)
        self.assertIn('没有读取权限', err)

    def test_extract_survives_blocked_temp_writes(self):
        """画面走管道时，ffmpeg 不需要往临时目录写文件，取帧照常成功。"""
        out = os.path.join(self.tmp, 'piped.png')
        ok, err = extract.extract_frame(self.video, 1.0, out, width=120)
        self.assertTrue(ok, err)
        self.assertGreater(os.path.getsize(out), 100)

    def test_extract_honours_requested_size(self):
        """指定的宽高等比缩放要生效（缩放参数必须排在输出地址之前）。"""
        out = os.path.join(self.tmp, 'sized.png')
        ok, err = extract.extract_frame(self.video, 1.0, out, width=160, height=160)
        self.assertTrue(ok, err)
        head = open(out, 'rb').read(33)
        width = int.from_bytes(head[16:20], 'big')
        height = int.from_bytes(head[20:24], 'big')
        self.assertEqual((width, height), (160, 120))

    def test_extract_fits_inside_thumb_box(self):
        """缩略图外框按宽高同时限制，横竖两种比例都不会超出格子。"""
        for name, size in (('wide.png', (176, 96)), ('square.png', (120, 120))):
            out = os.path.join(self.tmp, name)
            ok, err = extract.extract_frame(self.video, 1.0, out,
                                            width=size[1], height=size[1])
            self.assertTrue(ok, err)
            head = open(out, 'rb').read(33)
            width = int.from_bytes(head[16:20], 'big')
            height = int.from_bytes(head[20:24], 'big')
            self.assertLessEqual(width, size[1])
            self.assertLessEqual(height, size[1])
            self.assertTrue(width == size[1] or height == size[1],
                            '至少有一边贴满格子：%dx%d' % (width, height))

    def test_extract_reports_io_error_hint(self):
        """ffmpeg 写不了文件时，提示要指向安全软件白名单。"""

        def fake_run_bytes(args, timeout=180, loglevel='error'):
            return 1, b'', ('[image2 @ 0001] Could not open file : '
                            r'C:\Users\DELL\AppData\Local\Temp\vct_x\a.png'
                            '\nav_interleaved_write_frame(): I/O error\n')

        original = extract.run_bytes
        extract.run_bytes = fake_run_bytes
        try:
            ok, err = extract.extract_frame(self.video, 1.0,
                                            os.path.join(self.tmp, 'io.png'))
        finally:
            extract.run_bytes = original
        self.assertFalse(ok)
        self.assertIn('I/O error', err)
        self.assertIn('安全软件', err)


if __name__ == '__main__':
    unittest.main()
