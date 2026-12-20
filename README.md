# 视频封面工具 · vct

给本地视频换一张像样的封面：拖进窗口、拖到想用的那一帧、点一下就写完。
写回是**无损**的——只改容器里的封面，不重编码视频，几秒钟结束，画质一点不掉。

一开始只是我自己的需求：下载的一堆视频，封面要么是黑屏、要么是片头白字，光看缩略图根本不知道讲什么。
于是写了个小工具，把封面统一换成"第 5 分钟"那一帧——通常这时片头已经放完，画面最能说明内容。

## 功能

- **一句话换封面**：打开视频 → 拖时间 → 点「设为封面」，覆盖原文件或另存副本
- **拖拽打开**：视频文件直接拖进窗口（需要 `tkinterdnd2`，没装也能用菜单）
- **时间轴缩略图**：自动铺 24 格缩略图，点哪格就是哪一帧，悬停有描边
- **自动推荐帧**：一次扫描整片，按"镜头切换 + 亮度适中 + 饱和度"打分，挑出几个最像封面的画面
- **批量处理**：整个文件夹一次搞定，规则可以是「固定第 X 分钟」「按比例」「逐条自动挑」，支持子目录、CSV 台账
- **多尺寸导出**：横版 1920×1080 / 1280×720、竖版 1080×1440 / 1080×1350、方图 1080×1080，裁切或留边可选
- **撤销**：写之前自动备份，一条命令回到原样
- **命令行**：GUI 能干的事，`vct` 命令都能干，方便塞进脚本

手把手步骤、以及“换完封面文件夹预览没变”“.mov 被跳过”这类常见疑问，都在 **[上手教程](docs/TUTORIAL.md)** 里。

## 安装

需要 Python 3.8+ 和 ffmpeg。**不装也能直接用**：

```bash
git clone https://github.com/rurred/video-cover-tool.git
cd video-cover-tool
python -m vct
```

想装成 `vct` 命令（需要 pip ≥ 21.3、setuptools ≥ 61）：

```bash
python -m pip install -U pip setuptools
python -m pip install -e .
```

> 老版本 pip 会报 `File "setup.py" or "setup.cfg" not found`——它还不认 `pyproject.toml` 里的项目元数据。升级 pip，或者继续用 `python -m vct`。

ffmpeg 的找法，按顺序：

1. 环境变量 `VCT_FFMPEG` 指向 `ffmpeg.exe`
2. 程序目录下的 `ffmpeg.exe`
3. 程序目录下的 `bin/ffmpeg.exe`
4. 系统 `PATH`

Windows 上最省事的做法：把 ffmpeg 的 `ffmpeg.exe` 直接放到项目目录，双击 `启动封面工具.bat`。

## 用法

### 图形界面

```bash
vct
# 或者带一个文件直接打开
vct D:\videos\某视频.mp4
```

也可以 `python -m vct`，或者双击 `启动封面工具.bat`。

界面右边是全部动作，快捷键：

| 操作 | 快捷键 |
| --- | --- |
| 打开视频 | `Ctrl+O` |
| 批量处理 | `Ctrl+B` |
| 自动推荐帧 | `Ctrl+R` |
| 导出多尺寸 | `Ctrl+M` |
| 撤销上次更改 | `Ctrl+Z` |
| 前后 1 秒 | `←` / `→` |
| 前后 0.2 秒 | `Ctrl+←` / `Ctrl+→` |
| 前后 5 秒 | `Shift+←` / `Shift+→` |
| 微调 0.04 秒 | `↑` / `↓` |

### 命令行

```bash
# 看视频信息
vct info 视频.mp4

# 把第 5 分钟那一帧设为封面（覆盖原文件，自动备份 .bak）
vct set 视频.mp4 -t 300

# 时间也能写成 05:00，或者用 -m copy 另存副本
vct set 视频.mp4 -t 05:00 -m copy

# 只导出某一帧，不改视频
vct set 视频.mp4 -t 300 --frame-out cover.png

# 用现成的图片当封面
vct set 视频.mp4 --cover cover.jpg

# 看自动推荐了哪几帧
vct scan 视频.mp4 -n 6

# 整个文件夹批量：统一第 5 分钟，覆盖，出 CSV 台账
vct batch D:\videos -r -t 300 -m overwrite --report report.csv

# 批量按 40% 位置取帧，另存副本
vct batch D:\videos -p 40 -m copy

# 逐条自动挑帧（慢，但最挑得准）
vct batch D:\videos --auto -m copy

# 撤销
vct undo 视频.mp4
```

## 它到底做了什么

1. 用 ffmpeg 在指定时间点取一帧，存成 JPEG（`-map 0:V:0`，避开封面流本身）
2. 把这张图作为一条新的视频流写进容器，打上 `attached_pic` 标记：
   ```
   ffmpeg -i 原文件 -i 封面.jpg -map 0:V:0 -map 0:a? -map 0:s? -map 1 \
          -c copy -disposition:v:1 attached_pic 输出
   ```
3. 校验输出确实只有一张封面、时长没变，再原子替换回原文件（先写同目录临时文件）

因为全程 `-c copy`，视频音频都是原样搬运，速度只跟文件大小有关，跟时长关系不大。

### 兼容性

| 容器 | 内嵌封面 |
| --- | --- |
| `.mp4` / `.m4v` / `.mkv` | 支持 |
| `.mov` | 跳过：QuickTime 会把它当第二条视频轨，很多播放器直接播错 |
| 其他 | 视 ffmpeg 而定，失败会明确报错 |

### 一个必须说清楚的限制

Windows 资源管理器（文件夹里的大图标预览）读的是**第一帧**，不看内嵌封面。
所以换完封面，你在文件夹里看到的缩略图可能没变——这不是没写进去。

用 `vct info 视频.mp4` 能看到 `封面 1`，`ffprobe` 也能看到那条 `attached_pic` 流。
真正会显示新封面的是：PotPlayer、VLC、MPV、Emby / Jellyfin / Kodi、群晖 Video Station、各类播放列表和媒体库。
如果你要让文件夹预览也变，只能重编码或者另存一张同名 `.jpg` 放在旁边——那是另一件事，本工具不做。

## 开发

```bash
python -m unittest discover -s tests -v
```

代码分层：

```
vct/
  cli.py            命令行入口
  config.py         配置（%APPDATA%\VCT\config.json）
  paths.py          找 ffmpeg、定位配置目录
  core/
    ffmpeg.py       调 ffmpeg 的统一出口
    probe.py        ffprobe 解析：时长、流数量、封面
    extract.py      取帧（三级回退：输入定位 → 无缩放 → 输出定位）
    write.py        写封面、校验、原子替换
    history.py      备份与撤销
    candidates.py   自动推荐帧（一次扫描打完分）
    export.py       多尺寸导出
    batch.py        批量流程与台账
  ui/
    app.py          主窗口
    filmstrip.py    时间轴缩略图条
    candidates_dialog.py / batch_dialog.py / export_dialog.py
```

配置和备份都在 `%APPDATA%\VCT\`（macOS / Linux 在 `~/.config/VCT`），删掉就等于恢复出厂。

## License

MIT，见 [LICENSE](LICENSE)。
