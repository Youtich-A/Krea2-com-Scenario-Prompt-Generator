# Krea2-com-Scenario-Prompt-Generator

本机运行的中文场景提示词生成器。输入「主角牵着狗在公园走」，或自己选镜头、环境、光线、道具等标签。本地 Qwen 先拟定构图卡，供你核对机位、可见范围和人物与地面或道具的接触关系，再生成可编辑、可保存的英文场景提示词。角色信息可以在工作流中另行接入，便于复用场景。

## 安装与启动

[下载 Windows x64 安装包](https://github.com/Youtich-A/Krea2-com-Scenario-Prompt-Generator/releases/latest/download/Krea2-com-Scenario-Prompt-Generator-win-x64.zip) · [查看发布记录](https://github.com/Youtich-A/Krea2-com-Scenario-Prompt-Generator/releases)

1. Windows x64 用户解压 `Krea2-com-Scenario-Prompt-Generator-win-x64.zip`，双击其中的 EXE 或 `Start.cmd`。
2. 浏览器会打开本机向导。参考内存、显存和磁盘检查，连接已运行的本地 Qwen，或者指定 GGUF 和 llama.cpp。也可以在向导里选择下载源。
3. 连接测试通过后进入场景台。ComfyUI 为可选项。你可以复制提示词，也可以连接 ComfyUI 后使用自带的场景读取节点。

Windows EXE 未做代码签名。启动窗口显示实际本机地址，关闭窗口会停止场景台。下载后可用校验文件核对完整性。 [SHA-256 校验文件](https://github.com/Youtich-A/Krea2-com-Scenario-Prompt-Generator/releases/latest/download/SHA256SUMS.txt)

[详细操作手册](docs/USER_GUIDE.md) · [架构、数据与发布检查](docs/ARCHITECTURE.md) · [第三方声明](THIRD_PARTY_NOTICES.md)

## 从源码运行

需要 Python 3.10 或以上，运行时只使用标准库。在项目目录执行：

```text
python app.py
```

默认只在 `127.0.0.1` 上启动，自动选择空闲端口。可用 `--port 18090` 固定端口，用 `--data-dir <目录>` 指定数据目录。Windows x64 提供托管 GGUF 启动与下载功能。其他系统可尝试运行源码并连接已有本机模型服务，当前发布包的实际验证针对 Windows x64。

## 推荐起点

对于向导提供的 Qwen3.5-4B Q4_K_M，建议 16 GiB 或以上的总内存、启动前至少 6 GiB 可用内存、数据盘至少预留 4 GiB。CPU 可以运行，建议从 4096 上下文开始。检测到 NVIDIA GPU 有至少 6 GiB 空闲显存时，向导推荐 Vulkan 加速。具备至少 8 GiB 空闲显存、同时至少 8 GiB 可用内存时，向导可推荐 8192 上下文。阈值是这套工具的保守建议，实际速度和峰值占用会随设备、模型、上下文与并发变化。

本地推理会增加发热、功耗和内存占用。首次使用短输入测试。笔记本如果出现异常高温、持续卡顿或自动关机，先停止运行并检查散热。与 ComfyUI 同时运行时，按两个程序的总占用留余量。

## 许可

项目原创代码、示例与标签规则采用 MIT 许可。发布包内含工作台、安装向导、标签与构图规则、示例、可选 ComfyUI 节点和使用手册。Krea、Qwen 和 ComfyUI 的名称用于说明适用场景及兼容关系，本项目为独立项目。第三方模型权重、第三方工作流、受限插件及其场景与角色库依各自许可获取。详见 [MIT 许可](LICENSE) 和 [第三方声明](THIRD_PARTY_NOTICES.md)。
