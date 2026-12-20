# -*- coding: utf-8 -*-
"""批量处理。"""
import os
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..core import batch


class BatchDialog(tk.Toplevel):

    def __init__(self, master, app):
        tk.Toplevel.__init__(self, master)
        self.app = app
        self.files = []
        self.running = False
        self.stop_flag = False
        self.q = []
        self.current_t0 = None
        self.done_count = 0

        self.title('批量处理')
        self.geometry('820x660')
        self.transient(master)

        body = ttk.Frame(self, padding=10)
        body.pack(fill='both', expand=True)

        # 文件夹
        folder_row = ttk.Frame(body)
        folder_row.pack(fill='x')
        ttk.Label(folder_row, text='文件夹', width=8).pack(side='left')
        self.folder = ttk.Entry(folder_row)
        self.folder.pack(side='left', fill='x', expand=True)
        ttk.Button(folder_row, text='选择…', command=self.choose_folder).pack(side='left', padx=(4, 0))
        ttk.Button(folder_row, text='扫描', command=self.scan_folder).pack(side='left', padx=(4, 0))

        opt_row = ttk.Frame(body)
        opt_row.pack(fill='x', pady=(4, 8))
        self.recursive = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt_row, text='包含子文件夹', variable=self.recursive).pack(side='left')
        ttk.Button(opt_row, text='添加文件…', command=self.add_files).pack(side='left', padx=8)
        ttk.Button(opt_row, text='清空列表', command=self.clear_list).pack(side='left')

        # 列表
        list_frame = ttk.Frame(body)
        list_frame.pack(fill='both', expand=True)
        scroll = ttk.Scrollbar(list_frame)
        scroll.pack(side='right', fill='y')
        self.listbox = tk.Listbox(list_frame, yscrollcommand=scroll.set, selectmode='extended',
                                  font=('Microsoft YaHei UI', 9))
        self.listbox.pack(side='left', fill='both', expand=True)
        scroll.config(command=self.listbox.yview)

        # 规则
        rule = ttk.LabelFrame(body, text='取帧规则', padding=8)
        rule.pack(fill='x', pady=(8, 0))
        self.rule = tk.StringVar(value='fixed')
        line_one = ttk.Frame(rule)
        line_one.pack(fill='x')
        ttk.Radiobutton(line_one, text='固定时间点：第', variable=self.rule,
                        value='fixed').pack(side='left')
        self.minutes = ttk.Spinbox(line_one, from_=0, to=600, increment=0.5, width=6)
        self.minutes.set(5)
        self.minutes.pack(side='left', padx=2)
        ttk.Label(line_one, text='分钟处（不到这么长的视频取结尾前一点）').pack(side='left')

        line_two = ttk.Frame(rule)
        line_two.pack(fill='x', pady=(4, 0))
        ttk.Radiobutton(line_two, text='按比例：视频', variable=self.rule,
                        value='percent').pack(side='left')
        self.percent = ttk.Spinbox(line_two, from_=1, to=99, increment=5, width=5)
        self.percent.set(40)
        self.percent.pack(side='left', padx=2)
        ttk.Label(line_two, text='% 位置').pack(side='left')

        line_three = ttk.Frame(rule)
        line_three.pack(fill='x', pady=(4, 0))
        ttk.Radiobutton(line_three, text='自动挑一帧（逐条分析画面，慢一些）',
                        variable=self.rule, value='auto').pack(side='left')

        # 写回方式
        write = ttk.LabelFrame(body, text='写回方式', padding=8)
        write.pack(fill='x', pady=(8, 0))
        self.mode = tk.StringVar(value='copy')
        ttk.Radiobutton(write, text='另存为副本（原文件不动）', variable=self.mode,
                        value='copy').pack(side='left')
        ttk.Radiobutton(write, text='覆盖原文件', variable=self.mode,
                        value='overwrite').pack(side='left', padx=10)
        self.backup = tk.BooleanVar(value=True)
        ttk.Checkbutton(write, text='覆盖前备份为 .bak', variable=self.backup).pack(side='left')

        # 执行
        run_row = ttk.Frame(body)
        run_row.pack(fill='x', pady=(8, 0))
        self.btn_start = ttk.Button(run_row, text='开始处理', command=self.start)
        self.btn_start.pack(side='left')
        self.btn_stop = ttk.Button(run_row, text='停止', command=self.stop, state='disabled')
        self.btn_stop.pack(side='left', padx=6)
        self.progress = ttk.Progressbar(run_row, mode='determinate')
        self.progress.pack(side='left', fill='x', expand=True, padx=8)
        self.count_label = ttk.Label(run_row, text='0 / 0', width=10)
        self.count_label.pack(side='left')

        self.log = tk.Text(body, height=7, font=('Consolas', 9), state='disabled',
                           background='#fafafa', relief='flat')
        self.log.pack(fill='x', pady=(8, 0))

        self.after(100, self._poll)

    # ---------- 列表 ----------
    def choose_folder(self):
        path = filedialog.askdirectory(title='选择视频所在文件夹')
        if path:
            self.folder.delete(0, 'end')
            self.folder.insert(0, path)
            self.scan_folder()

    def scan_folder(self):
        folder = self.folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning('文件夹不对', '请先选一个存在的文件夹')
            return
        found = batch.collect(folder, recursive=self.recursive.get())
        self.files = found
        self._refresh_list()
        self._log('在 %s 找到 %d 个视频' % (folder, len(found)))

    def add_files(self):
        paths = filedialog.askopenfilenames(
            title='选择视频',
            filetypes=[('视频文件', ' '.join('*' + e for e in batch.VIDEO_EXTS))])
        for path in paths:
            if path not in self.files:
                self.files.append(path)
        self._refresh_list()

    def clear_list(self):
        self.files = []
        self._refresh_list()

    def _refresh_list(self):
        self.listbox.delete(0, 'end')
        for path in self.files:
            self.listbox.insert('end', path)

    def _log(self, text):
        self.log.config(state='normal')
        self.log.insert('end', text + '\n')
        self.log.see('end')
        self.log.config(state='disabled')

    # ---------- 执行 ----------
    def _rule_params(self):
        rule = self.rule.get()
        if rule == 'fixed':
            return 'fixed', float(self.minutes.get()) * 60.0
        if rule == 'percent':
            return 'percent', float(self.percent.get()) / 100.0
        return 'auto', 0.0

    def start(self):
        if self.running:
            return
        if not self.files:
            messagebox.showinfo('列表是空的', '先扫描文件夹或添加几个视频')
            return
        mode = self.mode.get()
        backup = self.backup.get()
        if mode == 'overwrite':
            text = '将直接改写 %d 个视频文件的封面%s。\n\n确定继续？' % (
                len(self.files), '（会先存 .bak 备份）' if backup else '，且不做备份')
            if not messagebox.askyesno('确认覆盖', text):
                return
        rule, value = self._rule_params()
        files = list(self.files)
        self.running = True
        self.stop_flag = False
        self.current_t0 = time.time()
        self.done_count = 0
        self.btn_start.config(state='disabled')
        self.btn_stop.config(state='normal')
        self.progress.config(maximum=len(files), value=0)
        self.count_label.config(text='0 / %d' % len(files))
        self._log('开始：%d 个文件，规则 %s' % (len(files), rule))

        def on_start(index, total, path):
            self.q.append(('start', index, os.path.basename(path)))

        def on_done(index, total, result):
            self.q.append(('done', index, result))

        def work():
            batch.run_batch(files, rule, value, mode=mode, backup=backup,
                            on_start=on_start, on_done=on_done,
                            should_stop=lambda: self.stop_flag)
            self.q.append(('finished', None, None, True, ''))

        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        self.stop_flag = True
        self._log('已请求停止，当前文件做完就停')

    def _poll(self):
        while self.q:
            item = self.q.pop(0)
            if item[0] == 'start':
                self.current_t0 = time.time()
                self._log('→ %s' % item[2])
            elif item[0] == 'done':
                _, index, result = item
                name = os.path.basename(result.get('path', ''))
                ok = result.get('ok')
                message = result.get('error') or ''
                self.done_count = index + 1
                self.current_t0 = None
                self.progress.config(value=index + 1)
                self.count_label.config(text='%d / %d' % (index + 1, len(self.files)))
                self._log(('  ✓ ' if ok else '  ✗ ') + name + ('  ' + message if message else ''))
            elif item[0] == 'finished':
                self.running = False
                self.current_t0 = None
                self.btn_start.config(state='normal')
                self.btn_stop.config(state='disabled')
                self._log('全部结束')
        if self.running and self.current_t0:
            self.count_label.config(text='%d / %d  · 当前已用 %ds' % (
                self.done_count, len(self.files), int(time.time() - self.current_t0)))
        self.after(100, self._poll)
