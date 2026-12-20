# -*- coding: utf-8 -*-
"""自动推荐帧。"""
import os
import threading
import tkinter as tk
from tkinter import ttk

from ..core import candidates
from ..core.extract import extract_frame
from .util import fmt

TILE_W, TILE_H = 300, 200


class CandidatesDialog(tk.Toplevel):

    def __init__(self, master, app, video, duration):
        tk.Toplevel.__init__(self, master)
        self.app = app
        self.video = video
        self.duration = duration
        self.images = []
        self.results = []
        self.q = []

        self.title('自动推荐帧 · %s' % os.path.basename(video))
        self.geometry('1020x620')
        self.transient(master)

        head = ttk.Frame(self, padding=10)
        head.pack(fill='x')
        self.head_label = ttk.Label(head, text='正在扫描画面变化、亮度和色彩…',
                                    font=('Microsoft YaHei UI', 10))
        self.head_label.pack(side='left')
        self.bar = ttk.Progressbar(head, mode='indeterminate', length=160)
        self.bar.pack(side='right')
        self.bar.start(12)

        self.body = ttk.Frame(self, padding=(10, 0))
        self.body.pack(fill='both', expand=True)

        foot = ttk.Frame(self, padding=10)
        foot.pack(fill='x')
        ttk.Label(foot, text='点任意一张就用那一帧。数字是时间点，下面小字是评分。',
                  foreground='#666666').pack(side='left')
        ttk.Button(foot, text='关闭', command=self.destroy).pack(side='right')

        self.after(80, self._poll)
        threading.Thread(target=self._scan, daemon=True).start()

    def _scan(self):
        try:
            points = candidates.scan(self.video, self.duration)
            self.q.append(('scan_done', points, None))
        except Exception as exc:
            self.q.append(('scan_failed', str(exc), None))

    def _poll(self):
        while self.q:
            item = self.q.pop(0)
            if item[0] == 'scan_done':
                self.bar.stop()
                self.bar.pack_forget()
                self.head_label.config(text='推荐 %d 帧，点一张应用' % len(item[1]))
                self.results = item[1]
                if not item[1]:
                    ttk.Label(self.body, text='这段视频没扫出明显不同的画面，'
                                              '可以退回去手动拖时间。').pack(pady=30)
                self._render(item[1])
            elif item[0] == 'scan_failed':
                self.bar.stop()
                self.bar.pack_forget()
                self.head_label.config(text='扫描失败：%s' % item[1])
            elif item[0] == 'thumb':
                _, index, path = item
                if path and index < len(self.images):
                    try:
                        self.images[index] = tk.PhotoImage(file=path)
                    except Exception:
                        self.images[index] = None
                if index < len(self.images):
                    self._set_tile_image(index)
        self.after(80, self._poll)

    def _render(self, points):
        for column in range(3):
            self.body.columnconfigure(column, weight=1)
        self.tiles = []
        for index, item in enumerate(points):
            t = item['t']
            tile = ttk.Frame(self.body, padding=6)
            tile.grid(row=index // 3, column=index % 3, sticky='nsew')
            holder = ttk.Frame(tile, width=TILE_W, height=TILE_H)
            holder.pack_propagate(False)
            holder.pack()
            label = ttk.Label(holder, text='…', anchor='center')
            label.pack(fill='both', expand=True)
            caption = ttk.Button(
                tile, text='%s   评分 %.2f' % (fmt(t), item['score']),
                command=lambda value=t: self.use(value))
            caption.pack(fill='x', pady=(4, 0))
            self.tiles.append((holder, label))
            self.images.append(None)
            threading.Thread(target=self._thumb, args=(index, t), daemon=True).start()

    def _thumb(self, index, point):
        out = os.path.join(self.app.tmpdir, 'cand_%d_%d.png' % (index, int(point * 1000)))
        ok, _err = extract_frame(self.video, point, out, TILE_W, TILE_H)
        self.q.append(('thumb', index, out if ok else ''))

    def _set_tile_image(self, index):
        image = self.images[index]
        _holder, label = self.tiles[index]
        if image is not None:
            label.config(image=image, text='')

    def use(self, t):
        self.app.goto(t)
        self.destroy()
