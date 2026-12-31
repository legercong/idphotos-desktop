import csv
import os

# 预设相纸（高, 宽），与 hivision.creator.layout_calculator 的默认排版画布一致
DEFAULT_LAYOUT = (1205, 1795)  # 六寸

# 排版参数，必须与 layout_calculator.generate_layout_array 保持一致
_PHOTO_INTERVAL = 1  # 照片间距 1px（约 0.5mm）
_SIDES_INTERVAL = 0  # 与画布边缘留白 0
_MAX_ROWS = 3
_MAX_COLS = 8


def px_to_mm(px: int) -> str:
    """300dpi 像素换算毫米，整数就不带小数。"""
    mm = px * 25.4 / 300
    nearest = round(mm)
    return str(nearest) if abs(mm - nearest) < 0.1 else "{:.1f}".format(mm)


def _fit_count(unit: int, gap: int, limit: int, steps: int) -> int:
    """沿一个方向最多能排几张（复刻 judge_layout 的 "< limit" 判定）。"""
    n = 0
    for i in range(1, steps + 1):
        if unit * i + gap * (i - 1) < limit:
            n = i
        else:
            break
    return n


def count_layout_photos(
    height: int,
    width: int,
    layout_height: int = DEFAULT_LAYOUT[0],
    layout_width: int = DEFAULT_LAYOUT[1],
) -> int:
    """一张相纸上能裁出几张，与实际排版结果对齐。"""
    limit_h = layout_height - 2 * _SIDES_INTERVAL
    limit_w = layout_width - 2 * _SIDES_INTERVAL

    # 照片不小于画布：铺满相纸，只有 1 张
    if width >= limit_w or height >= limit_h:
        return 1

    # 一寸配六寸：排版算法里是硬编码的 4 列 3 行 = 12 张
    if (height, width, limit_h, limit_w) == (413, 295, 1205, 1795):
        return 12

    rows = _fit_count(height, _PHOTO_INTERVAL, limit_h, _MAX_ROWS)
    cols = _fit_count(width, _PHOTO_INTERVAL, limit_w, _MAX_COLS)
    rotate_rows = _fit_count(width, _PHOTO_INTERVAL, limit_h, _MAX_ROWS)
    rotate_cols = _fit_count(height, _PHOTO_INTERVAL, limit_w, _MAX_COLS)

    return max(rows * cols, rotate_rows * rotate_cols, 1)


def size_display(
    name: str,
    height: int,
    width: int,
    layout: tuple = DEFAULT_LAYOUT,
    unit: str = "张",
) -> str:
    """下拉框里的显示文本：名称 + 毫米 + 该相纸上的裁剪张数。"""
    return "{}\t\t{}×{}mm\t{}{}".format(
        name,
        px_to_mm(width),
        px_to_mm(height),
        count_layout_photos(height, width, layout[0], layout[1]),
        unit,
    )


def size_unit_for(language: str) -> str:
    """张数单位随界面语言；注意 en/ja/ko 共用同一份尺寸字典，必须与
    csv_to_size_list 按文件名判定的结果保持一致，否则下拉选项与映射表会对不上。"""
    return "张" if language == "zh" else "pcs"


def size_name_of(display: str) -> str:
    """从显示文本取回尺寸名（用于相纸切换后保留用户当前选择）。"""
    return display.split("\t")[0]


def build_size_choices(
    size_dict: dict, layout: tuple = DEFAULT_LAYOUT, unit: str = "张"
) -> list:
    """按给定相纸重建下拉选项，key 与 value 顺序保持字典序。"""
    return [
        size_display(size_name_of(key), value[0], value[1], layout, unit)
        for key, value in size_dict.items()
    ]


def csv_to_size_list(
    csv_file: str, layout: tuple = DEFAULT_LAYOUT, unit: str = None
) -> dict:
    if unit is None:
        # 中文版用「张」，其余语言（en/ja/ko 共用这份表）用 pcs
        unit = "张" if "_CN" in os.path.basename(csv_file) else "pcs"

    # 初始化一个空字典
    size_list_dict = {}

    # 打开 CSV 文件并读取数据
    with open(csv_file, mode="r", encoding="utf-8") as file:
        reader = csv.reader(file)
        # 跳过表头
        next(reader)
        # 读取数据并填充字典
        for row in reader:
            size_name, h, w = row
            size_name_add_size = size_display(size_name, int(h), int(w), layout, unit)
            size_list_dict[size_name_add_size] = (int(h), int(w))

    return size_list_dict


def csv_to_color_list(csv_file: str) -> dict:
    # 初始化一个空字典
    color_list_dict = {}

    # 打开 CSV 文件并读取数据
    with open(csv_file, mode="r", encoding="utf-8") as file:
        reader = csv.reader(file)
        # 跳过表头
        next(reader)
        # 读取数据并填充字典
        for row in reader:
            color_name, hex_code = row
            color_list_dict[color_name] = hex_code

    return color_list_dict


def range_check(value, min_value=0, max_value=255):
    value = int(value)
    return max(min_value, min(value, max_value))
