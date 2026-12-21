# CapsWriter 语音输入状态提示

给 Windows 离线语音输入工具 [CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline)（v2.6）做的配套小工具：

- 🎤 **屏幕底部提示浮窗**：小巧的圆角提示条；录音中 → 正在识别，识别完成自动消失（结果直接打进输入框）
- ⚡ **一键装好开机自启**：登录后自动依次启动服务端、客户端和浮窗
- 📖 **附一份个人技术术语热词库示例**（`examples/hot.txt`，137 条开发/嵌入式/视觉术语）

## 为什么做这个

CapsWriter-Offline 本身没有屏幕上的“正在录音”提示——作者的原话是：原本用 CapsLock 当触发键，键盘灯就是提示。但把触发键改成 **右 Alt**（或其它没有灯的键）后，就没有任何反馈了：不知道按上没按上、是不是在识别。

本项目用零侵入的方式补上这一点：**只读取客户端日志并弹提示**，不修改 CapsWriter 本体（打包 exe），而且浮窗**不抢焦点、不进任务栏**，不影响你正在打字的窗口。

## 提示状态

| 颜色 | 文字 | 时机 |
|---|---|---|
| 蓝 | `正在录音…` | 按下触发键开始录音 |
| 橙 | `正在识别…` | 松开按键，等待识别 |
| 灰 | `录音太短` / `未识别到内容` | 短按 / 空结果 |
| 绿 | `语音输入已就绪 · 按住 右 Alt 说话` | 客户端连上服务端时 |

## 环境要求

- Windows 10 / 11（圆角需要 Windows 11；Win10 下自动退化为方角）
- Python 3（安装时勾选 *Add python.exe to PATH*；tkinter 随 Python 自带）
- [CapsWriter-Offline v2.6](https://github.com/HaujetZhao/CapsWriter-Offline/releases) 已安装

## 安装

```powershell
git clone https://github.com/AAAzhengdianmoney/capswriter-voice-hint.git
cd capswriter-voice-hint
powershell -ExecutionPolicy Bypass -File .\install.ps1 -CapsWriterDir "D:\Tools\CapsWriter-Offline\app\CapsWriter-Offline"
```

`-CapsWriterDir` 指向包含 `start_server.exe` / `start_client.exe` 的目录（也可以只给外层 `CapsWriter-Offline` 目录，脚本会自动找）。

`install.ps1` 会：

1. 找到 `pythonw.exe`
2. 在当前用户的「启动」文件夹写入 `CapsWriter-Offline.vbs`（登录后依次启动 服务端 → 客户端 → 提示浮窗）
3. 立即启动一次（加 `-NoStart` 可跳过）

### 管理员权限启动（在管理员终端/CLI 里使用时）

Windows 的 UIPI 机制会让普通权限的程序无法向管理员权限的窗口输入文字。如果你在**以管理员身份运行的终端/CLI** 里使用语音输入，请用 `-Admin` 模式安装（改为创建登录时触发的计划任务，最高权限、不弹 UAC），需要**以管理员身份打开 PowerShell** 再运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -CapsWriterDir "D:\Tools\CapsWriter-Offlinepp\CapsWriter-Offline" -Admin
```

卸载开机自启：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Uninstall
```

手动运行浮窗（只开浮窗，不装自启）：

```powershell
pythonw voice_hint.pyw "D:\Tools\CapsWriter-Offline\app\CapsWriter-Offline"
```

如果把 `voice_hint.pyw` 放在 `D:\Tools\CapsWriter-Offline\hint\`（相对路径 `..\app\CapsWriter-Offline` 能定位到程序目录），也可以省略目录参数。

## 配置

- `voice_hint.pyw` 顶部的 `HOTKEY_LABEL = "右 Alt"`：只影响提示文字，改成你自己的触发键。
- 调试日志：脚本同目录的 `hint.log`。

## 术语热词库（可选）

`examples/hot.txt` 是一份个人技术术语热词库示例（137 条），覆盖 嵌入式/机器人视觉/系统网络/开发工具。用法：合并进 CapsWriter 程序目录的 `hot.txt`（**记得先备份原文件**），**保存约 3 秒后自动生效**，不用重启。

格式：每行一条，`目标写法 | 别名1 | 别名2`（支持 `~~~ 黑名单` 语法，详见 [CapsWriter 热词文档](https://github.com/HaujetZhao/CapsWriter-Offline/blob/master/docs/热词功能如何使用.md)）：

```text
STM32H750 | STM32 H750
ArUco | ar uco
GitHub | Git Hub
CAN总线
```

> 小提示：`CAN` 这种同时是常用英文单词的缩写，用短语写法（`CAN总线`/`CAN通信`）避免英文句子里的 "can" 被误改。
>
> ⚠️ 不要把长词表填进 `config_client.py` 的 `context`：Qwen3-ASR 在短音频/静音时会把 system 提示里的词表整段念出来（踩过的坑）。术语纠错用 `hot.txt` 就够了。

## 原理

`voice_hint.pyw` 用 tkinter 画一个置顶的底部提示条，每 120ms 增量读取 `logs/client_latest.log`，匹配 CapsWriter 客户端写入的状态日志：

- `触发：开始录音` → 正在录音
- `释放：完成录音` → 正在识别
- `收到最终识别结果: ...` → 隐藏提示（结果已经上屏，不再弹窗）
- `WebSocket 建立成功` → 已就绪

## 已知限制

- 依赖 CapsWriter-Offline v2.6 的日志文本（升级大版本后日志措辞可能变）
- 如果把客户端 `config_client.py` 里的 `log_level` 改了，部分日志可能缺失（默认 `DEBUG` 没问题）

## License

[MIT](LICENSE)

感谢 [CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline)（Haujet Zhao，MIT）以及 [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR)。
