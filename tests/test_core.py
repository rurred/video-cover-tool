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
        cls.tmp = tempfile.mkdtemp(prefix='vct_test_')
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

        def fake_run(args, timeout=180, loglevel='error'):
            return 1, '', "file.mp4: Permission denied\n"

        original = extract.run
        extract.run = fake_run
        try:
            ok, err = extract.extract_frame(self.video, 1.0,
                                            os.path.join(self.tmp, 'none.png'))
        finally:
            extract.run = original
        self.assertFalse(ok)
        self.assertIn('Permission denied', err)
        self.assertIn('没有读取权限', err)


if __name__ == '__main__':
    unittest.main()
