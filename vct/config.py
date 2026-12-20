# -*- coding: utf-8 -*-
"""用户偏好持久化（JSON，放在 %APPDATA%\\VCT\\config.json）。"""
import json
import os

from .paths import user_config_dir

CONFIG_DIR = user_config_dir()
CONFIG_FILE = os.path.join(CONFIG_DIR, 'config.json')

DEFAULTS = {
    'last_dir': '',
    'rule': 'fixed',                      # fixed | percent | auto
    'value': 300.0,                       # fixed 用秒数，percent 用 0-1
    'fit': 'crop',                        # crop | pad
    'sizes': ['1920x1080', '1280x720'],
    'backup': True,                       # 写封面前备份原封面，支持撤销
    'ffmpeg': '',                         # 自定义 ffmpeg 路径（空=自动）
}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            cfg.update(data)
    except (IOError, OSError, ValueError):
        pass
    return cfg


def save(cfg):
    """写配置；失败静默返回 False，不影响主流程。"""
    try:
        if not os.path.isdir(CONFIG_DIR):
            os.makedirs(CONFIG_DIR)
        tmp = CONFIG_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_FILE)
        return True
    except (IOError, OSError):
        return False
