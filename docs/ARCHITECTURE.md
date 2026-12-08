# 架构、隐私和发版

## 数据流

浏览器向 `app.py` 的本机服务提交场景需求。 `scene_catalog.py` 提供独立标签目录与写作规则。 `scene_layout.py` 定义构图卡和正文结构，校验可见范围、空间接触与视角关系，保留 `[CHARACTER]`。 `scene_writer.py` 将用户主动保存的场景写入独立库。 `setup_engine.py` 管理硬件检测、模型连接、下载校验和可选 ComfyUI 对接。 `web/` 和 `resources/` 分别是界面与原创示例。 `integrations/` 下的可选读取节点只接收文本并替换占位符。

## 隐私和端口

- 服务绑定回环地址，验证 HTTP Host，与浏览器通过同源 JSON 请求交互。模型及 ComfyUI 地址仅接受本机回环 HTTP。该服务面向个人电脑的本地桌面使用。
- 提示词由浏览器发往本机应用及本机模型服务，没有遥测和远程推理。使用外部配置好的本机代理时，代理的日志或转发取决于用户自身配置。
- 用户的输入、保存日期、运行时 ID、自己选择的模型路径和 ComfyUI 路径只存在运行目录。外部模型令牌仅驻留进程内存。托管模型鉴权文件保存在单个运行会话的临时目录，正常退出时清理。运行时日志和导出提示词由用户自行保管。
- 只有点选并确认下载才会访问对应的第三方文件源。发布归档采用显式文件清单，不从运行目录收集数据，发布路径、哈希和回环端口属于公开配置。

## 构建和发布

在 Windows x64 的 Python 3.10+ 环境中运行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe scripts\build_windows.py
```

构建输出位于 `dist/`，包含源码 ZIP、Windows x64 ZIP 和 SHA-256 清单。构建脚本由清单选择文件，并检查公开文本及归档内容。发布前运行 `python -m unittest discover -s tests`，再在干净数据目录里试跑向导、标签、提示词和可选导出。Git 仓库只纳入源文件。创建 Git 提交时检查作者名和邮箱归属，发布账号可使用平台提供的隐私邮箱。发布前复核外部依赖的许可和链接，并按需从可信环境重建或签名 EXE。
