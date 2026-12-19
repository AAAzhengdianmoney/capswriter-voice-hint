# -*- coding: utf-8 -*-
"""CapsWriter-Offline 语音输入状态提示浮窗。

监听 CapsWriter-Offline 客户端日志，在屏幕底部居中显示状态提示：
    录音中 -> 正在识别 -> 识别完成及文本（短暂停留后自动消失）
不抢焦点、不进任务栏，使用系统自带 tkinter，无第三方依赖。

适配 CapsWriter-Offline v2.6（Windows 10/11）。
"""
import ctypes
import os
import re
import sys
import tkinter as tk
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
HINT_LOG = os.path.join(HERE, "hint.log")

# 录音快捷键的显示文字（按 config_client.py 里的设置修改）
HOTKEY_LABEL = "右 Alt"

FONT = ("Microsoft YaHei UI", 12)
COLOR_REC = "#2563eb"    # 录音中：蓝
COLOR_WAIT = "#d97706"   # 识别中：橙
COLOR_OK = "#16a34a"     # 完成：绿
COLOR_GREY = "#6b7280"   # 取消/空结果：灰


def log(msg):
    try:
        with open(HINT_LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%m-%d %H:%M:%S} {msg}\n")
    except OSError:
        pass


def find_app_dir():
    """定位 CapsWriter-Offline 目录（含 start_client.exe 的目录）。

    优先级：命令行参数 > 环境变量 CAPSWRITER_APP_DIR > 常见相对路径。
    """
    if len(sys.argv) > 1 and sys.argv[1]:
        return os.path.abspath(sys.argv[1])
    env = os.environ.get("CAPSWRITER_APP_DIR")
    candidates = [env] if env else []
    candidates += [
        os.path.join(HERE, "..", "app", "CapsWriter-Offline"),
        os.path.join(HERE, "..", "CapsWriter-Offline"),
        os.path.join(HERE, "CapsWriter-Offline"),
        os.path.expanduser(r"~\CapsWriter-Offline"),
    ]
    for c in candidates:
        c = os.path.abspath(c)
        if os.path.isfile(os.path.join(c, "start_client.exe")) or \
           os.path.isfile(os.path.join(c, "logs", "client_latest.log")):
            return c
    return os.path.abspath(candidates[-1])


APP_DIR = find_app_dir()
CLIENT_LOG = os.path.join(APP_DIR, "logs", "client_latest.log")


class Toast:
    """屏幕底部居中的提示条。"""

    def __init__(self, root):
        self.root = root
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.frame = tk.Frame(self.win, bg=COLOR_REC)
        self.frame.pack(fill="both", expand=True)
        self.label = tk.Label(self.frame, text="", fg="white", bg=COLOR_REC,
                              font=FONT, padx=18, pady=10)
        self.label.pack()
        self._hide_job = None
        self._setup_no_activate()
        self._setup_round_corners()

    def _setup_round_corners(self):
        """Windows 11：用 DWM 给无边框窗口加圆角。"""
        try:
            self.win.update_idletasks()
            user32 = ctypes.windll.user32
            user32.GetParent.restype = ctypes.c_void_p
            user32.GetParent.argtypes = [ctypes.c_void_p]
            hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            dwmwa_window_corner_preference = 33
            dwmwcp_round = 2
            value = ctypes.c_int(dwmwcp_round)
            hr = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(dwmwa_window_corner_preference),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
            log(f"dwm rounded corners hr={hr}")
        except Exception as e:
            log(f"rounded corners failed: {e}")

    def _setup_no_activate(self):
        """加上 WS_EX_NOACTIVATE/TOOLWINDOW，避免抢焦点、不进任务栏。"""
        try:
            self.win.update_idletasks()
            user32 = ctypes.windll.user32
            user32.GetParent.restype = ctypes.c_void_p
            user32.GetParent.argtypes = [ctypes.c_void_p]
            hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            gwl_exstyle = -20
            ws_ex_toolwindow = 0x00000080
            ws_ex_noactivate = 0x08000000
            get_long = user32.GetWindowLongW
            set_long = user32.SetWindowLongW
            get_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
            get_long.restype = ctypes.c_long
            set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
            set_long.restype = ctypes.c_long
            style = get_long(hwnd, gwl_exstyle)
            set_long(hwnd, gwl_exstyle, style | ws_ex_toolwindow | ws_ex_noactivate)
        except Exception as e:
            log(f"set exstyle failed: {e}")

    def show(self, text, color=COLOR_REC, duration_ms=None):
        if self._hide_job is not None:
            self.root.after_cancel(self._hide_job)
            self._hide_job = None
        self.label.config(text=text, bg=color)
        self.frame.config(bg=color)
        self.label.update_idletasks()
        w = self.label.winfo_reqwidth()
        h = self.label.winfo_reqheight()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, sh - h - 90)
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.deiconify()
        self.win.attributes("-topmost", True)
        log(f"show: {text!r}")
        if duration_ms:
            self._hide_job = self.root.after(duration_ms, self.hide)

    def hide(self):
        self._hide_job = None
        self.win.withdraw()


class LogWatcher:
    """增量读取日志文件的新增行。"""

    def __init__(self, path):
        self.path = path
        self.pos = None
        self.buf = b""

    def poll(self):
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return []
        if self.pos is None:
            self.pos = size      # 忽略启动前的历史日志
            return []
        if size < self.pos:      # 文件被截断/重建
            self.pos = 0
            self.buf = b""
        if size == self.pos:
            return []
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                data = f.read()
                self.pos = f.tell()
        except OSError:
            return []
        self.buf += data
        parts = self.buf.split(b"\n")
        self.buf = parts.pop()
        return [l.decode("utf-8", "ignore").replace(chr(13), "") for l in parts if l.strip()]


def main():
    try:
        open(HINT_LOG, "w").close()
    except OSError:
        pass
    root = tk.Tk()
    root.withdraw()
    toast = Toast(root)
    watcher = LogWatcher(CLIENT_LOG)

    def handle(line):
        if "触发：开始录音" in line:
            toast.show(f"正在录音…（松开 {HOTKEY_LABEL} 结束）", COLOR_REC)
        elif "取消录音任务" in line:
            toast.show("录音太短，已取消", COLOR_GREY, 1000)
        elif "释放：完成录音" in line:
            toast.show("正在识别…", COLOR_WAIT, 15000)
        elif "收到最终识别结果:" in line:
            m = re.search(r"收到最终识别结果:\s*(.*?),\s*时延:", line)
            text = m.group(1).strip() if m else ""
            if text:
                shown = text if len(text) <= 40 else text[:38] + "…"
                toast.show("识别完成：" + shown, COLOR_OK, 2000)
            else:
                toast.show("未识别到内容", COLOR_GREY, 1500)
        elif "WebSocket 建立成功" in line:
            toast.show(f"语音输入已就绪 · 按住 {HOTKEY_LABEL} 说话", COLOR_OK, 2500)
        elif "已断开服务端连接" in line:
            toast.show("与服务端已断开，正在重连…", COLOR_WAIT, 3000)

    def tick():
        for line in watcher.poll():
            try:
                handle(line)
            except Exception as e:
                log(f"handle error: {e}")
        root.after(120, tick)

    log(f"started; app={APP_DIR}")
    toast.show(f"语音输入已就绪 · 按住 {HOTKEY_LABEL} 说话", COLOR_OK, 2500)
    root.after(120, tick)
    root.mainloop()


if __name__ == "__main__":
    main()
