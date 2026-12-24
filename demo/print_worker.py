import sys
import os
import json
import time
import traceback

LOG_FILE = os.path.join(os.path.dirname(__file__), "print_debug.log")

# 打印校色配置（可选）。没有这个文件时，打印链路与改动前完全一致：原像素直送驱动。
# 也可以用环境变量 HIVISION_PRINT_COLOR_JSON 指向另一份配置，便于对比测试而不改默认文件。
COLOR_CONFIG_FILE = os.environ.get("HIVISION_PRINT_COLOR_JSON") or os.path.join(
    os.path.dirname(__file__), "print_color.json")

def log(msg):
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(f"{time.strftime('%H:%M:%S')} - {msg}\n")
    except:
        pass

def load_color_config(log):
    """读取 demo/print_color.json；没有配置但 assets 里放了打印机 icc/icm 时自动选用。"""
    cfg = {}
    try:
        if os.path.exists(COLOR_CONFIG_FILE):
            with open(COLOR_CONFIG_FILE, 'r', encoding='utf-8-sig') as f:
                cfg = json.load(f) or {}
            log(f"校色配置: {cfg}")
            return cfg
        for name in ("hiti_p525l.icm", "hiti_p525l.icc", "printer.icm", "printer.icc"):
            candidate = os.path.join(os.path.dirname(__file__), "assets", name)
            if os.path.exists(candidate):
                cfg = {"icc_profile": candidate}
                log(f"自动选用打印机配置: {candidate}")
                break
    except Exception as e:
        log(f"校色配置读取失败，按不校色处理: {e}")
    return cfg or {}

def resolve_icc_path(value):
    """
    把配置里写的 icc_profile 解析成真实文件路径，支持三种写法：
      1) 绝对路径；2) 相对 demo 目录的路径（如 assets/xxx.icc）；
      3) 只写文件名/型号（如 P525-K-Vc-V0.92）—— 到 Windows 的色彩配置目录和
         打印机驱动目录去找，昇阳驱动装驱动时会把官方 P525 配置放进这两处。
    """
    if os.path.isabs(value) and os.path.exists(value):
        return value
    roots = [
        os.path.dirname(__file__),
        os.path.join(os.environ.get("SystemRoot", r"C:\\Windows"), "System32", "spool", "drivers", "color"),
        os.path.join(os.environ.get("SystemRoot", r"C:\\Windows"), "System32", "spool", "drivers", "x64", "3"),
    ]
    names = [value]
    if not value.lower().endswith((".icc", ".icm")):
        names += [value + ".icc", value + ".icm"]
    for root in roots:
        for name in names:
            candidate = os.path.join(root, name)
            if os.path.exists(candidate):
                return candidate
    return value

def list_hiti_profiles(limit=40):
    """列出系统里可用的 HiTi P525 打印机配置名，只进日志，便于照着填。"""
    found = []
    seen = set()
    for root in (
        os.path.join(os.environ.get("SystemRoot", r"C:\\Windows"), "System32", "spool", "drivers", "color"),
        os.path.join(os.environ.get("SystemRoot", r"C:\\Windows"), "System32", "spool", "drivers", "x64", "3"),
    ):
        try:
            for name in sorted(os.listdir(root)):
                if name.upper().startswith(("P525-", "HTP52")) and name.lower().endswith((".icc", ".icm")):
                    if name not in seen:
                        seen.add(name)
                        found.append(name)
        except Exception:
            continue
    return found[:limit]

def apply_print_color(img, cfg, log):
    """
    按配置做两件事，默认都不做（原图返回）：

    1) 色调补偿 gamma/brightness/contrast/saturation —— 热升华相纸普遍比屏幕暗一点、
       饱和一点，可用 gamma>1 整体提亮，或把 saturation 调到 0.95 左右压一压。
    2) sRGB → 打印机 ICC 转换 —— 只有填了 icc_profile 才执行。昇阳 P525L 官方不单独
       发布 icc（驱动内置即为其配置），所以这项留给自测/定制配置的使用场景；
       一旦启用，驱动「颜色」页要改成「不使用色彩管理」，否则会转两次。
    """
    alpha = img.split()[-1] if img.mode == "RGBA" else None
    rgb = img.convert("RGB")

    # 1) 色调补偿
    try:
        gamma = float(cfg.get("gamma", 1.0) or 1.0)
        if abs(gamma - 1.0) > 1e-3:
            inv = 1.0 / gamma
            lut = [min(255, max(0, int(round(255 * ((i / 255.0) ** inv))))) for i in range(256)]
            rgb = rgb.point(lut * 3)
            log(f"色调补偿 gamma={gamma}")
    except Exception as e:
        log(f"gamma 补偿跳过: {e}")

    try:
        from PIL import ImageEnhance
        enhancers = {
            "brightness": ImageEnhance.Brightness,
            "contrast": ImageEnhance.Contrast,
            "saturation": ImageEnhance.Color,
        }
        applied = []
        for key, cls in enhancers.items():
            factor = float(cfg.get(key, 1.0) or 1.0)
            if abs(factor - 1.0) > 1e-3:
                rgb = cls(rgb).enhance(factor)
                applied.append(f"{key}={factor}")
        if applied:
            log("色调补偿 " + ", ".join(applied))
    except Exception as e:
        log(f"亮度/对比度/饱和度补偿跳过: {e}")

    # 2) sRGB → 打印机配置
    raw_icc = str(cfg.get("icc_profile") or "").strip()
    icc_path = resolve_icc_path(raw_icc) if raw_icc else ""
    if icc_path and os.path.exists(icc_path):
        try:
            from PIL import ImageCms
            # Pillow 10 起渲染意图挪进了 ImageCms.Intent 枚举，老版本是模块级常量，
            # 两套都试一遍再退到 ICC 规范的整数编号，免得版本差异把转换整段跳过。
            intent_names = {
                "perceptual": ("PERCEPTUAL", "Perceptual", 0),
                "relative": ("RELATIVE_COLORIMETRIC", "RelativeColorimetric", 1),
                "saturation": ("SATURATION", "Saturation", 2),
                "absolute": ("ABSOLUTE_COLORIMETRIC", "AbsoluteColorimetric", 3),
            }
            key = str(cfg.get("render_intent", "perceptual")).lower()
            if key not in intent_names:
                key = "perceptual"
            intent = None
            for holder in (getattr(ImageCms, "Intent", None), ImageCms):
                if holder is None or intent is not None:
                    continue
                for attr in intent_names[key][:2]:
                    if hasattr(holder, attr):
                        intent = getattr(holder, attr)
                        break
            if intent is None:
                intent = intent_names[key][2]
            flags = 0
            flag_cls = getattr(ImageCms, "Flags", None)
            if flag_cls is not None and hasattr(flag_cls, "BLACKPOINTCOMPENSATION"):
                flags = int(flag_cls.BLACKPOINTCOMPENSATION)
            transform = ImageCms.buildTransform(
                ImageCms.createProfile("sRGB"),
                ImageCms.getOpenProfile(icc_path),
                "RGB", "RGB", renderingIntent=intent, flags=flags)
            rgb = ImageCms.applyTransform(rgb, transform, inPlace=False)
            log(f"已做 sRGB→{os.path.basename(icc_path)} 转换（intent={key}），驱动颜色页请选「不使用色彩管理」")
        except Exception as e:
            log(f"ICC 转换失败，改为原图输出: {e}")
    else:
        if raw_icc:
            log(f"配置的打印机 ICC「{raw_icc}」没找到，本张按原图输出。系统里可用的有：{', '.join(list_hiti_profiles())}")
        else:
            log("未提供打印机 ICC：像素保持 sRGB 原值，驱动颜色页请选「HiTi Classic Color」")

    if alpha is not None:
        rgb.putalpha(alpha)
        return rgb
    return rgb.convert("RGBA")

def main():
    log("=== 开始 ===")
    
    if len(sys.argv) < 2:
        log("参数错误")
        sys.exit(1)

    config_file = sys.argv[1]
    # 试印模式：命令行第 2 个参数给 PDF 路径，或配置文件里写 "pdf_out"。
    # 给了就不弹预览、不进打印队列，直接把同一套绘制结果写成 PDF，
    # 用于零成本验证打印链路（色彩处理、页面、缩放、居中）是否正常工作。
    pdf_out = sys.argv[2].strip() if len(sys.argv) > 2 else ""
    log(f"配置文件: {config_file}")

    try:
        with open(config_file, 'r', encoding='utf-8-sig') as f:
            config = json.load(f)
        
        img_path = config["img_path"]
        printer_name = config["printer_name"]
        pdf_out = str(config.get("pdf_out", "") or "").strip() or pdf_out
        log(f"图片: {img_path}, 打印机: {printer_name}, 试印PDF: {pdf_out or '（否）'}")

        time.sleep(0.3)

        log("导入PyQt5...")
        os.environ['QT_QPA_PLATFORM'] = 'windows'
        
        from PyQt5.QtWidgets import QApplication, QMessageBox
        from PyQt5.QtPrintSupport import QPrinter, QPrintPreviewDialog
        from PyQt5.QtGui import QPixmap, QImage, QPainter
        from PyQt5.QtCore import Qt
        log("PyQt5导入成功")

        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(True)
        log("QApplication创建成功")

        # 加载图片
        from PIL import Image as PILImage
        img = PILImage.open(img_path)
        dpi_info = img.info.get("dpi") or (0, 0)
        try:
            src_dpi = (float(dpi_info[0]), float(dpi_info[1]))
        except Exception:
            src_dpi = (0.0, 0.0)
        log(f"原图: {img.mode} {img.width}x{img.height}, 自带ICC={'icc_profile' in img.info}, "
            f"自带dpi={src_dpi[0]:.0f}x{src_dpi[1]:.0f}")
        color_cfg = load_color_config(log)
        print_mode = str(color_cfg.get("print_mode", "fill") or "fill").lower()
        img = apply_print_color(img, color_cfg, log)
        img = img.convert("RGBA")
        qimage = QImage(img.tobytes(), img.width, img.height, QImage.Format_RGBA8888)
        pixmap = QPixmap.fromImage(qimage)
        log(f"图片加载: {img.width}x{img.height}")

        # 创建打印机
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPrinterName(printer_name)
        if pdf_out:
            try:
                printer.setOutputFormat(QPrinter.PdfFormat)
                printer.setOutputFileName(pdf_out)
                log("输出目标已改为 PDF（不发送打印机）")
            except Exception as e:
                log(f"改为 PDF 输出失败: {e}")
            # 试印尽量模拟 4x6 相纸 + 横向的真实上纸状态：驱动里 4x6 幅面是 102x152mm，
            # 再交给 Qt 横向排版，得到 152x102mm 的页面（跟实测 HiTi 页面 145.8x102.2mm 同向）。
            try:
                from PyQt5.QtGui import QPageLayout, QPageSize
                from PyQt5.QtCore import QSizeF, QMarginsF
                page_size = QPageSize(QSizeF(102.0, 152.0), QPageSize.Millimeter, "Photo 4x6")
                layout = QPageLayout(page_size, QPageLayout.Landscape,
                                    QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
                printer.setPageLayout(layout)
                log("试印页面已设为 4x6 横向（152x102mm）无边距")
            except Exception as e:
                log(f"设置 4x6 页面失败，沿用默认幅面: {e}")
        
        # 默认横向（Landscape）
        printer.setOrientation(QPrinter.Landscape)
        
        # 尝试设置页边距为0
        # Qt setPageMargins: left, top, right, bottom, units
        try:
            printer.setPageMargins(0.0, 0.0, 0.0, 0.0, QPrinter.Millimeter)
            log("页边距已设置为0mm")
        except Exception as e:
            log(f"设置setPageMargins失败: {e}")
            try:
                # 尝试另一种方式
                from PyQt5.QtCore import QMarginsF
                margins = QMarginsF(0, 0, 0, 0)
                printer.setPageMargins(margins, QPrinter.Millimeter)
                log("页边距已设置为0mm (方式2)")
            except Exception as e2:
                log(f"设置页边距失败2: {e2}")
        
        log(f"打印机方向: 横向(Landscape)")

        # 创建打印预览对话框（试印模式不建窗口，直接绘制到 PDF）
        preview = None
        if not pdf_out:
            preview = QPrintPreviewDialog(printer)
            preview.setWindowTitle("打印预览 - HivisionIDPhotos")
            preview.resize(900, 700)
        
        # 定义绘制函数
        def handle_paint_requested(printer_to_draw):
            """当预览需要重绘时调用（包括用户点击打印时）"""
            log("绘制请求触发")
            
            # 获取页面尺寸
            page_rect = printer_to_draw.pageRect(QPrinter.DevicePixel)
            
            # 尝试获取可打印区域
            try:
                paint_rect = printer_to_draw.paintRect(QPrinter.DevicePixel)
                paint_w = int(paint_rect.width())
                paint_h = int(paint_rect.height())
                paint_x = int(paint_rect.x())
                paint_y = int(paint_rect.y())
            except:
                # 如果paintRect不可用，使用pageRect并减去一些边距
                paint_w = int(page_rect.width())
                paint_h = int(page_rect.height())
                paint_x = int(page_rect.x())
                paint_y = int(page_rect.y())
            
            log(f"页面: {int(page_rect.width())}x{int(page_rect.height())}, 可打印: {paint_w}x{paint_h}, 图片: {pixmap.width()}x{pixmap.height()}")
            
            from PyQt5.QtCore import QRectF
            painter = QPainter(printer_to_draw)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

            iw, ih = pixmap.width(), pixmap.height()
            # 保持原来的摆法：按图片自身方向等比铺满可打印区、居中，不做任何自动转向
            # （真机 4x6 横向页面 3442x2413 下，六寸排版图正好铺满；单张二寸竖版也不会躺倒）。
            scale = min(paint_w / iw, paint_h / ih)
            draw_w = iw * scale
            draw_h = ih * scale
            how = f"缩放{scale:.3f}"
            rotate = False
            if (iw > ih) != (paint_w > paint_h):
                s_rot = min(paint_w / ih, paint_h / iw)
                c_now = draw_w * draw_h / float(paint_w * paint_h) * 100
                c_rot = iw * ih * s_rot * s_rot / float(paint_w * paint_h) * 100
                log(f"提示：页面方向与图片方向不一致（图 {iw}x{ih}，页 {paint_w}x{paint_h}），"
                    f"按原方向只占幅面 {c_now:.0f}%，转 90° 能占 {c_rot:.0f}%；"
                    f"这里仍按原方向输出，只在日志提醒（去打印首选项把方向调过来即可铺满）")

            # 默认一律铺满相纸（标准照/高清照就是要在一张相纸上出一张大图）。
            # 只有把 print_color.json 里 print_mode 显式改成 "actual"，才按图片自带 dpi
            # 的真实尺寸上纸（二寸真打 35x49mm 居中），留给需要小尺寸单张的场景。
            if print_mode == "actual" and src_dpi[0] > 0 and src_dpi[1] > 0:
                try:
                    page_pt = printer_to_draw.pageRect(QPrinter.Point)
                    px_per_mm_x = paint_w / max(page_pt.width() * 25.4 / 72.0, 0.1)
                    px_per_mm_y = paint_h / max(page_pt.height() * 25.4 / 72.0, 0.1)
                    want_w = iw / src_dpi[0] * 25.4 * px_per_mm_x
                    want_h = ih / src_dpi[1] * 25.4 * px_per_mm_y
                    if want_w <= paint_w + 1 and want_h <= paint_h + 1:
                        rotate, draw_w, draw_h = False, want_w, want_h
                        how = f"按实际尺寸 {iw / src_dpi[0] * 25.4:.0f}x{ih / src_dpi[1] * 25.4:.0f}mm 上纸"
                    elif want_h <= paint_w + 1 and want_w <= paint_h + 1:
                        rotate, draw_w, draw_h = True, want_w, want_h
                        how = f"转90°，按实际尺寸 {ih / src_dpi[1] * 25.4:.0f}x{iw / src_dpi[0] * 25.4:.0f}mm 上纸"
                except Exception as e:
                    log(f"实际尺寸模式计算失败，退回铺满: {e}")

            log(f"绘制: 可打印区 {paint_x},{paint_y} {paint_w}x{paint_h}, {how}, "
                f"落图{draw_w:.0f}x{draw_h:.0f}, 幅面覆盖{draw_w * draw_h / float(paint_w * paint_h) * 100:.0f}%")

            painter.translate(paint_x + paint_w / 2.0, paint_y + paint_h / 2.0)
            if rotate:
                painter.rotate(90)
            painter.drawPixmap(QRectF(-draw_w / 2.0, -draw_h / 2.0, draw_w, draw_h),
                               pixmap, QRectF(0, 0, iw, ih))
            painter.end()
        
        if pdf_out:
            # 试印：不走对话框、不进打印队列，直接执行与真实打印完全相同的绘制逻辑
            log("试印模式：直接绘制到 PDF（不发送打印机）")
            handle_paint_requested(printer)
            size = os.path.getsize(pdf_out) if os.path.exists(pdf_out) else 0
            log(f"PDF 已写出: {pdf_out}（{size} 字节）")
        else:
            # 连接paintRequested信号
            preview.paintRequested.connect(handle_paint_requested)

            log("显示预览对话框...")

            # 使用exec_显示模态对话框
            # 用户点击预览窗口的"打印"按钮后，系统会自动弹出打印对话框
            # 打印完成后，对话框关闭
            preview.exec_()

            log("预览对话框已关闭")

        log("=== 结束 ===")

    except Exception as e:
        error = traceback.format_exc()
        log(f"错误: {error}")
        try:
            # 试印（pdf_out）是后台跑的，出错只记日志，弹窗会把进程堵死
            if not pdf_out:
                QMessageBox.critical(None, "打印错误", str(e))
        except:
            pass
        sys.exit(1)

if __name__ == "__main__":
    main()
