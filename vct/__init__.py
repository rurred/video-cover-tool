# -*- coding: utf-8 -*-
"""Video Cover Tool —— 给本地视频挑一帧当封面，无损写回容器。

模块划分：
    vct.core.*   纯逻辑，不依赖 GUI，可被 CLI / 批处理 / 测试复用
    vct.ui.*     Tkinter 界面
    vct.cli      命令行入口
"""

__version__ = '1.0.0'
__author__ = 'rurred'
__license__ = 'MIT'


def force_utf8_console():
    """尽量把标准输出/错误切到 UTF-8，避免 Windows 控制台 GBK 下打印中文崩溃。"""
    import sys

    for name in ('stdout', 'stderr'):
        stream = getattr(sys, name, None)
        if stream is None:
            continue
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
            continue
        except Exception:
            pass
        try:
            import io

            buffer = getattr(stream, 'buffer', None)
            if buffer is not None:
                setattr(sys, name, io.TextIOWrapper(
                    buffer, encoding='utf-8', errors='replace', line_buffering=True))
        except Exception:
            pass
