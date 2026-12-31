# CHANGELOG — 本仓库相对上游 HivisionIDPhotos 的改动

上游基线：<https://github.com/Zeyi-Lin/HivisionIDPhotos>（Apache-2.0，见 `NOTICE`）

本文件按 Apache-2.0 第 4(b) 条要求，声明本仓库对上游代码做了修改，
并列出修改的范围。带 ✔ 的文件是**本仓库新增或 substantially 重写**的，
其余为在上游文件上的局部改动。

## 新增功能

### 1. 桌面应用形态
| 文件 | 说明 |
| --- | --- |
| `launcher.py` ✔ | 桌面启动器：本机起 Gradio 服务 + PyQt5 无边框窗口与加载动画，含窗口存在性检测、端口 7860–7870 自动避让 |
| `desktop_app_fast.py` ✔ | 快速桌面壳（服务就绪探测与窗口关闭回收） |
| `launcher.spec`、`HivisionIDPhotos_Launcher.spec`、`HivisionIDPhotos_Launcher_Console.spec` ✔ | PyInstaller 打包配置 |

### 2. 放宽人脸检测的硬性限制
普通照片（无人脸或多人脸）也需要能被裁切成任意尺寸，因此不再抛错：
检测到 0 张或多张人脸时降级为**画幅裁切**模式并给出提示，始终产出图片。

- `hivision/creator/context.py`：新增 `face_num` 字段标记降级模式
- `hivision/creator/__init__.py`：检测失败时返回抠图结果而非抛出
- `demo/processor.py`：`画幅裁切降级处理`
- `demo/ui.py`、`demo/locales.py`：新增"裁切模式（无人脸/多人脸时生效）"选项

### 3. 尺寸预设与裁切默认值修正
- `demo/assets/size_list_CN.csv`：四寸修正为 1205×900 px（二寸维持 35×49 mm 口径）
- `demo/assets/size_list_EN.csv`、`color_list_*.csv`：与中文版同步
- 裁切模式默认排序改为"按比例填充（Cover）"在前、"按比例拟合"在后，四语文案
  与 CLI/API 默认值保持一致
- 预览框按图片真实宽高比渲染，与"预览"弹窗一致

### 4. 排版打印与交互修复
- `demo/print_worker.py`：打印排版与出片流程
- 修复二次拖入图片后预览空白、加载动画卡顿等问题

### 5. 启动速度与模型加载时机
桌面版启动从实测 23 s（用户口径 28 s）先降到 7.4–8.2 s，再降到双击后服务就绪 3.2 s、
窗口出现 4.2 s、界面可点约 5 s（三次复测一致）：

- 关闭 Gradio 与 HuggingFace 遥测：启动时那次对 huggingface.co 的探测请求在本机长期挂起。
- `grind_skin.py` 自带的 Gradio 演示界面移入 `if __name__ == "__main__"`，不再在作为库
  被导入时构建（约 1.4 s）。
- `find_free_port()` 改为直接尝试绑定端口。原来用 `connect_ex` 逐个探测 7860–7870，
  本机对未监听的本地端口每次要等约 0.2 s，白烧两秒，而且探到的端口在真正绑定前还可能被抢。
- 闪屏不再并行探测端口，只等桌面窗口出现（`EnumWindows` 一轮一毫秒级），最短停留时间
  由 3 s 降到 1.2 s；应用进程若启动失败，闪屏直接退出而不是把用户锁在动画上。
- 快捷方式走的是控制台版 `python.exe`，原来的处理是再重新起一个 `pythonw.exe` 跑自己，
  等于解释器和 PyQt5 各加载两遍。现在改为一行 Win32 调用把控制台窗口藏掉，进程还是同一个。
- 闪屏不再挡在应用前面：`main()` 第一件事就把桌面应用拉起来，建 QApplication、画 36 帧
  转圈图和应用启动两件事并行做，用户看到窗口的时间是两条路里慢的那条，不是两条之和。
- 任务栏图标不再借用别的 Python 程序：任务栏按 AppUserModelID 归组，所有 python/pythonw
  进程的默认 ID 都指向同一个解释器可执行文件，本应用的窗口因此会和 PDF tool 合并成同一个
  按钮并显示它的图标。现在显式声明自己的 ID，桌面快捷方式也补上了 `assets/hivision_logo.ico`。
- 剩下的时间基本是 gradio 自身的导入（约 1.9 s）加 WebView2 起窗口与首屏渲染（约 1.8 s），
  这两块不动架构压不下去。

### 6. 安装位置搬到 SSD
上面那 5 秒是**热**的时候。用户口径的"第一次打开快 20 秒"发生在冷启动：机器开着放一阵，
文件缓存被挤掉，再双击时整个 Python 依赖库要重新从盘上读。测下来卡的是盘，不是代码——

| 场景 | 端口就绪 | 窗口出现 | 启动期磁盘读取 |
| --- | --- | --- | --- |
| D:\ 机械盘（TOSHIBA 5400rpm SMR），冷 | 17.2 s | 19.2 s | 430 MB |
| D:\ 机械盘，热 | 2.9 s | 3.8 s | — |
| C:\ SSD（Kingston NV2），冷 | 3.2 s | 5.2 s | 162 MB |

冷机械盘这 17 秒里，`import gradio` 一步就占 15.1 s（热的时候 2.2 s、SSD 冷读约 1 s）。
所以把项目连同 Python 环境一起挪到 C 盘：

- 环境用 `conda create --clone base -p C:/HivisionPy` 复制，python 3.13 / gradio 6.10 /
  onnxruntime 1.24 等版本与原环境逐项一致，原 `D:\software\miniconda3` 不动，别的程序照旧。
- 项目目录整份复制到 `C:\HivisionIDPhotos 3.3`，含 `*.onnx` 权重与 `.git`。
- 桌面快捷方式改为 `C:\HivisionPy\pythonw.exe "C:\HivisionIDPhotos 3.3\launcher.py"`。
- `D:\HivisionIDPhotos 3.3` 保留不动，作为回退：把快捷方式指回原路径即可，数据没有分叉。
- 结果核对：同一张测试图走完整默认流水线，输出 295×413、124884 字节、指纹 `93f53b8bdf60`，
  与搬移前逐字节一致；单张生成还从 11.0 s 降到 7.5 s。

### 7. 底色标准值与打印校色
- `demo/assets/color_list_CN.csv`、`demo/assets/color_list_EN.csv`：蓝色由 `#628bce`
  （RGB 98,139,206，偏灰偏浅）改为证件照标准蓝 `#438edb`（RGB 67,142,219，
  出入境/证照通用口径，CMYK 约 C67 M2 Y0 K0）。已验证合成后底色像素逐通道就等于
  `#438edb`——`demo/processor.py` 把 hex 的 R 直接送进 `add_background(bgr=...)`，
  与 `hivision/utils.py` 里 BGR/RGB 命名互反，两次错位刚好抵消，不需要再动代码。
- `hivision/utils.py`：新增 `get_srgb_icc_bytes()`，`save_image_dpi_to_bytes()` 输出 PNG 时
  除 DPI 外再嵌入 sRGB IEC61966-2.1 配置（588 字节，只打标签、不改像素，自检为往返
  逐字节一致）。原先输出的 PNG 是"未标记"，PS / Windows / 打印驱动各自猜色域，
  是屏幕与相片色差的来源之一。
- `demo/ui.py`：打印用的临时 PNG 同样写入 300dpi 与 sRGB 标签。
- `demo/print_worker.py` + `demo/print_color.json`（新增，默认全关，不改变现有出片）：
  送打印机前可选两步校色——① 色调补偿 `gamma/brightness/contrast/saturation`
  （热升华相纸通常比屏幕暗，可试 gamma 1.05~1.15）；② sRGB→打印机 ICC 转换，
  `icc_profile` 支持只写配置名，本机驱动已把诚研官方配置装到
  `C:\Windows\System32\spool\drivers\color`（`P525-K-*` / `P525-T-*`，按色带包装上的
  RK-P525**K**/RK-P525**T** 选前缀，`P525-*-Vc-V0.92` 为最新），littleCMS 感知意图下
  标准蓝 (67,142,219) 需送 (105,148,253) 才等于屏幕上的这块蓝。
  启用 ② 时驱动「打印首选项 → 颜色」必须改选「不使用色彩管理」，否则会转两次。
- 为什么要自己做转换：本机 PyQt5 是 Qt 5.15.2 / 5.15.11 绑定，`QPrinter` 既没有
  `setColorManagement` 也没有 `QColorSpace`，走 Qt 这条路控制不了色彩管理，
  只能在 Python 侧把像素转好再交给 Qt。
- 未改动：`resize_image_to_kb()` 的 JPEG 仍不带配置——那是报名系统按 KB 卡大小的
  上传路径，嵌入配置会把体积挤到需要降质量，先不动。

#### 模拟打印（软打样，不烧相纸）
- `demo/print_worker.py` 增加试印通道：配置文件里写 `"pdf_out"`，或命令行第 2 个参数给
  PDF 路径，就走「同一套色彩处理 + 同一套绘制」直接输出 PDF，不弹预览、不进打印队列、
  不消耗相纸；试印模式下报错只写日志，不弹窗。
- 校色参数可用环境变量 `HIVISION_PRINT_COLOR_JSON` 临时指向另一份 json，方便 A/B 对比，
  不用改 `demo/print_color.json`。
- 用驱动自带的 `P525-K-Vc-V0.92.icc` 做双向转换（送图 perceptual、回显 relative）模拟
  "相纸上实际出现的颜色"，标准蓝 #438edb 的结果（CIE76 ΔE）：

  | 取样区 | 屏幕原图 | 不校色直送 | 按 P525 校色 | ΔE 直送 | ΔE 校色 |
  | --- | --- | --- | --- | --- | --- |
  | 蓝底 | 67,142,218 | 0,115,176 | 69,135,197 | 13.9 | 8.2 |
  | 皮肤 | 174,134,118 | 172,123,94 | 175,133,116 | 9.9 | 1.1 |
  | 亮部 | 228,186,167 | 236,182,149 | 229,186,168 | 9.5 | 0.6 |

  也就是：不校色时偏色主要落在肤色和高光（ΔE 10 上下，肉眼就是"脸发红发暗"）；
  开校色后人物基本不偏（ΔE ≤ 1.1），只剩蓝底本身超出热升华耗材色域，约 ΔE 8——
  反解过 50 万组送图值找"打印后最接近标准蓝"的预补偿底色，也只到 ΔE 8.7，
  属于耗材物理上限，不值得为它改底色预设。K/T 两族配置的差异只有 ΔE 1.35。
- 对照板与试印件（`01–09` 系列、`07_色值报告.txt`、`试印_*.pdf` 及其预览）**只留在本机**，
  不入库：这些图用的是真实客户照片。仓库已在 `.gitignore` 里屏蔽 `/模拟打印/` 等出片目录，
  本机需要复核时直接看该目录。方法本身可复现：`demo/print_worker.py` 的试印通道 +
  `HIVISION_PRINT_COLOR_JSON` 指向另一份配置即可换图重跑。

#### 试印暴露的排版问题与处理
- 绘制摆法保持原样：按图片自身方向等比铺满、居中，不自动转向（标准照/高清照一张相纸
  出一张大图，竖版不会被打横）。新增一条日志提示——页面方向与图片方向不一致时
  （横图配竖页会把 1795×1205 的排版图缩到只占约 45% 幅面）写明两种摆法的覆盖率，
  由你去打印首选项调方向，脚本不擅自旋转画面。
- 新增可选 `print_mode`：默认 `fill`，一律铺满相纸（标准照/高清照就是要在一张相纸上出一张大图，
  维持原有行为）；改成 `actual` 才按 PNG 自带 300dpi 的真实尺寸上纸（二寸打 35×49mm 居中），
  留给需要小尺寸单张的场合。六寸排版图本身就是 152×102mm，两种模式都是铺满。
- 配置 json 读取改为 `utf-8-sig`，记事本另存产生的 BOM 不会再让打印静默失败。

### 8. 背景颜色新增「不换底」
客户送来的照片背景往往已经处理干净（纯白布、已换底、已修脏点），再走一遍抠图换底反而会
破坏边缘、抹掉原有渐变，还慢一截。为此在"背景颜色"里加了一项**不换底**（四语：
`不换底` / `No Background Change` / `背景そのまま` / `배경 그대로`），位置排在"美式证件照"**之前**
——既有判定全部用 `choices[-1]/[-2]/[-3]` 倒索引，插在前面才不会把自定义 RGB/HEX 的索引挤错位。

- `hivision/creator/photo_adjuster.py`：新增 `adjust_photo_keep_background(ctx)`。复用 `adjust_photo`
  的构图公式（`crop_measure = w×h / head_measure_ratio` → `resize_ratio` → 裁剪框，
  `x1 = 人脸中心 x − 框宽/2`，`y1 = 人脸中心 y − 框高 × head_height_ratio`），
  但**不做 alpha 精修、不做底部补白**：裁剪框超出原图时先整体等比缩小、再平移夹住边界，
  宁可少裁一点都不在画面里造出白边；缩小用 `INTER_AREA`、放大用 `INTER_LANCZOS4`，
  高清照只保证短边 ≥ 600 px 且放大不超过 2 倍。返回四元组与 `adjust_photo` 同形，
  水印 / 排版 / 模板 / 保存整条链路零改动。
- 为什么不直接用现成的 `crop_only=True`：`IDCreator` 的 `crop_only` 只跳过抠图
  （`ctx.matting_image = ctx.processing_image`，三通道），而 `adjust_photo` 整条路是按 RGBA 写的——
  `IDphotos_cut` 先铺 4 通道全透明底再贴三通道切片、`U.get_box(model=2)` 与 `move()` 都靠 alpha
  找人像边界，直接跑必崩。另修 `hivision/plugin/beauty/handler.py` 的三通道分支
  （原来 `_, _, _, alpha = cv2.split(...)` 在三通道时抛 `ValueError`）。
- `demo/processor.py`：新增 `_is_keep_original_bg()` 统一判定；`_process_color_mode` 里该项把
  `color_bgr` 置 `None`（不参与底色计算）；`_generate_id_photo` 传 `crop_only=True`，
  而"只换底"尺寸模式本就没有目标尺寸（`size=(None,None)`），此时不换底等于原图直出，直接返回；
  `_render_background` 开头直接返回。无人脸 / 多人脸的画幅裁切降级路径本来就不换底，行为一致。
- `demo/ui.py`：选「不换底」时把"渲染方式"置灰（纯色 / 上下渐变 / 中心渐变对该项无效），
  `change_color` 由 2 入 2 出改为 2 入 3 出。
- 实测（1280×1706 实拍图，二寸 413×579）：高清照与原图对应区域**逐像素全等**
  （定位偏移 (171,237)，差异像素 0 / 1 223 540），日志里不再出现 `Start Human Matting`，
  整条流水线 0.13 s（同图蓝底换底 0.48 s）。自定义 px / mm、四寸触发裁剪框缩小、横版图走降级、
  360×480 小图放大、水印、限 20 KB、JPEG 格式、人脸旋转对齐、水平翻转、排版照裁剪线均正常。
- 顺带修掉 `_save_image` 里"只限体积"那条分支的命名 bug：原代码在基础名（本就没有扩展名）上
  连加两次扩展名，产出 `_standard_20kb.png.png`、`_hd.png.png`，而且整个保存动作被写进了
  遍历 `output_paths` 的循环里、每张图重复保存 2–3 次。现改为路径各补一次、保存只执行一次，
  与"没有自定义设置"分支保持一致。修后实测：`_standard_20kb.png`(20.0KB) / `_hd.png`、
  限 30KB、`JPEG格式` 插件下的 `_standard_20kb.jpeg` / `_hd.jpeg`、
  限体积＋自定义 DPI 的 `_standard_600dpi_20kb.png` / `_hd_600dpi.png`、
  以及「不换底」＋限体积组合，扩展名与体积均正常。

### 9. 预设尺寸改为「毫米 + 裁剪张数」
下拉框原来显示 `一寸 (413, 295)`——像素值对客户没用，能裁几张才是报价和相纸消耗的依据。
现改为 `一寸  25×35mm  12张`。

- `demo/utils.py`：新增 `px_to_mm()`（300dpi 反算，整数不带小数，四寸这类除不尽的给一位小数）、
  `count_layout_photos()`、`size_display()`、`size_name_of()`、`build_size_choices()`；
  `csv_to_size_list()` 改用 `size_display()` 生成选项文字。毫米按**宽×高**排（`25×35mm`），
  与行业口径一致；CSV 里存的是 Height/Width，转换时已交换。
- 张数不是查表，是把排版算法复刻了一遍：照片间距 1px、贴边 0、竖排最多 3 行 × 横排最多 8 列、
  转置排列取两者较大值、照片不小于画布则铺满算 1 张，并保留「一寸配六寸硬编码 4 列 3 行 = 12 张」
  这条特例。参数集中在 `_PHOTO_INTERVAL` / `_SIDES_INTERVAL` / `_MAX_ROWS` / `_MAX_COLS`，
  与 `hivision/creator/layout_calculator.py` 改动时需同步。之所以在 `demo/utils.py` 里复刻而不是
  直接 import 排版模块：`demo/locales.py` 在启动链上构造下拉项，引入 `hivision.creator` 会把
  那条链提前，得不偿失。
- `demo/ui.py`：新增事件 `print_options.input(refresh_size_choices, ...)`——切相纸时按新画布
  重建选项，并按尺寸名找回当前选中项（选项字符串本身是键，不找回会把用户挑好的尺寸顶掉）。
  切换语言时相纸会回到默认六寸，选项文本随之复位，不产生不一致。
- 对账：12 个预设尺寸 × 5 种相纸 × 4 种语言共 240 组，显示张数与 `generate_layout_array()`
  返回的数组长度全部一致；再用实拍图生成排版照，按 4 连通域数画布上真实落纸的格子，
  一寸@六寸 12、小一寸@六寸 18、二寸@六寸 8、小二寸@六寸 8、大二寸@六寸 4、三寸@六寸 2、
  二寸@五寸 4、一寸@A4 24，三处数字（显示 / 数组 / 像素计数）逐项相等。
- 六寸相纸各预设的张数：一寸 12、小一寸 18、大一寸 9、二寸 8、小二寸 8、大二寸 4、三寸 2，
  四寸及以上在六寸上就是铺满，1 张。
- 体积与启动无退化：`create_ui` 0.29 s、`launch` 0.38 s、进程起来到首屏 HTTP 200 合计 3.38 s。

### 10. 导出文件的格式名实一致

改动前有两处「文件名说一种、文件里装另一种」：

- 勾了「JPEG格式」时，`xxx_hd.jpeg` / `xxx_layout.jpeg` 里装的其实是 PNG 字节
  （`save_image_dpi_to_bytes()` 写死 `format="PNG"`，界面只改了后缀）。
- 反向也有一处：勾 PNG 又设了限定体积时，`xxx_100kb.png` 里装的是 JPEG 字节
  （`resize_image_to_kb()` 为了压到指定 KB 只能按质量反复重编码，产出永远是 JPEG）。

微信报名系统、政务网上传口这类地方按文件头判断类型，名实不符会直接被打回，所以：

- `hivision/utils.py`：`save_image_dpi_to_bytes()` 新增 `fmt` / `jpeg_quality` 参数，不显式指定时
  按输出路径后缀决定编码（`.jpg/.jpeg/.jpe` → JPEG，`.png` → PNG，拿不到后缀时保持原来的 PNG
  行为）；JPEG 用质量 95 + `optimize` + `progressive`，DPI 与 sRGB 标签照旧写入。带透明通道的图
  （透明标准照 / 透明高清照）转 JPEG 前先把 alpha 垫到白底上再压，不用 `convert("RGB")` 直接丢
  alpha —— 那样透明像素原本的全黑 RGB 会留在画面上，出来是一圈黑边。
- `demo/processor.py`：限定体积的两条分支里标准照后缀固定写 `jpeg`，如实反映编码方式；高清照、
  排版照仍跟随「JPEG格式」勾选，由上面的按后缀编码保证一致。
- 核验：6 种后缀 × RGB/RGBA 共 12 例，文件头与 `PIL.Image.format` 全部等于后缀应有的类型；
  `_save_image()` 在（PNG / JPEG）×（默认 / 自定义 DPI / 限体积）6 组合下产出的 18 个文件，
  后缀与文件头逐一对上，0 处不符；限体积 60KB / 120KB 实测落盘 60.0KB / 120.0KB。
- 附带说明：PNG 的 DPI 存的是整数「像素/米」，300dpi 写进去读回来是 299.9994，这是 PNG 格式本身
  的取整，Photoshop / Windows 里仍显示 300 dpi。

### 11. 免安装整合包（客户机不用装 Python）

- Release 里新增「免安装版」附件：包内自带一份完整 Python 运行环境（`python\` 目录），解压后双击
  「启动.cmd」就能用，不需要装 Python、不需要 pip、不需要联网。包内置两个抠图权重
  （`hivision_modnet`、`modnet_photographic_portrait_matting`）与 mtcnn 的 pnet/onet/rnet；
  **未内置 `retinaface-resnet50.onnx`**（104 MB，为控制体积），此时「人脸检测模型」只有
  face++（联网）与 mtcnn（默认）。需要它时把该 onnx 放进
  `hivision\creator\retinaface\weights\` 重启即可，下拉框会自动多出该选项——代码本来就按文件
  是否存在来生成候选项（`demo/ui.py` 里缺省值也会自动回落到 mtcnn），不用改任何配置。
- `启动.cmd` 找解释器的顺序：`HIVISION_PYTHON` → 包内 `python\pythonw.exe` → `C:\HivisionPy` → 系统 PATH；
  启动前设 `PYTHONNOUSERSITE=1` 并清空 `PYTHONHOME` / `PYTHONPATH`，避免客户机上已装的别的 Python
  或用户站点里的包串味。另有「启动_调试.cmd」，出错时能直接在窗口里看到 traceback。
- 环境做了裁剪：本机 conda 环境 1.5 GB，剔掉本应用不到的 matplotlib、scipy、numba、llvmlite、
  skimage、sklearn、sympy、networkx、pymupdf、androguard、rapidocr、sqlalchemy、IPython 栈、pip
  以及各包的 `test/tests` 目录，只留 numpy / pandas / gradio / opencv / onnxruntime / Pillow /
  pywebview / PyQt5，压到约 1.1 GB（未压缩）。
- **再做一轮瘦身后压缩包 479 MB → 251 MB（解包 1155 MB → 590 MB）**，只删运行时用不到的东西：
  `python\Library\lib`（conda `.lib` 静态库 105 MB）与 `include`、mamba 包管理链与 `Library\bin`
  里的命令行工具、gradio 前端 `.map` 调试符号（79 MB）、界面没 import 的 Qt 模块
  （Quick/Qml/Designer/Location/Web… 连同 `Qt5\qml`、`translations`、无用的 plugins 类别）、
  OpenCV 旧版 `opencv_videoio_ffmpeg4130_64.dll` 与没被引用的 `cv2\data`（haar 级联）、
  `fontTools`/`PyInstaller`/`conda`/`mpmath`/`shapely.libs`/pip 卸载残留 `~il`、libarchive 手册页、
  以及全部 `__pycache__`（客户机首用自动重建，仅第一次启动慢 2~4 秒）。
  **保留清单**：numpy / numpy.libs / pandas / gradio / cv2.pyd / onnxruntime / PyQt5
  的 QtCore+QtGui+QtWidgets+QtPrintSupport / `pywin32_system32`（`demo/ui.py` 用 `win32print`
  枚举打印机，少了 `pywintypes313.dll` 列不出打印机）/ 抠图权重 / `demo/print_color.json`。
  验收方式：把压缩包解压到全新目录，只用包内 `python\python.exe` 跑 `launcher.py --selftest`，
  标准照 / 高清 / 排版三个文件的后缀与文件头逐一对上，出片检查通过。
- 一个必须连环境一起处理的坑：本机 `numpy` 和 `PyQt5` 其实装在**用户站点**
  （`%APPDATA%\Python\Python313\site-packages`），conda 环境里那份 numpy 的 `numpy.libs` 已被 pip
  卸载残留改名成 `~umpy.libs`，只用包内那份会直接 `ImportError: DLL load failed while importing
  _multiarray_umath`。所以打包时把用户站点的 numpy / numpy.libs / PyQt5 复制进包内 `site-packages`，
  实测包内解释器 `sys.prefix` 指向包目录、依赖导入与出片自检均正常。
- **单文件 exe 版没有交付**：`launcher.py` 已补 `sys.frozen` 分支（原来用 `sys.executable` 起
  `desktop_app_fast.py`，打成 exe 就变成「用 exe 跑 exe」无限自启），并加了 `--selftest` 自检；
  `build_exe.spec` 也写好了。但 PyInstaller 在这台机器上打出的包，`onnxruntime.dll` 一律加载失败——
  连最小实验包（只有一个 `import onnxruntime`）都一样，`ctypes.WinDLL` 直接返回 gle=1114
  「DLL 初始化例程失败」，而同一套权重与环境在源码模式下完全正常。已逐一排除包内 CRT 版本、
  `api-ms-win-*` 存根、PATH 注入、`os.add_dll_directory` 四个方向；再往下要换成 python.org 干净解释器
  重装依赖重新打包，属于另开一轮的工程。因此「客户机免装环境」这个需求先由免安装整合包满足。

## 已知限制

- 「不换底」只保证背景像素不被重绘；美白、亮度、对比度、锐化、饱和度这些整图调整仍会作用到
  背景上，需要背景一点不动时把这些滑杆留在 0。
- 打印色差：打印机色域有限，蓝色打出来比屏幕略灰略暗属正常，不是软件错误。需要更接近
  屏幕效果时，把实际色带对应的 ICC 填进 `demo/print_color.json` 的 `icc_profile`
  （K 色带用 `P525-K-Vc-V0.92.icc`，T 色带用 `P525-T-Vc-V0.92.icc`）。
- 未配置 `icc_profile` 时，软件只嵌入 sRGB 标记并把 DPI 写为 300，不做色彩空间转换。
