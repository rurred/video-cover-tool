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
