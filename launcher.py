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
        log_path = os.path.join(current_dir, "launcher_error.log")
        with open(log_path, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - Error: {str(e)}\n")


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
        log_path = os.path.join(Path(__file__).parent, "launcher_error.log")
        with open(log_path, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - Error: {str(e)}\n")
        start_desktop_app()


def run_simple():
    start_desktop_app()


def main():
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
