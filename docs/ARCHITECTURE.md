# 架构、隐私和发版

## 数据流

浏览器向 `app.py` 的本机服务提交场景或人物需求。 `scene_catalog.py`、`scene_layout.py` 和 `scene_diagnostics.py` 定义标签、构图卡、可见范围和空间检查。`character_analysis.py` 先拆分、归类原文，再将已确认的条目交给模型。`model_gateway.py` 负责结构化输出与网络协议。`setup_engine.py` 管理硬件检测、下载校验、Qwen 和可选 ComfyUI 对接。`web/` 是界面，`resources/` 是经过发版检查的附带示例。`integrations/` 下的可选节点读取文字并替换 `[CHARACTER]`。

## 安全取消

ComfyUI 按任务编号检查运行或排队状态。这个工作台同样按编号取消，适用范围为场景与人物的模型文本生成。应用一次接收一个生成请求。取消命中当前编号后会关闭该条上游推理连接，并拦下该任务的后续模型调用和返回结果。保存与导出独立执行。第三方服务器如何处理客户端断连由其接口决定。

## 隐私和端口

- 服务绑定回环地址，验证 HTTP Host，与浏览器通过同源 JSON 请求交互。环境向导的 Qwen 与 ComfyUI 地址使用本机回环 HTTP。
- 默认提示词留在本机。主动启用网络模型后，所选服务会接收本次模型调用使用的文本与必要上下文。网络 API 使用 HTTPS，本机兼容端点也可用回环 HTTP。应用没有遥测。第三方费用、日志和数据处理以服务条款为准。
- 用户的输入、保存日期、运行时 ID、自己选择的模型路径和 ComfyUI 路径只存在运行目录。外部模型令牌仅驻留进程内存。托管模型鉴权文件保存在单个运行会话的临时目录，正常退出时清理。运行时日志和导出提示词由用户自行保管。
- 只有点选并确认下载才会访问对应的第三方文件源。发布归档按显式文件清单构建。附带资源使用独立示例编号和清理过的 JPEG，应用的本机背景、用户库、日志、设置与密钥保存在运行目录。

## 构建和发布

在 Windows x64 的 Python 3.10+ 环境中运行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe scripts\build_windows.py
```

构建输出位于 `dist/`，包含源码 ZIP、Windows x64 ZIP 和 SHA-256 清单。构建脚本由清单选择文件，并检查公开文本及归档内容。发布前运行 `python -m unittest discover -s tests`，再在干净数据目录里试跑向导、标签、提示词和可选导出。Git 仓库只纳入源文件。创建 Git 提交时检查作者名和邮箱归属，发布账号可使用平台提供的隐私邮箱。发布前复核外部依赖的许可和链接，并按需从可信环境重建或签名 EXE。
