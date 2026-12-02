# 哔哩下载器

![哔哩下载器像素风界面](assets/preview.png)

粘贴一个哔哩哔哩视频链接，即可把视频保存到本地。界面采用 8-bit 像素风，默认输出为 **MP4（H.264 + AAC）**，会自动下载并合并音视频，Windows 自带播放器、手机和常见剪辑软件都可以直接打开。

## 快速开始

1. 双击 `start.bat`。
2. 第一次运行时，脚本会自动创建独立运行环境并安装依赖，需要联网并等待几分钟。
3. 粘贴视频链接，选择保存位置和画质，点击“开始下载”。

默认保存到 `用户目录\Downloads\Bilibili`，也可以在界面中修改。

## 支持的链接

- `https://www.bilibili.com/video/BV...`
- `https://b23.tv/...` 短链
- 直接粘贴包含链接的分享文案
- 直接输入 `BV...` 号或 `av...` 号

## 高清画质与登录

部分 1080P 及以上画质需要登录。界面中的“登录状态”支持读取 Edge、Chrome、Firefox 已登录的 Cookie，也支持选择导出的 `cookies.txt` 文件。

程序只在本机读取登录信息，不会上传到任何服务器。

## 输出格式

- 视频：MP4 容器，优先选择 H.264 视频和 AAC 音频
- 音频：MP3 192 kbps
- 文件名：`视频标题 [BV号].mp4`

如果某个视频只提供 HEVC/AV1 原画，程序可能下载为其他可用兼容画质，以保证本地播放。

## 命令行

```powershell
# 默认 1080P MP4
.\download.bat "https://www.bilibili.com/video/BV..."

# 指定画质和保存目录
.\download.bat "https://b23.tv/..." -q "720P MP4" -o "D:\Videos"

# 使用已登录的 Edge 浏览器 Cookie
.\download.bat "https://www.bilibili.com/video/BV..." --cookies-from-browser edge

# 使用 cookies.txt
.\download.bat "https://www.bilibili.com/video/BV..." --cookies "C:\path\cookies.txt"
```

也可以使用项目虚拟环境直接运行：

```powershell
.\.venv\Scripts\python.exe -m bilidownloader.cli "BV1xxxxxxxxx"
```

## Web 版

项目同时包含可部署到 Linux 服务器的 Web 界面，适合在云服务器上通过浏览器使用：

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-web.txt
BILIDL_DATA_DIR=/opt/bilidl/data BILIDL_PORT=8091 \
  .venv/bin/python -m webapp.server
```

默认只监听 `127.0.0.1:8091`，建议通过 Caddy/Nginx 反向代理并开启访问认证。任务文件默认保留 6 小时，服务端一次只执行一个下载任务，避免小内存服务器被并发拖垮。

`deploy/` 目录提供了 systemd 服务和 Caddy 子路径代理示例。

## 常见问题

**提示 403 或 412**

B 站暂时拒绝了请求。先确认链接能在浏览器中正常播放，然后尝试在“登录状态”中选择已登录的浏览器，或稍后重试。

**没有 1080P/4K**

高清画质通常需要登录。登录后仍不可用，可能是视频本身未提供该画质或需要大会员。

**首次启动较慢**

第一次运行需要安装 Python 依赖。之后启动会快很多。

**重新安装依赖**

删除 `.venv` 文件夹，再运行 `setup.bat`。

## 开发与测试

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 使用提醒

本工具用于保存你有权下载的内容。请遵守哔哩哔哩平台规则和著作权法律，不要将下载内容用于侵权传播或商业用途。

## 字体许可

界面使用 [Fusion Pixel Font](https://github.com/TakWolf/fusion-pixel-font)，按 SIL Open Font License 1.1 分发，许可全文见 `assets/OFL-Fusion-Pixel.txt`。
