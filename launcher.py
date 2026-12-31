# -*- coding: utf-8 -*-
# 本文件为本仓库新增，不属于上游项目 HivisionIDPhotos。
# 许可遵循 Apache-2.0（见 LICENSE 与 NOTICE）。

"""
HivisionIDPhotos 启动器
"""

import os
import sys
import subprocess
import time
import threading
from pathlib import Path

os.environ["QT_LOGGING_RULES"] = "qt.qpa.fonts=false"

# 打包成"无控制台"exe 后 sys.stdout/stderr 可能是 None，代码里任何 print 都会炸。
# 兜一层空设备，保证日志语句在任何启动方式下都安全。
for _name in ("stdout", "stderr"):
    if getattr(sys, _name, None) is None:
        try:
            setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))
        except Exception:
            pass

# PyInstaller 打包后 sys.frozen 为真。此时 sys.executable 就是这个 exe 自己，
# 原来的启动方式（用 sys.executable 去跑 desktop_app_fast.py）会变成"用 exe 跑 exe"，
# 无限自启而不进应用 —— 旧版打包出来的 exe 打不开就是这个原因。
IS_FROZEN = bool(getattr(sys, "frozen", False))

# 子进程标记：打包版由父进程（带闪屏）用自身 exe 带这个环境变量再拉一次自己，
# 子进程读到它就跳过闪屏、直接在主线程里起服务和窗口。
CHILD_ENV = "HIVISION_APP_CHILD"


def app_root():
    """应用资源（weights / assets / demo 数据）所在目录。

    源码运行 = 本文件所在目录；打包运行 = PyInstaller 解出来的 _MEIPASS 目录，
    数据文件跟着进 _internal，用户想加权重就往 _internal/hivision/creator/weights 里放。
    """
    if IS_FROZEN:
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


def log_dir():
    """写日志的目录。打包时不能往 _MEIPASS 里写（临时目录，关掉就没了），落在 exe 旁边。"""
    if IS_FROZEN:
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def write_launcher_error(message):
    try:
        path = os.path.join(log_dir(), "launcher_error.log")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - {message}\n")
    except Exception:
        pass

try:
    from PyQt5.QtWidgets import QApplication, QSplashScreen
    from PyQt5.QtGui import QPixmap, QFont, QPainter, QColor
    from PyQt5.QtCore import Qt, QTimer
    PYQT5_AVAILABLE = True
except ImportError:
    PYQT5_AVAILABLE = False


class AnimatedSplashScreen(QSplashScreen):
    FRAME_COUNT = 36
    SPEED_DEG_PER_SEC = 300

    def __init__(self, pixmap):
        super().__init__(pixmap)
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.FramelessWindowHint)

        # 静态内容（背景 + 文字）只渲染一次，逐帧只是贴图
        base = pixmap.copy()
        painter = QPainter(base)
        painter.setRenderHint(QPainter.Antialiasing)
        self._draw_labels(painter, base)
        painter.end()
        self.setPixmap(base)

        self._frames = self._render_spinner_frames()
        self._current_index = -1
        self._start_time = time.time()

    def _draw_labels(self, painter, pixmap):
        painter.setPen(QColor(255, 255, 255))
        font = QFont("Microsoft YaHei", 12)
        painter.setFont(font)
        painter.drawText(
            pixmap.rect(), Qt.AlignCenter | Qt.AlignBottom, "正在启动证件照制作工具"
        )

        small_font = QFont("Microsoft YaHei", 9)
        painter.setFont(small_font)
        painter.setPen(QColor(180, 180, 180))
        version_text = "HivisionIDPhotos v1.3.1"
        painter.drawText(
            pixmap.rect().adjusted(0, 0, -20, -20),
            Qt.AlignRight | Qt.AlignBottom,
            version_text,
        )

    def _render_spinner_frames(self):
        box = 88
        radius = 35
        frames = []
        for i in range(self.FRAME_COUNT):
            frame = QPixmap(box, box)
            frame.fill(Qt.transparent)
            painter = QPainter(frame)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(box / 2, box / 2)
            painter.rotate(i * 360 / self.FRAME_COUNT)
            for k in range(12):
                painter.save()
                painter.rotate(k * 30)
                if k == 0:
                    painter.setPen(QColor(100, 180, 255))
                    painter.setBrush(QColor(100, 180, 255))
                    painter.drawRect(-2, -radius, 4, 15)
                else:
                    alpha = int(255 * (1 - k / 12))
                    painter.setPen(QColor(100, 180, 255, alpha))
                    painter.setBrush(QColor(100, 180, 255, alpha))
                    painter.drawRect(-1, -radius, 2, 10)
                painter.restore()
            painter.end()
            frames.append(frame)
        return frames

    def drawContents(self, painter: QPainter):
        elapsed = time.time() - self._start_time
        index = int(elapsed * self.SPEED_DEG_PER_SEC / (360 / self.FRAME_COUNT)) % self.FRAME_COUNT
        self._current_index = index
        frame = self._frames[index]
        x = self.width() // 2 - frame.width() // 2
        y = self.height() // 2 + 20 - frame.height() // 2
        painter.drawPixmap(x, y, frame)

    def tick(self):
        # 时间驱动的帧索引，只有帧变化时才调度重绘（update 会自动合并，不阻塞）
        elapsed = time.time() - self._start_time
        index = int(elapsed * self.SPEED_DEG_PER_SEC / (360 / self.FRAME_COUNT)) % self.FRAME_COUNT
        if index != self._current_index:
            self.update()


def create_default_pixmap(width=600, height=400):
    from PyQt5.QtGui import QPixmap, QPainter, QLinearGradient, QColor, QFont

    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    gradient = QLinearGradient(0, 0, width, height)
    gradient.setColorAt(0, QColor(30, 30, 40))
    gradient.setColorAt(1, QColor(50, 50, 70))
    painter.fillRect(pixmap.rect(), gradient)

    painter.setPen(QColor(100, 180, 255, 100))
    painter.drawLine(50, height // 2 - 50, width - 50, height // 2 - 50)
    painter.drawLine(50, height // 2 + 50, width - 50, height // 2 + 50)

    painter.setPen(QColor(255, 255, 255))
    font = QFont("Microsoft YaHei", 28, QFont.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "HivisionIDPhotos")

    small_font = QFont("Microsoft YaHei", 12)
    painter.setFont(small_font)
    painter.setPen(QColor(180, 180, 180))
    painter.drawText(
        pixmap.rect().adjusted(0, 60, 0, 0), Qt.AlignCenter, "智能证件照制作工具"
    )

    painter.end()
    return pixmap


def start_desktop_app():
    global app_process, spawn_started
    # 应用进程只起一次：main() 里先拉起，闪屏失败时的兜底路径再调到这里也不能重复起。
    # 用进入函数就立刻置位的标记判断，不能等 Popen 赋值后再看，那样两条线程会同时通过。
    if spawn_started:
        return
    spawn_started = True
    current_dir = Path(__file__).parent.absolute()

    if IS_FROZEN:
        # 打包版：用自身 exe 再拉一个子进程当应用本体（带标记环境变量，
        # 子进程在 main() 里会直接进 run_frozen_app，不再显示闪屏）。
        current_dir = Path(log_dir())
        try:
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env[CHILD_ENV] = "1"
            kwargs = {
                "cwd": str(current_dir),
                "env": env,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "stdin": subprocess.DEVNULL,
            }
            if sys.platform == "win32":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            else:
                kwargs["start_new_session"] = True
            app_process = subprocess.Popen([sys.executable], **kwargs)
        except Exception as e:
            write_launcher_error(f"打包版启动子进程失败: {e}")
        return

    search_paths = [
        current_dir,
        current_dir.parent,
        current_dir.parent.parent,
        current_dir.parent.parent.parent
    ]

    script_path = None
    for path in search_paths:
        temp_path = path / "desktop_app_fast.py"
        if temp_path.exists():
            script_path = temp_path
            current_dir = path
            break

    if not script_path:
        return

    try:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        python_exe = sys.executable

        if sys.platform == "win32":
            pythonw_exe = python_exe.replace("python.exe", "pythonw.exe")

            if os.path.exists(pythonw_exe):
                app_process = subprocess.Popen(
                    [pythonw_exe, str(script_path)],
                    cwd=str(current_dir),
                    env=env,
                    shell=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL
                )
            else:
                app_process = subprocess.Popen(
                    [python_exe, str(script_path)],
                    cwd=str(current_dir),
                    env=env,
                    shell=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
        else:
            app_process = subprocess.Popen(
                [python_exe, str(script_path)],
                cwd=str(current_dir),
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
    except Exception as e:
        write_launcher_error(f"Error: {e}")


# 打包版的应用本体：直接 import 桌面应用并跑它的主流程，等价于源码运行时
# 用 pythonw 执行 desktop_app_fast.py。必须在主线程调用（pywebview 的窗口要求）。
def run_frozen_app():
    try:
        import desktop_app_fast

        desktop_app_fast.run_app()
    except Exception as e:
        write_launcher_error(f"打包版应用退出: {e}")
        raise


# 桌面窗口的完整标题，闪屏靠它判断"有东西可切过去了"。
# 用全名而不是 "HivisionIDPhotos"：双击 .py 起的那个控制台窗口标题里也带这个字样，
# 只匹配前半段会在应用还没起来时就把闪屏关掉。
WINDOW_TITLE = "HivisionIDPhotos - 证件照制作"

# 由 start_desktop_app 赋值，闪屏靠它判断应用进程是不是已经退了（启动失败时别锁住用户）
app_process = None
spawn_started = False


def check_window_exists():
    try:
        import ctypes
        user32 = ctypes.windll.user32
        found = [False]

        def callback(hwnd, extra):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buffer, length + 1)
                    if WINDOW_TITLE in buffer.value:
                        found[0] = True
                        return False
            return True

        user32.EnumWindows(
            ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(callback),
            None
        )
        return found[0]
    except Exception:
        return False


def run_with_pyqt5():
    try:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)

        pixmap = create_default_pixmap()
        splash = AnimatedSplashScreen(pixmap)
        splash.show()

        # 就绪探测放到后台线程，避免网络/窗口枚举阻塞动画主线程导致卡顿
        ready_event = threading.Event()

        def watch_ready():
            # 只等桌面窗口出现：EnumWindows 一轮一毫秒级。以前这里还并行探测 7860-7870
            # 每个端口，而这台机器对没监听的本地端口发一次连接要 0.2 秒左右，一轮 11 个
            # 端口就是两秒多，闪屏因此比应用真正就绪晚关掉两秒。
            deadline = time.time() + 45
            while time.time() < deadline:
                if check_window_exists():
                    break
                if app_process is not None and app_process.poll() is not None:
                    break  # 应用进程已经退出（多半是启动失败），别把用户锁在动画上
                time.sleep(0.15)
            ready_event.set()

        threading.Thread(target=watch_ready, daemon=True).start()

        app_started = False
        minimum_show_time = time.time() + 1.2

        def update_animation():
            nonlocal app_started

            if app_started:
                return

            splash.tick()

            if time.time() >= minimum_show_time and ready_event.is_set():
                app_started = True
                timer.stop()
                splash.close()
                QTimer.singleShot(200, app.quit)

        timer = QTimer()
        timer.timeout.connect(update_animation)
        timer.start(16)

        sys.exit(app.exec_())
    except Exception as e:
        write_launcher_error(f"闪屏异常，退回无闪屏启动: {e}")
        start_desktop_app()


def run_simple():
    start_desktop_app()


def run_selftest():
    """自检模式：`HivisionIDPhotos.exe --selftest`。

    不弹窗、不联网，按顺序检查「包内数据齐不齐 → 界面建不建得起来 → 能不能真出一张片」，
    结果写到 exe 同目录的 selftest.log。换电脑、改版、打包后跑一次，几分钟内就能确认
    权重 / 尺寸表 / 字体 / 编码链路是否都在，不用手工点界面。
    """
    out_dir = log_dir()
    log_path = os.path.join(out_dir, "selftest.log")
    lines = []

    def log(*a):
        s = " ".join(str(x) for x in a)
        lines.append(s)
        try:
            print(s)
        except Exception:
            pass

    def flush():
        try:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except Exception:
            pass

    try:
        import numpy as np
        from PIL import Image

        sys.path.insert(0, app_root())
        root = app_root()
        log("== HivisionIDPhotos 自检 ==")
        log("打包状态 =", "PyInstaller" if IS_FROZEN else "源码", "| 解释器 =", sys.version.split()[0])
        log("资源目录 =", root)

        # 1) 包内数据
        weights = os.path.join(root, "hivision", "creator", "weights")
        onnx = [f for f in os.listdir(weights) if f.endswith((".onnx", ".mnn"))] if os.path.isdir(weights) else []
        rf = os.path.join(root, "hivision", "creator", "retinaface", "weights", "retinaface-resnet50.onnx")
        imgs = os.path.join(root, "demo", "images")
        jpgs = [f for f in os.listdir(imgs) if f.endswith((".jpg", ".png"))] if os.path.isdir(imgs) else []
        fonts = os.path.join(root, "hivision", "plugin", "font")
        ttfs = [f for f in os.listdir(fonts) if f.endswith(".ttf")] if os.path.isdir(fonts) else []
        tpl = os.path.join(root, "hivision", "plugin", "template", "assets")
        # 尺寸表在 demo/assets 下（demo/config.py 另会读根级 assets 作兜底）
        csv_dirs = [os.path.join(root, "demo", "assets"), os.path.join(root, "assets")]
        csvs = []
        for d in csv_dirs:
            if os.path.isdir(d):
                csvs += [os.path.relpath(os.path.join(d, f), root)
                         for f in os.listdir(d) if f.endswith(".csv")]
        log(f"抠图权重 {len(onnx)} 个 = {onnx} | retinaface={'有' if os.path.exists(rf) else '缺'}")
        log(f"尺寸表 {len(csvs)} 个 = {csvs} | 示例图 {len(jpgs)} 个 | 字体 {len(ttfs)} 个 | "
            f"模板目录={'有' if os.path.isdir(tpl) else '缺'}")
        log("打印校色配置 =", "有" if os.path.exists(os.path.join(root, "demo", "print_color.json")) else "无（默认不校色）")

        # 2) 界面构建
        t0 = time.time()
        from demo.processor import IDPhotoProcessor
        from demo.ui import create_ui
        from hivision.creator.choose_handler import HUMAN_MATTING_MODELS

        log(f"import 耗时 {time.time() - t0:.2f}s")
        t0 = time.time()
        models = [m for m in HUMAN_MATTING_MODELS if m in [os.path.splitext(f)[0] for f in onnx]]
        faces = ["face++ (联网Online API)", "mtcnn"] + (["retinaface-resnet50"] if os.path.exists(rf) else [])
        processor = IDPhotoProcessor()
        demo_ui = create_ui(processor, root, models, faces, ["zh", "en", "ko", "ja"])
        log(f"create_ui 耗时 {time.time() - t0:.2f}s | 可选抠图模型 {models} | 人脸检测 {faces}")

        # 3) 真出一张片：照"生成"按钮的入参表喂默认值，图片位塞实拍图
        try:
            import gradio as gr

            target = None
            for key in list(getattr(demo_ui, "fns", {}) or {}):
                ev = demo_ui.fns[key]
                ins, outs = list(ev.inputs), list(ev.outputs)
                if len(outs) >= 6 and len(ins) >= 20:
                    target = ev
                    break
            if target is None:
                log("未定位到「生成」事件，跳过出片检查")
            else:
                src = os.path.join(imgs, "test.jpg")
                if not os.path.exists(src):
                    cand = [f for f in jpgs if f.lower().endswith(".jpg")]
                    src = os.path.join(imgs, cand[0]) if cand else None
                img = np.array(Image.open(src).convert("RGB")) if src else None
                vals = []
                for comp in target.inputs:
                    if isinstance(comp, gr.Image):
                        vals.append(img)
                    else:
                        vals.append(getattr(comp, "value", None))
                t0 = time.time()
                res = target.fn(*vals)
                log(f"出片耗时 {time.time() - t0:.2f}s，返回 {len(res)} 项")

                # 落盘明细在返回的 output_paths 里，形如 {"standard": {"path": ...}}，
                # 递归找 path / name 键，逐个核对"后缀 = 真实编码"。
                found = []

                def walk(node):
                    if isinstance(node, dict):
                        for k, v in node.items():
                            if k in ("path", "name") and isinstance(v, str):
                                found.append(v)
                            else:
                                walk(v)
                    elif isinstance(node, (list, tuple)):
                        for v in node:
                            walk(v)
                    elif isinstance(node, str) and node.lower().endswith(
                        (".png", ".jpg", ".jpeg")
                    ):
                        # 生成函数的返回值里标准照 / 高清照 / 排版照是直接的文件路径字符串
                        if os.path.exists(node):
                            found.append(node)

                walk(res)
                for p in found:
                    if not os.path.exists(p):
                        log(f"  {os.path.basename(p)} -> 文件不存在 ✗")
                        continue
                    head = open(p, "rb").read(4)
                    kind = "JPEG" if head[:2] == b"\xff\xd8" else ("PNG" if head[:4] == b"\x89PNG" else "?")
                    im = Image.open(p)
                    ext = os.path.splitext(p)[1].lower()
                    want = "JPEG" if ext in (".jpg", ".jpeg") else "PNG"
                    log(f"  {os.path.basename(p)}  {im.width}x{im.height}  内容={kind}  "
                        f"后缀应有={want}  {'✓' if kind == want else '✗'}  {os.path.getsize(p) // 1024}KB")
                n_img = sum(1 for i in res if isinstance(i, np.ndarray) and getattr(i, "ndim", 0) == 3)
                log(f"图像数组 {n_img} 个，落盘文件 {len(found)} 个 -> "
                    f"{'出片检查通过' if n_img and found else '出片检查未见图像/文件'}")
        except Exception as e:
            log(f"出片检查异常: {type(e).__name__}: {e}")

        log("DONE")
    except Exception as e:
        log(f"自检失败: {type(e).__name__}: {e}")
    finally:
        flush()
    return 0


def main():
    if "--selftest" in sys.argv[1:]:
        sys.exit(run_selftest())

    # 打包版的子进程（由本 exe 自己带 HIVISION_APP_CHILD=1 拉起）：不再显示闪屏，
    # 直接在当前进程的主线程里起 Gradio 服务和桌面窗口。
    if IS_FROZEN and os.environ.get(CHILD_ENV) == "1":
        run_frozen_app()
        return

    # 第一件事就是把桌面应用拉起来。闪屏本身要建 QApplication、画 36 帧转圈图，
    # 这些和应用启动没有先后关系，串行做就是白等；放在子线程里两边并行，
    # 用户看到窗口的时间就是两条路里慢的那条，而不是两条加起来。
    threading.Thread(target=start_desktop_app, daemon=True).start()

    if PYQT5_AVAILABLE:
        try:
            run_with_pyqt5()
        except Exception as e:
            print(f"PyQt5 启动失败: {e}")
            run_simple()
    else:
        run_simple()


def hide_console():
    """双击走 python.exe（控制台版）时把黑窗口藏掉。

    以前这里改成重新用 pythonw.exe 起一遍自己，等于解释器和 PyQt5 各加载两次，
    白花一两秒。藏窗口是一行 Win32 调用，进程还是同一个。
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


if __name__ == "__main__":
    hide_console()
    main()
