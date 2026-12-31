# -*- coding: utf-8 -*-
# 本文件为本仓库新增，不属于上游项目 HivisionIDPhotos。许可遵循 Apache-2.0。
"""免环境 exe 的 PyInstaller 配置（onedir）。

打包对象是 launcher.py：PyInstaller 会把 demo / hivision 的 .py 编进 exe，
但 csv / onnx / ttf / png / json 这类数据文件不会自动带上，必须显式列出，
所以这里按目录收集"非代码文件"，运行时代码用 sys._MEIPASS 定位它们。
"""
import os
from fnmatch import fnmatch

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

PRJ = os.environ.get("HIVISION_PRJ", r"D:\HivisionIDPhotos 3.3")

# 不进包的目录（体积大或运行时用不到）
SKIP_DIRS = {
    ".git", "__pycache__", ".idea", ".vscode", "node_modules",
    "build", "dist", "docs", ".github", "test", "scripts",
    "模拟打印", "整合包构建", "归档_已移除功能",
}
# 需要把非代码文件带进包的目录（权重、字体、尺寸表、图标、配置）
DATA_DIRS = ("demo", "assets", "hivision", "print_support")
# 根级需要带的文件
ROOT_FILES = ("LICENSE", "NOTICE", "README.md", "CHANGELOG.md", "requirements-app.txt")
# 明确排除的数据文件类型/名字
SKIP_EXT = (".py", ".pyc", ".pyo", ".zip", ".bundle", ".pdf", ".log", ".ps1", ".spec", ".7z", ".rar")

datas = []
hidden = []
binaries = []


def keep_file(name):
    if name.lower().endswith(SKIP_EXT):
        return False
    if name.endswith(".gitkeep"):
        return False
    return True


for sub in DATA_DIRS:
    base = os.path.join(PRJ, sub)
    if not os.path.isdir(base):
        continue
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if not keep_file(f):
                continue
            src = os.path.join(root, f)
            dst = os.path.relpath(os.path.dirname(src), PRJ).replace("\\", "/")
            datas.append((src, dst or "."))

for f in ROOT_FILES:
    p = os.path.join(PRJ, f)
    if os.path.exists(p):
        datas.append((p, "."))

# 这几个包的模板/静态/js 资源非常多且是运行时必需，整包收集
for pkg in ("gradio", "gradio_client", "webview", "onnxruntime", "pydub", "media_server"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hidden += h
    except Exception as exc:  # 包不存在就跳过（media_server 在新版可能改名）
        print("[spec] collect_all(%s) 跳过: %s" % (pkg, exc))

for pkg in ("orjson", "pydantic", "uvicorn", "anyio", "rich", "typer", "safehttpx", "pythonnet"):
    try:
        datas += collect_data_files(pkg)
        hidden += collect_submodules(pkg)
    except Exception as exc:
        print("[spec] %s 跳过: %s" % (pkg, exc))

# pywebview 在 Windows 上的后端是按需 import 的，不显式列出打进去会"窗口打不开"
hidden += [
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "webview.platforms.mshtml",
    "webview.js",
    "bottle",
    "proxy_tools",
    "clr",
    "PyQt5.QtWidgets",
    "PyQt5.QtGui",
    "PyQt5.QtCore",
    "demo.ui",
    "demo.processor",
    "demo.locales",
    "demo.utils",
    "hivision",
    "desktop_app_fast",
]

icon = os.path.join(PRJ, "assets", "hivision_logo.ico")
if not os.path.exists(icon):
    icon = None

a = Analysis(
    [os.path.join(PRJ, "launcher.py")],
    pathex=[PRJ],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch", "torchvision", "torchaudio", "matplotlib", "IPython", "notebook",
        "jupyter", "pytest", "scipy", "sklearn", "opencv_contrib",
        "PyQt6", "PySide2", "PySide6", "tkinter", "rembg", "setuptools", "pip",
        # pkg_resources 必须一起排除：本机 setuptools 80 的 pkg_resources 会 import jaraco.text，
        # 而这个环境里没有装 jaraco.text。只要它进包，PyInstaller 就会挂上 pyi_rth_pkgres 运行时
        # 钩子，exe 一启动就在钩子里崩（No module named 'jaraco.text'），连累整个应用起不来。
        "pkg_resources",
        # 注意：pandas 不能排除 —— gradio 6 硬依赖它（gr.DataFrame），排掉会在启动时崩。
    ],
    noarchive=False,
)

# 运行库裁剪。_internal 是 exe 的第一顺位 DLL 搜索目录，所以打进包的那份运行库会盖掉系统里的那份。
# 实测本机 conda 环境带进包顶层的 msvcp140.dll 只有 14.29，而 onnxruntime 1.24 需要 14.4x 才有的导出，
# 结果 exe 里 import onnxruntime 报 "DLL load failed while importing onnxruntime_pybind11_state:
# 动态链接库(DLL)初始化例程失败"（同一份包 numpy、PyQt5 都正常，只有它崩）。
# 处理：只动两类，
#   1) api-ms-win-* / ext-ms-* / ucrtbase.dll —— API Set 存根本来就该由系统提供，打进包有害无益；
#   2) _internal 顶层那份 CRT —— 交给 Windows\System32（CRT 向后兼容，新的能跑老的）。
# 各包自己的私有副本一律保留：numpy.libs\msvcp140-<hash>.dll 这种名字不同、按名解析，
# PyQt5\Qt5\bin 里的在子目录不占顶层；mkl_* / libiomp* / tbb* 更要保留 —— conda 版 numpy 2.4 硬依赖，
# 上一轮把这三个一起过滤掉，numpy 立刻崩在 _multiarray_umath。
CRT_NAMES = {
    "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_3.dll",
    "msvcp140_codec_convert_engine.dll", "msvcp140_atomic_wait.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "vcruntime140_threads.dll",
    "vccorlib140.dll", "concrt140.dll", "vcomp140.dll", "vcomp140d.dll",
}
APISET_PREFIX = ("api-ms-win-", "ext-ms-")
_dropped = []
_kept = []
for item in a.binaries:
    name = os.path.basename(str(item[0])).lower()
    top_level = "/" not in str(item[0]).replace("\\", "/")
    if name.startswith(APISET_PREFIX) or name == "ucrtbase.dll" or (top_level and name in CRT_NAMES):
        _dropped.append(name)
    else:
        _kept.append(item)
a.binaries = _kept
print("[spec] 剔除系统运行库/API Set 存根 %d 个：%s" % (
    len(_dropped), ", ".join(sorted(set(_dropped))[:8])))

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HivisionIDPhotos",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # 无黑窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="HivisionIDPhotos",
)
