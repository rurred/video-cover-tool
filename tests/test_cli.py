# -*- coding: utf-8 -*-
"""命令行测试：跑真实的 vct 子命令，检查输出与文件状态。"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_core import HAVE_FFMPEG, make_video          # noqa: E402
from vct import cli                                           # noqa: E402
from vct.core.ffmpeg import ffmpeg_version                    # noqa: E402
from vct.core.probe import probe                              # noqa: E402


@unittest.skipUnless(HAVE_FFMPEG and bool(ffmpeg_version()), '没有可用的 ffmpeg')
class CliTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='vct_cli_')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.video = make_video(os.path.join(self.tmp, 'clip.mp4'), seconds=3)

    def test_version_flag(self):
        with self.assertRaises(SystemExit) as ctx:
            cli.main(['--version'])
        self.assertEqual(ctx.exception.code, 0)

    def test_info(self):
        self.assertEqual(cli.main(['info', self.video]), 0)

    def test_set_copy_creates_cover(self):
        self.assertEqual(cli.main(['set', self.video, '-t', '1.5', '-m', 'copy']), 0)
        copy = os.path.join(self.tmp, 'clip_cover.mp4')
        self.assertTrue(os.path.isfile(copy))
        self.assertEqual(probe(copy).covers, 1)
        self.assertEqual(probe(self.video).covers, 0)     # 原文件没动

    def test_set_overwrite_and_undo(self):
        self.assertEqual(cli.main(['set', self.video, '-t', '2', '--no-backup']), 0)
        self.assertEqual(probe(self.video).covers, 1)
        self.assertEqual(cli.main(['set', self.video, '-t', '1']), 0)
        self.assertEqual(probe(self.video).covers, 1)     # 还是只有一张
        self.assertEqual(cli.main(['undo', self.video]), 0)

    def test_frame_out_does_not_touch_video(self):
        out = os.path.join(self.tmp, 'frame.png')
        self.assertEqual(cli.main(['set', self.video, '-t', '1', '--frame-out', out]), 0)
        self.assertTrue(os.path.isfile(out))
        self.assertEqual(probe(self.video).covers, 0)

    def test_scan(self):
        self.assertEqual(cli.main(['scan', self.video, '-n', '3']), 0)

    def test_batch_folder(self):
        folder = os.path.join(self.tmp, 'many')
        os.makedirs(folder, exist_ok=True)
        for index in range(2):
            make_video(os.path.join(folder, 'v%d.mp4' % index), seconds=2)
        report = os.path.join(self.tmp, 'report.csv')
        self.assertEqual(cli.main(['batch', folder, '-t', '1', '-m', 'copy',
                                   '--report', report]), 0)
        self.assertTrue(os.path.isfile(report))
        self.assertEqual(len([n for n in os.listdir(folder) if n.endswith('_cover.mp4')]), 2)

    def test_missing_file(self):
        self.assertEqual(cli.main(['info', os.path.join(self.tmp, 'nope.mp4')]), 1)

    def test_chinese_output_survives_narrow_console(self):
        """PIPE/控制台是 cp1252 等窄编码时，中文输出不能抛 UnicodeEncodeError。"""
        env = dict(os.environ)
        env['PYTHONIOENCODING'] = 'cp1252'
        env['PYTHONPATH'] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        proc = subprocess.run([sys.executable, '-m', 'vct', 'info', self.video],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(proc.returncode, 0,
                         proc.stderr.decode('utf-8', 'replace'))


if __name__ == '__main__':
    unittest.main()
