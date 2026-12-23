# -*- coding: utf-8 -*-
"""主窗口。"""
import os
import shutil
import tempfile
import threading
import time

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import config as cfgmod
from ..core import history
from ..core.extract import extract_frame
from ..core.ffmpeg import FFMPEG, FFError, ffmpeg_version
from ..core.probe import probe
from ..core.write import write_cover
from ..log import log, log_path
from .filmstrip import FilmStrip
from .util import fmt, hhmmss, human_size, open_in_explorer

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAVE_DND = True
except Exception:                                    # 可选依赖
    HAVE_DND = False

FONT = ('Microsoft YaHei UI', 10)
FONT_SMALL = ('Microsoft YaHei UI', 9)
MONO = ('Consolas', 10)
VIDEO_EXTS = ('.mp4', '.mkv', '.m4v', '.mov', '.avi', '.flv',
              '.wmv', '.webm', '.ts', '.mpg', '.mpeg', '.3gp')


def make_root():
    """有 tkinterdnd2 就用它，否则退回普通 Tk。"""
    return TkinterDnD.Tk() if HAVE_DND else tk.Tk()


class App(object):

    def __init__(self, root, initial=None):
        self.root = root
        self.cfg = cfgmod.load()
        self.video = None
        self.duration = 0.0
        self.current_t = 0.0
        self.covers = 0
        self.token = 0
        self._syncing = False      # goto() 同步刻度时屏蔽 Scale 回调，免得时间被四舍五入
        self._scale_active = False  # 只有用户真的在拖刻度时才让 Scale 改时间
        self.preview_img = None
        self.hint = None
        self.shown_img = None
        self._resize_job = None
        self._req_size = (0, 0)
        self.q = []
        self.busy = False
        self.tmpdir = tempfile.mkdtemp(prefix='vct_')

        self._build()
        log('启动：user=%s cwd=%s temp=%s tmpdir=%s ffmpeg=%s(%s)' % (
            os.environ.get('USERNAME', '?'), os.getcwd(), tempfile.gettempdir(),
            self.tmpdir, FFMPEG, ffmpeg_version() or '不可用'))
        self.root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.root.after(60, self._pump)
        self.root.after(200, self._selfcheck)
        if initial:
            self.root.after(120, lambda: self.load(initial))

    # ---------------- 布局 ----------------
    def _build(self):
        self.root.title('视频封面工具  Video Cover Tool')
        self.root.geometry('1180x800')
        self.root.minsize(920, 640)

        self._build_menu()

        outer = ttk.Frame(self.root, padding=8)
        outer.pack(fill='both', expand=True)

        # 顶部：文件操作
        top = ttk.Frame(outer)
        top.pack(fill='x', pady=(0, 6))
        ttk.Button(top, text='打开视频…', command=self.choose_file).pack(side='left')
        ttk.Button(top, text='批量处理…', command=self.open_batch).pack(side='left', padx=(6, 0))
        self.path_label = ttk.Label(top, text='把视频拖进来，或点「打开视频…」',
                                    font=FONT_SMALL, foreground='#666666')
        self.path_label.pack(side='left', padx=10, fill='x', expand=True)
        self.cover_label = ttk.Label(top, text='', font=FONT_SMALL)
        self.cover_label.pack(side='right')

        # 中部：左预览 + 右操作
        middle = ttk.Frame(outer)
        middle.pack(fill='both', expand=True)

        left = ttk.Frame(middle)
        left.pack(side='left', fill='both', expand=True)
        self.canvas = tk.Canvas(left, bg='#111111', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self._redraw_preview())

        right = ttk.Frame(middle, width=260)
        right.pack(side='right', fill='y', padx=(10, 0))
        right.pack_propagate(False)
        self._build_panel(right)

        # 底部：时间轴 + 缩略图
        bottom = ttk.Frame(outer)
        bottom.pack(fill='x', pady=(8, 0))

        line = ttk.Frame(bottom)
        line.pack(fill='x')
        self.lbl_time = ttk.Label(line, text='00:00.0', font=('Consolas', 18, 'bold'))
        self.lbl_time.pack(side='left')
        self.scale = tk.Scale(line, from_=0, to=1, orient='horizontal',
                              showvalue=0, resolution=0.05, command=self._on_scale,
                              bg='#f0f0f0', highlightthickness=0)
        self.scale.pack(side='left', fill='x', expand=True, padx=10)
        self.scale.bind('<Button-1>', lambda e: self._set_scale_active(True))
        self.scale.bind('<ButtonRelease-1>', self._on_scale_release)

        self.film = FilmStrip(bottom, on_seek=self.goto_soft)
        self.film.pack(fill='x', pady=(6, 0))

        # 状态栏
        status = ttk.Frame(outer)
        status.pack(fill='x', pady=(6, 0))
        self.progress = ttk.Progressbar(status, mode='indeterminate', length=110)
        self.progress.pack(side='right', padx=(8, 0))
        self.status = ttk.Label(status, text='就绪', font=FONT_SMALL, foreground='#666666')
        self.status.pack(side='left', fill='x', expand=True)

        if HAVE_DND:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind('<<Drop>>', self._on_drop)

    def _build_panel(self, parent):
        ttk.Label(parent, text='跳转', font=FONT_SMALL).pack(anchor='w')
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=(2, 8))
        self.entry_t = ttk.Entry(row, font=MONO)
        self.entry_t.pack(side='left', fill='x', expand=True)
        self.entry_t.insert(0, '300')
        self.entry_t.bind('<Return>', lambda e: self.jump_entry())
        ttk.Button(row, text='Go', width=4, command=self.jump_entry).pack(side='left', padx=(4, 0))

        ttk.Label(parent, text='微调', font=FONT_SMALL).pack(anchor='w')
        grid = ttk.Frame(parent)
        grid.pack(fill='x', pady=(2, 8))
        for column, (text, delta) in enumerate((('-5s', -5), ('-1s', -1), ('-0.2s', -0.2))):
            ttk.Button(grid, text=text, width=5,
                       command=lambda d=delta: self.nudge(d)).grid(row=0, column=column, padx=1, pady=1)
        for column, (text, delta) in enumerate((('+0.2s', 0.2), ('+1s', 1), ('+5s', 5))):
            ttk.Button(grid, text=text, width=5,
                       command=lambda d=delta: self.nudge(d)).grid(row=1, column=column, padx=1, pady=1)

        ttk.Separator(parent).pack(fill='x', pady=6)
        ttk.Label(parent, text='动作', font=FONT_SMALL).pack(anchor='w')
        self.btn_auto = ttk.Button(parent, text='★ 自动推荐帧', command=self.open_candidates)
        self.btn_auto.pack(fill='x', pady=2)
        self.btn_over = ttk.Button(parent, text='设为封面（覆盖原文件）', command=self.do_overwrite)
        self.btn_over.pack(fill='x', pady=2)
        self.btn_copy = ttk.Button(parent, text='另存为副本', command=self.do_copy)
        self.btn_copy.pack(fill='x', pady=2)
        self.btn_png = ttk.Button(parent, text='导出当前帧图片', command=self.do_export_png)
        self.btn_png.pack(fill='x', pady=2)
        self.btn_sizes = ttk.Button(parent, text='导出多尺寸封面…', command=self.open_export)
        self.btn_sizes.pack(fill='x', pady=2)
        self.btn_undo = ttk.Button(parent, text='撤销上次更改', command=self.do_undo)
        self.btn_undo.pack(fill='x', pady=2)

        ttk.Separator(parent).pack(fill='x', pady=6)
        self.info_label = ttk.Label(parent, text='', font=FONT_SMALL,
                                    foreground='#666666', justify='left', wraplength=240)
        self.info_label.pack(anchor='w')

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label='打开视频…', accelerator='Ctrl+O', command=self.choose_file)
        file_menu.add_command(label='批量处理…', accelerator='Ctrl+B', command=self.open_batch)
        file_menu.add_separator()
        file_menu.add_command(label='退出', command=self.on_close)
        menubar.add_cascade(label='文件', menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label='撤销封面更改', accelerator='Ctrl+Z', command=self.do_undo)
        edit_menu.add_command(label='打开备份目录', command=self.open_backups)
        menubar.add_cascade(label='编辑', menu=edit_menu)

        tool_menu = tk.Menu(menubar, tearoff=0)
        tool_menu.add_command(label='自动推荐帧', accelerator='Ctrl+R', command=self.open_candidates)
        tool_menu.add_command(label='导出多尺寸封面…', accelerator='Ctrl+M', command=self.open_export)
        menubar.add_cascade(label='工具', menu=tool_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label='打开日志', command=self.open_log)
        help_menu.add_command(label='关于', command=self.about)
        menubar.add_cascade(label='帮助', menu=help_menu)

        self.root.config(menu=menubar)

        self.root.bind('<Control-o>', lambda e: self.choose_file())
        self.root.bind('<Control-b>', lambda e: self.open_batch())
        self.root.bind('<Control-r>', lambda e: self.open_candidates())
        self.root.bind('<Control-m>', lambda e: self.open_export())
        self.root.bind('<Control-z>', lambda e: self.do_undo())
        self.root.bind('<Left>', lambda e: self.nudge(-1))
        self.root.bind('<Right>', lambda e: self.nudge(1))
        self.root.bind('<Shift-Left>', lambda e: self.nudge(-5))
        self.root.bind('<Shift-Right>', lambda e: self.nudge(5))
        self.root.bind('<Control-Left>', lambda e: self.nudge(-0.2))
        self.root.bind('<Control-Right>', lambda e: self.nudge(0.2))
        self.root.bind('<Up>', lambda e: self.nudge(0.04))
        self.root.bind('<Down>', lambda e: self.nudge(-0.04))

    # ---------------- 文件 ----------------
    def choose_file(self):
        start = self.cfg.get('last_dir') or os.path.expanduser('~')
        path = filedialog.askopenfilename(
            title='选择视频', initialdir=start,
            filetypes=[('视频文件', ' '.join('*' + e for e in VIDEO_EXTS)), ('所有文件', '*.*')])
        if path:
            self.load(path)

    def _on_drop(self, event):
        paths = self.root.tk.splitlist(event.data)
        for path in paths:
            if os.path.isfile(path) and path.lower().endswith(VIDEO_EXTS):
                self.load(path)
                return
        self.status.config(text='拖进来的是文件夹或非视频文件')

    def load(self, path):
        # 文件对话框里双击会把这个文件回调两次，重复载入只会白跑一遍取帧
        now = time.time()
        try:
            same = bool(path) and bool(self.video) and \
                os.path.abspath(path) == self.video
        except (AttributeError, TypeError):
            same = False
        if same and now - getattr(self, '_last_load_at', 0.0) < 1.0:
            return
        self._last_load_at = now
        try:
            info = probe(path)
        except FFError as exc:
            messagebox.showerror('打不开这个文件', str(exc))
            return
        self.video = os.path.abspath(path)
        self.duration = info.duration
        self.covers = info.covers
        log('open %s dur=%.2f covers=%d' % (self.video, info.duration, info.covers))
        self.path_label.config(text=self.video)
        self.cover_label.config(
            text='已内嵌封面' if info.covers else '无封面',
            foreground='#1a7f37' if info.covers else '#999999')
        self.info_label.config(text='时长 %s\n%s\n视频流 %d · 音频流 %d · 字幕 %d\n封面 %d 张'
                               % (hhmmss(info.duration), human_size(os.path.getsize(path)),
                                  info.videos, info.audios, info.subs, info.covers))
        self.scale.config(to=max(0.1, info.duration))
        self.film.load(self.video, info.duration, self.tmpdir)

        start = float(self.cfg.get('value') or 300.0)
        if str(self.cfg.get('rule')) == 'percent':
            start = info.duration * float(self.cfg.get('value') or 0.4)
        start = min(start, info.duration - 0.5) if info.duration > 1 else 0.0
        self.goto(max(0.0, start))

        self.cfg['last_dir'] = os.path.dirname(self.video)
        cfgmod.save(self.cfg)
        self.status.config(text='已载入 %s' % os.path.basename(self.video))

    # ---------------- 预览 ----------------
    def _on_scale(self, value):
        if self._syncing or not self._scale_active:
            return
        if not self.video:
            return
        self.current_t = float(value)
        self.lbl_time.config(text=fmt(self.current_t))

    def _set_scale_active(self, active):
        self._scale_active = active

    def _on_scale_release(self, event):
        if not self._scale_active:
            return
        self._scale_active = False
        if self.video:
            self.goto(float(self.scale.get()))

    def goto(self, t, force=False):
        if not self.video:
            return
        t = max(0.0, min(float(t), max(0.0, self.duration - 0.05)))
        self._syncing = True
        try:
            self.scale.set(t)
        finally:
            self._syncing = False
        self.current_t = t
        self.lbl_time.config(text=fmt(t))
        self.film.mark(t)
        self.token += 1
        token = self.token
        self._show_hint('正在取第 %s 帧…' % fmt(t))
        width = max(320, self.canvas.winfo_width() - 4)
        height = max(200, self.canvas.winfo_height() - 4)
        self._req_size = (width, height)
        video = self.video

        def work():
            out = os.path.join(self.tmpdir, 'pv_%d.png' % token)
            ok, err = extract_frame(video, t, out, width, height)
            self.q.append(('preview', token, out if ok else '', t, err))

        threading.Thread(target=work, daemon=True).start()

    def goto_soft(self, t):
        """缩略图点击：时间已知，直接跳。"""
        self.goto(t)

    def nudge(self, delta):
        if self.video:
            self.goto(self.current_t + delta)

    def jump_entry(self):
        if not self.video:
            return
        try:
            self.goto(float(self.entry_t.get()))
        except ValueError:
            messagebox.showwarning('输入有误', '请输入秒数，例如 300 或 312.5')

    def _pump(self):
        while self.q:
            item = self.q.pop(0)
            if item[0] == 'preview':
                _, token, path, t, err = item
                if token == self.token:
                    self.show_preview(path, t, err)
            elif item[0] == 'done':
                _, text, ok = item
                self._set_busy(False)
                if ok:
                    messagebox.showinfo('完成', text)
                    self.status.config(text=text)
                    self._refresh_cover_state()
                else:
                    messagebox.showerror('失败', text)
                    self.status.config(text=text)
        self.root.after(60, self._pump)

    def show_preview(self, path, t, err):
        if err:
            self.preview_img = None
            self._show_hint('这一帧取不出来\n\n' + err[-400:], '#ff9a9a')
            self.status.config(text='取帧失败，可以换个时间点，或点「重新预览」'
                                    '（日志：%s）' % log_path())
            return
        try:
            img = tk.PhotoImage(file=path)
        except Exception as exc:
            self.preview_img = None
            self._show_hint('这一帧无法显示：%s' % exc)
            return
        self.preview_img = img
        self._redraw_preview()
        self.status.config(text='当前画面 %s（%d×%d）' % (fmt(t), img.width(), img.height()))

    def _show_hint(self, text, color='#8a8a8a'):
        self.hint = (text, color)
        self.preview_img = None
        self._redraw_preview()

    def _redraw_preview(self):
        self.canvas.delete('all')
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        if self.preview_img is not None:
            shown = self._fit(self.preview_img, width, height)
            self.shown_img = shown
            self.canvas.create_image(width // 2, height // 2, image=shown)
            self._maybe_refetch(width, height)
        elif self.hint:
            text, color = self.hint
            self.canvas.create_text(width // 2, height // 2, text=text, fill=color,
                                    width=max(240, width - 60), justify='center', font=FONT)

    def _fit(self, img, width, height):
        """把画面等比缩到画布内，避免超出边界（或比画布小得离谱）。"""
        iw, ih = img.width(), img.height()
        if iw <= 0 or ih <= 0 or width <= 2 or height <= 2:
            return img
        if iw <= width and ih <= height:
            return img
        factor = min(float(width) / iw, float(height) / ih)
        if factor >= 1.0:
            return img
        subsample = max(1, int(1.0 / factor + 0.999))
        if subsample <= 1:
            return img
        return img.subsample(subsample, subsample)

    def _maybe_refetch(self, width, height):
        """窗口明显放大后才按新尺寸重取一帧；用「上次请求的尺寸」比，避免死循环。"""
        img = self.preview_img
        if img is None or not self.video or self.busy:
            return
        req_w, req_h = self._req_size
        if width < req_w * 1.3 and height < req_h * 1.3:
            return
        if self._resize_job:
            self.canvas.after_cancel(self._resize_job)
        self._resize_job = self.canvas.after(450, self._refetch_preview)

    def _refetch_preview(self):
        self._resize_job = None
        if self.video and not self.busy:
            self.goto(self.current_t)

    # ---------------- 动作 ----------------
    def _set_busy(self, busy, text=''):
        self.busy = busy
        state = 'disabled' if busy else 'normal'
        for button in (self.btn_auto, self.btn_over, self.btn_copy,
                       self.btn_png, self.btn_sizes, self.btn_undo):
            button.config(state=state)
        if busy:
            self.progress.start(12)
            if text:
                self.status.config(text=text)
        else:
            self.progress.stop()

    def _need_video(self):
        if not self.video:
            messagebox.showinfo('提示', '先打开一个视频')
            return False
        if self.busy:
            messagebox.showinfo('稍等', '上一个操作还没结束')
            return False
        return True

    def _current_frame_jpg(self, quality=2):
        """按当前时间取一张全尺寸 jpg 到临时目录。"""
        out = os.path.join(self.tmpdir, 'cover_%d.jpg' % self.token)
        ok, err = extract_frame(self.video, self.current_t, out, quality=quality)
        if not ok:
            raise FFError('取帧失败：%s' % err)
        return out

    def _run_async(self, func, done_text):
        """在后台执行 func()，结束后回到主线程弹结果。"""
        self._set_busy(True, '处理中…')

        def work():
            try:
                func()
                self.q.append(('done', done_text, True))
            except FFError as exc:
                self.q.append(('done', str(exc), False))
            except Exception as exc:                 # 兜底，避免线程静默死掉
                self.q.append(('done', '意外错误：%s' % exc, False))

        threading.Thread(target=work, daemon=True).start()

    def do_overwrite(self):
        if not self._need_video():
            return
        video = self.video
        backup = bool(self.cfg.get('backup', True))

        def job():
            cover = self._current_frame_jpg()
            if backup:
                history.snapshot(video)
            write_cover(video, cover, mode='overwrite', backup=backup)

        self._run_async(job, '已把 %s 设为封面并覆盖原文件%s'
                        % (fmt(self.current_t), '（原文件备份为 .bak）' if backup else ''))

    def do_copy(self):
        if not self._need_video():
            return
        video = self.video

        def job():
            cover = self._current_frame_jpg()
            write_cover(video, cover, mode='copy')

        self._run_async(job, '已另存为副本：%s_cover%s'
                        % (os.path.splitext(os.path.basename(video))[0],
                           os.path.splitext(video)[1]))

    def do_export_png(self):
        if not self._need_video():
            return
        stem = os.path.splitext(os.path.basename(self.video))[0]
        name = '%s_%s.png' % (stem, fmt(self.current_t).replace(':', '-'))
        target = os.path.join(os.path.dirname(self.video), name)
        ok, err = extract_frame(self.video, self.current_t, target)
        if ok:
            self.status.config(text='已导出 %s' % target)
            if messagebox.askyesno('导出成功', '已保存到：\n%s\n\n要打开所在文件夹吗？' % target):
                open_in_explorer(target)
        else:
            messagebox.showerror('导出失败', err)

    def do_undo(self):
        if not self._need_video():
            return
        video = self.video
        entry = history.last_entry(video)
        if not entry:
            messagebox.showinfo('没有可撤销的记录',
                                '只有通过本工具写过封面的文件才有备份。')
            return
        when = entry.get('time', 0)
        import time as _time
        text = '把 %s 恢复成 %s 的状态？' % (
            os.path.basename(video), _time.strftime('%m-%d %H:%M', _time.localtime(when)))
        if not messagebox.askyesno('撤销', text):
            return

        def job():
            if not history.undo(video):
                raise FFError('找不到备份，无法撤销')

        self._run_async(job, '已恢复原封面状态')

    def _refresh_cover_state(self):
        if not self.video:
            return
        try:
            info = probe(self.video)
        except FFError:
            return
        self.covers = info.covers
        self.cover_label.config(text='已内嵌封面' if info.covers else '无封面',
                                foreground='#1a7f37' if info.covers else '#999999')

    # ---------------- 子窗口 ----------------
    def open_candidates(self):
        if not self._need_video():
            return
        from .candidates_dialog import CandidatesDialog
        CandidatesDialog(self.root, self, self.video, self.duration)

    def open_batch(self):
        from .batch_dialog import BatchDialog
        BatchDialog(self.root, self)

    def open_export(self):
        if not self._need_video():
            return
        from .export_dialog import ExportDialog
        ExportDialog(self.root, self)

    def open_backups(self):
        root = history.backup_root()
        if os.path.isdir(root):
            open_in_explorer(root)
        else:
            messagebox.showinfo('还没有备份', '备份目录会在第一次写封面时自动创建。')

    def about(self):
        messagebox.showinfo(
            '关于',
            '视频封面工具 Video Cover Tool 1.0.0\n\n'
            '给本地视频挑一帧当封面，无损写回容器（不重编码）。\n'
            'MIT License · ffmpeg %s\n'
            '拖拽支持：%s' % (ffmpeg_version() or '未找到', '已启用' if HAVE_DND else '未安装 tkinterdnd2'))

    def open_log(self):
        """打开排错日志；没有就先生成一行环境信息。"""
        path = log_path()
        if not os.path.isfile(path):
            log('打开日志（尚无记录）：ffmpeg=%s' % (ffmpeg_version() or '未找到'))
        try:
            os.startfile(path)
        except Exception as exc:
            messagebox.showinfo('日志位置', '%s\n\n（%s）' % (path, exc))

    def _selfcheck(self):
        if not ffmpeg_version():
            self.status.config(text='没找到 ffmpeg：请把 ffmpeg.exe 放到程序目录，或设置环境变量 VCT_FFMPEG',
                               foreground='#c62828')
            self._show_hint('没找到 ffmpeg\n\n请把 ffmpeg.exe 放在本程序同目录，\n'
                            '或设置环境变量 VCT_FFMPEG 指向它。', '#ff9a9a')

    def on_close(self):
        try:
            cfgmod.save(self.cfg)
        except Exception:
            pass
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        self.root.destroy()
