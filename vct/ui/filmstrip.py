# -*- coding: utf-8 -*-
"""底部时间轴缩略图条：点击跳转、悬停描边、当前帧描边。"""
import os
import threading

import tkinter as tk
from tkinter import ttk

from ..core.extract import extract_frame
from .util import fmt


class FilmStrip(tk.Frame):
    """固定 24 格缩略图。每格记录自己的矩形与时间，点击做命中测试。"""

    THUMB_W = 176
    THUMB_H = 96          # 缩略图外框：宽高都受限，竖屏视频也不会被裁掉
    COUNT = 24
    GAP = 6
    PAD = 6

    def __init__(self, master, on_seek=None, on_ready=None):
        tk.Frame.__init__(self, master)
        self.on_seek = on_seek
        self.on_ready = on_ready

        self.canvas = tk.Canvas(self, height=self.THUMB_H + 2 * self.PAD + 4,
                                bg='#1b1b1b', highlightthickness=0)
        self.bar = ttk.Scrollbar(self, orient='horizontal', command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.bar.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.bar.grid(row=1, column=0, sticky='ew')
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.canvas.bind('<Button-1>', self._on_click)
        self.canvas.bind('<Motion>', self._on_motion)
        self.canvas.bind('<Leave>', self._on_leave)
        self.canvas.bind('<MouseWheel>', self._on_wheel)
        self.canvas.bind('<Shift-MouseWheel>', self._on_wheel)

        self._imgs = []
        self._q = []
        self._token = 0
        self._polling = False
        self.thumbs = {}          # index -> (t, x0, y0, x1, y1)
        self.step = 0.0
        self.sel_t = None
        self.hover_index = None
        self.reset()

    # ---------------- 对外接口 ----------------
    def reset(self):
        """清空并作废正在跑的线程。"""
        self._token += 1
        self._q = []
        self.thumbs = {}
        self._imgs = []
        self.sel_t = None
        self.hover_index = None
        self.step = 0.0
        self.canvas.delete('all')
        self.canvas.configure(scrollregion=(0, 0, 0, 0))

    def load(self, path, duration, tmpdir):
        """重建整条缩略图（后台线程，边生成边显示）。"""
        self.reset()
        if not path or duration <= 0:
            return
        self.step = float(duration) / self.COUNT
        token = self._token

        def work():
            for index in range(self.COUNT):
                if token != self._token:
                    return
                t = index * self.step
                out = os.path.join(tmpdir, 'th_%d_%d.png' % (token, index))
                ok, _ = extract_frame(path, t, out, width=self.THUMB_W,
                                      height=self.THUMB_H, timeout=120)
                self._q.append(('thumb', token, index, out if ok else '', t))
            self._q.append(('done', token, 0, '', 0.0))

        threading.Thread(target=work, daemon=True).start()
        if not self._polling:
            self._polling = True
            self.after(60, self._poll)

    def mark(self, t):
        """把当前预览时间对应的格子描成橙色。"""
        self.sel_t = t
        self.canvas.delete('sel')
        if not self.thumbs or not self.step:
            return
        best = None
        for index, box in self.thumbs.items():
            distance = abs(box[0] - t)
            if best is None or distance < best[0]:
                best = (distance, index, box)
        if best is None or best[0] > self.step / 2.0:
            return
        _, x0, y0, x1, y1 = best[2]
        self.canvas.create_rectangle(x0, y0, x1, y1, outline='#ff9f1a',
                                     width=3, tags=('sel',))

    # ---------------- 内部 ----------------
    def _poll(self):
        while self._q:
            kind, token, index, path, t = self._q.pop(0)
            if token != self._token:
                self._q = []
                self._polling = False
                return
            if kind == 'done':
                self._polling = False
                if self.on_ready:
                    self.on_ready()
                return
            self._add_thumb(index, path, t)
        self.after(60, self._poll)

    def _add_thumb(self, index, path, t):
        if not path:
            return
        try:
            img = tk.PhotoImage(file=path)
        except Exception:
            return
        width, height = img.width(), img.height()
        slot_x = self.PAD + index * (self.THUMB_W + self.GAP)
        center_x = slot_x + self.THUMB_W // 2
        center_y = self.PAD + self.THUMB_H // 2
        x = center_x - width // 2
        y = center_y - height // 2
        self.canvas.create_rectangle(x - 2, y - 2, x + width + 2, y + height + 2,
                                     fill='#ffffff', outline='#3c3c3c', tags=('cell',))
        self.canvas.create_image(x, y, image=img, anchor='nw', tags=('cell',))
        self.canvas.create_text(x + 2, y + height - 2, text=fmt(t), anchor='sw',
                                fill='#ffd400', font=('Consolas', 8), tags=('cell',))
        self._imgs.append(img)
        self.thumbs[index] = (t, slot_x, self.PAD, slot_x + self.THUMB_W,
                              self.PAD + self.THUMB_H)
        self.canvas.configure(scrollregion=(
            0, 0, 2 * self.PAD + self.COUNT * (self.THUMB_W + self.GAP),
            self.THUMB_H + 2 * self.PAD))
        if self.sel_t is not None:
            self.mark(self.sel_t)
        if self.hover_index == index:
            self._draw_hover(index)

    def _cell_at(self, event):
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        for index, (t, x0, y0, x1, y1) in self.thumbs.items():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return index, t
        return None, None

    def _on_click(self, event):
        index, t = self._cell_at(event)
        if index is None:
            return
        self.mark(t)
        if self.on_seek:
            self.on_seek(t)

    def _draw_hover(self, index):
        self.canvas.delete('hover')
        if index not in self.thumbs:
            return
        _, x0, y0, x1, y1 = self.thumbs[index]
        self.canvas.create_rectangle(x0, y0, x1, y1, outline='#1e90ff',
                                     width=2, tags=('hover',))

    def _on_motion(self, event):
        index, _ = self._cell_at(event)
        if index == self.hover_index:
            return
        self.hover_index = index
        if index is None:
            self.canvas.delete('hover')
            self.canvas.configure(cursor='')
            return
        self.canvas.configure(cursor='hand2')
        self._draw_hover(index)

    def _on_leave(self, _event):
        if self.hover_index is None:
            return
        self.hover_index = None
        self.canvas.delete('hover')
        self.canvas.configure(cursor='')

    def _on_wheel(self, event):
        delta = -1 if event.delta > 0 else 1
        self.canvas.xview_scroll(delta * 2, 'units')
