# 第三方声明

- **Krea 2**。名称用于描述提示词的使用对象。Krea 模型与权重需单独获得，按模型提供方的条款使用。 [Krea 官方仓库](https://github.com/krea-ai/krea-2) · [Krea 2 Community License](https://github.com/krea-ai/krea-2/blob/main/docs/KREA-2-COMMUNITY-LICENSE)
- **Qwen3.5-4B**。向导默认推荐该模型的 Q4_K_M GGUF。用户可选 Hugging Face 或国内可访问的 ModelScope 下载地址，权重不随本项目安装包分发。模型页和 GGUF 发布页均标为 Apache 2.0。 [Qwen 官方模型](https://huggingface.co/Qwen/Qwen3.5-4B) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) · [ModelScope 镜像](https://modelscope.cn/models/unsloth/Qwen3.5-4B-GGUF)
- **llama.cpp**。Windows 向导按需从官方 GitHub Release 下载固定版本的 Windows 运行时，MIT 许可。也可手动选择已安装的 `llama-server.exe`。 [对应发布版本](https://github.com/ggml-org/llama.cpp/releases/tag/b11135) · [llama.cpp 许可](https://github.com/ggml-org/llama.cpp/blob/b11135/LICENSE)
- **ComfyUI**。本项目提供独立编写的可选读取节点，通过 ComfyUI 的节点接口使用，不包含 ComfyUI 的发行文件。 [ComfyUI 项目](https://github.com/Comfy-Org/ComfyUI)
- **Windows EXE**。EXE 由 PyInstaller 构建，适用 PyInstaller 的引导程序发行例外，并包含 CPython 运行时。Windows ZIP 中附带相关许可及所用 CPython 组件的声明。 [PyInstaller 许可及例外](https://pyinstaller.org/en/stable/license.html) · [Python 许可](https://docs.python.org/3/license.html)

项目网页使用系统字体。随包示例包括作者提供的场景、人物提示词及其配图，供查看和学习提示词写法。例图所用模型和素材仍按各自的许可使用。其他作者的插件、预设、角色库、示例画作和模型权重使用各自的原始发布渠道。

**第三方下载说明**。Hugging Face、ModelScope 和 GitHub 由第三方运营。网络可达性、速度、账号要求和服务条款可能变化。选择下载时，请求会按通常的网络方式发往对应服务，服务可能获得连接 IP 等网络信息。项目会核验已知文件哈希，哈希不一致会停止安装。哈希核验用于确认文件与固定发行记录一致，使用前仍应自行确认来源和条款。可以完全跳过下载，手动指定文件或连接已运行的本地服务。
