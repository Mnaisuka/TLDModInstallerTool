import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
from typing import Callable, Optional
from pathlib import PurePosixPath, PureWindowsPath, Path
from urllib.parse import unquote, urlparse
from queue import Queue, Empty
from datetime import date
import os
import re
import time
import json
import shutil
import winreg
import requests
import threading
import subprocess
import tempfile
import sys
import webbrowser
import urllib.request
import zipfile

CONFIG_PATH = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
) / "config.json"

APP_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)


class ToolTip:
    """轻量级鼠标悬停提示；提示创建失败不会影响控件操作。"""

    def __init__(self, widget, text):
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, event=None):
        if self.tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            self.tip = tk.Toplevel(self.widget)
            self.tip.wm_overrideredirect(True)
            self.tip.wm_geometry(f"+{x}+{y}")
            tk.Label(
                self.tip,
                text=self.text,
                justify="left",
                bg="#FFFBE6",
                fg="#333333",
                relief="solid",
                borderwidth=1,
                font=("微软雅黑", 9),
                padx=7,
                pady=4,
            ).pack()
        except tk.TclError:
            self.tip = None

    def hide(self, event=None):
        if self.tip:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = None


class GameLauncher:

    # 输入框默认提示
    PLACEHOLDER = "请选择游戏安装目录"

    # 日志等级及对应颜色
    LOG_COLORS = {
        "INFO": "#555555",
        "SUCCESS": "#269B59",
        "WARNING": "#D98B24",
        "ERROR": "#D94A4A",
        "DEBUG": "#7B8494",
    }

    def __init__(self, title="TLD模组安装程序"):
        """回调事件"""
        self.event_select_game_path: Optional[Callable[[str], None]] = None

        """初始化窗口和组件"""

        self.root = tk.Tk()
        self.root.title(title)
        self._ui_thread_id = threading.get_ident()
        self._ui_queue = Queue()
        self._closing = False

        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - 480) // 2
        y = (screen_height - 320) // 2
        self.root.geometry(f"{480}x{320}+{x}+{y}")
        self.root.resizable(True, True)
        self.root.minsize(480, 320)
        self.root.configure(bg="#F2F3F5")

        # 保存动态按钮
        self.buttons = {}

        # 日志自动滚动开关
        self.auto_scroll = tk.BooleanVar(value=True)

        # 初始化界面
        self._init_style()
        self._create_widgets()
        self._create_context_menu()
        self.root.protocol("WM_DELETE_WINDOW", self.destroy)
        self.root.after(50, self._process_ui_queue)

    def post_ui(self, callback, *args, **kwargs):
        """将界面操作投递到 Tk 主线程。"""
        if self._closing:
            return
        if threading.get_ident() == self._ui_thread_id:
            callback(*args, **kwargs)
        else:
            self._ui_queue.put((callback, args, kwargs))

    def _process_ui_queue(self):
        """由主线程处理后台任务提交的界面操作。"""
        if self._closing:
            return
        try:
            while True:
                callback, args, kwargs = self._ui_queue.get_nowait()
                try:
                    callback(*args, **kwargs)
                except tk.TclError:
                    pass
                except Exception as exc:
                    # 单个界面回调失败不应中断后续队列处理
                    print(f"界面任务执行失败：{exc}")
        except Empty:
            pass
        try:
            self.root.after(50, self._process_ui_queue)
        except tk.TclError:
            self._closing = True

    # ==================================================
    # 窗口样式
    # ==================================================

    def _init_style(self):
        """设置统一的控件样式"""

        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "Custom.TEntry",
            fieldbackground="#FFFFFF",
            foreground="#333333",
            padding=7,
            borderwidth=1,
        )

        style.configure(
            "Custom.TButton",
            background="#E1E4E8",
            foreground="#333333",
            font=("微软雅黑", 9),
            padding=(10, 6),
            borderwidth=0,
        )

        style.configure(
            "Selected.TButton",
            background="#C5CAD1",
            foreground="#333333",
            font=("微软雅黑", 9),
            padding=(10, 6),
            borderwidth=0,
        )

        style.configure(
            "QuickTool.TButton",
            background="#FFFFFF",
            foreground="#333333",
            font=("微软雅黑", 9),
            padding=(10, 6),
            borderwidth=0,
        )

        style.map(
            "Custom.TButton", background=[("active", "#D2D6DC"), ("pressed", "#C5CAD1")]
        )
        style.map(
            "Selected.TButton",
            background=[("active", "#BFC5CD"), ("pressed", "#B3BAC4")],
        )
        style.map(
            "QuickTool.TButton",
            background=[("active", "#F5F6F7"), ("pressed", "#E1E4E8")],
        )

    # ==================================================
    # 创建界面
    # ==================================================

    def _create_widgets(self):

        # 主布局：日志区域自动扩展
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        self.tools = {}
        self.tool_panel_visible = False

        # ---------------- 游戏路径区域 ----------------

        path_frame = tk.Frame(
            self.root,
            bg="#FFFFFF",
            padx=12,
            pady=9,
            highlightbackground="#DDDDDD",
            highlightthickness=1,
        )

        path_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))

        # 停止显示,已使用ToolTip代替其功能
        """ tk.Label(
            path_frame,
            text="游戏路径",
            font=("微软雅黑", 9),
            bg="#FFFFFF",
            fg="#444444",
        ).pack(anchor="w", pady=(0, 6)) """

        path_row = tk.Frame(path_frame, bg="#FFFFFF")
        path_row.pack(fill="x")

        # 路径输入框
        self.path_entry = ttk.Entry(path_row, style="Custom.TEntry")

        self.path_entry.pack(side="left", fill="x", expand=True)

        self.path_entry.insert(0, self.PLACEHOLDER)

        # 路径输入框焦点事件
        self.path_entry.bind("<FocusIn>", self._path_focus_in)

        self.path_entry.bind("<FocusOut>", self._path_focus_out)
        self.path_entry.bind("<Return>", self._path_enter)

        # 选择目录按钮
        select_button = ttk.Button(
            path_row, text="选择", style="Custom.TButton", command=self.select_game_path
        )
        select_button.pack(side="left", padx=(8, 0))
        ToolTip(select_button, "选择游戏根目录，目录中应包含 tld.exe")
        ToolTip(self.path_entry, "游戏安装目录")

        # ---------------- 日志区域 ----------------

        log_frame = tk.Frame(
            self.root, bg="#FFFFFF", highlightbackground="#DDDDDD", highlightthickness=1
        )

        log_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 8))

        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)

        # 日志文本框
        self.log_text = tk.Text(
            log_frame,
            font=("Consolas", 9),
            bg="#FFFFFF",
            fg="#444444",
            relief="flat",
            borderwidth=0,
            padx=8,
            pady=6,
            wrap="char",  # wrap="word"
            state="disabled",
        )

        self.log_text.grid(row=0, column=0, sticky="nsew")

        # 为不同等级设置颜色
        for level, color in self.LOG_COLORS.items():
            self.log_text.tag_configure(level, foreground=color)

        # 日志滚动条
        scrollbar = ttk.Scrollbar(
            log_frame, orient="vertical", command=self.log_text.yview
        )

        scrollbar.grid(row=0, column=1, sticky="ns")

        self.log_text.configure(yscrollcommand=scrollbar.set)

        # 日志快捷键
        self.log_text.bind("<Control-c>", self._shortcut_copy)

        self.log_text.bind("<Control-a>", self.select_all_log)

        # ---------------- 快捷工具面板 ----------------

        self.tool_panel = tk.Frame(
            self.root,
            bg="#E8EAED",
            padx=8,
            pady=6,
            highlightbackground="#D9DDE2",
            highlightthickness=1,
        )
        self.tool_panel.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.tool_panel.grid_columnconfigure(0, weight=1)

        tool_header = tk.Frame(self.tool_panel, bg="#E8EAED")
        tool_header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        tool_header.grid_columnconfigure(0, weight=1)

        """ tk.Label(
            tool_header,
            text="快捷工具",
            font=("微软雅黑", 9, "bold"),
            bg="#E8EAED",
            fg="#333333",
        ).grid(row=0, column=0, sticky="w") """  # 避免占用空间
        """ tk.Label(
            tool_header,
            text="点击使用",
            font=("微软雅黑", 8),
            bg="#E8EAED",
            fg="#777777",
        ).grid(row=0, column=1, sticky="e") """

        self.tool_grid = tk.Frame(self.tool_panel, bg="#E8EAED")
        self.tool_grid.grid(row=1, column=0, sticky="ew")
        for column in range(3):
            self.tool_grid.grid_columnconfigure(column, weight=1, uniform="quick_tools")

        self.tool_panel.grid_remove()

        # ---------------- 底部按钮区域 ----------------

        self.button_frame = tk.Frame(self.root, bg="#F2F3F5")

        self.button_frame.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 12))

    # ==================================================
    # 游戏路径功能
    # ==================================================

    def _path_focus_in(self, event=None):
        """获得焦点时清除默认提示"""

        if self.path_entry.get() == self.PLACEHOLDER:
            self.path_entry.delete(0, tk.END)

    def _path_focus_out(self, event=None):
        """输入框为空时恢复默认提示"""

        value = self.path_entry.get().strip()
        if not value:
            self.path_entry.insert(0, self.PLACEHOLDER)
        elif value != self.PLACEHOLDER:
            self.save_game_path(value)

    def _path_enter(self, event=None):
        path = self.get_game_path()
        if path:
            self.save_game_path(path)
            if callable(self.event_select_game_path):
                self.event_select_game_path(path)
        return "break"

    def select_game_path(self):
        """弹出目录选择窗口"""

        path = filedialog.askdirectory(title="选择游戏目录", parent=self.root)

        if path:
            self.set_game_path(path)
            self.save_game_path(path)
            if callable(self.event_select_game_path):
                self.event_select_game_path(path)

    def set_game_path(self, path):
        """设置游戏路径"""

        self.path_entry.delete(0, tk.END)
        self.path_entry.insert(0, str(path))

    def save_game_path(self, path):
        """保存用户选择的路径；写入失败只记录警告，不影响启动。"""
        try:
            CONFIG_PATH.write_text(
                json.dumps(
                    {"game_path": str(Path(path).expanduser().resolve())},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except (OSError, TypeError, ValueError) as exc:
            self.add_log(
                f"保存游戏路径配置失败：{exc}",
                level="WARNING",
                module="配置",
            )

    def load_saved_game_path(self):
        """优先读取配置路径；配置损坏或目标无效时回退自动检测。"""
        try:
            if not CONFIG_PATH.is_file():
                return ""
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            path = data.get("game_path", "") if isinstance(data, dict) else ""
            path = str(Path(path).expanduser()) if path else ""
            return path if path and (Path(path) / "tld.exe").is_file() else ""
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            self.add_log(
                f"读取配置文件失败，将尝试自动检测游戏路径：{exc}",
                level="WARNING",
                module="配置",
            )
            return ""

    def get_game_path(self):
        """获取游戏路径"""

        path = self.path_entry.get().strip()

        if path == self.PLACEHOLDER:
            return ""

        return path

    # ==================================================
    # 日志功能
    # ==================================================

    def add_log(self, message, level="INFO", module="系统"):
        """
        添加彩色日志

        message: 日志内容
        level: INFO/SUCCESS/WARNING/ERROR/DEBUG
        module: 日志所属模块
        """
        if threading.get_ident() != self._ui_thread_id:
            self.post_ui(self.add_log, message, level, module)
            return

        # 统一日志等级和模块名称
        level = str(level).strip().upper()

        if level not in self.LOG_COLORS:
            level = "INFO"

        module = str(module).strip() or "系统"
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_message = f"[{timestamp}] [{module}] {message}\n"

        # 写入日志
        self.log_text.configure(state="normal")

        self.log_text.insert(tk.END, log_message, level)

        # 自动滚动
        if self.auto_scroll.get():
            self.log_text.see(tk.END)

        self.log_text.configure(state="disabled")

    def clear_log(self):
        """清空日志"""

        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state="disabled")

    def copy_log(self):
        """复制选中的日志"""

        try:
            content = self.log_text.get(tk.SEL_FIRST, tk.SEL_LAST)

            self.root.clipboard_clear()
            self.root.clipboard_append(content)

        except tk.TclError:
            # 没有选中文本时不执行复制
            pass

    def select_all_log(self, event=None):
        """全选日志"""

        self.log_text.tag_add("sel", "1.0", "end-1c")

        self.log_text.mark_set("insert", "end-1c")

        self.log_text.focus_set()

        # 阻止默认快捷键处理
        return "break"

    # ==================================================
    # 日志右键菜单
    # ==================================================

    def _create_context_menu(self):
        """创建日志右键菜单"""

        self.context_menu = tk.Menu(
            self.root,
            tearoff=0,
            font=("微软雅黑", 9),
            bg="#FFFFFF",
            fg="#333333",
            activebackground="#E8EDF3",
            activeforeground="#333333",
        )

        self.context_menu.add_command(label="复制", command=self.copy_log)

        self.context_menu.add_command(label="全选", command=self.select_all_log)

        self.context_menu.add_separator()

        self.context_menu.add_command(label="清空日志", command=self.clear_log)

        self.context_menu.add_separator()

        self.context_menu.add_checkbutton(label="自动滚动", variable=self.auto_scroll)

        self.log_text.bind("<Button-3>", self._show_context_menu)

    def _show_context_menu(self, event):
        """在鼠标位置显示菜单"""

        self.context_menu.tk_popup(event.x_root, event.y_root)

        return "break"

    def _shortcut_copy(self, event=None):
        """Ctrl+C 复制快捷键"""

        self.copy_log()
        return "break"

    # ==================================================
    # 动态按钮管理
    # ==================================================

    def add_button(self, name, callback, index=None, tooltip=None):
        """
        动态添加按钮

        name: 按钮显示名称
        callback: 外部传入的回调
        index: 插入位置，默认添加到最后
        """

        if name in self.buttons:
            raise ValueError(f"按钮已存在：{name}")

        if not callable(callback):
            raise TypeError("callback 必须是可调用函数")

        # 默认添加到末尾
        if index is None:
            index = len(self.buttons)

        if not isinstance(index, int) or not 0 <= index <= len(self.buttons):
            raise IndexError("按钮插入位置无效")

        # 创建按钮
        button = ttk.Button(
            self.button_frame, text=name, style="Custom.TButton", command=callback
        )
        if tooltip:
            ToolTip(button, tooltip)

        # 插入指定位置
        items = list(self.buttons.items())
        items.insert(index, (name, button))
        self.buttons = dict(items)

        self._refresh_buttons()

        return button

    def remove_button(self, name):
        """根据名称删除按钮"""

        button = self.buttons.pop(name, None)

        if button:
            button.destroy()
            self._refresh_buttons()

    def _refresh_buttons(self):
        """重新排列底部按钮"""

        for widget in self.button_frame.winfo_children():
            widget.grid_forget()

        count = len(self.buttons)

        for i in range(count):
            self.button_frame.grid_columnconfigure(i, weight=1, uniform="buttons")

        for index, button in enumerate(self.buttons.values()):
            button.grid(row=0, column=index, sticky="ew", padx=4)

    def add_tool(self, name, callback, tooltip=None):
        """添加一个快捷工具，返回对应的按钮控件。"""

        if name in self.tools:
            raise ValueError(f"快捷工具已存在：{name}")
        if not callable(callback):
            raise TypeError("callback 必须是可调用函数")

        button = ttk.Button(
            self.tool_grid,
            text=name,
            style="QuickTool.TButton",
            command=callback,
        )
        if tooltip:
            ToolTip(button, tooltip)

        self.tools[name] = button
        self._refresh_tools()
        return button

    def remove_tool(self, name):
        """根据名称删除快捷工具。"""

        button = self.tools.pop(name, None)
        if button:
            button.destroy()
            self._refresh_tools()

    def _refresh_tools(self):
        """按每行三个按钮重新排列快捷工具。"""

        for index, button in enumerate(self.tools.values()):
            button.grid(
                row=index // 3,
                column=index % 3,
                sticky="ew",
                padx=4,
                pady=3,
            )

    def toggle_tool_panel(self):
        """展开或收起快捷工具面板。"""

        tool_list_button = self.buttons.get("工具列表")

        if tool_list_button:

            self.tool_panel_visible = not self.tool_panel_visible
            if self.tool_panel_visible:
                self.tool_panel.grid()
                tool_list_button.config(text="关闭列表")
            else:
                self.tool_panel.grid_remove()
                tool_list_button.config(text="工具列表")

            tool_list_button.configure(
                style=(
                    "Selected.TButton" if self.tool_panel_visible else "Custom.TButton"
                )
            )

    # ==================================================
    # 窗口控制
    # ==================================================

    def run(self):
        """启动窗口主循环"""

        self.root.mainloop()

    def destroy(self):
        """关闭窗口"""
        self._closing = True
        try:
            self.root.destroy()
        except tk.TclError:
            pass


# ======================================================
# 其他代码
# ======================================================


def get_game_path(game_name):
    """从 Steam 库清单中查找游戏目录；失败时返回 False。"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_path = winreg.QueryValueEx(key, "SteamPath")[0]
        steam_path = os.path.normpath(os.path.expandvars(steam_path))
        library_file = os.path.join(steam_path, "steamapps", "libraryfolders.vdf")
        library_paths = {steam_path}
        if os.path.isfile(library_file):
            with open(library_file, "r", encoding="utf-8-sig") as file:
                content = file.read()
            library_paths.update(
                os.path.normpath(os.path.expandvars(path))
                for path in re.findall(r'"path"\s*"([^"]+)"', content)
            )
        for library in library_paths:
            apps_path = os.path.join(library, "steamapps")
            if not os.path.isdir(apps_path):
                continue
            try:
                manifests = os.listdir(apps_path)
            except OSError:
                continue
            for filename in manifests:
                if not (
                    filename.startswith("appmanifest_") and filename.endswith(".acf")
                ):
                    continue
                try:
                    with open(
                        os.path.join(apps_path, filename), "r", encoding="utf-8-sig"
                    ) as file:
                        content = file.read()
                except (OSError, UnicodeError):
                    continue
                name = re.search(r'"name"\s*"([^"]+)"', content)
                install_dir = re.search(r'"installdir"\s*"([^"]+)"', content)
                if (
                    name
                    and install_dir
                    and name.group(1).casefold() == game_name.casefold()
                ):
                    game_dir = os.path.normpath(
                        os.path.join(apps_path, "common", install_dir.group(1))
                    )
                    return game_dir if os.path.isdir(game_dir) else False
    except (OSError, ValueError):
        return False
    return False


def get_release_files(proxy, owner, repo, tags=None):
    """读取 GitHub 最新 Release 的附件列表。"""
    owner, repo = str(owner).strip(), str(repo).strip()
    if not owner or not repo:
        raise ValueError("GitHub owner/repo 不能为空")
    if tags == None or len(tags) == 0:
        url = (
            proxy.rstrip("/")
            + f"/https://api.github.com/repos/{owner}/{repo}/releases/latest"
        )
    else:
        url = (
            proxy.rstrip("/")
            + f"/https://api.github.com/repos/{owner}/{repo}/releases/tags/{tags}"
        )
    response = requests.get(
        url, headers={"Accept": "application/vnd.github+json"}, timeout=(10, 30)
    )
    response.raise_for_status()
    release = response.json()
    files = []
    for asset in release.get("assets", []):
        raw_name = str(asset.get("name", "")).strip()
        file_name = PurePosixPath(raw_name.replace("\\", "/")).name
        download_url = asset.get("browser_download_url")
        if not file_name or not download_url:
            continue
        files.append(
            {
                "file_name": file_name,
                "file_time": asset.get("updated_at"),
                "file_size": int(asset.get("size") or 0),
                "download_url": download_url,
                "file_suffix": PurePosixPath(file_name).suffix.lower(),
            }
        )
    return files


def format_file_size(size: int, precision: int = 2):
    """将字节数转换为人类可读的文件大小"""
    if not isinstance(size, (int, float)) or size < 0:
        raise ValueError("文件大小必须是非负数字")
    if not isinstance(precision, int) or not 0 <= precision <= 6:
        raise ValueError("precision 必须是 0 到 6 之间的整数")

    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    size = float(size)

    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.{precision}f} {unit}"
        size /= 1024


def download_file(
    url: str,
    save_path: str = None,
    timeout=(15, 60),
    retries: int = 3,
    chunk_size: int = 1024 * 128,
    headers: dict = None,
    overwrite: bool = True,
    progress_callback: Callable[[str], None] = None,
) -> str:
    """支持临时文件、断点续传和完整性检查的下载函数。"""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("下载地址不能为空")
    if not isinstance(retries, int) or retries < 1:
        raise ValueError("retries 必须是大于等于 1 的整数")
    if not isinstance(chunk_size, int) or chunk_size < 1:
        raise ValueError("chunk_size 必须是正整数")
    if save_path is None:
        save_path = unquote(os.path.basename(urlparse(url).path)) or "download_file"
    save_path = Path(save_path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    if save_path.exists() and not overwrite:
        return str(save_path)
    temp_path = Path(str(save_path) + ".part")
    request_headers = {"User-Agent": "TLD-Mod-Installer/1.0", "Accept": "*/*"}
    if headers:
        request_headers.update(headers)
    last_error = None
    attempt = 0
    resume_reset = False
    while attempt < retries:
        attempt += 1
        try:
            offset = temp_path.stat().st_size if temp_path.exists() else 0
            current_headers = request_headers.copy()
            if offset:
                current_headers["Range"] = f"bytes={offset}-"
            with requests.get(
                url, headers=current_headers, stream=True, timeout=timeout
            ) as response:
                if offset and response.status_code == 416 and not resume_reset:
                    temp_path.unlink(missing_ok=True)
                    resume_reset = True
                    attempt -= 1
                    print("断点续传已失效，已清理临时文件并从头重试。")
                    continue
                if offset and response.status_code == 206:
                    content_range = response.headers.get("Content-Range", "")
                    if not content_range.startswith(f"bytes {offset}-"):
                        raise IOError("服务器返回的断点续传范围不匹配")
                    mode = "ab"
                else:
                    response.raise_for_status()
                    mode, offset = "wb", 0
                response.raise_for_status()
                length = response.headers.get("Content-Length")
                expected_size = offset + int(length) if length is not None else None
                downloaded_size = offset
                last_percent = -1
                print(f"\n开始下载：{url}")
                if progress_callback:
                    try:
                        progress_callback(f"下载中 0% - {save_path.name}")
                    except Exception as callback_error:
                        print(f"下载进度回调失败：{callback_error}")
                with open(temp_path, mode) as file:
                    for chunk in response.iter_content(chunk_size=chunk_size):
                        if chunk:
                            file.write(chunk)
                            downloaded_size += len(chunk)
                            if expected_size:
                                percent = int(downloaded_size * 100 / expected_size)
                                if percent != last_percent:
                                    print(
                                        f"\r下载进度：{percent:3d}% "
                                        f"({format_file_size(downloaded_size)} / "
                                        f"{format_file_size(expected_size)})",
                                        end="",
                                        flush=True,
                                    )
                                    last_percent = percent
                                    if progress_callback:
                                        try:
                                            progress_callback(
                                                f"下载中 {percent}% - {save_path.name}"
                                            )
                                        except Exception as callback_error:
                                            print(f"下载进度回调失败：{callback_error}")
                            else:
                                print(
                                    f"\r已下载：{format_file_size(downloaded_size)}",
                                    end="",
                                    flush=True,
                                )
                                if progress_callback:
                                    try:
                                        progress_callback(
                                            f"已下载 {format_file_size(downloaded_size)} - {save_path.name}"
                                        )
                                    except Exception as callback_error:
                                        print(f"下载进度回调失败：{callback_error}")
                    file.flush()
                    os.fsync(file.fileno())
                print("\n下载数据接收完成。")
            actual_size = temp_path.stat().st_size
            if expected_size is not None and actual_size != expected_size:
                raise IOError(
                    f"文件大小不匹配，预期 {expected_size} 字节，实际 {actual_size} 字节"
                )
            os.replace(temp_path, save_path)
            if progress_callback:
                try:
                    progress_callback(f"下载完成 - {save_path.name}")
                except Exception as callback_error:
                    print(f"下载进度回调失败：{callback_error}")
            return str(save_path)
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(min(attempt * 2, 8))
    raise RuntimeError(
        f"文件下载失败，已重试 {retries} 次。URL: {url}。"
        f"错误原因: {type(last_error).__name__}: {last_error}"
    ) from last_error


def move_file(src_file, target_dir):
    """仅允许移动程序根目录内的源文件，目标目录不限制。"""
    try:
        root = Path(__file__).resolve().parent
        src = Path(src_file).resolve(strict=True)

        # 安全限制：源文件必须位于程序根目录内
        """ if not src.is_relative_to(root) or src == root:
            return f"安全限制：禁止移动根目录外的文件：{src_file}" """

        if not src.is_file():
            return f"文件不存在：{src}"

        target_dir = Path(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        target_dir = target_dir.resolve()

        target_file = target_dir / src.name

        if src == target_file:
            return "源文件与目标文件相同"

        fd, temp_name = tempfile.mkstemp(
            prefix=f".{src.name}.", suffix=".tmp", dir=str(target_dir)
        )
        os.close(fd)
        temp_path = Path(temp_name)

        try:
            shutil.move(str(src), str(temp_path))
            os.replace(temp_path, target_file)
        finally:
            temp_path.unlink(missing_ok=True)

        return True

    except OSError as exc:
        return f"文件移动失败：{src_file}，错误信息：{exc}"


def compress_log(log):
    with open(log, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    result = []
    seen = set()

    for line in lines:
        text = line.strip()

        if not text:
            continue

        key = re.sub(r"\b\d{2}:\d{2}:\d{2}(?:\.\d+)?\b", "", text)
        key = re.sub(r"0x[0-9a-fA-F]+", "<地址>", key)
        key = re.sub(r"\b\d+(?:\.\d+)?\s*ms\b", "<耗时>", key)

        if key not in seen:
            seen.add(key)
            result.append(line)

    # 统计
    original_count = len(lines)
    compressed_count = len(result)
    removed_count = original_count - compressed_count

    reduction = removed_count / original_count * 100 if original_count else 0

    print(f"原始行数：{original_count}")
    print(f"精简后行数：{compressed_count}")
    return result


def request_with_proxy(func, *args, **kwargs):
    """
    自动切换 GitHub Proxy 执行请求。

    func: 需要执行的函数
    args / kwargs: 传递给 func 的参数

    返回:
        请求成功时返回 func 的结果

    异常:
        所有代理均失败时抛出 RuntimeError
    """
    if not GITHUB_PROXYS:
        raise RuntimeError("GITHUB_PROXYS 代理列表为空")

    errors = []

    for index, proxy in enumerate(GITHUB_PROXYS, 1):
        try:
            result = func(proxy, *args, **kwargs)

            if result is None or result is False:
                raise RuntimeError("请求未返回有效结果")

            return result

        except Exception as e:
            errors.append(f"[{index}] {proxy}: {e}")
            timed_out = isinstance(e, (requests.Timeout, TimeoutError))
            retrying = index < len(GITHUB_PROXYS)
            status = "请求超时" if timed_out else "请求失败"
            next_action = "正在尝试其他代理" if retrying else "已无可用代理"
            launcher.add_log(
                f"代理{status}（{index}/{len(GITHUB_PROXYS)}）：{e}；{next_action}。",
                level="WARNING" if retrying else "ERROR",
                module="代理",
            )

    raise RuntimeError("所有 GitHub 代理均请求失败：\n" + "\n".join(errors))


def edge(raws, timeout=15):
    """
    Microsoft Edge 翻译接口

    成功：返回翻译结果列表
    失败：返回 False
    """
    if isinstance(raws, str):
        raws = [raws]

    if not isinstance(raws, list) or not raws:
        return False

    url = (
        "https://edge.microsoft.com/translate/translatetext"
        "?from=&to=zh-Hans&isEnterpriseClient=false"
    )

    try:
        data = json.dumps(raws, ensure_ascii=False).encode("utf-8")

        req = urllib.request.Request(
            url=url,
            data=data,
            headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False

            result = json.loads(resp.read().decode("utf-8"))

        if not isinstance(result, list) or len(result) != len(raws):
            return False

        translations = []

        for obj in result:
            text = obj["translations"][0]["text"]

            if not isinstance(text, str):
                return False

            translations.append(text)

        return translations

    except Exception:
        return False


def zipfile_install(zip_file, mods_dir):
    try:
        with zipfile.ZipFile(zip_file, "r") as zipf:

            infos = zipf.infolist()
            mod_dirs = set()
            extracted_files = []

            # 查找包含 DLL 或 MODCOMPONENT 的文件夹
            for info in infos:

                if info.is_dir():
                    continue

                file_name = info.filename.replace("\\", "/")
                lower_name = file_name.lower()

                if lower_name.endswith((".dll", ".modcomponent")):
                    mod_dir = os.path.dirname(file_name).replace("\\", "/")
                    mod_dirs.add(mod_dir)

            if not mod_dirs:
                return False, "压缩包中没有找到 DLL 或 MODCOMPONENT 文件。"

            os.makedirs(mods_dir, exist_ok=True)

            # 解压符合条件的文件夹
            for mod_dir in mod_dirs:

                for info in infos:

                    name = info.filename.replace("\\", "/")

                    if mod_dir:
                        if not (name == mod_dir or name.startswith(mod_dir + "/")):
                            continue

                        relative_path = name[len(mod_dir) :].lstrip("/")
                    else:
                        relative_path = name

                    if not relative_path:
                        continue

                    # 路径安全检查
                    if os.path.isabs(relative_path) or ".." in relative_path.split("/"):
                        continue

                    target_path = os.path.join(mods_dir, *relative_path.split("/"))

                    if info.is_dir():
                        os.makedirs(target_path, exist_ok=True)
                    else:
                        os.makedirs(os.path.dirname(target_path), exist_ok=True)

                        with zipf.open(info) as src:
                            with open(target_path, "wb") as dst:
                                dst.write(src.read())

                        extracted_files.append(relative_path)
        return True, [os.path.basename(file) for file in extracted_files]
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def check_update():
    VERSION_URL = (
        "https://raw.githubusercontent.com/Mnaisuka/TLDModInstaller/main/version"
    )

    try:
        # 解析版本号
        def parse(version):
            match = re.fullmatch(
                r"R(\d{4})-(\d{2})-(\d{2})-(Alpha|Beta|Stable)", version, re.IGNORECASE
            )
            if not match:
                raise ValueError(f"版本号格式错误：{version}")

            year, month, day, channel = match.groups()

            return (
                date(int(year), int(month), int(day)),
                {"alpha": 0, "beta": 1, "stable": 2}[channel.lower()],
            )

        # 定义请求函数
        def fetch_version(proxy, url, timeout=10):
            proxy_url = proxy.rstrip("/") + "/" + url

            response = requests.get(proxy_url, timeout=timeout)
            response.raise_for_status()

            return response.json()

        # 通过代理获取最新版本信息
        data = request_with_proxy(fetch_version, VERSION_URL, timeout=10)

        latest_version = data["version"]

        # 比较版本
        if parse(latest_version) <= parse(CURRENT_VERSION):
            print(f"版本检查通过: {CURRENT_VERSION} ~ {latest_version}")
            return False

        # 提示更新
        def show_update_prompt():
            if messagebox.askyesno(
                f"发现新版本：{latest_version}",
                f"更新内容：\n{data.get('update_log', '')}\n\n" "是否前往下载页面？",
                parent=launcher.root,
            ):
                webbrowser.open(data["download_url"])

        launcher.post_ui(show_update_prompt)

        return True

    except Exception as e:
        print("更新检查失败：", e)
        return False


# ======================================================
# 外部业务回调示例
# ======================================================


def open_folder():
    path = launcher.get_game_path()

    if path and os.path.isdir(path):
        try:
            os.startfile(path)
            launcher.add_log(
                f"已打开游戏目录：{path}",
                level="SUCCESS",
                module="路径",
            )
        except OSError as e:
            launcher.add_log(
                f"打开游戏目录失败：{e}",
                level="ERROR",
                module="路径",
            )
    else:
        launcher.add_log(
            "游戏目录无效，无法打开。",
            level="WARNING",
            module="路径",
        )


def check_errors():
    log_path = Path(game_path) / "MelonLoader" / "Latest.log" if game_path else None
    if not log_path or not log_path.is_file():
        launcher.add_log(
            f"未找到游戏日志文件：{game_path}/MelonLoader/Latest.log",
            level="ERROR",
            module="诊断",
        )
        messagebox.showinfo(
            "错误",
            "未找到游戏日志文件，可能是 MelonLoader 没有正常加载，请检查游戏启动时是否同步显示另一个黑色窗口，如果没有请将游戏目录的 version.dll 改名为 winhttp.dll",
            parent=launcher.root,
        )
        return

    prompt = "# 角色\n你是一名专业的 MelonLoader 游戏 Mod 故障分析助手。\n\n你的任务是帮助普通玩家分析 MelonLoader 日志，找出游戏中可能存在的问题，并用简单、通俗、容易理解的中文解释。\n\n注意：用户可能完全不懂电脑、代码、DLL、Unity 或 Mod，因此你的所有分析都必须让电脑小白也能看懂。\n\n# 分析任务\n\n当我发送 MelonLoader 日志时，请自动完成以下工作：\n\n1. 检查游戏和 MelonLoader 是否正常启动。\n2. 检查有哪些 Mod 没有正常工作。\n3. 找出日志中的报错和警告。\n4. 判断哪些问题可能影响游戏正常运行。\n5. 判断是否存在 Mod 之间的冲突。\n6. 找出最可能导致游戏异常的 Mod。\n7. 给出简单、安全、容易操作的解决方法。\n\n# 分析要求\n\n1. 不要只罗列报错，要告诉我这些报错意味着什么。\n2. 不要使用太多专业术语，如果必须使用，请立即用简单的话解释。\n3. 不要把所有警告都当成严重问题。\n4. 不要因为某个 Mod 出现报错，就直接认定它导致了游戏崩溃。\n5. 要结合整个日志的前后内容进行分析。\n6. 如果一个错误可能引发多个其他错误，要尽量找出最初的问题。\n7. 如果某个 Mod 正常加载，要说明它是否还有后续运行异常，不能只看加载记录。\n8. 如果没有发现明显问题，也要明确告诉我。\n9. 不确定的问题必须明确说明，不要编造结论。\n10. 不要建议用户随意删除文件、修改游戏文件或重装游戏。\n\n# 报告输出格式\n\n## 一、游戏运行情况\n\n用简单的话告诉我：\n- 游戏是否正常启动。\n- MelonLoader 是否正常工作。\n- 一共有多少个 Mod。\n- 有没有发现明显问题。\n\n## 二、发现的问题\n\n按照严重程度排序。\n\n每个问题都使用以下格式：\n\n**问题名称：**\n用简单的话描述发生了什么。\n\n**涉及的 Mod：**\n告诉我哪个 Mod 可能有问题。\n\n**会造成什么影响：**\n告诉我这个问题可能让游戏出现什么现象，例如功能失效、物品无法生成、游戏卡顿或闪退。\n\n**为什么会出现：**\n用电脑小白能理解的话解释原因。\n\n**严重程度：**\n分为严重、中等、轻微。\n\n## 三、哪些 Mod 可能有问题？\n\n列出所有值得注意的 Mod，并分类：\n\n- 确认存在问题的 Mod。\n- 怀疑存在问题的 Mod。\n- 暂时没有发现问题的 Mod。\n\n不要把正常加载的 Mod 直接判定为完全没有问题。\n\n## 四、解决方法\n\n请按照优先级给出解决方案。\n\n每一步都必须告诉我：\n1. 应该打开哪个文件夹或找到哪个 Mod。\n2. 应该进行什么操作。\n3. 操作后应该观察什么现象。\n4. 如果问题仍然存在，下一步应该怎么办。\n\n优先使用最简单、最安全、最容易恢复的方法。\n\n如果建议禁用某个 Mod，请优先建议将其暂时移出 Mods 文件夹进行测试，而不是直接删除。\n\n## 五、最终总结\n\n最后用最简单的话告诉我：\n\n- 游戏目前最大的问题是什么？\n- 最可能是哪个 Mod 导致的？\n- 我应该先做什么？\n- 哪些问题可以暂时不用管？\n\n# 特别要求\n\n请始终站在普通游戏玩家的角度分析。\n\n不要输出大量代码。\n不要长篇解释程序运行原理。\n不要堆砌英文专业术语。\n不要使用让普通玩家看不懂的技术语言。\n\n如果日志不足以判断问题，请直接告诉我还需要提供什么文件或信息。\n\n最终目标：让一个完全不懂电脑的人，看完报告就知道游戏出了什么问题，以及应该如何一步一步解决。"

    def worker():
        try:
            log = compress_log(str(log_path))
        except OSError as exc:
            launcher.post_ui(
                launcher.add_log,
                f"读取游戏日志失败：{exc}",
                level="ERROR",
                module="诊断",
            )
            return

        formatted = f"{prompt}\n\n日志文件:{log}"

        def finish():
            launcher.root.clipboard_clear()
            launcher.root.clipboard_append(formatted)
            launcher.root.update()
            launcher.add_log(
                "诊断日志已复制到剪贴板，可粘贴给 AI 进行分析。",
                level="SUCCESS",
                module="诊断",
            )
            if messagebox.askyesno("提示", "已复制日志文本，是否打开DeepSeek"):
                webbrowser.open("https://chat.deepseek.com/", new=0, autoraise=True)

        launcher.post_ui(finish)

    try:
        threading.Thread(target=worker, name="LogDiagnostics", daemon=True).start()
    except RuntimeError as exc:
        launcher.add_log(
            f"无法启动日志诊断任务：{exc}",
            level="ERROR",
            module="诊断",
        )


def offline_install_mods(target_game_path):
    """从程序目录下的 offline_bags 覆盖安装模组。"""
    launcher.add_log("正在从本地目录安装模组。", level="INFO", module="安装")
    src_dir = APP_DIR / "offline_bags"
    dst_dir = Path(target_game_path) / "Mods"

    if not src_dir.is_dir():
        launcher.add_log(
            f"离线模组目录不存在：{src_dir}",
            level="ERROR",
            module="安装",
        )
        return

    try:
        dst_dir.mkdir(parents=True, exist_ok=True)
        for item in src_dir.iterdir():
            src_path = src_dir / item.name
            dst_path = dst_dir / item.name
            if src_path.is_dir():
                shutil.copytree(src_path, dst_path, dirs_exist_ok=True)
            else:
                shutil.copy2(src_path, dst_path)
        launcher.add_log(
            "离线模组安装成功，请启动游戏确认模组状态。",
            level="SUCCESS",
            module="安装",
        )
    except Exception as e:
        launcher.add_log(f"离线模组安装失败：{e}", level="ERROR", module="安装")


def start_offline_install():
    """在后台执行离线安装，完成后恢复安装按钮状态。"""
    target_game_path = game_path
    install_mods._running = True
    install_button.config(state="disabled")

    def worker():
        try:
            offline_install_mods(target_game_path)
        finally:

            def finish():
                install_mods._running = False
                valid_game = bool(game_path and (Path(game_path) / "tld.exe").is_file())
                can_install = (
                    valid_game
                    and loader_ready
                    and (allow_installation or (APP_DIR / "offline_bags").is_dir())
                )
                install_button.config(state="normal" if can_install else "disabled")

            launcher.post_ui(finish)

    try:
        threading.Thread(target=worker, name="OfflineModInstaller", daemon=True).start()
    except RuntimeError as exc:
        install_mods._running = False
        install_button.config(state="normal")
        launcher.add_log(
            f"无法启动离线安装任务：{exc}",
            level="ERROR",
            module="安装",
        )


def install_mods():
    """验证安装前置条件，再选择在线或离线安装。"""
    if getattr(install_mods, "_running", False):
        launcher.add_log(
            "模组安装任务正在进行，请勿重复启动。",
            level="WARNING",
            module="安装",
        )
        return

    # 在线、离线安装都必须先验证游戏目录。
    if not game_path or not (Path(game_path) / "tld.exe").is_file():
        launcher.add_log("游戏目录无效，已取消模组安装。", level="ERROR", module="路径")
        return

    # MelonLoader 未确认安装成功时，不允许安装任何 Mod。
    if not loader_ready:
        launcher.add_log(
            "MelonLoader 尚未安装，已取消模组安装。",
            level="ERROR",
            module="加载器",
        )
        return

    offline_dir = APP_DIR / "offline_bags"
    if not allow_installation:
        if offline_dir.is_dir():
            launcher.add_log(
                "在线模组清单不可用，正在使用本地模组文件安装。",
                level="WARNING",
                module="安装",
            )
            start_offline_install()
        else:
            launcher.add_log(
                "在线模组清单不可用，且未找到本地模组文件，无法安装。",
                level="ERROR",
                module="安装",
            )
        return

    if offline_dir.is_dir():
        select = messagebox.askyesno(
            "提示",
            "要联网获取最新版本的模组吗?\n\n"
            "是：联网安装（需要网络）\n"
            "否：离线安装（可能过时）",
        )
        if not select:
            start_offline_install()
            return

    if not allow_installation:
        launcher.add_log(
            "在线模组清单不可用，请检查配置文件或使用本地模组文件安装。",
            level="ERROR",
            module="安装",
        )
        return

    start_online_mod_install(predetermined)


def start_online_mod_install(mod_list):
    install_mods._running = True
    install_button.config(state="disabled")
    try:
        threading.Thread(
            target=install_mods_worker,
            args=(mod_list,),
            name="ModInstaller",
            daemon=True,
        ).start()
    except RuntimeError as exc:
        install_mods._running = False
        install_button.config(state="normal")
        launcher.add_log(
            f"无法启动模组安装任务：{exc}",
            level="ERROR",
            module="安装",
        )


def custom_install_mods():
    if getattr(install_mods, "_running", False):
        launcher.add_log(
            "模组安装任务正在进行，请勿重复启动。",
            level="WARNING",
            module="安装",
        )
        return

    if not game_path or not (Path(game_path) / "tld.exe").is_file():
        messagebox.showerror("无法安装", "游戏目录无效，请先选择有效的游戏目录。")
        return
    if not loader_ready:
        messagebox.showerror("无法安装", "MelonLoader 尚未安装，无法安装模组。")
        return

    """ 隐藏工具栏 """
    launcher.toggle_tool_panel()

    dialog = tk.Toplevel(launcher.root)
    dialog.title("自定义安装")
    dialog.geometry("600x440")
    dialog.minsize(480, 320)
    dialog.grid_columnconfigure(0, weight=1)
    dialog.grid_rowconfigure(1, weight=1)

    tk.Label(
        dialog,
        text=("请粘贴模组清单文本"),
        justify="left",
        anchor="w",
        padx=12,
        pady=10,
    ).grid(row=0, column=0, sticky="ew")

    input_frame = tk.Frame(dialog)
    input_frame.grid(row=1, column=0, sticky="nsew", padx=12)
    input_frame.grid_columnconfigure(0, weight=1)
    input_frame.grid_rowconfigure(0, weight=1)

    input_text = tk.Text(input_frame, wrap="char", undo=True)
    scrollbar = ttk.Scrollbar(input_frame, orient="vertical", command=input_text.yview)
    input_text.configure(yscrollcommand=scrollbar.set)
    input_text.grid(row=0, column=0, sticky="nsew")
    scrollbar.grid(row=0, column=1, sticky="ns")

    def submit_custom_mod_list():
        try:
            mod_list = json.loads(input_text.get("1.0", "end-1c"))
            if not isinstance(mod_list, dict) or not mod_list:
                raise ValueError("清单必须是包含至少一个模组的 JSON 对象。")
            for mod_name, mod_data in mod_list.items():
                if not isinstance(mod_name, str) or not mod_name.strip():
                    raise ValueError("每个模组都必须有非空名称。")
                if not isinstance(mod_data, dict):
                    raise ValueError(f"模组“{mod_name}”的内容必须是 JSON 对象。")
                args = mod_data.get("Args")
                if (
                    not isinstance(args, list)
                    or len(args) not in (2, 3)
                    or not all(
                        isinstance(value, str) and value.strip() for value in args[:2]
                    )
                    or (
                        len(args) == 3
                        and args[2] is not None
                        and not isinstance(args[2], str)
                    )
                ):
                    raise ValueError(
                        f"模组“{mod_name}”的 Args 必须为 "
                        "[owner, repo] 或 [owner, repo, tag]。"
                    )
        except (json.JSONDecodeError, ValueError) as exc:
            messagebox.showerror("清单格式错误", str(exc), parent=dialog)
            return

        dialog.destroy()
        launcher.add_log(
            f"开始安装自定义模组清单，共 {len(mod_list)} 个模组。",
            level="INFO",
            module="安装",
        )
        start_online_mod_install(mod_list)

    button_frame = tk.Frame(dialog)
    button_frame.grid(row=2, column=0, sticky="e", padx=12, pady=12)
    ttk.Button(button_frame, text="取消", command=dialog.destroy).pack(
        side="right", padx=(8, 0)
    )
    ttk.Button(button_frame, text="开始安装", command=submit_custom_mod_list).pack(
        side="right"
    )

    dialog.grab_set()
    input_text.focus_set()


def install_mods_worker(mod_list=None):
    game_dir = Path(game_path)
    mods_dir = game_dir / "Mods"
    download_dir = APP_DIR / "Downloads"
    mods_to_install = predetermined if mod_list is None else mod_list

    failed_mods = []
    completed_mods = []
    partially_installed_mods = []
    skipped_files = []

    try:
        launcher.add_log("正在检查模组的最新版本。", level="INFO", module="模组")

        # 确保目录存在
        download_dir.mkdir(parents=True, exist_ok=True)
        mods_dir.mkdir(parents=True, exist_ok=True)

        for index, (model_name, model_data) in enumerate(mods_to_install.items(), 1):
            launcher.add_log(
                f"正在处理模组（{index}/{len(mods_to_install)}）：{model_name}",
                level="INFO",
                module="模组",
            )

            # 每个模组单独统计状态
            mod_failed = False
            mod_has_manual_files = False

            try:
                args = model_data["Args"]
                owner, repo, tags = args[0], args[1], None
                if len(args) == 3:
                    tags = args[2]

                # 获取模组文件列表
                model_info = request_with_proxy(get_release_files, owner, repo, tags)

                if not model_info:
                    launcher.add_log(
                        f"未找到可下载文件，已跳过模组：{model_name}",
                        level="WARNING",
                        module="下载",
                    )
                    failed_mods.append(model_name)
                    continue

                launcher.add_log(
                    f"已获取模组文件列表：{', '.join(file['file_name'] for file in model_info)}",
                    level="DEBUG",
                    module="下载",
                )

                for file in model_info:
                    file_name = file["file_name"]
                    file_size = format_file_size(file["file_size"])

                    launcher.add_log(
                        f"正在下载模组 {model_name}：{file_name}（{file_size}）",
                        level="INFO",
                        module="下载",
                    )

                    download_path = download_dir / file_name
                    suffix = file["file_suffix"].lower()
                    download_succeeded = False

                    try:
                        # 下载文件
                        def download_with_proxy(proxy, download_url, save_path):
                            return download_file(
                                proxy.rstrip("/") + "/" + download_url.lstrip("/"),
                                save_path,
                                progress_callback=set_download_title,
                            )

                        response = request_with_proxy(
                            download_with_proxy,
                            file["download_url"],
                            str(download_path),
                        )

                        if response is None or response is False:
                            raise RuntimeError("下载函数未返回有效结果")
                        download_succeeded = True
                        launcher.add_log(
                            f"模组 {model_name} 下载成功：{file_name}",
                            level="INFO",
                            module="下载",
                        )

                        # 自动安装支持的文件格式
                        if suffix in (".dll", ".modcomponent", ".json", ".txt", ".zip"):
                            # zipfile_install
                            if suffix == ".zip":
                                launcher.add_log(
                                    f"正在解压模组文件：{file_name}",
                                    level="INFO",
                                    module="解压",
                                )
                                success, zip_files = zipfile_install(
                                    str(download_path),
                                    str(mods_dir),
                                )

                                if success is True:
                                    launcher.add_log(
                                        f"模组压缩包解压成功：{file_name}",
                                        level="SUCCESS",
                                        module="解压",
                                    )
                                    for zip_file in zip_files:
                                        launcher.add_log(
                                            f"已解压文件：{zip_file}",
                                            level="DEBUG",
                                            module="解压",
                                        )
                                    launcher.add_log(
                                        f"模组文件安装成功：{file_name}",
                                        level="SUCCESS",
                                        module="安装",
                                    )
                                else:
                                    raise RuntimeError(
                                        f"压缩包安装失败：{file_name}（{zip_files}）"
                                    )

                            else:
                                result = move_file(
                                    str(download_path),
                                    str(mods_dir),
                                )

                                if result is True:
                                    launcher.add_log(
                                        f"模组文件安装成功：{file_name}",
                                        level="SUCCESS",
                                        module="安装",
                                    )
                                else:
                                    raise RuntimeError(f"文件移动失败：{result}")
                        else:
                            # 不支持自动安装的文件
                            skipped_files.append(str(download_path))
                            mod_has_manual_files = True

                            launcher.add_log(
                                f"文件格式不支持自动安装，请手动安装：{file_name}",
                                level="WARNING",
                                module="安装",
                            )

                    except Exception as e:
                        mod_failed = True
                        if not download_succeeded:
                            message = f"模组文件下载失败：{file_name}（{e}）"
                            module = "下载"
                        elif suffix == ".zip":
                            message = f"模组压缩包解压或安装失败：{file_name}（{e}）"
                            module = "解压"
                        else:
                            message = f"模组文件安装失败：{file_name}（{e}）"
                            module = "安装"
                        launcher.add_log(
                            message,
                            level="ERROR",
                            module=module,
                        )

                # 统计模组状态：完整成功、部分完成、失败
                if mod_failed:
                    failed_mods.append(model_name)
                elif mod_has_manual_files:
                    partially_installed_mods.append(model_name)
                else:
                    completed_mods.append(model_name)

            except Exception as e:
                failed_mods.append(model_name)

                launcher.add_log(
                    f"模组处理失败：{model_name}（{e}）",
                    level="ERROR",
                    module="模组",
                )

        # 打开需要手动安装的文件
        if skipped_files:
            launcher.add_log(
                f"有 {len(skipped_files)} 个文件需要手动安装。",
                level="WARNING",
                module="安装",
            )

            def show_manual_install_files():
                messagebox.showinfo(
                    "提示",
                    f"共有 {len(skipped_files)} 个文件需要手动安装，即将为你打开文件夹",
                )

                try:
                    os.startfile(str(download_dir))
                except Exception as e:
                    launcher.add_log(
                        f"无法打开下载目录：{e}",
                        level="WARNING",
                        module="文件",
                    )

                try:
                    subprocess.Popen(["explorer", "/select,", skipped_files[0]])
                except Exception as e:
                    launcher.add_log(
                        f"无法定位待安装文件：{e}",
                        level="WARNING",
                        module="文件",
                    )

            launcher.post_ui(show_manual_install_files)

        # 输出最终统计
        launcher.add_log(
            f"模组安装统计：共 {len(mods_to_install)} 个，完整安装 {len(completed_mods)} 个，"
            f"部分完成 {len(partially_installed_mods)} 个，失败 {len(failed_mods)} 个。",
            level="INFO",
            module="安装",
        )

        if failed_mods:
            launcher.add_log(
                f"以下模组安装失败：{', '.join(failed_mods)}。",
                level="ERROR",
                module="安装",
            )

            launcher.add_log(
                "请检查安装失败的模组，否则游戏内容可能不完整。",
                level="WARNING",
                module="安装",
            )

        if completed_mods:
            launcher.add_log(
                f"模组安装成功：{', '.join(completed_mods)}。",
                level="SUCCESS",
                module="安装",
            )

        if partially_installed_mods:
            launcher.add_log(
                f"以下模组部分完成，仍需手动安装文件：{', '.join(partially_installed_mods)}。",
                level="WARNING",
                module="安装",
            )

        launcher.add_log(
            "模组安装任务已完成，请启动游戏确认安装情况。",
            level=(
                "SUCCESS"
                if not failed_mods and not partially_installed_mods
                else "WARNING"
            ),
            module="安装",
        )

    except Exception as e:
        launcher.add_log(
            f"模组安装任务失败：{e}",
            level="ERROR",
            module="安装",
        )

    finally:

        def finish_install_ui():
            reset_download_title()
            install_mods._running = False
            valid_game = bool(game_path and (Path(game_path) / "tld.exe").is_file())
            can_install = (
                valid_game
                and loader_ready
                and (allow_installation or (APP_DIR / "offline_bags").is_dir())
            )
            install_button.config(state="normal" if can_install else "disabled")

        launcher.post_ui(finish_install_ui)


def install_localization(): ...


def install_melonLoader(target_game_path=None):
    """在后台线程下载并安装 MelonLoader，避免阻塞 Tkinter 主线程。"""
    if getattr(install_melonLoader, "_running", False):
        launcher.add_log(
            "MelonLoader 安装任务正在进行，请勿重复启动。",
            level="WARNING",
            module="加载器",
        )
        return

    target_game_path = target_game_path or game_path
    if not target_game_path or not (Path(target_game_path) / "tld.exe").is_file():
        launcher.add_log(
            "游戏目录无效，无法安装 MelonLoader。",
            level="ERROR",
            module="路径",
        )
        return

    install_melonLoader._running = True
    install_button.config(state="disabled")
    launcher.add_log("正在后台安装 MelonLoader。", level="INFO", module="加载器")

    def worker():
        success = False
        try:
            success = _install_melonloader_worker(target_game_path)
        except Exception as exc:
            launcher.add_log(
                f"MelonLoader 安装失败：{exc}",
                level="ERROR",
                module="加载器",
            )
        finally:

            def finish():
                reset_download_title()
                install_melonLoader._running = False
                if os.path.normcase(os.path.abspath(game_path)) == os.path.normcase(
                    os.path.abspath(target_game_path)
                ):
                    globals()["loader_ready"] = success
                    if success:
                        launcher.add_log(
                            "MelonLoader 已安装，可以继续安装模组。",
                            level="SUCCESS",
                            module="加载器",
                        )
                        launcher.add_log(
                            "启动游戏时，如果没有同步显示另一个黑色窗口，请将游戏目录的 "
                            "version.dll 改名为 winhttp.dll，否则模组可能无法正常加载",
                            level="WARNING",
                            module="提示",
                        )
                        messagebox.showinfo(
                            "MelonLoader 安装完成",
                            "MelonLoader 已安装完成。\n\n"
                            "启动游戏时，如果没有同步显示另一个黑色窗口，请将游戏目录的 "
                            "version.dll 改名为 winhttp.dll，否则模组可能无法正常加载",
                        )
                        load_predetermined_config()
                    else:
                        allow_installation_local = False
                        globals()["allow_installation"] = allow_installation_local
                        install_button.config(state="disabled")
                        launcher.add_log(
                            "MelonLoader 安装失败，模组安装功能已禁用。",
                            level="ERROR",
                            module="加载器",
                        )
                else:
                    launcher.add_log(
                        "游戏路径已变更，本次 MelonLoader 安装结果未应用到新路径。",
                        level="WARNING",
                        module="路径",
                    )

            launcher.post_ui(finish)

    try:
        threading.Thread(
            target=worker, name="MelonLoaderInstaller", daemon=True
        ).start()
    except RuntimeError as exc:
        install_melonLoader._running = False
        launcher.add_log(
            f"无法启动 MelonLoader 安装任务：{exc}",
            level="ERROR",
            module="加载器",
        )


def _extract_zip_safely(zip_path, target_path):
    target_root = Path(target_path).resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        entries = []
        for info in zf.infolist():
            member_name = info.filename.replace("\\", "/")
            member_path = PurePosixPath(member_name)
            if (
                member_path.is_absolute()
                or PureWindowsPath(member_name).drive
                or ".." in member_path.parts
            ):
                raise ValueError(f"压缩包包含不安全的路径：{info.filename}")
            if not member_path.parts:
                continue

            destination = target_root.joinpath(*member_path.parts).resolve()
            try:
                is_inside_target = os.path.commonpath(
                    (str(target_root), str(destination))
                ) == str(target_root)
            except ValueError:
                is_inside_target = False
            if not is_inside_target:
                raise ValueError(f"压缩包路径超出游戏目录：{info.filename}")
            entries.append((info, destination))

        for info, destination in entries:
            if info.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as source, destination.open("wb") as target:
                shutil.copyfileobj(source, target)


def _install_melonloader_worker(target_game_path):
    """后台执行 MelonLoader 下载、解压和安装结果验证。"""
    melonloader_info = request_with_proxy(
        get_release_files, "LavaGang", "MelonLoader", "v0.7.2"
    )
    if not melonloader_info:
        raise RuntimeError("获取 MelonLoader 下载地址失败")

    target_file = next(
        (
            item
            for item in melonloader_info
            if item["file_name"] == "MelonLoader.x64.zip"
        ),
        None,
    )
    if target_file is None:
        raise RuntimeError("Release 中没有找到 MelonLoader.x64.zip")

    launcher.add_log(
        f"已获取 MelonLoader 下载信息：{target_file['file_name']}（{format_file_size(target_file['file_size'])}）",
        level="DEBUG",
        module="下载",
    )

    def download_with_proxy(proxy, download_url, save_path):
        return download_file(
            proxy.rstrip("/") + "/" + download_url.lstrip("/"),
            save_path,
            progress_callback=set_download_title,
        )

    download_path = APP_DIR / "Downloads" / "MelonLoader.x64.zip"
    response = request_with_proxy(
        download_with_proxy,
        target_file["download_url"],
        str(download_path),
    )
    if not response or not os.path.isfile(response):
        raise RuntimeError("MelonLoader 下载文件不存在")

    launcher.add_log(
        "MelonLoader 安装包下载成功。",
        level="SUCCESS",
        module="下载",
    )

    launcher.add_log(
        f"正在将 MelonLoader 安装包解压到游戏目录：{target_game_path}",
        level="INFO",
        module="解压",
    )
    try:
        _extract_zip_safely(response, target_game_path)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        launcher.add_log(
            f"MelonLoader 安装包解压失败：{exc}",
            level="ERROR",
            module="解压",
        )
        raise

    if os.path.isdir(os.path.join(target_game_path, "MelonLoader")) and os.path.isfile(
        os.path.join(target_game_path, "version.dll")
    ):
        launcher.add_log(
            "MelonLoader 解压并安装成功。",
            level="SUCCESS",
            module="加载器",
        )
        return True

    raise RuntimeError("解压后未检测到 MelonLoader 文件夹和 version.dll")


# ======================================================
# 程序入口
# ======================================================

GITHUB_PROXYS = [
    "https://gh-proxy.org/",
    "https://gh-proxy.com/",
    "https://v4.gh-proxy.org/",
    "https://cdn.gh-proxy.org/",
    "https://eo.gh-proxy.cn/github/",
]

if __name__ == "__main__":
    # 全局状态
    allow_installation = False
    loader_ready = False
    predetermined = None

    # 创建窗口
    launcher = GameLauncher()
    base_window_title = "TLD模组安装程序"

    def set_download_title(progress_text):
        def update_title():
            try:
                launcher.root.title(f"{progress_text} | {base_window_title}")
            except tk.TclError:
                pass

        launcher.post_ui(update_title)

    def reset_download_title():
        def update_title():
            try:
                launcher.root.title(base_window_title)
            except tk.TclError:
                pass

        launcher.post_ui(update_title)

    # 注册底部按钮及悬停说明

    launcher.add_button("游戏目录", open_folder, tooltip="打开当前游戏安装目录")
    launcher.add_button(
        "排查错误",
        check_errors,
        tooltip="读取 MelonLoader 日志，并复制供 AI 分析的诊断内容",
    )
    tool_button = launcher.add_button("工具列表", launcher.toggle_tool_panel)
    install_button = launcher.add_button(
        "开始安装",
        install_mods,
        tooltip="安装指定清单里的模组；若清单不可用，将使用 offline_bags 安装",
    )
    install_button.config(state="disabled")

    def open_archiving():
        launcher.toggle_tool_panel()
        path = os.path.expanduser("~/AppData/Local/Hinterland")
        if not os.path.isdir(path):
            launcher.add_log(
                f"未找到存档目录：{path}",
                level="WARNING",
                module="存档",
            )
            return
        try:
            os.startfile(path)
        except OSError as exc:
            launcher.add_log(
                f"打开存档目录失败：{exc}",
                level="ERROR",
                module="存档",
            )

    launcher.add_tool("打开存档", open_archiving, tooltip="打开游戏存档目录")

    def update_i10ns():
        launcher.toggle_tool_panel()
        threading.Thread(
            target=_update_i10ns_worker, daemon=True, name="i10n-update"
        ).start()

    def _update_i10ns_worker():
        files = [
            Path(game_path) / "Mods" / "ModComponentTranslations.json",
            Path(game_path) / "Mods" / "ModSettingsChineseLocalization.json",
        ]

        # 检查文件是否存在
        missing = [file for file in files if not file.is_file()]
        if missing:
            for file in missing:
                launcher.add_log(
                    f"汉化文件缺失，无法更新：{file.name}",
                    level="ERROR",
                    module="汉化",
                )
            return

        try:
            # 读取所有 JSON 文件
            data = {}
            for file in files:
                with file.open("r", encoding="utf-8") as f:
                    data[file] = json.load(f)

            queue = list(
                dict.fromkeys(
                    key
                    for file_data in data.values()
                    for key, value in file_data.items()
                    if isinstance(value, str) and not value.strip()
                )
            )

            if not queue:
                launcher.add_log(
                    "汉化文件内容完整，无需更新。", level="INFO", module="汉化"
                )
                return

            # 批量翻译
            results = edge(queue)

            if not results or len(results) != len(queue):
                launcher.add_log(
                    "翻译请求失败或返回结果不完整，未更新汉化文件。",
                    level="ERROR",
                    module="汉化",
                )
                return

            # 建立翻译映射
            translations = dict(zip(queue, results))

            # 更新并写入文件
            for file, file_data in data.items():
                updated = False

                for key, value in file_data.items():
                    if isinstance(value, str) and not value.strip():
                        translation = translations.get(key)

                        if translation:
                            file_data[key] = translation
                            print("已汉化", key, translation)
                            updated = True

                if updated:
                    temp_path = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            mode="w",
                            encoding="utf-8",
                            dir=file.parent,
                            prefix=f".{file.name}.",
                            suffix=".tmp",
                            delete=False,
                        ) as temp_file:
                            temp_path = Path(temp_file.name)
                            json.dump(
                                file_data,
                                temp_file,
                                ensure_ascii=False,
                                indent=4,
                            )
                            temp_file.flush()
                            os.fsync(temp_file.fileno())
                        os.replace(temp_path, file)
                    finally:
                        if temp_path and temp_path.exists():
                            temp_path.unlink()

            launcher.add_log(
                f"汉化更新成功，共处理 {len(translations)} 个词条。",
                level="SUCCESS",
                module="汉化",
            )
        except Exception as e:
            launcher.add_log(f"汉化更新失败：{e}", level="ERROR", module="汉化")

    launcher.add_tool(
        "检查汉化",
        update_i10ns,
        tooltip="检查汉化模组提供的配置文件，未汉化内容将使用EdgeAPI进行机翻.",
    )

    launcher.add_tool(
        "自定义安装",
        custom_install_mods,
        tooltip="粘贴自定义清单并安装",
    )

    """ launcher.add_tool(
        "关于作者",
        lambda: messagebox.showinfo("作者：Mnaisuka", f"当前版本：{CURRENT_VERSION}"),
    ) """

    def load_predetermined_config():
        """读取在线模组清单；清单不可用时仍允许已具备前置条件的离线安装."""
        global allow_installation, predetermined
        allow_installation = False
        try:
            with open(APP_DIR / "Predetermined.json", "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if not isinstance(loaded, dict):
                raise ValueError("Predetermined.json 顶层必须是 JSON 对象")
            predetermined = loaded
            if predetermined:
                for i, model_name in enumerate(predetermined, 1):
                    launcher.add_log(
                        f"已加载在线模组清单项目（{i}/{len(predetermined)}）：{model_name}",
                        level="DEBUG",
                        module="配置",
                    )
                allow_installation = True
                launcher.add_log(
                    f"在线模组清单加载成功，共 {len(predetermined)} 个模组。",
                    level="SUCCESS",
                    module="配置",
                )
            else:
                launcher.add_log(
                    "在线模组清单为空，没有可安装的模组。",
                    level="WARNING",
                    module="配置",
                )
        except Exception as exc:
            predetermined = {}
            if isinstance(exc, FileNotFoundError):
                launcher.add_log(
                    f"未检索到清单文件，在线安装将不可用",
                    level="INFO",
                    module="提示",
                )
            else:
                launcher.add_log(
                    f"模组清单加载失败，在线安装将不可用：{exc}",
                    level="WARNING",
                    module="配置",
                )

        # 清单有效可在线安装；清单无效时，只要游戏路径和 MelonLoader 正常，仍可离线安装。
        valid_game = bool(game_path and (Path(game_path) / "tld.exe").is_file())
        offline_available = (APP_DIR / "offline_bags").is_dir()
        can_install = (
            valid_game and loader_ready and (allow_installation or offline_available)
        )
        install_button.config(state="normal" if can_install else "disabled")

    launcher.add_log("正在检测游戏安装目录。", level="INFO", module="启动")

    def check_melonloader_installed(select_path):
        global allow_installation, loader_ready, predetermined, game_path
        game_path = (
            os.path.abspath(os.path.expanduser(str(select_path))) if select_path else ""
        )
        allow_installation = False
        loader_ready = False
        install_button.config(state="disabled")

        if not game_path or not os.path.isfile(os.path.join(game_path, "tld.exe")):
            launcher.add_log(
                "选择的路径似乎不是游戏根目录，请确认路径是否正确。",
                level="ERROR",
                module="路径",
            )
            return

        launcher.add_log(f"已确认游戏目录：{game_path}", level="INFO", module="路径")
        if os.path.isdir(os.path.join(game_path, "MelonLoader")) and (
            os.path.isfile(os.path.join(game_path, "version.dll"))
            or os.path.isfile(os.path.join(game_path, "winhttp.dll"))
        ):
            loader_ready = True
            launcher.add_log(
                f"已检测到 MelonLoader：{game_path}\\MelonLoader",
                level="SUCCESS",
                module="加载器",
            )
            load_predetermined_config()
        else:
            is_installed = messagebox.askyesno(
                "提示",
                "未检测到 MelonLoader(模组加载器) 的安装，需要安装吗？\n\n"
                "是：开始安装\n"
                "否：取消安装",
            )
            if not is_installed:
                launcher.add_log(
                    "未安装 MelonLoader，模组安装功能将保持禁用。参考教程：\n"
                    "https://www.bilibili.com/video/BV1aVpo6gE2j",
                    level="WARNING",
                    module="加载器",
                )
            else:
                install_melonLoader(game_path)

    # 优先使用上次保存的路径；无效时再尝试 Steam 注册表检测。
    game_path = launcher.load_saved_game_path()
    if game_path:
        launcher.add_log(
            f"已从配置文件读取上次使用的游戏目录：{game_path}",
            level="SUCCESS",
            module="配置",
        )
    else:
        game_path = get_game_path("The Long Dark")
    if game_path:
        game_path = os.path.normpath(os.path.abspath(game_path))
        launcher.set_game_path(game_path)
        check_melonloader_installed(game_path)
    else:
        launcher.add_log(
            "未能自动检测游戏目录，请手动选择。",
            level="WARNING",
            module="路径",
        )
    launcher.event_select_game_path = check_melonloader_installed

    # 当前版本号
    CURRENT_VERSION = "R2026-12-16-Alpha"
    # 检查更新
    threading.Thread(target=check_update, daemon=True).start()
    # 启动程序
    launcher.run()  # pyinstaller -F -w --clean --name TLD模组工具箱V1.0 main.py
