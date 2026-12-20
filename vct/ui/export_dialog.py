# -*- coding: utf-8 -*-
"""导出多尺寸封面图。"""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..core.export import PRESETS, export_sizes
from .util import fmt, open_in_explorer


class ExportDialog(tk.Toplevel):

    def __init__(self, master, app):
        tk.Toplevel.__init__(self, master)
        self.app = app
        self.q = []
        self.vars = []

        self.title('导出多尺寸封面')
        self.geometry('440x430')
        self.transient(master)

        body = ttk.Frame(self, padding=12)
        body.pack(fill='both', expand=True)

        ttk.Label(body, text='从第 %s 帧导出，勾选需要的尺寸：' % fmt(app.current_t),
                  font=('Microsoft YaHei UI', 10)).pack(anchor='w')

        sizes = ttk.LabelFrame(body, text='尺寸', padding=8)
        sizes.pack(fill='x', pady=8)
        for label, width, height in PRESETS:
            var = tk.BooleanVar(value=(width, height) in ((1920, 1080), (1280, 720)))
            ttk.Checkbutton(sizes, text=label, variable=var).pack(anchor='w')
            self.vars.append(((width, height), var))

        fit = ttk.LabelFrame(body, text='比例不一致时', padding=8)
        fit.pack(fill='x')
        self.fit = tk.StringVar(value='crop')
        ttk.Radiobutton(fit, text='裁切填满（推荐）', variable=self.fit,
                        value='crop').pack(anchor='w')
        ttk.Radiobutton(fit, text='留黑边完整显示', variable=self.fit,
                        value='pad').pack(anchor='w')

        out_row = ttk.Frame(body)
        out_row.pack(fill='x', pady=8)
        ttk.Label(out_row, text='输出到').pack(side='left')
        self.outdir = ttk.Entry(out_row)
        self.outdir.pack(side='left', fill='x', expand=True, padx=4)
        self.outdir.insert(0, app.cfg.get('last_dir') or os.path.expanduser('~'))
        ttk.Button(out_row, text='…', width=3, command=self.choose_dir).pack(side='left')

        self.status = ttk.Label(body, text='', foreground='#666666',
                                font=('Microsoft YaHei UI', 9), wraplength=380)
        self.status.pack(anchor='w', pady=6)

        buttons = ttk.Frame(body)
        buttons.pack(fill='x', side='bottom')
        self.btn = ttk.Button(buttons, text='导出', command=self.run)
        self.btn.pack(side='left')
        ttk.Button(buttons, text='关闭', command=self.destroy).pack(side='right')

        self.after(100, self._poll)

    def choose_dir(self):
        path = filedialog.askdirectory(title='选择输出目录')
        if path:
            self.outdir.delete(0, 'end')
            self.outdir.insert(0, path)

    def run(self):
        sizes = [size for size, var in self.vars if var.get()]
        if not sizes:
            messagebox.showinfo('提示', '至少勾一个尺寸')
            return
        outdir = self.outdir.get().strip()
        if not outdir or not os.path.isdir(outdir):
            messagebox.showwarning('目录不对', '输出目录不存在')
            return
        self.btn.config(state='disabled')
        self.status.config(text='正在导出…')
        video = self.app.video
        t = self.app.current_t
        fit = self.fit.get()

        def work():
            try:
                made = export_sizes(video, t, outdir, sizes, fit=fit)
                self.q.append(('ok', outdir, made))
            except Exception as exc:
                self.q.append(('fail', str(exc), []))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        while self.q:
            item = self.q.pop(0)
            if item[0] == 'ok':
                self.status.config(text='已导出 %d 张到 %s' % (len(item[2]), item[1]))
                if messagebox.askyesno('完成', '导出 %d 张图片。\n\n打开文件夹看看？' % len(item[2])):
                    open_in_explorer(item[1])
                self.destroy()
            elif item[0] == 'fail':
                self.status.config(text='导出失败：%s' % item[1])
                messagebox.showerror('导出失败', item[1])
                self.btn.config(state='normal')
        self.after(100, self._poll)
