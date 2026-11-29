"""
GUI面板组件 - 各种功能面板

这个文件包含所有面板组件：
- ConfigPanel: 配置面板（工序列表、编辑功能）
- KPIDashboard: KPI仪表盘（显示关键指标）
- AlertPanel: 报警面板（显示瓶颈、浪费等警报）
- StationDialog: 工序编辑对话框

面板设计原则：
1. 独立性：每个面板是独立的组件，可以单独测试
2. 回调机制：通过回调函数与主窗口通信
3. 数据绑定：面板显示数据，但不直接修改数据
"""

import tkinter as tk
import os
import webbrowser
import copy
import math
from tkinter import ttk, filedialog
from typing import List, Optional, Callable, Dict, Any

from src.models import (
    Station,
    Alert,
    CollaborationType,
    JobRole,
    ProductionLine,
)
from src.utils import (
    validate_station,
    validate_production_line,
    get_alert_color,
    get_app_data_dir,
    parse_shift_params,
    resolve_template_reset,
)
from src.scenario_manager import ScenarioManager
from src.theme import (
    ALERT_ICONS,
    COLORS,
    ToolTip,
    resolve_font_family,
    show_toast,
)
from src.ui_controls import cn_messagebox as messagebox, style_text_widget
from src.glossary import GLOSSARY
from src.version import (
    BUG_REPORT_URL,
    PRODUCT_NAME,
    WECHAT_QR_PATH,
    WECHAT_QR_SMALL_PATH,
    __version__,
)
from src.models import (
    ProductionType,
)
from src.hr_planning import (
    LaborCostConfig,
    LearningCurveConfig,
    ShiftPlan,
    build_hr_summary,
    current_headcount_by_role,
)
from src.reporting import export_hr_pdf, export_hr_report
from src.history import (
    KPI_NAMES,
    append_snapshot,
    build_snapshot,
    kpi_series,
    load_history,
    export_history,
    clear_history,
)
from src.sensitivity import run_sweep
from src.optimizer import _params_text, optimize
from src.simulation import SimulationEngine
from src.gui_jobs import BackgroundJob, set_dialog_busy


def format_cost(value, digits=3):
    """Zero output has no unit cost; never render it as a free product."""
    return "不可计算" if value is None else f"{value:.{digits}f}"


def format_actual_unit_cost(value, digits=3) -> str:
    """本次单位人工成本。零产出或空值显示「无法计算」，不显示成 0。"""
    if value is None or isinstance(value, bool):
        return "无法计算"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "无法计算"
    if not math.isfinite(number):
        return "无法计算"
    return f"{number:.{digits}f}"


def format_effective_takt(station) -> str:
    """列表节拍与产能公式一致：有机台节拍用机台，否则用单件加工时间。"""
    if station.machine_takt is not None:
        return f"{float(station.machine_takt):.1f}（机台）"
    return f"{float(station.process_time):.1f}"


def capacity_heading(unit: str) -> str:
    """窄工序列表用短表头，避免「产能」被列宽裁掉。"""
    text = str(unit or "件").strip() or "件"
    if len(text) <= 2:
        return f"产能/{text}"
    return "产能"


def station_column_spec() -> dict:
    """左侧工序列表列宽。

    非拉伸列的 width 之和加上名称列 minwidth，要能放进约 1280 宽窗口的
    左侧树（大约 300px），这样表头不用横向滚动。
    表头和单元格都用靠左锚点，避免表头在列宽里居中、和下面的值错位。
    """
    return {
        "name": {"width": 96, "minwidth": 72, "stretch": True, "anchor": tk.W},
        "time": {"width": 84, "minwidth": 76, "stretch": False, "anchor": tk.W},
        "workers": {"width": 44, "minwidth": 40, "stretch": False, "anchor": tk.W},
        "capacity": {"width": 72, "minwidth": 64, "stretch": False, "anchor": tk.W},
    }


def apply_station_columns(tree, unit: str = "件") -> None:
    """按同一套锚点和列宽摆工序表。

    ``#0`` 是树形展开列。``show='headings'`` 时它仍可能占默认宽度，
    把表头相对单元格整体挤偏，所以宽度收成 0。
    """
    tree.column("#0", width=0, minwidth=0, stretch=False, anchor=tk.W)
    tree.heading("#0", text="", anchor=tk.W)
    headings = {
        "name": "工序名称",
        "time": "节拍(秒)",
        "workers": "人数",
        "capacity": capacity_heading(unit),
    }
    for column_id, options in station_column_spec().items():
        tree.column(column_id, **options)
        tree.heading(column_id, text=headings[column_id], anchor=tk.W)


def place_dialog_on_screen(
    screen_w: int,
    screen_h: int,
    req_w: int,
    req_h: int,
    min_w: int = 640,
    min_h: int = 420,
    margin_x: int = 40,
    margin_y: int = 64,
) -> tuple:
    """把对话框宽高和坐标限制在屏幕内，标题栏和底边都留得住。"""
    screen_w = max(int(screen_w), 1)
    screen_h = max(int(screen_h), 1)
    avail_w = max(320, screen_w - margin_x)
    avail_h = max(280, screen_h - margin_y)
    width = min(max(int(req_w), min_w), avail_w)
    height = min(max(int(req_h), min_h), avail_h)
    # 屏幕比最小尺寸还小时继续缩小，避免把窗口顶到屏幕外。
    width = min(width, max(200, screen_w - 16))
    height = min(height, max(200, screen_h - 32))
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 2)
    return width, height, x, y


def _place_dialog(
    dialog: tk.Toplevel,
    req_w: int,
    req_h: int,
    *,
    min_w: int = 360,
    min_h: int = 220,
) -> None:
    """按屏幕边界夹紧并居中显示对话框，避免小屏裁切或负坐标。"""
    dialog.update_idletasks()
    width, height, x, y = place_dialog_on_screen(
        dialog.winfo_screenwidth(),
        dialog.winfo_screenheight(),
        req_w,
        req_h,
        min_w=min_w,
        min_h=min_h,
    )
    dialog.geometry(f"{width}x{height}+{x}+{y}")


ALERT_SEVERITY_LABELS = {
    "critical": "严重",
    "warning": "警告",
    "info": "信息",
}


def format_alert_entry(alert: Alert) -> str:
    """格式化单条分析提醒为纯中文文本，消除英文 [CRITICAL]/[WARNING]/[INFO]。"""
    time_str = f"{alert.timestamp_minutes:.1f}分钟"
    icon = ALERT_ICONS.get(alert.severity, "•")
    level = ALERT_SEVERITY_LABELS.get(alert.severity, "提醒")
    text = f"[{time_str}] {icon} [{level}] {alert.message}\n"
    if alert.suggestion:
        text += f"  建议：{alert.suggestion}\n"
    return text + "\n"


def parse_float_field(raw: str, field_name: str, *, allow_empty: bool = False):
    """解析表单浮点输入，失败时抛出指明中文栏位的 ValueError。"""
    text = str(raw or "").strip()
    if not text:
        if allow_empty:
            return None
        raise ValueError(f"「{field_name}」不能为空")
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"「{field_name}」必须是有效数字（当前输入：{text}）")
    if not math.isfinite(value):
        raise ValueError(f"「{field_name}」必须是有限数值")
    return value


def parse_int_field(raw: str, field_name: str) -> int:
    """解析表单整数输入，失败时抛出指明中文栏位的 ValueError。"""
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"「{field_name}」不能为空")
    try:
        value = float(text)
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError("not integer")
        return int(value)
    except ValueError:
        raise ValueError(f"「{field_name}」必须是整数（当前输入：{text}）")


def default_changeover_minutes(station: Optional[Station]) -> str:
    """停机切换弹窗默认时长：优先取所选工序切换时间（>0），否则回退 45 分钟。"""
    if station is not None:
        raw = getattr(station, "changeover_time", 0) or 0
        try:
            minutes = float(raw)
            if math.isfinite(minutes) and minutes > 0:
                return str(int(round(minutes)))
        except (TypeError, ValueError):
            pass
    return "45"


def history_actual_cost_text(kpis) -> str:
    """历史表「本次」列只读 actual_unit_cost；未仿真的快照没有该字段。"""
    if not isinstance(kpis, dict) or "actual_unit_cost" not in kpis:
        return "无法计算"
    return format_actual_unit_cost(kpis.get("actual_unit_cost"))


def describe_history_storage() -> str:
    """说明历史文件在应用支持目录，避免用户去仓库 configs 里找。"""
    folder = get_app_data_dir()
    return (
        "目的：查看跨运行 KPI 变化趋势，评估优化效果。\n"
        "记录时机：点击「记录当前产线」立即记录；"
        "仿真完成或「计算本班结果」后自动记录。\n"
        f"历史保存在应用支持目录（当前：{folder}）中的 run_history.json，最多 200 条。"
        "该目录随操作系统变化，不要到项目仓库里查找。"
    )


def validate_station_in_line(production_line, station, replace_id=None):
    """在产线副本上替换或追加工序，再走现有产线校验。"""
    if production_line is not None:
        probe = copy.deepcopy(production_line)
    else:
        probe = ProductionLine("新产线")
    replacement = copy.deepcopy(station)
    if replace_id is None:
        probe.add_station(replacement)
    else:
        replaced = False
        for index, existing in enumerate(probe.stations):
            if existing.id == replace_id:
                probe.stations[index] = replacement
                replaced = True
                break
        if not replaced:
            probe.add_station(replacement)
    return validate_production_line(probe)


SCENARIO_COMPARE_HELP = (
    "目的：一次最多对比 3 个已保存方案的 KPI，并给出推荐。\n"
    "方案库最多保存 5 个；一次对比的上限是 3 个，与方案库上限不同。\n"
    "推荐依据：默认按预计单位人工成本最低推荐。\n"
    "差异列 = 各方案相对第一个方案（基准）的差值。"
)

SWEEP_HELP = (
    "目的：对同一参数的一组取值批量仿真，观察产出/成本/UPPH 变化。\n"
    "参数：工序人数 / 机台数量 / 机台节拍（秒）/ OEE / 班次时长（小时），"
    "选择后自动给出常用取值建议。\n"
    "作用工序：下拉选择要试算的工序（列表显示 工序ID+名称，"
    "如 s01 零件装配）；选“空=瓶颈”则自动作用于瓶颈工序。\n"
    "取值列表：该参数要试的几个档位，每个取值运行一次仿真，"
    "如 1,2,3 表示三档。\n"
    "仿真时长：每次仿真的模拟时长，默认取当前产线班次。\n"
    "列含义：本次总产出是仿真末端良品；预计日产量和预计 UPPH 来自当前配置公式；"
    "本次单位人工成本 = 本次人工 ÷ 末端良品，零产出显示「无法计算」。"
)

CHANGEOVER_HELP = (
    "作用：仿真运行中模拟一次换型停机（如更换型号或规格，"
    "硬件模板常见于零件装配、功能测试），观察对上下游与产出的影响。\n"
    "选择工序：下拉已列出全部工序（ID+名称），无需在画布或"
    "工序列表中寻找；确认后该工序会在画布上高亮。\n"
    "确认只提交请求；当前加工完成后开始换型，不中断在制品。"
    "空闲工序会立即换型，暂停状态下需恢复仿真后执行。"
)

OEE_INPUT_HINT = "确定性节拍折减，不是经典可用×性能×质量，也不是随机停机。"

# 关于、帮助和主路径共用同一段边界，避免各处各写一套承诺。
PRODUCT_SCOPE_TEXT = (
    "【本工具回答】这条线理论上能不能扛：产能、瓶颈，以及加人、节拍、OEE 的试算。\n"
    "【本工具不回答】这张单能不能交：没有订单、MPS 或交期承诺。\n"
    "【主路径】打开配置 → 计算本班结果 → 看瓶颈与报告。"
    "墙钟动画（「开始仿真」）是可选演示，不改变计算口径。"
)

# 技能矩阵和洁净区仍会随 JSON/Excel 保存，但不能让界面看起来像能派工。
DATA_FIELD_NOTE = "技能矩阵、洁净区：数据字段，本版不参与派工/界面编辑。"


def format_liquid_readonly_summary(line) -> str:
    """液体批次只读摘要。主界面不编辑配方、罐容或换型矩阵。

    向导完成页和主界面共用这段文字，避免一处说能改、另一处说不能改。
    """
    if line is None or getattr(line, "production_type", None) != ProductionType.LIQUID_FILLING:
        return ""
    lines = [
        "【液体批次只读摘要】",
        "主界面不能修改配方、收率、罐容或换型矩阵。修改请用 Excel 模板再导入。",
    ]
    recipes = list(getattr(line, "recipes", []) or [])
    if not recipes:
        lines.append("配方：未配置")
    for recipe in recipes:
        ingredients = getattr(recipe, "ingredients", None) or {}
        ingredient_text = "、".join(
            f"{name} {quantity:g}" for name, quantity in ingredients.items()
        ) or "未列原料"
        lines.append(
            f"配方 {recipe.name}：批次量 {recipe.batch_volume_l:g} 千克，"
            f"收率 {recipe.yield_rate:.1%}，原料 {ingredient_text}"
        )
    tanks = list(getattr(line, "tanks", []) or [])
    if not tanks:
        lines.append("储罐：未配置")
    for tank in tanks:
        lines.append(f"储罐 {tank.name}（{tank.id}）：罐容 {tank.capacity_l:g} 千克")
    batches = list(getattr(line, "batches", []) or [])
    if not batches:
        lines.append("批次：未配置")
    else:
        shown = batches[:6]
        points = "；".join(
            f"{batch.id} / {batch.recipe_name} / {batch.quantity_l:g} 千克"
            for batch in shown
        )
        hidden = len(batches) - len(shown)
        suffix = f"；另有 {hidden} 个批次" if hidden else ""
        lines.append(f"批次要点：{points}{suffix}")
    pairs = []
    matrix = getattr(line, "changeover_matrix", None) or {}
    for source, targets in matrix.items():
        if not isinstance(targets, dict):
            continue
        for target, minutes in targets.items():
            pairs.append(f"{source}→{target} {minutes:g} 分钟")
    if pairs:
        lines.append("换型矩阵（只读）：" + "；".join(pairs[:8]))
    else:
        lines.append("换型矩阵：未定义。主界面不能编辑。")
    return "\n".join(lines)


def scrollable_form(parent, padding=15):
    """A resizable form whose controls remain reachable on small displays."""
    container = ttk.Frame(parent)
    container.pack(fill=tk.BOTH, expand=True)
    canvas = tk.Canvas(container, bg=COLORS['surface'],
                       highlightthickness=0, takefocus=False)
    scrollbar = ttk.Scrollbar(container, orient=tk.VERTICAL, command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    content = ttk.Frame(canvas, padding=padding)
    window = canvas.create_window((0, 0), window=content, anchor="nw")
    content.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
    # 键盘走到视口外的字段时，把它滚进可见区域。
    def reveal(event):
        widget = event.widget
        if not str(widget).startswith(str(content)):
            return
        canvas.update_idletasks()
        top = widget.winfo_rooty() - content.winfo_rooty()
        bottom = top + widget.winfo_height()
        visible_top = canvas.canvasy(0)
        if top < visible_top or bottom > visible_top + canvas.winfo_height():
            height = max(1, content.winfo_reqheight())
            canvas.yview_moveto(max(0, top - 20) / height)

    def wheel(event):
        # 指针停在输入框上时，事件发生在子控件，不会冒泡到对话框本身。
        # Linux 滚轮是 Button-4/5，没有 MouseWheel 的 delta。
        if not str(event.widget).startswith(str(container)):
            return
        try:
            if content.winfo_reqheight() <= canvas.winfo_height():
                return
        except tk.TclError:
            return
        number = getattr(event, "num", None)
        delta = getattr(event, "delta", 0) or 0
        if number == 4 or delta > 0:
            steps = -1
        elif number == 5 or delta < 0:
            steps = 1
        else:
            return
        canvas.yview_scroll(steps, "units")
        return "break"

    bound = set()

    def bind_wheel(widget):
        path = str(widget)
        if path not in bound:
            bound.add(path)
            widget.bind("<MouseWheel>", wheel, add="+")
            widget.bind("<Button-4>", wheel, add="+")
            widget.bind("<Button-5>", wheel, add="+")
        for child in widget.winfo_children():
            bind_wheel(child)

    def bind_later(_event=None):
        bind_wheel(container)

    parent.bind("<FocusIn>", reveal, add="+")
    # 字段是函数返回后才 grid 上去的，内容区尺寸变化时再补绑滚轮。
    content.bind("<Configure>", bind_later, add="+")
    container.after_idle(bind_later)
    return content


def fuzzy_contains(text: str, query: str) -> bool:
    """
    模糊匹配（V3.3.3 术语搜索）

    - 子串匹配：query 出现在 text 中（忽略大小写）；
    - 顺序匹配：query 的字符按顺序全部出现在 text 中（容忍缺字）。
    """
    text_lower = text.lower()
    query_lower = query.lower()
    if not query_lower:
        return True
    if query_lower in text_lower:
        return True
    position = 0
    for char in text_lower:
        if position < len(query_lower) and char == query_lower[position]:
            position += 1
    return position == len(query_lower)


def format_history_title(primary: str, comparison: str = "", reference=None) -> str:
    """Build a useful title even when there is no current-line reference."""
    title = primary + (f" vs {comparison}" if comparison else "")
    if reference is not None:
        title += f"（红虚线=当前值 {reference:.2f}）"
    return title


def build_template_line(key: str) -> ProductionLine:
    """
    按模板 key 创建产线（纯函数，供向导与测试复用）

    Args:
        key: simple / standard / complex / blank

    Returns:
        ProductionLine: 新产线
    """
    from src.models import CollaborationType

    line = ProductionLine("新产线")
    if key == "blank":
        return line

    for idx, (name, time, workers, mode) in enumerate(WizardDialog.TEMPLATES[key], 1):
        line.add_station(Station(
            id=f"s{idx:02d}",
            name=name,
            process_time=time,
            worker_count=workers,
            collaboration_type=(
                CollaborationType.PARALLEL if mode == "parallel" else CollaborationType.COLLABORATIVE
            ),
        ))
    return line


def station_edit_fields(production_type: ProductionType) -> set:
    """按执行模型开放能力；离散装配与包装共享机台和质检字段。"""
    quality = {'sampling_rate', 'defect_rate', 'rework_minutes', 'job_role'}
    if production_type == ProductionType.LIQUID_FILLING:
        return {'clean_time_minutes'} | quality
    return {'machine_takt'} | quality



JOB_ROLE_LABELS = {
    JobRole.MIXER.value: "调配工",
    JobRole.FILLING_OPERATOR.value: "灌装操作员",
    JobRole.QC_TECHNICIAN.value: "QC 化验员",
    JobRole.PACKAGING_OPERATOR.value: "包装机手",
    JobRole.CLEANER.value: "清洗工",
    JobRole.ASSEMBLER.value: "装配工",
    JobRole.TEST_OPERATOR.value: "测试员",
    JobRole.MAINTENANCE.value: "维修技术员",
    JobRole.GENERAL.value: "通用装配工",
}


class ConfigPanel(ttk.Frame):
    """
    配置面板 - 显示和管理工序列表
    
    功能：
    - 显示所有工序
    - 提供添加、编辑、删除按钮
    - 支持工序选择
    
    使用方式：
        panel = ConfigPanel(parent, on_add=add_callback, ...)
        panel.update_stations(stations)
    """
    
    def __init__(
        self,
        parent,
        on_add: Optional[Callable] = None,
        on_edit: Optional[Callable] = None,
        on_delete: Optional[Callable] = None,
        on_select: Optional[Callable] = None
    ):
        """
        初始化配置面板
        
        Args:
            parent: 父组件
            on_add: 添加工序回调函数
            on_edit: 编辑工序回调函数
            on_delete: 删除工序回调函数
            on_select: 选择工序回调函数
        """
        super().__init__(parent)
        
        # 回调函数
        self.on_add = on_add
        self.on_edit = on_edit
        self.on_delete = on_delete
        self.on_select = on_select
        
        # 当前选中的工序和产线引用（用于查找Station对象）
        self.selected_station: Optional[Station] = None
        self.production_line: Optional[Any] = None  # 保存产线引用，用于查找Station对象
        
        # 创建界面
        self._create_widgets()
    
    def _create_widgets(self) -> None:
        """创建界面组件"""
        # 标题 + 术语速查
        title_frame = ttk.Frame(self)
        title_frame.pack(fill=tk.X, pady=(2, 1))
        ttk.Label(title_frame, text="工序配置", style="Section.TLabel").pack(side=tk.LEFT, padx=5)
        self.production_type_label = ttk.Label(
            title_frame,
            text="类型：通用离散装配",
            foreground=COLORS['text_secondary'],
            font=(resolve_font_family(), 9),
        )
        self.production_type_label.pack(side=tk.LEFT, padx=8)
        self.btn_glossary = ttk.Button(
            title_frame,
            text="术语速查",
            width=8,
            command=self._open_glossary,
        )
        self.btn_glossary.pack(side=tk.RIGHT, padx=5)
        ToolTip(self.btn_glossary, "查看供应链关键术语说明")
        
        # 按钮框架
        button_frame = ttk.Frame(self)
        button_frame.pack(fill=tk.X, padx=5, pady=(2, 2))
        
        # 添加按钮
        self.btn_add = ttk.Button(button_frame, text="添加", command=self._btn_add)
        self.btn_add.pack(side=tk.LEFT, padx=2)
        ToolTip(self.btn_add, "添加新工序")

        # 编辑按钮
        self.btn_edit = ttk.Button(button_frame, text="编辑", command=self._btn_edit)
        self.btn_edit.pack(side=tk.LEFT, padx=2)
        ToolTip(self.btn_edit, "编辑选中工序")

        # 删除按钮
        self.btn_delete = ttk.Button(button_frame, text="删除", command=self._btn_delete)
        self.btn_delete.pack(side=tk.LEFT, padx=2)
        ToolTip(self.btn_delete, "删除选中工序")
        
        # 工序列表（使用Treeview显示）
        list_frame = ttk.Frame(self)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 创建Treeview（表格视图）
        columns = ('name', 'time', 'workers', 'capacity')
        self.tree = ttk.Treeview(list_frame, columns=columns, show='headings', height=12)
        # 表头默认居中；名称列被拉宽后标题会漂到列中间，这里改成和单元格一样靠左。
        apply_station_columns(self.tree)
        
        # 绑定选择与快捷编辑事件
        self.tree.bind('<<TreeviewSelect>>', self._on_select)
        self.tree.bind('<Double-1>', self._on_tree_activate)
        self.tree.bind('<Return>', self._on_tree_activate)
        self._editable = True
        
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar_x = ttk.Scrollbar(list_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=scrollbar.set, xscrollcommand=scrollbar_x.set)
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        scrollbar_x.grid(row=1, column=0, sticky="ew")
    
    def update_stations(self, stations: List[Station], production_line: Optional[Any] = None) -> None:
        """
        更新工序列表显示
        
        Args:
            stations: 工序列表
            production_line: 产线对象（可选，用于查找Station对象）
        """
        # 保存产线引用
        if production_line is not None:
            self.production_line = production_line
            self.set_production_type(production_line.production_type)
        
        # 记住更新前选中的工序 ID，刷新后尽量保留选中态
        previous_id = self.selected_station.id if self.selected_station else None

        # 清空现有数据
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # 重置选中状态
        self.selected_station = None
        
        # 添加新数据
        restored_item = None
        for station in stations:
            capacity = station.get_capacity()
            item = self.tree.insert(
                '',
                tk.END,
                values=(
                    station.name,
                    format_effective_takt(station),
                    station.worker_count,
                    f"{capacity:.0f}"
                ),
                tags=(station.id,)  # 使用ID作为tag，便于查找
            )
            if previous_id is not None and station.id == previous_id:
                restored_item = item
                self.selected_station = station
        if restored_item is not None:
            self.tree.selection_set(restored_item)
            self.tree.focus(restored_item)
            self.tree.see(restored_item)
    
    def get_selected_station(self) -> Optional[Station]:
        """
        获取选中的工序
        
        Returns:
            Optional[Station]: 选中的工序对象，如果没有选中返回None
        """
        return self.selected_station

    def select_station(self, station_id: str) -> None:
        """按 ID 选中工序列表中的一行（供画布单击联动）"""
        for item in self.tree.get_children():
            tags = self.tree.item(item, 'tags')
            if tags and tags[0] == station_id:
                self.tree.selection_set(item)
                self.tree.focus(item)
                self.tree.see(item)
                break
    
    def _btn_add(self) -> None:
        """添加按钮点击"""
        if self.on_add:
            self.on_add()
    
    def _btn_edit(self) -> None:
        """编辑按钮点击"""
        if self.on_edit:
            self.on_edit()
    
    def _btn_delete(self) -> None:
        """删除按钮点击"""
        if self.on_delete:
            self.on_delete()

    def _on_tree_activate(self, _event=None) -> None:
        """双击或回车编辑当前选中工序（运行锁定时忽略）。"""
        if not getattr(self, "_editable", True):
            return
        if self.selected_station is not None:
            self._btn_edit()

    def set_editable(self, enabled: bool) -> None:
        """切换工序编辑能力（仿真运行中禁用）"""
        self._editable = bool(enabled)
        state = tk.NORMAL if enabled else tk.DISABLED
        for btn in (self.btn_add, self.btn_edit, self.btn_delete):
            btn.config(state=state)

    def _open_glossary(self) -> None:
        """打开术语说明对话框"""
        GlossaryDialog(self.winfo_toplevel())

    def set_production_type(self, production_type: ProductionType) -> None:
        """更新生产类型标签"""
        label_map = {
            ProductionType.ASSEMBLY: "类型：通用离散装配",
            ProductionType.LIQUID_FILLING: "类型：液体批次",
            ProductionType.POUCH_PACKAGING: "类型：机台包装",
        }
        if hasattr(self, 'production_type_label'):
            self.production_type_label.config(
                text=label_map.get(production_type, "类型：通用离散装配")
            )

    def set_unit(self, unit: str) -> None:
        """按生产类型更新工序列表产能单位"""
        if hasattr(self, 'tree'):
            self.tree.heading('capacity', text=capacity_heading(unit), anchor=tk.W)
    
    def _on_select(self, event: tk.Event) -> None:
        """工序选择事件"""
        selection = self.tree.selection()
        if not selection:
            self.selected_station = None
            return
        
        # 获取选中的行
        item = selection[0]
        tags = self.tree.item(item, 'tags')
        if tags and len(tags) > 0:
            station_id = tags[0]
            
            # 从产线对象中查找Station对象
            if self.production_line:
                station = self.production_line.get_station(station_id)
                if station:
                    self.selected_station = station
                    
                    # 触发选择回调
                    if self.on_select:
                        self.on_select(station)
                else:
                    self.selected_station = None
            else:
                self.selected_station = None


class KPIDashboard(ttk.LabelFrame):
    """
    KPI仪表盘 - 显示关键绩效指标
    
    显示的KPI：
    - 瓶颈产能：产线最大产能
    - 日产量：预计日产量
    - 总成本：日人力成本
    - 单颗成本：单颗物料成本
    - 产线平衡率：产线平衡程度
    
    使用方式：
        dashboard = KPIDashboard(parent)
        dashboard.update_kpis({'bottleneck_capacity': 850, ...})
    """
    
    def __init__(self, parent):
        """初始化KPI仪表盘"""
        super().__init__(parent, text="产能与人力预估", padding=8)
        
        # KPI标签
        self.kpi_labels: Dict[str, ttk.Label] = {}
        self.kpi_name_labels: Dict[str, tk.Label] = {}
        self.kpi_unit_labels: Dict[str, tk.Label] = {}
        self.kpi_cells: Dict[str, tk.Frame] = {}
        
        # 创建界面
        self._create_widgets()
    
    def _create_widgets(self) -> None:
        """创建界面组件"""
        # 时间戳显示（第一行，单独显示）
        timestamp_frame = ttk.Frame(self)
        timestamp_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(timestamp_frame, text="仿真时间:", font=(resolve_font_family(), 10)).pack(side=tk.LEFT, padx=5)
        self.timestamp_label = ttk.Label(
            timestamp_frame,
            text="0.0 分钟",
            font=(resolve_font_family(), 12, 'bold'),
            foreground=COLORS['success']
        )
        self.timestamp_label.pack(side=tk.LEFT, padx=5)

        # 运行状态徽标
        self.run_state_label = ttk.Label(
            timestamp_frame,
            text="● 已停止",
            font=(resolve_font_family(), 10, 'bold'),
            foreground=COLORS['text_secondary'],
        )
        self.run_state_label.pack(side=tk.RIGHT, padx=5)
        
        # 分隔线
        separator = ttk.Separator(self, orient=tk.HORIZONTAL)
        separator.pack(fill=tk.X, pady=5)
        
        # 使用Grid布局，6列显示6个KPI（卡片化）
        kpis = [
            ('bottleneck_capacity', '预计瓶颈产能', '件/h'),
            ('daily_output', '预计日产量', '件'),
            ('total_cost', '预计日人工成本', '元'),
            ('unit_cost', '预计单位人工成本', '元/件'),
            ('balance_rate', '预计平衡率', '%'),
            ('upph', '预计 UPPH', '件/人·h')
        ]

        kpi_frame = ttk.Frame(self)
        kpi_frame.pack(fill=tk.BOTH, expand=True)

        family = resolve_font_family()
        for i, (key, label, unit) in enumerate(kpis):
            # 卡片容器
            cell = tk.Frame(
                kpi_frame,
                bg=COLORS['surface'],
                highlightbackground=COLORS['border'],
                highlightthickness=0,
                padx=10,
                pady=3,
            )
            cell.grid(row=0, column=i, sticky='nsew', padx=6, pady=4)
            kpi_frame.grid_columnconfigure(i, weight=1)
            self.kpi_cells[key] = cell

            # KPI 名称
            name_label = tk.Label(
                cell,
                text=label,
                bg=COLORS['surface'],
                fg=COLORS['text_secondary'],
                font=(family, 9),
            )
            name_label.pack()
            self.kpi_name_labels[key] = name_label

            # KPI 数值
            value_label = tk.Label(
                cell,
                text="--",
                bg=COLORS['surface'],
                fg=COLORS['text'],
                font=(family, -20, 'bold'),
            )
            value_label.pack()
            if key == 'total_cost':
                ToolTip(value_label, "日成本 = 总人数 × 时薪 × 班次时长（元/天）")

            # 单位
            unit_label = tk.Label(
                cell,
                text=unit,
                bg=COLORS['surface'],
                fg=COLORS['text_secondary'],
                font=(family, 8),
            )
            unit_label.pack()
            self.kpi_unit_labels[key] = unit_label

            self.kpi_labels[key] = value_label

        # V1.3 扩展 KPI 摘要行
        self.v13_label = ttk.Label(
            self,
            text="",
            font=(family, 9),
            foreground=COLORS['text_secondary'],
        )
        self.v13_label.pack(fill=tk.X, pady=(4, 0))
        self.actual_output_label = ttk.Label(
            self, text="本次仿真产出：--", foreground=COLORS['text_secondary'],
        )
        self.actual_output_label.pack(fill=tk.X, pady=(2, 0))
        self._kpi_frame = kpi_frame
        self._kpi_columns = 6
        self.bind("<Configure>", self._reflow_kpis)

    def _reflow_kpis(self, event):
        columns = 6 if event.width >= 640 else (3 if event.width >= 420 else 2)
        if columns == self._kpi_columns:
            return
        self._kpi_columns = columns
        for column in range(6):
            self._kpi_frame.grid_columnconfigure(column, weight=1 if column < columns else 0)
        for index, cell in enumerate(self.kpi_cells.values()):
            cell.grid(row=index // columns, column=index % columns, sticky="nsew", padx=3, pady=3)

    def _style_actual_output(self, state: str) -> None:
        """按空态/过期/有效实绩为本次仿真产出着色，帮助识别配置变化后的失效状态。"""
        label = getattr(self, "actual_output_label", None)
        if not isinstance(label, tk.Widget):
            return
        family = resolve_font_family()
        if state == "stale":
            label.config(foreground=COLORS['stale_text'], font=(family, -13, 'bold'))
        elif state == "valid":
            label.config(foreground=COLORS['text'], font=(family, -13, 'bold'))
        else:
            label.config(foreground=COLORS['text_secondary'], font=(family, -13))

    def clear_actual_output(self, reason="尚未仿真"):
        self.actual_output_label.config(text=f"本次仿真产出：--（{reason}）")
        self._style_actual_output("stale" if "配置已变化" in str(reason) else "empty")
        self.reset_timestamp()

    def update_actual_output(self, output: float) -> None:
        """Show simulated output separately from formula-based estimates."""
        unit = getattr(self, "current_unit", "件")
        value = f"{output:,.3f}".rstrip("0").rstrip(".") if output % 1 else f"{output:,.0f}"
        self.actual_output_label.config(text=f"本次仿真产出：{value} {unit}")
        self._style_actual_output("valid")
    
    def update_timestamp(self, minutes: float) -> None:
        """
        更新时间戳显示
        
        Args:
            minutes: 仿真时间（分钟）
        """
        if hasattr(self, 'timestamp_label'):
            self.timestamp_label.config(text=f"{minutes:.1f} 分钟")
    
    def reset_timestamp(self) -> None:
        """重置时间戳为0"""
        if hasattr(self, 'timestamp_label'):
            self.timestamp_label.config(text="0.0 分钟")

    def set_run_state(self, state: str) -> None:
        """
        更新运行状态徽标

        Args:
            state: running / paused / stopped
        """
        if not hasattr(self, 'run_state_label'):
            return
        state_map = {
            'running': ('● 运行中', COLORS['success']),
            'computing': ('● 计算中', COLORS['primary']),
            'paused': ('⏸ 已暂停', COLORS['warning']),
            'stopped': ('■ 已停止', COLORS['text_secondary']),
        }
        text, color = state_map.get(state, state_map['stopped'])
        self.run_state_label.config(text=text, foreground=color)
    
    def update_kpis(self, kpis: Dict[str, float]) -> None:
        """
        更新KPI显示
        
        Args:
            kpis: KPI字典，包含所有KPI值
        """
        # 更新瓶颈产能
        if 'bottleneck_capacity' in kpis:
            value = kpis['bottleneck_capacity']
            self.kpi_labels['bottleneck_capacity'].config(text=f"{value:.0f}")
        
        # 更新日产量
        if 'daily_output' in kpis:
            value = kpis['daily_output']
            self.kpi_labels['daily_output'].config(text=f"{value:.0f}")
        
        # 更新总成本
        if 'total_cost' in kpis:
            value = kpis['total_cost']
            self.kpi_labels['total_cost'].config(text=f"{value:.0f}")
        
        # 更新单颗成本
        if 'unit_cost' in kpis:
            value = kpis['unit_cost']
            self.kpi_labels['unit_cost'].config(text=f"{value:.2f}")
        
        # 更新平衡率
        if 'balance_rate' in kpis:
            value = kpis['balance_rate']
            self.kpi_labels['balance_rate'].config(text=f"{value*100:.1f}")
        
        # 更新UPPH
        if 'upph' in kpis:
            value = kpis['upph']
            self.kpi_labels['upph'].config(text=f"{value:.1f}")

    def update_v13_kpis(self, kpis: Dict[str, float]) -> None:
        """更新 V1.3 扩展 KPI 摘要（批次/收率/机台 OEE/单位成本）"""
        if not hasattr(self, 'v13_label'):
            return
        parts = []
        for key, label, fmt in [
            ('batch_cycle_min', '本次批次周期', '{:.1f} 分钟'),
            ('batch_pass_rate', '本次批次合格率', '{:.1%}'),
            ('yield_rate', '预计收率', '{:.1%}'),
            ('machine_oee', '预计机台OEE', '{:.1%}'),
            ('cost_per_liter', '本次人工元/千克', '{:.2f}'),
            ('cost_per_pouch', '本次人工元/单位', '{:.2f}'),
        ]:
            if key in kpis and kpis[key]:
                parts.append(f"{label}: {fmt.format(kpis[key])}")
        self.v13_label.config(text="  |  ".join(parts))

    def set_unit(self, unit: str) -> None:
        """按生产类型更新 KPI 计量单位（颗/千克/袋）"""
        if not hasattr(self, 'kpi_name_labels'):
            return
        label_map = {
            'bottleneck_capacity': ('预计瓶颈产能', f'{unit}/h'),
            'daily_output': ('预计日产量', unit),
            'total_cost': ('预计日人工成本', '元'),
            'unit_cost': ('预计单位人工成本', f'元/{unit}'),
            'balance_rate': ('预计平衡率', '%'),
            'upph': ('预计 UPPH', f'{unit}/人·h'),
        }
        self.current_unit = unit
        for key, (name, unit_text) in label_map.items():
            if key in self.kpi_name_labels:
                self.kpi_name_labels[key].config(text=name)
            if key in self.kpi_unit_labels:
                self.kpi_unit_labels[key].config(text=unit_text)

    def recolor(self, palette: dict) -> None:
        """按主题色板重绘 KPI 卡片（V3.0）"""
        for key, cell in self.kpi_cells.items():
            cell.config(bg=palette['surface'], highlightbackground=palette['border'])
            if key in self.kpi_name_labels:
                self.kpi_name_labels[key].config(bg=palette['surface'], fg=palette['text_secondary'])
            if key in self.kpi_labels:
                self.kpi_labels[key].config(bg=palette['surface'], fg=palette['text'])
            if key in self.kpi_unit_labels:
                self.kpi_unit_labels[key].config(bg=palette['surface'], fg=palette['text_secondary'])
        if hasattr(self, 'v13_label'):
            self.v13_label.config(foreground=palette['text_secondary'])


class AlertPanel(ttk.LabelFrame):
    """
    报警面板 - 显示各种报警信息
    
    报警类型：
    - 瓶颈警报：产线瓶颈工序
    - 浪费警报：产能过剩的工序
    - 堵塞警报：WIP堆积过多
    
    使用方式：
        panel = AlertPanel(parent)
        panel.add_alert(alert)
    """
    
    def __init__(self, parent):
        """初始化报警面板"""
        super().__init__(parent, text="分析提醒", padding=8)
        self._alerts: List[Alert] = []
        self._visible_alerts: List[Alert] = []
        self._collapsed = False

        # 头部：筛选 + 条数计数
        header = ttk.Frame(self)
        header.pack(fill=tk.X)
        self.filter_var = tk.StringVar(value="全部")
        self.filter_combo = ttk.Combobox(
            header,
            textvariable=self.filter_var,
            values=["全部", "严重", "警告", "信息"],
            width=4,
            state="readonly",
        )
        self.filter_combo.pack(side=tk.LEFT, padx=2)
        self.filter_combo.bind('<<ComboboxSelected>>', lambda e: self._apply_filter())
        self.count_label = ttk.Label(
            header,
            text="0 条",
            foreground=COLORS['text_secondary'],
            font=(resolve_font_family(), 9),
        )
        self.count_label.pack(side=tk.RIGHT, padx=4)

        actions = ttk.Frame(self)
        actions.pack(fill=tk.X, pady=(6, 4))
        self.btn_clear = ttk.Button(actions, text="清空", command=self._clear)
        self.btn_clear.pack(side=tk.LEFT, padx=2)
        ToolTip(self.btn_clear, "清空当前界面的提醒列表（不影响 KPI 历史）")
        self.btn_collapse = ttk.Button(
            actions, text="折叠", command=self._toggle_collapse
        )
        self.btn_collapse.pack(side=tk.LEFT, padx=2)
        self.btn_copy_alerts = ttk.Button(
            actions,
            text="复制",
            command=self._copy_alerts,
        )
        self.btn_copy_alerts.pack(side=tk.RIGHT)
        ToolTip(self.btn_copy_alerts, "复制当前筛选下的提醒文本到剪贴板")

        # 报警列表容器（Text + 垂直滚动条），便于折叠/展开整体控制
        self.body_frame = ttk.Frame(self)
        self.body_frame.pack(fill=tk.BOTH, expand=True)
        self.text_widget = tk.Text(
            self.body_frame, height=10, width=28, wrap=tk.WORD, bg=COLORS['surface'],
            fg=COLORS['text'], relief=tk.FLAT, borderwidth=0, highlightthickness=1,
            highlightbackground=COLORS['border'], highlightcolor=COLORS['focus'],
            padx=10, pady=10, font=(resolve_font_family(), -13), spacing3=6,
            selectbackground=COLORS['primary_soft'], insertbackground=COLORS['text'])
        self.scrollbar = ttk.Scrollbar(
            self.body_frame, orient=tk.VERTICAL, command=self.text_widget.yview
        )
        self.text_widget.configure(yscrollcommand=self.scrollbar.set)
        self.text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 配置文本样式与初始空态引导
        self.text_widget.tag_config('empty_hint', foreground=COLORS['text_secondary'])
        self._render()
    
    def add_alert(self, alert: Alert) -> None:
        """
        添加报警信息
        
        Args:
            alert: 报警对象
        """
        self._alerts.append(alert)
        self._render()

    def _filtered_alerts(self) -> List[Alert]:
        severity_map = {"全部": "all", "严重": "critical", "警告": "warning", "信息": "info"}
        target = severity_map.get(self.filter_var.get(), "all")
        if target == "all":
            return list(self._alerts)
        return [alert for alert in self._alerts if alert.severity == target]

    def _render(self) -> None:
        """按筛选条件渲染报警列表（V3.5.2：中文级别 + 空态提示 + 条数计数）"""
        self.text_widget.config(state=tk.NORMAL)
        self.text_widget.delete("1.0", tk.END)

        visible = self._filtered_alerts()
        self._visible_alerts = visible
        total = len(self._alerts)
        shown = len(visible)
        if hasattr(self, "count_label"):
            count_text = f"{total} 条" if shown == total else f"{shown}/{total} 条"
            self.count_label.config(text=count_text)

        if not visible:
            hint = (
                "暂无分析提醒。\n\n点击「计算本班结果」后，瓶颈、WIP 堆积、饥饿与堵塞提醒会显示在这里。"
                if total == 0
                else f"当前筛选「{self.filter_var.get()}」下暂无提醒（共 {total} 条，切回「全部」可查看）。"
            )
            self.text_widget.insert("1.0", hint, ("empty_hint",))
            self.text_widget.config(state=tk.DISABLED)
            return

        for alert in visible:
            color = get_alert_color(alert.severity)
            text = format_alert_entry(alert)
            start_pos = self.text_widget.index(tk.END)
            self.text_widget.insert(tk.END, text)
            end_pos = self.text_widget.index(tk.END)
            self.text_widget.tag_add(alert.severity, start_pos, end_pos)
            self.text_widget.tag_config(alert.severity, foreground=color)

        self.text_widget.see(tk.END)
        self.text_widget.config(state=tk.DISABLED)

    def clear(self) -> None:
        """清空报警信息"""
        self._alerts = []
        self._visible_alerts = []
        self._render()

    def _apply_filter(self) -> None:
        """应用报警级别筛选"""
        self._render()

    def _clear(self) -> None:
        """清空按钮。确认后再清，避免误删刚算出的本班报警。"""
        if self._alerts and not messagebox.askyesno(
            "确认清空",
            "确定清空当前报警？此操作只影响界面，不删除 KPI 历史。",
            parent=self.winfo_toplevel(),
        ):
            return
        self.clear()

    def _toggle_collapse(self) -> None:
        """折叠/展开报警列表"""
        self._collapsed = not self._collapsed
        if self._collapsed:
            self.body_frame.pack_forget()
            self.btn_collapse.config(text="展开")
        else:
            self.body_frame.pack(fill=tk.BOTH, expand=True)
            self.btn_collapse.config(text="折叠")

    def _copy_alerts(self) -> None:
        """一键复制当前筛选下的全部真实报警文本到剪贴板（不复制空态提示）"""
        visible = getattr(self, "_visible_alerts", None)
        if visible is None:
            visible = self._filtered_alerts()
        content = "".join(format_alert_entry(alert) for alert in visible).strip()
        if not content:
            messagebox.showinfo("提示", "当前没有可复制的提醒信息")
            return
        top = self.winfo_toplevel()
        top.clipboard_clear()
        top.clipboard_append(content)
        self.btn_copy_alerts.config(text="已复制")

        def _restore_copy_label() -> None:
            try:
                if self.btn_copy_alerts.winfo_exists():
                    self.btn_copy_alerts.config(text="复制")
            except tk.TclError:
                pass

        self.after(1200, _restore_copy_label)

    def recolor(self) -> None:
        """按当前主题刷新报警级别颜色（V3.0）"""
        for severity in ('critical', 'warning', 'info'):
            try:
                self.text_widget.tag_config(severity, foreground=get_alert_color(severity))
            except Exception:
                pass


class StationDialog:
    """
    工序编辑对话框 - 用于添加或编辑工序
    
    这是一个模态对话框，用户输入工序参数后点击确定
    
    使用方式：
        dialog = StationDialog(parent, title="添加工序")
        if dialog.result:
            station = dialog.result  # 获取创建的工序对象
    """
    
    def __init__(self, parent, title: str = "编辑工序", station: Optional[Station] = None, production_line: Optional[Any] = None):
        """
        初始化对话框
        
        Args:
            parent: 父窗口
            title: 对话框标题
            station: 要编辑的工序对象（如果为None则是添加模式）
            production_line: 产线对象（用于生成新ID）
        """
        self.result: Optional[Station] = None  # 对话框结果
        self.production_line = production_line  # 保存产线引用
        self.station = station  # 保存原始station引用（如果是编辑模式）
        self.line_type = (
            production_line.production_type
            if production_line is not None
            else ProductionType.ASSEMBLY
        )
        
        # 创建对话框窗口
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        screen_h = parent.winfo_screenheight()
        # 默认高一些，让「人员效率 / 缓冲区容量」不用先滚动就能看到。
        self.dialog.geometry(f"660x{min(920, max(720, screen_h - 140))}")
        self.dialog.transient(parent)  # 设置为父窗口的子窗口
        self.dialog.grab_set()  # 模态对话框
        
        # 创建输入字段
        self._create_widgets(station)
        # V3.0 键盘可达：Esc 取消，Enter 确定
        self.dialog.bind('<Escape>', lambda e: self._btn_cancel())
        self.dialog.bind('<Return>', lambda e: self._btn_ok())
        
        # 居中显示并夹紧屏幕边界
        _place_dialog(
            self.dialog,
            660,
            min(920, max(720, screen_h - 140)),
            min_w=560,
            min_h=480,
        )
        
        # 等待对话框关闭
        self.dialog.wait_window()
    
    def _create_widgets(self, station: Optional[Station]) -> None:
        """分组双列表单；仅表单体滚动，标题和保存操作保持可见。"""
        header = ttk.Frame(self.dialog, padding=(24, 18))
        header.pack(fill=tk.X)
        ttk.Label(header, text="编辑工序" if station else "添加工序",
                  style="Heading.TLabel").pack(anchor=tk.W)
        ttk.Label(header, text="配置加工能力、岗位与质量参数",
                  foreground=COLORS['text_secondary']).pack(anchor=tk.W, pady=(6, 0))
        ttk.Separator(self.dialog).pack(fill=tk.X)
        footer = ttk.Frame(self.dialog, padding=(24, 14))
        footer.pack(side=tk.BOTTOM, fill=tk.X)
        self.save_button = ttk.Button(
            footer, text="保存修改", command=self._btn_ok, style="Primary.TButton")
        self.save_button.pack(side=tk.RIGHT)
        ttk.Button(footer, text="取消", command=self._btn_cancel).pack(side=tk.RIGHT, padx=8)
        main_frame = scrollable_form(self.dialog, padding=24)
        for column in (0, 1):
            main_frame.columnconfigure(column, weight=1, uniform='fields')

        def section(text, row):
            ttk.Label(main_frame, text=text, style="Section.TLabel").grid(
                row=row, column=0, columnspan=2, sticky=tk.W, pady=(12, 12))

        def field(text, variable, row, column, values=None):
            label = ttk.Label(main_frame, text=text, foreground=COLORS['text_secondary'])
            label.grid(row=row, column=column, sticky=tk.W, padx=(0, 18), pady=(2, 7))
            if values is None:
                widget = ttk.Entry(main_frame, textvariable=variable, width=22)
            else:
                widget = ttk.Combobox(main_frame, textvariable=variable, values=values,
                                      state='readonly', width=20)
            widget.grid(row=row + 1, column=column, sticky=tk.EW, padx=(0, 18), pady=(0, 13))
            return label, widget

        self.name_var = tk.StringVar(value=station.name if station else "")
        self.time_var = tk.StringVar(value=str(station.process_time) if station else "30")
        self.workers_var = tk.StringVar(value=str(station.worker_count) if station else "1")
        self.mode_var = tk.StringVar(
            value=station.collaboration_type.value if station else "parallel")
        self.oee_var = tk.StringVar(value=str(station.oee) if station else "0.85")
        self.efficiency_var = tk.StringVar(
            value=str(station.efficiency) if station else "0.95")
        self.buffer_capacity_var = tk.StringVar(
            value=str(station.buffer_capacity) if station else "100")
        self._role_label_to_value = {label: role for role, label in JOB_ROLE_LABELS.items()}
        current_role = station.job_role.value if station else JobRole.GENERAL.value
        self.job_role_var = tk.StringVar(value=JOB_ROLE_LABELS[current_role])
        self.machine_takt_var = tk.StringVar(
            value=str(station.machine_takt) if station and station.machine_takt else "")
        self.machine_count_var = tk.StringVar(value=str(station.machine_count) if station else "1")
        self.min_takt_var = tk.StringVar(
            value=str(station.min_machine_takt) if station and station.min_machine_takt else "")
        self.changeover_var = tk.StringVar(value=str(station.changeover_time) if station else "0")
        self.clean_time_var = tk.StringVar(value=str(station.clean_time_minutes) if station else "0")
        self.sampling_var = tk.StringVar(value=str(station.sampling_rate) if station else "0")
        self.defect_var = tk.StringVar(value=str(station.defect_rate) if station else "0")
        self.rework_var = tk.StringVar(value=str(station.rework_minutes) if station else "0")

        section("基本信息", 0)
        _, name_entry = field("工序名称", self.name_var, 1, 0)
        self.job_role_label, self.job_role_combo = field(
            "岗位", self.job_role_var, 1, 1, list(JOB_ROLE_LABELS.values()))
        section("加工能力", 3)
        field("单件加工时间 / 秒", self.time_var, 4, 0)
        field("人员数量 / 人", self.workers_var, 4, 1)
        ttk.Label(main_frame, text="人工协作方式", foreground=COLORS['text_secondary']).grid(
            row=6, column=0, sticky=tk.W, pady=(2, 7))
        modes = ttk.Frame(main_frame)
        modes.grid(row=7, column=0, sticky=tk.W, pady=(0, 13))
        for value, text in [('parallel', '并联'), ('collaborative', '协同')]:
            ttk.Radiobutton(modes, text=text, variable=self.mode_var, value=value).pack(
                side=tk.LEFT, padx=(0, 14))
        # 旁注必须看得见。只放在悬停提示里，用户会把输入 OEE 当成经典三项乘积。
        oee_label = ttk.Label(
            main_frame, text="设备综合效率 OEE / 0–1",
            foreground=COLORS['text_secondary'],
        )
        oee_label.grid(row=6, column=1, sticky=tk.W, padx=(0, 18), pady=(2, 7))
        oee_holder = ttk.Frame(main_frame)
        oee_holder.grid(row=7, column=1, sticky=tk.EW, padx=(0, 18), pady=(0, 13))
        oee_entry = ttk.Entry(oee_holder, textvariable=self.oee_var, width=22)
        oee_entry.pack(anchor=tk.W)
        ttk.Label(
            oee_holder, text=OEE_INPUT_HINT, wraplength=250, justify=tk.LEFT,
            foreground=COLORS['text_secondary'],
        ).pack(anchor=tk.W, pady=(4, 0))
        ToolTip(oee_entry, OEE_INPUT_HINT)
        self.machine_takt_label, self.machine_takt_entry = field(
            "机台节拍 / 秒", self.machine_takt_var, 8, 0)
        self.machine_count_label, self.machine_count_entry = field(
            "机台数量 / 台", self.machine_count_var, 8, 1)
        if self.line_type != ProductionType.LIQUID_FILLING:
            _, entry = field("最低机台节拍 / 秒", self.min_takt_var, 10, 0)
            ToolTip(entry, "现场可行下界；留空不授权优化器缩短当前节拍。")
        field("每班计划换型 / 分钟", self.changeover_var, 10, 1)
        ToolTip(self.machine_count_entry, "机台台数决定设备能力，人数用于岗位与人工成本。")
        _, efficiency_entry = field("人员效率 / 0–1", self.efficiency_var, 12, 0)
        ToolTip(efficiency_entry, "技能与疲劳对节拍的确定性折减，和 OEE 相乘后进入产能。")
        field("缓冲区容量", self.buffer_capacity_var, 12, 1)
        section("质量与返工", 14)
        self.sampling_label, self.sampling_entry = field(
            "抽检比例 / 0–1", self.sampling_var, 15, 0)
        self.defect_label, self.defect_entry = field(
            "缺陷率 / 0–1", self.defect_var, 15, 1)
        self.rework_label, self.rework_entry = field(
            "原工序返工时间 / 分钟", self.rework_var, 17, 0)
        self.clean_time_label, self.clean_time_entry = field(
            "清洗时间 / 分钟", self.clean_time_var, 17, 1)
        self._apply_type_fields()
        name_entry.focus_set()

    def _apply_type_fields(self) -> None:
        """
        按生产类型显示/隐藏 V1.3 字段（标签与输入框成对隐藏）

        映射见 station_edit_fields()。
        """
        visible = station_edit_fields(self.line_type)
        fields = {
            'job_role': (self.job_role_label, self.job_role_combo),
            'machine_takt': (self.machine_takt_label, self.machine_takt_entry),
            'clean_time_minutes': (self.clean_time_label, self.clean_time_entry),
            'sampling_rate': (self.sampling_label, self.sampling_entry),
            'defect_rate': (self.defect_label, self.defect_entry),
            'rework_minutes': (self.rework_label, self.rework_entry),
        }
        for key, (label, entry) in fields.items():
            if key in visible:
                label.grid()
                entry.grid()
                entry.config(state="readonly" if isinstance(entry, ttk.Combobox) else tk.NORMAL)
            else:
                label.grid_remove()
                entry.grid_remove()
        for widget in (self.machine_count_label, self.machine_count_entry):
            if self.line_type != ProductionType.LIQUID_FILLING:
                widget.grid()
            else:
                widget.grid_remove()
    
    def _btn_ok(self) -> None:
        """确定按钮点击"""
        try:
            # 获取输入值（使用中文解析辅助，报错精确到字段名）
            name = self.name_var.get().strip()
            process_time = parse_float_field(self.time_var.get(), "单件加工时间")
            worker_count = parse_int_field(self.workers_var.get(), "人员数量")
            oee = parse_float_field(self.oee_var.get(), "设备综合效率 OEE")
            mode = CollaborationType(self.mode_var.get())
            job_role = JobRole(
                self._role_label_to_value.get(
                    self.job_role_var.get(), "general"
                )
            )

            # V1.3 可选字段
            machine_takt = parse_float_field(
                self.machine_takt_var.get(), "机台节拍", allow_empty=True
            )
            machine_count = parse_int_field(self.machine_count_var.get(), "机台数量")
            if machine_count < 1:
                raise ValueError("机台数量必须为正整数")
            changeover = parse_float_field(self.changeover_var.get(), "每班计划换型")
            if changeover < 0:
                raise ValueError("换型时间须为有限非负数")
            min_takt = parse_float_field(
                self.min_takt_var.get(), "最低机台节拍", allow_empty=True
            )
            if min_takt is not None and (
                    min_takt <= 0
                    or machine_takt is None or min_takt > machine_takt):
                raise ValueError("最低机台节拍须大于0且不高于当前机台节拍")
            clean_time = parse_float_field(
                self.clean_time_var.get() or "0", "清洗时间"
            )
            sampling = parse_float_field(
                self.sampling_var.get() or "0", "抽检比例"
            )
            defect = parse_float_field(
                self.defect_var.get() or "0", "缺陷率"
            )
            rework = parse_float_field(
                self.rework_var.get() or "0", "原工序返工时间"
            )
            efficiency = parse_float_field(self.efficiency_var.get(), "人员效率")
            buffer_capacity = parse_int_field(self.buffer_capacity_var.get(), "缓冲区容量")

            if machine_takt is not None and machine_takt <= 0:
                messagebox.showerror("错误", "机台节拍必须大于0")
                return
            if not 0 <= sampling <= 1 or not 0 <= defect <= 1:
                messagebox.showerror("错误", "抽检比例与缺陷率必须在0-1之间")
                return
            
            # 校验参数
            valid, error = validate_station(name, process_time, worker_count)
            if not valid:
                messagebox.showerror("错误", error)
                return
            
            # 校验OEE
            if not 0 <= oee <= 1:
                messagebox.showerror("错误", "OEE必须在0-1之间")
                return
            
            # 已经导入了Station类，直接使用即可
            
            # 生成工序ID（如果是添加模式）
            if self.station is None:  # 添加模式
                if self.production_line and self.production_line.stations:
                    # 基于现有工序数量生成ID
                    max_id = max([int(s.id.replace('s', '')) for s in self.production_line.stations if s.id.startswith('s') and s.id[1:].isdigit()], default=0)
                    station_id = f"s{max_id + 1:02d}"
                else:
                    station_id = "s01"
            else:  # 编辑模式，使用原有ID
                station_id = self.station.id
            
            self.result = Station(
                id=station_id,
                name=name,
                process_time=process_time,
                worker_count=worker_count,
                collaboration_type=mode,
                job_role=job_role,
                oee=oee,
                machine_takt=machine_takt,
                machine_count=machine_count,
                min_machine_takt=min_takt,
                changeover_time=changeover,
                efficiency=efficiency,
                buffer_capacity=buffer_capacity,
                bom=dict(self.station.bom) if self.station else {},
                cleanroom_zone=self.station.cleanroom_zone if self.station else "",
                clean_time_minutes=clean_time,
                sampling_rate=sampling,
                defect_rate=defect,
                rework_minutes=rework,
            )
            valid_line, line_error = validate_station_in_line(
                self.production_line,
                self.result,
                None if self.station is None else self.station.id,
            )
            if not valid_line:
                self.result = None
                messagebox.showerror("错误", line_error or "工序参数未通过产线校验")
                return
            
            # 关闭对话框
            self.dialog.destroy()
            
        except ValueError as e:
            messagebox.showerror("错误", f"输入格式错误：{e}")
        except Exception as e:
            messagebox.showerror("错误", f"创建工序失败：{e}")
    
    def _btn_cancel(self) -> None:
        """取消按钮点击"""
        self.dialog.destroy()


class ShiftConfigDialog:
    """
    班次配置对话框 - 用于配置班次时间和工时成本
    
    使用方式：
        dialog = ShiftConfigDialog(parent, shift_hours=8, break_minutes=60, worker_hourly_wage=20.0)
        if dialog.result:
            config = dialog.result  # 获取配置字典
    """
    
    def __init__(
        self,
        parent,
        shift_hours: int = 8,
        break_minutes: int = 60,
        worker_hourly_wage: float = 20.0
    ):
        """
        初始化对话框
        
        Args:
            parent: 父窗口
            shift_hours: 班次时长（小时）
            break_minutes: 休息时间（分钟）
            worker_hourly_wage: 工人时薪（元/小时）
        """
        self.result: Optional[Dict[str, Any]] = None  # 对话框结果
        
        # 创建对话框窗口（完整容纳底部日成本说明）
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("班次配置")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        # 创建输入字段
        self._create_widgets(shift_hours, break_minutes, worker_hourly_wage)
        # V3.0 键盘可达：Esc 取消，Enter 确定
        self.dialog.bind('<Escape>', lambda e: self._btn_cancel())
        self.dialog.bind('<Return>', lambda e: self._btn_ok())
        
        # 居中显示并限制在屏幕内
        _place_dialog(self.dialog, 390, 270, min_w=360, min_h=250)
        
        # 等待对话框关闭
        self.dialog.wait_window()
    
    def _create_widgets(self, shift_hours: int, break_minutes: int, worker_hourly_wage: float) -> None:
        """创建界面组件"""
        # 主框架（减小padding）
        main_frame = ttk.Frame(self.dialog, padding=15)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 班次时长（缩短输入框，width改为10）
        ttk.Label(main_frame, text="班次时长(小时):").grid(row=0, column=0, sticky=tk.W, pady=5, padx=5)
        self.shift_hours_var = tk.StringVar(value=str(shift_hours))
        shift_entry = ttk.Entry(main_frame, textvariable=self.shift_hours_var, width=10)
        shift_entry.grid(row=0, column=1, pady=5, padx=5, sticky=tk.W)
        
        # 休息时间
        ttk.Label(main_frame, text="休息时间(分钟):").grid(row=1, column=0, sticky=tk.W, pady=5, padx=5)
        self.break_minutes_var = tk.StringVar(value=str(break_minutes))
        break_entry = ttk.Entry(main_frame, textvariable=self.break_minutes_var, width=10)
        break_entry.grid(row=1, column=1, pady=5, padx=5, sticky=tk.W)
        
        # 工人时薪
        ttk.Label(main_frame, text="工人时薪(元/小时):").grid(row=2, column=0, sticky=tk.W, pady=5, padx=5)
        self.wage_var = tk.StringVar(value=str(worker_hourly_wage))
        wage_entry = ttk.Entry(main_frame, textvariable=self.wage_var, width=10)
        wage_entry.grid(row=2, column=1, pady=5, padx=5, sticky=tk.W)
        
        # 按钮框架（减小pady）
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=3, column=0, columnspan=2, pady=15)
        
        # 确定按钮
        btn_ok = ttk.Button(button_frame, text="确定", command=self._btn_ok, style="Primary.TButton")
        btn_ok.pack(side=tk.LEFT, padx=5)
        
        # 取消按钮
        btn_cancel = ttk.Button(button_frame, text="取消", command=self._btn_cancel)
        btn_cancel.pack(side=tk.LEFT, padx=5)
        
        # 聚焦到第一个输入框
        shift_entry.focus()

        # 日成本计算说明
        family = resolve_font_family()
        ttk.Label(
            main_frame,
            text="日成本 = 总人数 × 时薪 × 班次时长（不含休息扣减）",
            foreground=COLORS['text_secondary'],
            font=(family, 9),
        ).grid(row=4, column=0, columnspan=2, pady=(0, 5))
    
    def _btn_ok(self) -> None:
        """确定按钮点击"""
        try:
            # 复用 parse_shift_params：支持小数（如 8.0/7.5）且报错直指中文栏位
            shift_hours, break_minutes, worker_hourly_wage = parse_shift_params(
                self.shift_hours_var.get(),
                self.break_minutes_var.get(),
                self.wage_var.get(),
            )
            if shift_hours.is_integer():
                shift_hours = int(shift_hours)
            if break_minutes.is_integer():
                break_minutes = int(break_minutes)

            # 保存结果
            self.result = {
                'shift_hours': shift_hours,
                'break_minutes': break_minutes,
                'worker_hourly_wage': worker_hourly_wage
            }

            # 关闭对话框
            self.dialog.destroy()

        except ValueError as e:
            messagebox.showerror("参数错误", str(e), parent=self.dialog)
        except Exception as e:
            messagebox.showerror("错误", f"配置失败：{e}", parent=self.dialog)

    def _btn_cancel(self) -> None:
        """取消按钮点击：不保存，直接关闭对话框"""
        self.result = None
        self.dialog.destroy()


class SaveScenarioDialog:
    """
    保存方案对话框 - 用于保存当前产线配置为方案
    
    功能：
    - 输入方案名称（必填）
    - 输入方案描述（可选）
    - 验证名称是否重复
    - 检查方案数量限制（最多5个）
    
    使用方式：
        dialog = SaveScenarioDialog(parent, scenario_manager, production_line)
        if dialog.result:
            # 方案已保存
    """
    
    def __init__(self, parent, scenario_manager: ScenarioManager, production_line: ProductionLine):
        """
        初始化保存方案对话框
        
        Args:
            parent: 父窗口
            scenario_manager: 方案管理器
            production_line: 要保存的产线对象
        """
        self.scenario_manager = scenario_manager
        self.production_line = production_line
        self.result = None  # 保存结果：{'name': str, 'description': str} 或 None
        
        # 创建对话框窗口
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("保存方案")
        self.dialog.resizable(False, False)
        
        # 设置对话框为模态（阻塞父窗口）
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        # 创建界面（先创建界面，再计算位置）
        self._create_widgets()
        
        # 绑定回车键（焦点在多行描述框内时保留换行，不误触发提交）
        self.dialog.bind('<Return>', self._on_return_key)
        # V3.0 键盘可达：Esc 取消
        self.dialog.bind('<Escape>', lambda e: self._on_cancel())
        
        # 居中显示（相对于父窗口，而不是屏幕）
        # 必须在创建完所有widgets后调用update_idletasks()
        self.dialog.update_idletasks()
        
        # 获取父窗口位置和大小
        parent.update_idletasks()
        parent_x = parent.winfo_x()
        parent_y = parent.winfo_y()
        parent_width = parent.winfo_width()
        parent_height = parent.winfo_height()
        
        # 获取对话框大小
        dialog_width = self.dialog.winfo_width()
        dialog_height = self.dialog.winfo_height()
        
        # 计算居中位置（相对于父窗口）
        x = parent_x + (parent_width - dialog_width) // 2
        y = parent_y + (parent_height - dialog_height) // 2
        
        # 确保对话框不会超出屏幕
        screen_width = self.dialog.winfo_screenwidth()
        screen_height = self.dialog.winfo_screenheight()
        x = max(0, min(x, screen_width - dialog_width))
        y = max(0, min(y, screen_height - dialog_height))
        
        # 设置对话框位置
        self.dialog.geometry(f"{dialog_width}x{dialog_height}+{x}+{y}")
        
        # 等待对话框关闭
        self.dialog.wait_window()
    
    def _create_widgets(self) -> None:
        """创建界面组件"""
        # 主框架
        main_frame = ttk.Frame(self.dialog, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 方案名称输入
        ttk.Label(main_frame, text="方案名称:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.name_entry = ttk.Entry(main_frame, width=30)
        self.name_entry.grid(row=0, column=1, pady=5, padx=10)
        self.name_entry.focus()
        
        # 方案描述输入
        ttk.Label(main_frame, text="方案描述:").grid(row=1, column=0, sticky=tk.NW, pady=5)
        self.description_text = tk.Text(main_frame, width=30, height=4, wrap=tk.WORD)
        style_text_widget(self.description_text, padx=6, pady=4)
        self.description_text.grid(row=1, column=1, pady=5, padx=10, sticky=tk.EW)

        # 自定义保存路径（可选）
        ttk.Label(main_frame, text="保存位置(可选):").grid(row=2, column=0, sticky=tk.W, pady=5)
        path_frame = ttk.Frame(main_frame)
        path_frame.grid(row=2, column=1, pady=5, padx=10, sticky=tk.W)
        self.path_var = tk.StringVar(value="")
        self.path_entry = ttk.Entry(path_frame, textvariable=self.path_var, width=22)
        self.path_entry.pack(side=tk.LEFT)
        ttk.Button(path_frame, text="浏览...", command=self._browse_path).pack(side=tk.LEFT, padx=5)
        
        # 提示信息
        info_label = ttk.Label(
            main_frame,
            text=f"当前已保存 {self.scenario_manager.get_scenario_count()}/{self.scenario_manager.MAX_SCENARIOS} 个方案",
            font=(resolve_font_family(), 9),
            foreground=COLORS['text_secondary']
        )
        info_label.grid(row=3, column=0, columnspan=2, pady=10)
        
        # 按钮框架
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=4, column=0, columnspan=2, pady=10)
        
        ttk.Button(
            button_frame, text="确定", command=self._on_confirm, style="Primary.TButton"
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="取消", command=self._on_cancel).pack(side=tk.LEFT, padx=5)

    def _on_return_key(self, event=None):
        """在多行方案描述框内按回车保持换行，避免误提交。"""
        if event is not None and event.widget is self.description_text:
            return None
        self._on_confirm()
        return 'break'

    def _browse_path(self) -> None:
        """选择自定义保存路径（JSON）"""
        path = filedialog.asksaveasfilename(
            title="选择方案保存位置",
            defaultextension=".json",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")],
        )
        if path:
            self.path_var.set(path)
    
    def _on_confirm(self) -> None:
        """确认保存方案"""
        # 获取输入
        name = self.name_entry.get().strip()
        description = self.description_text.get("1.0", tk.END).strip()
        
        # 验证方案名称
        if not name:
            messagebox.showwarning("警告", "方案名称不能为空")
            return
        
        # 尝试保存方案
        success, error_msg = self.scenario_manager.save_scenario(
            name, self.production_line, description
        )
        
        if success:
            # 保存成功
            export_path = self.path_var.get().strip()
            if export_path:
                if not self.scenario_manager.export_scenario(name, export_path):
                    messagebox.showwarning("警告", "方案已保存到内部，但导出到自定义路径失败")
                    export_path = ""
            self.result = {
                'name': name,
                'description': description,
                'path': export_path or None,
            }
            self.dialog.destroy()
        else:
            # 保存失败，显示错误信息
            messagebox.showerror("错误", error_msg or "保存方案失败")
    
    def _on_cancel(self) -> None:
        """取消保存"""
        self.result = None
        self.dialog.destroy()


class ScenarioCompareDialog:
    """
    方案对比对话框 - 显示多个方案的KPI对比
    
    功能：
    - 显示所有方案的KPI对比表格
    - 计算并显示差异（相对于第一个方案）
    - 推荐最佳方案（单颗成本最低）
    
    使用方式：
        dialog = ScenarioCompareDialog(parent, scenario_manager, scenario_names)
        # 对话框会自动显示对比结果
    """
    
    def __init__(self, parent, scenario_manager: ScenarioManager, scenario_names: List[str]):
        """
        初始化方案对比对话框
        
        Args:
            parent: 父窗口
            scenario_manager: 方案管理器
            scenario_names: 要对比的方案名称列表（至少2个）
        """
        self.scenario_manager = scenario_manager
        self.scenario_names = scenario_names
        self.dialog = None
        self.export_rows: List[List[str]] = []
        # 先算对比。失败时不创建窗口，避免错误提示关掉后留下空白「方案对比」。
        try:
            self.comparison_data = scenario_manager.compare_scenarios(scenario_names)
        except Exception as exc:
            messagebox.showerror("错误", f"对比方案失败：{exc}", parent=parent)
            return

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("方案对比")
        self.dialog.geometry("900x680")
        self.dialog.resizable(True, True)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        first = self.scenario_manager.get_scenario(scenario_names[0])
        self.unit = first.production_line.get_unit() if first else "颗"
        
        # 创建界面（先创建界面，再计算位置）
        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        
        # 居中显示（相对于父窗口）
        self.dialog.update_idletasks()
        
        # 获取父窗口位置和大小
        parent.update_idletasks()
        parent_x = parent.winfo_x()
        parent_y = parent.winfo_y()
        parent_width = parent.winfo_width()
        parent_height = parent.winfo_height()
        
        # 获取对话框大小
        dialog_width = self.dialog.winfo_width()
        dialog_height = self.dialog.winfo_height()
        
        # 计算居中位置（相对于父窗口）
        x = parent_x + (parent_width - dialog_width) // 2
        y = parent_y + (parent_height - dialog_height) // 2
        
        # 确保对话框不会超出屏幕
        screen_width = self.dialog.winfo_screenwidth()
        screen_height = self.dialog.winfo_screenheight()
        x = max(0, min(x, screen_width - dialog_width))
        y = max(0, min(y, screen_height - dialog_height))
        
        # 设置对话框位置
        self.dialog.geometry(f"{dialog_width}x{dialog_height}+{x}+{y}")
    
    def _create_widgets(self) -> None:
        """创建界面组件"""
        # 主框架
        main_frame = ttk.Frame(self.dialog, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 标题
        title_label = ttk.Label(
            main_frame,
            text="方案对比",
            font=(resolve_font_family(), 14, 'bold')
        )
        title_label.pack(pady=10)
        
        # 表格最后再 pack，好把按钮和说明固定在窗口底部。
        table_frame = ttk.Frame(main_frame)
        
        # 创建Treeview表格
        # 列：指标 + 每个方案 + 差异列（每个方案相对于第一个方案的差异）
        columns = ['指标'] + self.scenario_names
        # 为每个非基准方案添加差异列
        for i, name in enumerate(self.scenario_names[1:], 1):
            columns.append(f'差异{i}')
        
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=15)
        
        # 设置列宽与表头（表头对齐与单元格一致，收起隐藏树列）
        self.tree.column('#0', width=0, minwidth=0, stretch=False)
        self.tree.column('指标', width=140, anchor=tk.W)
        for name in self.scenario_names:
            self.tree.column(name, width=110, anchor=tk.CENTER)
        for i in range(1, len(self.scenario_names)):
            self.tree.column(f'差异{i}', width=130, anchor=tk.W)
        
        # 设置列标题
        self.tree.heading('指标', text='指标', anchor=tk.W)
        for name in self.scenario_names:
            self.tree.heading(name, text=name, anchor=tk.CENTER)
        # 差异列标题
        for i, name in enumerate(self.scenario_names[1:], 1):
            self.tree.heading(f'差异{i}', text=f'{name} vs {self.scenario_names[0]}', anchor=tk.W)
        
        # 添加滚动条
        scrollbar_y = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar_x = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
        
        # 布局
        self.tree.grid(row=0, column=0, sticky='nsew')
        scrollbar_y.grid(row=0, column=1, sticky='ns')
        scrollbar_x.grid(row=1, column=0, sticky='ew')
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        
        # 填充数据
        self._populate_table()
        
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
        ttk.Button(button_frame, text="导出Excel", command=self._export_excel).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(button_frame, text="关闭", command=self.dialog.destroy).pack(side=tk.RIGHT)
        HelpSection(
            main_frame,
            "使用说明",
            SCENARIO_COMPARE_HELP,
        ).pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 4))
        if self.comparison_data.get('recommendation'):
            ttk.Label(
                main_frame,
                text=f"💡 推荐方案：{self.comparison_data['recommendation']}",
                font=(resolve_font_family(), 10, 'bold'),
                foreground=COLORS['success']
            ).pack(side=tk.BOTTOM, pady=(0, 6))
        table_frame.pack(fill=tk.BOTH, expand=True, pady=(4, 8))
    
    def _populate_table(self) -> None:
        """填充对比表格数据"""
        # KPI指标配置（指标键名, 显示名称, 单位, 格式化函数）
        unit = self.unit
        kpi_configs = [
            ('total_workers', '总人数', '人', lambda x: f"{int(x)}人"),
            ('bottleneck_capacity', '预计瓶颈产能', f'{unit}/h', lambda x: f"{x:.0f}"),
            ('daily_output', '预计日产量', unit, lambda x: f"{x:.0f}"),
            ('total_cost', '预计日人工成本', '元', lambda x: f"{x:.0f}"),
            ('unit_cost', '预计单位人工成本', f'元/{unit}', lambda x: f"{x:.2f}"),
            ('balance_rate', '预计平衡率', '%', lambda x: f"{x*100:.1f}%"),
            ('upph', '预计 UPPH', f'{unit}/人·h', lambda x: f"{x:.1f}")
        ]

        self.tree.tag_configure('even', background=COLORS['surface'])
        self.tree.tag_configure('odd', background=COLORS['bg'])
        
        # 遍历每个KPI指标
        for row_index, (metric_key, metric_name, unit, format_func) in enumerate(kpi_configs):
            # 查找对应的差异数据
            diff_data = next(
                (d for d in self.comparison_data['differences'] if d['metric_key'] == metric_key),
                None
            )
            
            if diff_data:
                # 构建行数据
                row_values = [f"{metric_name} ({unit})"]
                
                # 添加每个方案的值
                for scenario_data in self.comparison_data['scenarios']:
                    value = scenario_data['kpis'][metric_key]
                    row_values.append(format_func(value))
                
                # 添加差异列（每个非基准方案相对于第一个方案的差异）
                for i, diff_value in enumerate(diff_data['values'][1:], 1):
                    diff_abs = diff_value['diff_absolute']
                    diff_pct = diff_value['diff_percent']
                    
                    # 格式化差异文本
                    if abs(diff_abs) < 0.01:
                        diff_text = "无变化"
                    else:
                        sign = "+" if diff_abs > 0 else ""
                        diff_text = f"{sign}{format_func(diff_abs)} ({sign}{diff_pct:.1f}%)"
                    
                    row_values.append(diff_text)
                
                # 插入行
                self.tree.insert(
                    '', tk.END,
                    values=row_values,
                    tags=('even' if row_index % 2 == 0 else 'odd'),
                )
                
                # 根据差异设置颜色（改善=绿色，恶化=红色）
                # 注意：Treeview的颜色设置需要特殊处理，这里先不设置
                self.export_rows.append(row_values)

    def _export_excel(self) -> None:
        """按对比表格呈现方式导出 Excel（V3.3）"""
        try:
            import pandas as pd

            path = filedialog.asksaveasfilename(
                title="导出方案对比",
                defaultextension=".xlsx",
                initialfile="方案对比.xlsx",
                filetypes=[("Excel 文件", "*.xlsx")],
            )
            if not path:
                return
            headers = ['指标'] + list(self.scenario_names)
            for i in range(1, len(self.scenario_names)):
                headers.append(f'差异{i}（{self.scenario_names[i]} vs {self.scenario_names[0]}）')
            pd.DataFrame(self.export_rows, columns=headers).to_excel(path, index=False)
            messagebox.showinfo("成功", f"已导出：{path}")
        except Exception as e:
            messagebox.showerror("导出失败", f"{e}\n\n详细日志：logs/app.log")


class ScenarioManageDialog:
    """
    方案管理对话框（V3.3 合并方案对比）

    使用方式：
        dialog = ScenarioManageDialog(parent, scenario_manager, on_import=callback)
    - 导入方案：把所选方案加载到主界面
    - 删除方案：删除所选方案
    - 方案对比：切换对比模式 → 勾选最多 3 个 → 确认对比
    """

    def __init__(
        self,
        parent,
        scenario_manager: ScenarioManager,
        on_import=None,
    ):
        self.scenario_manager = scenario_manager
        self.on_import = on_import
        self.compare_mode = False
        self.checked: Dict[str, bool] = {}

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("方案管理 / 对比")
        self.dialog.geometry("780x640")
        self.dialog.minsize(720, 480)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self._img_unchecked = self._make_check_image(False)
        self._img_checked = self._make_check_image(True)

        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        self.dialog.bind('<Button-1>', self._on_tree_click)
        self.dialog.after_idle(self.tree.focus_set)

        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() // 2) - (self.dialog.winfo_width() // 2)
        y = (self.dialog.winfo_screenheight() // 2) - (self.dialog.winfo_height() // 2)
        self.dialog.geometry(f"+{x}+{y}")

    @staticmethod
    def _make_check_image(filled: bool) -> tk.PhotoImage:
        """生成 22x22 复选框图片（V3.3：增大点选与视觉面积）"""
        size = 22
        pixels = [[COLORS['surface']] * size for _ in range(size)]
        for i in range(size):
            pixels[0][i] = COLORS['connection']
            pixels[size - 1][i] = COLORS['connection']
            pixels[i][0] = COLORS['connection']
            pixels[i][size - 1] = COLORS['connection']
        if filled:
            for y in range(2, size - 2):
                for x in range(2, size - 2):
                    pixels[y][x] = COLORS['chart_primary']
            # 白色对勾
            for i in range(6):
                pixels[8 + i][5 + i] = COLORS['surface']
            for i in range(8):
                pixels[8 + i][12 - i] = COLORS['surface']
                pixels[7 + i][12 - i] = COLORS['surface']
        data = tuple(" ".join(row) for row in pixels)
        image = tk.PhotoImage(width=size, height=size)
        image.put(data)
        return image

    def _create_widgets(self) -> None:
        """创建界面组件"""
        main_frame = ttk.Frame(self.dialog, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        columns = ('name', 'created_at', 'description', 'unit_cost')
        self.tree = ttk.Treeview(
            main_frame, columns=columns, show='tree headings', height=14
        )
        self.tree.heading('#0', text='选择')
        self.tree.heading('name', text='方案名称')
        self.tree.heading('created_at', text='创建时间')
        self.tree.heading('description', text='描述')
        self.tree.heading('unit_cost', text='预计单位人工成本')
        self.tree.column('#0', width=0, stretch=False, anchor=tk.CENTER)
        self.tree.column('name', width=140)
        self.tree.column('created_at', width=140)
        self.tree.column('description', width=260)
        self.tree.column('unit_cost', width=110)
        self.selected_index: Optional[int] = None
        self.tree.bind(
            "<<TreeviewSelect>>",
            lambda e: setattr(
                self,
                "selected_index",
                self.tree.index(self.tree.selection()[0])
                if self.tree.selection()
                else None,
            ),
        )

        # 按钮栏先占住底部，列表再填充剩余高度，避免 480 高时把按钮裁出窗口。
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))
        ttk.Button(button_frame, text="导入方案", command=self._import_selected).pack(side=tk.LEFT)
        ttk.Button(button_frame, text="删除选中", command=self._delete_selected).pack(side=tk.LEFT)
        ttk.Button(button_frame, text="方案对比", command=self._toggle_compare).pack(side=tk.LEFT)
        self.btn_confirm_compare = ttk.Button(
            button_frame, text="确认对比", command=self._confirm_compare
        )
        ttk.Button(button_frame, text="关闭", command=self.dialog.destroy).pack(side=tk.RIGHT)

        self.compare_hint_var = tk.StringVar(value="")
        ttk.Label(
            main_frame,
            textvariable=self.compare_hint_var,
            foreground=COLORS["text_secondary"],
        ).pack(side=tk.BOTTOM, anchor=tk.W, fill=tk.X, pady=(6, 0))
        self.tree.pack(fill=tk.BOTH, expand=True)

        self._refresh()

    def _refresh(self) -> None:
        """刷新方案列表"""
        selection = self.tree.selection()
        selected_name = None
        if selection:
            tags = self.tree.item(selection[0], "tags")
            selected_name = tags[0] if tags else None
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.tree.tag_configure('even', background=COLORS['surface'])
        self.tree.tag_configure('odd', background=COLORS['bg'])
        selected_item = None
        for idx, name in enumerate(self.scenario_manager.list_scenarios()):
            scenario = self.scenario_manager.get_scenario(name)
            kpis = scenario.get_kpis()
            check_image = self._img_checked if self.checked.get(name) else self._img_unchecked
            item = self.tree.insert('', tk.END, values=(
                name,
                scenario.created_at,
                scenario.description,
                f"{kpis['unit_cost']:.3f}",
            ), image=check_image, text="", tags=(name, 'even' if idx % 2 == 0 else 'odd'))
            if selected_item is None or name == selected_name:
                selected_item = item
        if selected_item is not None:
            self.tree.selection_set(selected_item)
            self.tree.focus(selected_item)
            self.tree.see(selected_item)
        self.tree.focus_set()

    def _on_tree_click(self, event: tk.Event) -> None:
        """点击复选框列切换勾选状态（仅对比模式）"""
        if not self.compare_mode:
            return
        if self.tree.identify_region(event.x, event.y) not in ("cell", "tree"):
            return
        column = self.tree.identify_column(event.x)
        if column not in ("#0", "#1"):
            return
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        tags = self.tree.item(row_id, "tags")
        if not tags:
            return
        name = tags[0]
        self._toggle_check(name)

    def _toggle_check(self, name: str) -> None:
        """勾选/取消勾选，最多 3 个"""
        if self.checked.get(name):
            self.checked[name] = False
        else:
            if sum(1 for v in self.checked.values() if v) >= 3:
                messagebox.showwarning("提示", "最多只能对比 3 个方案")
                return
            self.checked[name] = True
        self._refresh()
        selected = self._selected_names()
        self.btn_confirm_compare.config(
            state=tk.NORMAL if len(selected) >= 2 else tk.DISABLED
        )
        self.compare_hint_var.set(
            f"已勾选 {len(selected)}/3：{'、'.join(selected) or '（点击左侧复选框勾选 2-3 个方案）'}"
        )

    def _selected_names(self) -> List[str]:
        return [
            name for name in self.scenario_manager.list_scenarios()
            if self.checked.get(name)
        ]

    def _toggle_compare(self) -> None:
        """切换对比模式：显示复选框与确认按钮"""
        self.compare_mode = not self.compare_mode
        width = 56 if self.compare_mode else 0
        self.tree.column('#0', width=width, stretch=False, anchor=tk.CENTER)
        if self.compare_mode:
            self.btn_confirm_compare.pack(side=tk.LEFT, padx=(4, 0))
            self.btn_confirm_compare.config(state=tk.DISABLED)
            self.compare_hint_var.set("点击左侧复选框勾选 2-3 个方案后点击「确认对比」")
        else:
            self.btn_confirm_compare.pack_forget()
            self.checked = {k: False for k in self.checked}
            self.compare_hint_var.set("")
        self._refresh()

    def _confirm_compare(self) -> None:
        """进入方案对比界面（最多 3 个）"""
        names = self._selected_names()
        if len(names) < 2:
            messagebox.showwarning("警告", "请至少勾选 2 个方案")
            return
        if len(names) > 3:
            messagebox.showwarning("警告", "最多只能对比 3 个方案")
            return
        ScenarioCompareDialog(self.dialog, self.scenario_manager, names)

    def _import_selected(self) -> None:
        """导入所选方案到主界面"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择一个方案")
            return
        tags = self.tree.item(selection[0], 'tags')
        if not tags:
            return
        name = tags[0]
        if self.on_import:
            if self.on_import(name):
                messagebox.showinfo("成功", f"已导入方案：{name}")
        else:
            messagebox.showinfo("提示", f"选中方案：{name}")

    def _delete_selected(self) -> None:
        """删除选中的方案"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择一个方案")
            return
        item = selection[0]
        tags = self.tree.item(item, 'tags')
        if not tags:
            return
        name = tags[0]
        if messagebox.askyesno("确认", f"确定删除方案 '{name}' 吗？"):
            ok, err = self.scenario_manager.delete_scenario(name)
            if ok:
                self._refresh()
            else:
                messagebox.showerror("错误", err or "删除失败")


class GlossaryDialog:
    """
    术语说明对话框 - 展示供应链关键术语与意义梗概

    使用方式：
        GlossaryDialog(parent)
    """

    def __init__(self, parent):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("术语说明")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        main_frame = ttk.Frame(self.dialog, padding=12)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            main_frame,
            text="供应链关键术语速查",
            font=(resolve_font_family(), 13, 'bold'),
        ).pack(anchor=tk.W, pady=(0, 8))

        search_frame = ttk.Frame(main_frame)
        search_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(search_frame, text="搜索:").pack(side=tk.LEFT, padx=(0, 4))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=30)
        self.search_entry.pack(side=tk.LEFT)
        self.search_entry.bind("<Return>", lambda e: self.search_entry.focus_set())
        self.search_var.trace_add("write", lambda *a: self._render())
        self.count_var = tk.StringVar(value=f"共 {len(GLOSSARY)} 条")
        ttk.Label(
            search_frame,
            textvariable=self.count_var,
            foreground=COLORS["text_secondary"],
        ).pack(side=tk.RIGHT)
        ttk.Label(
            main_frame,
            text="支持模糊搜索：输入关键词即可实时筛选（如 “罐容” 或 “WIP”）；点击条目下方显示完整说明",
            foreground=COLORS["text_secondary"],
        ).pack(anchor=tk.W, pady=(0, 6))

        # 底部关闭栏与完整释义预览先固定在底部，避免矮屏挤压关闭按钮或截断长说明。
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
        ttk.Button(button_frame, text="关闭", command=self.dialog.destroy).pack(side=tk.RIGHT)

        detail_frame = ttk.Frame(main_frame)
        detail_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
        ttk.Label(
            detail_frame,
            text="选中术语完整说明：",
            foreground=COLORS["text_secondary"],
            font=(resolve_font_family(), 9),
        ).pack(anchor=tk.W, pady=(0, 2))
        self.detail_text = tk.Text(
            detail_frame,
            height=3,
            wrap=tk.WORD,
            font=(resolve_font_family(), 10),
        )
        style_text_widget(self.detail_text, padx=8, pady=6)
        self.detail_text.config(state=tk.DISABLED)
        self.detail_text.pack(fill=tk.X)

        table_frame = ttk.Frame(main_frame)
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = ('term', 'meaning')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=10)
        self.tree.column('#0', width=0, minwidth=0, stretch=False)
        self.tree.heading('term', text='术语', anchor=tk.W)
        self.tree.heading('meaning', text='意义梗概', anchor=tk.W)
        self.tree.column('term', width=120, minwidth=90, stretch=False, anchor=tk.W)
        self.tree.column('meaning', width=460, minwidth=240, stretch=True, anchor=tk.W)
        self.tree.bind('<<TreeviewSelect>>', self._on_select_term)

        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self._render()

        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        _place_dialog(self.dialog, 660, 600, min_w=540, min_h=440)
        self.dialog.after_idle(self.search_entry.focus_set)

    def _set_detail(self, text: str) -> None:
        self.detail_text.config(state=tk.NORMAL)
        self.detail_text.delete("1.0", tk.END)
        self.detail_text.insert("1.0", text)
        self.detail_text.config(state=tk.DISABLED)

    def _on_select_term(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection:
            self._set_detail("点击上方术语行可查看完整释义。")
            return
        values = self.tree.item(selection[0], "values")
        if len(values) >= 2:
            self._set_detail(f"【{values[0]}】{values[1]}")

    def _render(self) -> None:
        """按关键词模糊筛选术语（V3.3.3）"""
        self.tree.delete(*self.tree.get_children())
        query = self.search_var.get().strip()
        count = 0
        first_item = None
        for term, meaning in GLOSSARY:
            if fuzzy_contains(f"{term} {meaning}", query):
                item = self.tree.insert("", tk.END, values=(term, meaning))
                if first_item is None:
                    first_item = item
                count += 1
        self.count_var.set(f"共 {count} / {len(GLOSSARY)} 条")
        if first_item is not None:
            self.tree.selection_set(first_item)
            self._on_select_term()
        else:
            self._set_detail("未找到匹配术语，请换个关键词重试。")


class AboutDialog:
    """
    关于对话框（V3.1）

    包含：版本/署名、隐私声明、免责声明、Bug 反馈与资助入口。
    """

    def __init__(self, parent):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("关于")
        self.dialog.geometry("600x660")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        family = resolve_font_family()
        main = ttk.Frame(self.dialog, padding=16)
        main.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(
            main,
            text=f"{PRODUCT_NAME} v{__version__}",
            font=(family, -23, 'bold'),
        )
        title.pack(anchor=tk.W, pady=(0, 4))

        ttk.Label(main, text="开发者：Max Hou", font=(family, 11)).pack(anchor=tk.W, pady=(0, 8))
        ttk.Label(
            main,
            text="基于 SimPy 的离散事件仿真引擎，用于产线设计与人力优化。",
            font=(family, 10),
            foreground=COLORS['text_secondary'],
        ).pack(anchor=tk.W, pady=(0, 10))

        text = tk.Text(main, height=10, width=56, wrap=tk.WORD, font=(family, 10))
        style_text_widget(text, padx=10, pady=8)
        text.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        text.insert('1.0', (
            PRODUCT_SCOPE_TEXT + "\n\n"
            "【隐私声明】\n"
            "本工具完全本地运行，不上传任何数据；产线配置、方案、UI 设置与日志均保存在您的设备上。\n\n"
            "【免责声明】\n"
            "结果只用于产线预评估，不构成产能、成本或交期承诺；实际投产前请以现场验证为准。"
            "作者不对因参考这些结果做出的决策损失承担责任。本工具按“现状”提供。\n\n"
            "【Bug 反馈】\n"
            f"GitHub Issues：{BUG_REPORT_URL}\n\n"
            "【资助作者】\n"
            "扫描上方二维码即可支持作者一杯咖啡的钱，感谢你的资助！\n"
        ))
        text.config(state=tk.DISABLED)
        self.about_text = text

        # 内嵌微信赞赏码图片（如存在）
        self._qr_image = None
        display_path = (
            WECHAT_QR_SMALL_PATH
            if WECHAT_QR_SMALL_PATH and os.path.exists(WECHAT_QR_SMALL_PATH)
            else WECHAT_QR_PATH
        )
        if display_path and os.path.exists(display_path):
            try:
                self._qr_image = tk.PhotoImage(file=display_path)
                ttk.Label(main, image=self._qr_image).pack(pady=(0, 8))
            except Exception:
                self._qr_image = None

        button_frame = ttk.Frame(main)
        button_frame.pack(fill=tk.X)
        ttk.Button(button_frame, text="报告 Bug", command=self._open_bug).pack(side=tk.LEFT, padx=2)
        ttk.Button(button_frame, text="微信赞赏码", command=self._show_wechat).pack(side=tk.LEFT, padx=2)
        ttk.Button(button_frame, text="关闭", command=self.dialog.destroy).pack(side=tk.RIGHT, padx=2)

        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        _place_dialog(self.dialog, 600, 660, min_w=520, min_h=500)

    def _open_bug(self) -> None:
        webbrowser.open(BUG_REPORT_URL)

    def _show_wechat(self) -> None:
        """打开微信赞赏码图片"""
        if not WECHAT_QR_PATH or not os.path.exists(WECHAT_QR_PATH):
            messagebox.showinfo(
                "微信赞赏码",
                "尚未配置赞赏码图片，请检查 assets/wechat_qr.png。",
            )
            return
        webbrowser.open("file://" + os.path.abspath(WECHAT_QR_PATH))


_HR_ROLE_ALIASES = {
    **{label.replace(" ", "").lower(): code for code, label in JOB_ROLE_LABELS.items()},
    "调香师": JobRole.MIXER.value,
    "化验员": JobRole.QC_TECHNICIAN.value,
    "通用": JobRole.GENERAL.value,
}


def _format_hr_role(role: str) -> str:
    """工种展示标签：优先给出中文名并保留工种代码，便于输入对照。"""
    label = JOB_ROLE_LABELS.get(role)
    return f"{label}（{role}）" if label else role


def _format_hr_station_params(derivation: Dict[str, Any]) -> str:
    """格式化人力规划工序参数，机台工序显示生效节拍和台数，避免误读乘法符号。"""
    if derivation.get("machine_takt") is not None:
        takt_text = (
            f"机台节拍 {derivation['machine_takt']}s"
            f"（{derivation.get('machine_count', 1)} 台）"
        )
    else:
        takt_text = f"单件耗时 {derivation['process_time']}s"
    return (
        f"{takt_text}，OEE {derivation['oee']}，效率 {derivation['efficiency']}，"
        f"切换/清洗 {derivation['changeover_minutes']}min"
    )


def _format_hr_unit_cost(value, unit: str) -> str:
    """格式化单位人力成本；产能不可行时返回「不可计算」，不输出 None。"""
    if value is None:
        return format_cost(None)
    return f"{format_cost(value, digits=4)} 元/{unit}"


class HrPlanningDialog:
    """
    人力规划对话框（V3.2） - 面向 HRBP/HR

    输入目标产量、班次、成本、爬坡与招聘计划，输出岗位人数、
    成本、招聘缺口与达产天数，支持导出 Excel/PDF。
    """

    def __init__(self, parent, production_line: Optional[ProductionLine]):
        self.line = production_line
        self.summary: Optional[Dict[str, Any]] = None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("人力规划（HRBP/HR）")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self._cancel())

        _place_dialog(
            self.dialog,
            760,
            min(760, parent.winfo_screenheight() - 120),
            min_w=640,
            min_h=480,
        )
        self.dialog.wait_window()

    def _line_roles(self) -> set:
        line = getattr(self, "line", None)
        if not line:
            return set()
        station_roles = {
            s.job_role.value if s.job_role else JobRole.GENERAL.value
            for s in line.stations
        }
        labor_roles = set(line.labor_config.keys())
        return station_roles | labor_roles

    def _is_single_role(self) -> bool:
        if hasattr(self, "_single_role"):
            return bool(self._single_role)
        return len(self._line_roles()) <= 1

    def _resolve_default_role(self) -> str:
        role_name = getattr(self, "_single_role_name", None)
        if role_name:
            return role_name
        roles = self._line_roles()
        if len(roles) == 1:
            return next(iter(roles))
        return JobRole.GENERAL.value

    def _normalize_role(self, raw_role: str, context: str) -> str:
        text = str(raw_role or "").strip()
        if not text:
            raise ValueError(f"{context}工种不能为空")
        line_roles = self._line_roles()
        valid_roles = line_roles if line_roles else {role.value for role in JobRole}
        if text in valid_roles:
            return text
        lowered = text.lower()
        if lowered in valid_roles:
            return lowered
        alias = _HR_ROLE_ALIASES.get(text.replace(" ", "").lower())
        if alias and alias in valid_roles:
            return alias
        valid_text = "、".join(_format_hr_role(r) for r in sorted(valid_roles))
        raise ValueError(
            f"{context}包含未知或当前产线未配置的工种「{text}」（当前可用工种：{valid_text}）"
        )

    def _create_widgets(self) -> None:
        line = self.line
        all_roles = self._line_roles()
        self._single_role = len(all_roles) <= 1
        self._single_role_name = (
            next(iter(all_roles)) if len(all_roles) == 1 else JobRole.GENERAL.value
        )
        unit = line.get_unit() if line else "件"
        daily_default = (
            str(int(line.calculate_daily_output()))
            if line and line.stations
            else "0"
        )
        shift_default = str(line.shift_hours) if line else "8"
        break_default = str(line.break_minutes) if line else "60"
        wage_default = str(line.worker_hourly_wage) if line else "20.0"

        main = scrollable_form(self.dialog, padding=15)

        def _row(row, col, label, var, width=12, padx=(0, 0), hint=None):
            label_widget = ttk.Label(main, text=label)
            label_widget.grid(
                row=row, column=col, sticky=tk.W, pady=4
            )
            if hint:
                ToolTip(label_widget, hint)
            ttk.Entry(main, textvariable=var, width=width).grid(
                row=row, column=col + 1, sticky=tk.W, pady=4, padx=padx
            )

        self.target_var = tk.StringVar(value=daily_default)
        self.shifts_var = tk.StringVar(value="1")
        self.shift_hours_var = tk.StringVar(value=shift_default)
        self.break_var = tk.StringVar(value=break_default)
        self.overtime_var = tk.StringVar(value="0")
        self.wage_var = tk.StringVar(value=wage_default)
        self.social_var = tk.StringVar(value="0.30")
        self.absence_var = tk.StringVar(value="0")
        self.turnover_var = tk.StringVar(value="0")
        self.ramp_var = tk.StringVar(value="90")
        self.recruit_cost_var = tk.StringVar(value="0")
        self.training_cost_var = tk.StringVar(value="0")

        _row(0, 0, f"目标日产量({unit}):", self.target_var,
             hint="产线每天需要达到的产出数量（单位随产线配置，如件/台/袋）")
        _row(0, 2, "班次数:", self.shifts_var, padx=(16, 0),
             hint="每天开几个班次，如 1/2/3 班")
        _row(1, 0, "班次时长(小时):", self.shift_hours_var,
             hint="每个班次的计划时长（含休息），通常 8-12 小时")
        _row(1, 2, "休息(分钟):", self.break_var, padx=(16, 0),
             hint="班次内休息时间，影响每日有效工时")
        _row(2, 0, "加班(小时/班):", self.overtime_var,
             hint="每个班次额外加班小时数，按加班倍率计薪")
        _row(2, 2, "时薪(元/h):", self.wage_var, padx=(16, 0),
             hint="基本时薪（不含加班/社保）")
        _row(3, 0, "社保/福利比例:", self.social_var,
             hint="公司承担的社保/福利占工资比例（如 0.30 = 30%）")
        _row(3, 2, "缺勤率(0-1):", self.absence_var, padx=(16, 0),
             hint="日常缺勤比例，用于放大在岗覆盖人数（如 0.1 = 10%）")
        _row(4, 0, "月离职率(0-1):", self.turnover_var,
             hint="月离职比例，按覆盖编制估算月替换人数；需填写人均招聘费或培训费才会产生月招培成本")
        _row(4, 2, "爬坡天数:", self.ramp_var, padx=(16, 0),
             hint="新员工从入职到满效率所需天数（默认 90 天线性爬坡）")
        _row(5, 0, "人均招聘费(元/人):", self.recruit_cost_var,
             hint="每名离职替换人员的一次性招聘费用（默认 0；需配合月离职率 > 0 计入月招培费）")
        _row(5, 2, "人均培训费(元/人):", self.training_cost_var, padx=(16, 0),
             hint="每名离职替换人员的一次性培训费用（默认 0；需配合月离职率 > 0 计入月招培费）")

        role_desc = _format_hr_role(self._single_role_name)
        current_label = (
            f"当前全日总编制（{role_desc}，直接填人数；留空按 0 计，可用「按当前产线填充」带入）:"
            if self._single_role
            else "当前全日总编制（每行 工种:人数；留空按 0 计）:"
        )
        ttk.Label(main, text=current_label).grid(
            row=6, column=0, columnspan=4, sticky=tk.W, pady=(12, 2)
        )
        self.current_text = tk.Text(main, height=3, width=60)
        style_text_widget(self.current_text, padx=6, pady=4)
        self.current_text.grid(row=7, column=0, columnspan=4, sticky=tk.EW)
        hiring_label = (
            f"招聘计划（{role_desc}，每行 周,人数，如 1,2；也可写 周,工种,人数）:"
            if self._single_role
            else "招聘计划（每行 周,工种,人数，如 1,packaging_operator,2）:"
        )
        ttk.Label(
            main, text=hiring_label
        ).grid(row=8, column=0, columnspan=4, sticky=tk.W, pady=(8, 2))
        self.hiring_text = tk.Text(main, height=3, width=60)
        style_text_widget(self.hiring_text, padx=6, pady=4)
        self.hiring_text.grid(row=9, column=0, columnspan=4, sticky=tk.EW)

        btn_frame = ttk.Frame(main)
        btn_frame.grid(row=10, column=0, columnspan=4, pady=10, sticky=tk.W)
        ttk.Button(
            btn_frame, text="计算", command=self._compute, style="Primary.TButton"
        ).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="按当前产线填充", command=self._fill_current).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_frame, text="导出Excel", command=self._export_excel).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_frame, text="导出PDF", command=self._export_pdf).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_frame, text="关闭", command=self._cancel).pack(side=tk.LEFT, padx=4)

        self.result_text = tk.Text(main, height=14, width=70, state=tk.DISABLED)
        style_text_widget(self.result_text, padx=8, pady=6)
        self.result_text.grid(row=11, column=0, columnspan=4, sticky=tk.NSEW, pady=(4, 0))
        main.rowconfigure(11, weight=1)
        HelpSection(
            main,
            "使用说明",
            "目的：按目标产量估算产线需要的人数、排班与人力成本，"
            "供 HRBP/HR 做预算、招聘与爬坡规划。\n"
            "需求口径：达成目标产量的每班最低岗位人数，乘班次数得到全日岗位编制；"
            "覆盖编制另外计入缺勤替补，招聘缺口、富余人数、达产天数和成本统一采用覆盖编制。"
            "每工序需求 = 每小时目标 ÷ 单人产能（向上取整）。\n"
            "机台与协同工序受设备/团队能力约束，加人不能越过硬件上限。\n"
            "当前在岗：留空按 0 人计（视为无在岗人员）；"
            "点「按当前产线填充」按每班配置×班次估算全日编制，请核实实际可用人数。\n"
            "缺口口径：缺口 = 覆盖编制 − 当前在岗 − 截至该周已计划到岗，"
            "指“还缺多少人”（累计），不是每周都要招这么多人；"
            "本周新增 = 较上周的新增缺口；"
            "一次性招聘建议 = 扣除当前在岗与全部周计划到岗后仍需补齐的人数。\n"
            "成本 = 覆盖编制（含缺勤） ×（基本工资 + 加班 + 社保福利）；"
            "月总成本另计入月离职替换招培费（需填写月离职率与人均招聘/培训费）。\n"
            "术语：UPPH=每人每小时产出；缺勤率/离职率/爬坡天数见字段提示。\n"
            "结果仅供规划参考，不构成用工承诺。",
        ).grid(row=12, column=0, columnspan=4, sticky=tk.W, pady=(8, 0))

    def _parse_current(self) -> Dict[str, int]:
        result: Dict[str, int] = {}
        raw = self.current_text.get("1.0", tk.END).strip()
        if not raw:
            return result
        normalized_raw = raw.replace("：", ":").replace("，", ",")
        if (":" not in normalized_raw
                and "," not in normalized_raw
                and "\n" not in normalized_raw):
            if not self._is_single_role():
                raise ValueError(
                    "当前产线包含多个工种，当前全日总编制请按每行「工种:人数」填写"
                )
            count = parse_int_field(normalized_raw, "当前全日总编制")
            if count < 0:
                raise ValueError("「当前全日总编制」人数不能为负数")
            return {self._resolve_default_role(): count}
        for line_no, raw_line in enumerate(raw.splitlines(), 1):
            text = raw_line.strip()
            if not text:
                continue
            normalized = text.replace("：", ":").replace("，", ",")
            if ":" in normalized:
                parts = normalized.split(":")
            elif "," in normalized:
                parts = normalized.split(",")
            else:
                raise ValueError(
                    f"当前全日总编制第 {line_no} 行格式无效：「{text}」，"
                    f"请使用「工种:人数」格式"
                )
            if len(parts) != 2:
                raise ValueError(
                    f"当前全日总编制第 {line_no} 行格式无效：「{text}」，"
                    f"请使用「工种:人数」格式"
                )
            role = self._normalize_role(parts[0], f"当前全日总编制第 {line_no} 行")
            count = parse_int_field(
                parts[1], f"当前全日总编制第 {line_no} 行人数"
            )
            if count < 0:
                raise ValueError(f"当前全日总编制第 {line_no} 行人数不能为负数")
            if role in result:
                raise ValueError(
                    f"当前全日总编制第 {line_no} 行工种「{role}」重复，请合并为一行"
                )
            result[role] = count
        return result

    def _parse_hiring(self):
        result = []
        raw = self.hiring_text.get("1.0", tk.END).strip()
        if not raw:
            return result
        for line_no, raw_line in enumerate(raw.splitlines(), 1):
            text = raw_line.strip()
            if not text:
                continue
            parts = [p.strip() for p in text.replace("，", ",").split(",")]
            if len(parts) == 2:
                if not self._is_single_role():
                    raise ValueError(
                        f"招聘计划第 {line_no} 行缺少工种：多工种产线请使用「周,工种,人数」格式"
                    )
                week = parse_int_field(parts[0], f"招聘计划第 {line_no} 行到岗周")
                role = self._resolve_default_role()
                count = parse_int_field(parts[1], f"招聘计划第 {line_no} 行计划人数")
            elif len(parts) == 3:
                week = parse_int_field(parts[0], f"招聘计划第 {line_no} 行到岗周")
                role = self._normalize_role(parts[1], f"招聘计划第 {line_no} 行")
                count = parse_int_field(parts[2], f"招聘计划第 {line_no} 行计划人数")
            else:
                fmt = "周,人数 或 周,工种,人数" if self._is_single_role() else "周,工种,人数"
                raise ValueError(
                    f"招聘计划第 {line_no} 行格式无效：「{text}」，请使用「{fmt}」格式"
                )
            if week < 1:
                raise ValueError(f"招聘计划第 {line_no} 行到岗周必须为正整数")
            if count < 0:
                raise ValueError(f"招聘计划第 {line_no} 行计划人数不能为负数")
            result.append((week, role, count))
        return result

    def _compute(self) -> bool:
        try:
            target = parse_float_field(self.target_var.get(), "目标日产量")
            shifts = parse_int_field(self.shifts_var.get(), "班次数")
            shift_hours = parse_float_field(self.shift_hours_var.get(), "班次时长")
            break_minutes = parse_float_field(self.break_var.get(), "休息时间")
            overtime = parse_float_field(self.overtime_var.get(), "加班时长")
            wage = parse_float_field(self.wage_var.get(), "时薪")
            social = parse_float_field(self.social_var.get(), "社保/福利比例")
            absence = parse_float_field(self.absence_var.get(), "缺勤率")
            turnover = parse_float_field(self.turnover_var.get(), "月离职率")
            ramp_days = parse_int_field(self.ramp_var.get(), "爬坡天数")
            recruit_cost_var = getattr(self, "recruit_cost_var", None)
            training_cost_var = getattr(self, "training_cost_var", None)
            recruit_cost = (
                parse_float_field(recruit_cost_var.get(), "人均招聘费")
                if recruit_cost_var is not None
                else 0.0
            )
            training_cost = (
                parse_float_field(training_cost_var.get(), "人均培训费")
                if training_cost_var is not None
                else 0.0
            )

            if target <= 0:
                messagebox.showerror("错误", "目标日产量必须大于 0")
                return False
            if shift_hours <= 0 or break_minutes < 0 or break_minutes >= shift_hours * 60:
                messagebox.showerror("错误", "班次时长/休息时间不合理")
                return False

            shift_plan = ShiftPlan(
                shifts_per_day=shifts,
                shift_hours=shift_hours,
                break_minutes=break_minutes,
                overtime_hours_per_shift=overtime,
            )
            cost = LaborCostConfig(
                base_hourly_wage=wage,
                social_insurance_rate=social,
                recruitment_cost_per_head=recruit_cost,
                training_cost_per_head=training_cost,
                absence_rate=absence,
                monthly_turnover_rate=turnover,
            )
            learning = LearningCurveConfig(ramp_days=ramp_days)
            current = self._parse_current()
            hiring_plan = self._parse_hiring()
            self.summary = build_hr_summary(
                self.line,
                target,
                shift_plan,
                cost,
                learning,
                current,
                hiring_plan,
            )
            self._render()
            self._open_result_table()
            return True
        except Exception as e:
            messagebox.showerror("计算失败", f"{e}\n\n详细日志：logs/app.log")
            return False

    def _fill_current(self) -> None:
        """按当前产线在岗配置填充（V3.3）"""
        if self.line:
            try:
                shifts = parse_int_field(self.shifts_var.get(), "班次数")
                if shifts < 1:
                    raise ValueError("「班次数」必须为大于 0 的整数")
            except ValueError as e:
                messagebox.showerror("班次无效", str(e))
                return
            self.current_text.delete("1.0", tk.END)
            current = {role: count * shifts
                       for role, count in current_headcount_by_role(self.line).items()}
            if self._is_single_role():
                self.current_text.insert("1.0", str(sum(current.values())))
            else:
                self.current_text.insert(
                    "1.0",
                    "\n".join(f"{role}:{count}" for role, count in current.items()),
                )

    def _open_result_table(self) -> None:
        """以表格展示人力规划结果（V3.3）"""
        if not self.summary:
            return
        s = self.summary
        c = s["costs"]
        line = getattr(self, "line", None)
        unit = s.get("unit") or (line.get_unit() if line else "件")
        rows = []
        rows.append({"category": "可行性", "item": "目标约束",
                     "value": "可行" if s.get("feasible", True) else "不可行"})
        for reason in s.get("constraints", []):
            rows.append({"category": "约束", "item": reason, "value": "需处理"})
        rows.append({"category": "编制", "item": "每班岗位人数",
                     "value": f"{s.get('headcount_per_shift', s['total_headcount'])} 人/班"})
        rows.append({"category": "编制", "item": "每班覆盖编制（含缺勤）",
                     "value": f"{s['covered_headcount_per_shift']} 人/班"})
        rows.append({"category": "编制", "item": "全天覆盖编制（含缺勤）",
                     "value": f"{s['covered_headcount']} 人"})
        rows.append({
            "category": "计算口径",
            "item": f"目标日产量 {s['daily_target']:.0f} {unit} ÷ 有效工时 "
                    f"{s['effective_hours_per_day']:.1f}h",
            "value": f"每小时需求 {s['required_hourly']:.2f} {unit}/h",
        })
        for d in s["station_derivation"]:
            rows.append({
                "category": "计算明细",
                "item": (
                    f"{d['name']}{'（瓶颈）' if d['is_bottleneck'] else ''}："
                    f"配置 {d['configured']} 人 / 工序能力 {d['capacity']} {unit}/h"
                    f"（{_format_hr_station_params(d)}）"
                ),
                "value": f"每班需求 {d['needed']} 人",
            })
        for role, count in s["headcount_by_role"].items():
            rows.append({
                "category": "全日总编制",
                "item": _format_hr_role(role),
                "value": f"{count} 人",
            })
        for role, count in s["covered_headcount_by_role"].items():
            rows.append({
                "category": "全天覆盖编制（含缺勤）",
                "item": _format_hr_role(role),
                "value": f"{count} 人",
            })
        for role, count in s["current_headcount"].items():
            rows.append({
                "category": "当前在岗",
                "item": _format_hr_role(role),
                "value": f"{count} 人",
            })
        rows.append({
            "category": "当前在岗", "item": "在岗合计",
            "value": f"{s['current_total']} 人",
        })
        rows.append({
            "category": "招聘缺口", "item": "初始缺口（覆盖编制−在岗）",
            "value": f"{s['initial_gap']} 人",
        })
        rows.append({
            "category": "招聘缺口",
            "item": "一次性招聘建议（扣除全部计划到岗）",
            "value": f"{s['one_time_hiring']} 人",
        })
        rows.append({
            "category": "招聘缺口", "item": "富余人数（在岗−覆盖编制）",
            "value": f"{s['excess_headcount']} 人",
        })
        rows += [
            {"category": "成本", "item": "在岗覆盖人数（含缺勤）",
             "value": f"{c['covered_headcount']} 人"},
            {"category": "成本", "item": "日人力成本", "value": f"{c['daily_labor_cost']} 元"},
            {"category": "成本", "item": "月人力成本", "value": f"{c['monthly_labor_cost']} 元"},
            {"category": "成本", "item": "月招聘/培训成本",
             "value": f"{c['monthly_recruit_training']} 元"},
            {"category": "成本", "item": "月总成本", "value": f"{c['monthly_total']} 元"},
            {"category": "成本", "item": "单位人力成本",
             "value": _format_hr_unit_cost(c.get("per_unit_labor_cost"), unit)},
            {"category": "达产", "item": "覆盖编制达产天数",
             "value": f"{s['days_to_full']} 天" if s['days_to_full'] is not None
             else "无法达成 / 尚需到岗计划"},
        ]
        for week in s["weekly_gap"]:
            rows.append({
                "category": "招聘缺口",
                "item": f"第 {week['week']} 周底还缺",
                "value": f"{week['total_gap']} 人（本周新增 {week['new_gap']}）",
            })
        ResultTableDialog(
            self.dialog,
            "人力规划结果",
            [
                ("category", "类别", 90, tk.W),
                ("item", "项目", 220, tk.W),
                ("value", "数值", 160, tk.W),
            ],
            rows,
        )

    def _render(self) -> None:
        s = self.summary
        c = s["costs"]
        line = getattr(self, "line", None)
        unit = s.get("unit") or (line.get_unit() if line else "件")
        lines = [
            f"目标日产量：{s['daily_target']:.0f} {unit}　"
            f"每日有效工时：{s['effective_hours_per_day']:.1f} 小时　"
            f"每小时需求：{s['required_hourly']:.2f} {unit}/h",
            "",
            "【计算明细】",
            "产能按工序模式计算；机台看台数，协同团队不按人数线性放大。",
        ]
        lines[0:0] = [
            f"目标可行性：{'可行' if s.get('feasible', True) else '不可行'}",
            *[f"约束：{reason}" for reason in s.get("constraints", [])],
            f"每班岗位人数：{s.get('headcount_per_shift', s['total_headcount'])} 人/班；"
            f"全日总编制：{s['total_headcount']} 人",
            f"每班覆盖编制（含缺勤）：{s['covered_headcount_per_shift']} 人/班；"
            f"全天覆盖编制（含缺勤）：{s['covered_headcount']} 人",
        ]
        lines += [
            f"  {d['name']}{'（瓶颈）' if d['is_bottleneck'] else ''}："
            f"{_format_hr_station_params(d)} → 产能 {d['capacity']} {unit}/h，"
            f"当前人均 {d['per_head']} {unit}/h（非扩编增益） → 每班需求 {d['needed']} 人"
            for d in s["station_derivation"]
        ]
        lines += [
            "",
            "【全日总编制（按目标反推，跨班人员不重复上岗）】",
        ]
        lines += [
            f"  {_format_hr_role(role)}: {n} 人"
            for role, n in s["headcount_by_role"].items()
        ]
        lines.append(f"总人数：{s['total_headcount']} 人")
        lines += ["", "【全天覆盖编制（含缺勤）】"]
        lines += [f"  {_format_hr_role(role)}: {count} 人"
                  for role, count in s["covered_headcount_by_role"].items()]
        lines += [
            "",
            "【当前在岗（按产线配置）】",
        ]
        if s["current_headcount"]:
            lines += [
                f"  {_format_hr_role(role)}: {n} 人"
                for role, n in s["current_headcount"].items()
            ]
        else:
            lines.append("  （未填写，按 0 人计）")
        lines.append(
            f"在岗合计：{s['current_total']} 人　"
            f"初始缺口（覆盖编制−在岗）：{s['initial_gap']} 人　"
            f"富余（在岗−覆盖编制）：{s['excess_headcount']} 人"
        )
        lines += [
            "",
            "【成本测算】",
            f"  在岗覆盖人数（含缺勤）：{c['covered_headcount']} 人",
            f"  日人力成本：{c['daily_labor_cost']} 元",
            f"  月人力成本：{c['monthly_labor_cost']} 元",
            f"  月招聘/培训成本：{c['monthly_recruit_training']} 元",
            f"  月总成本：{c['monthly_total']} 元",
            f"  单位人力成本：{_format_hr_unit_cost(c.get('per_unit_labor_cost'), unit)}",
            "",
            "【招聘缺口（前 12 周）】",
            "口径：缺口=截至该周末还缺的人数（累计）；"
            "本周新增=较上周的新增缺口；无新增时不会每周重复招聘。",
        ]
        lines += [
            f"  第 {w['week']} 周底还缺：{w['total_gap']} 人"
            f"（本周新增 {w['new_gap']}）"
            for w in s["weekly_gap"][:12]
        ]
        lines += [
            "",
            f"【一次性招聘建议】{s['one_time_hiring']} 人"
            f"（扣除当前在岗及全部周计划到岗后仍需补齐的人数）",
            f"【覆盖编制达产天数】约 {s['days_to_full']} 天" if s['days_to_full'] is not None
            else "【覆盖编制达产天数】无法达成 / 尚需到岗计划，请检查约束和招聘计划",
        ]

        self.result_text.config(state=tk.NORMAL)
        self.result_text.delete("1.0", tk.END)
        self.result_text.insert("1.0", "\n".join(lines))
        self.result_text.config(state=tk.DISABLED)

    def _export_excel(self) -> None:
        if self.summary is None:
            messagebox.showinfo("提示", "请先点击「计算」")
            return
        path = filedialog.asksaveasfilename(
            title="导出人力规划 Excel",
            defaultextension=".xlsx",
            initialfile="人力规划报告.xlsx",
            filetypes=[("Excel 文件", "*.xlsx")],
        )
        if not path:
            return
        if export_hr_report(self.summary, path):
            messagebox.showinfo("成功", f"已导出：{path}")
        else:
            messagebox.showerror("失败", "导出失败，请查看 logs/app.log")

    def _export_pdf(self) -> None:
        if self.summary is None:
            messagebox.showinfo("提示", "请先点击「计算」")
            return
        path = filedialog.asksaveasfilename(
            title="导出人力规划 PDF",
            defaultextension=".pdf",
            initialfile="人力规划摘要.pdf",
            filetypes=[("PDF 文件", "*.pdf")],
        )
        if not path:
            return
        if export_hr_pdf(self.summary, path):
            messagebox.showinfo("成功", f"已导出：{path}")
        else:
            messagebox.showerror("失败", "导出失败，请查看 logs/app.log")

    def _cancel(self) -> None:
        self.dialog.destroy()


class HistoryDialog:
    """
    KPI 历史趋势对话框（V3.2 P1）

    展示跨运行 KPI 记录（表格 + 简易折线图），可记录当前产线快照。
    """

    KPI_LABELS = {
        "bottleneck_capacity": "预计瓶颈产能",
        "daily_output": "预计日产量",
        "total_cost": "预计日人工成本",
        "unit_cost": "预计单位人工成本",
        "actual_unit_cost": "本次单位人工成本",
        "balance_rate": "预计平衡率",
        "upph": "预计 UPPH",
        "batch_cycle_min": "本次批次周期",
        "batch_pass_rate": "本次批次合格率",
        "yield_rate": "预计收率",
        "machine_oee": "预计机台OEE",
        "shippable_quantity": "本次可发运产出",
        "rejected_batches": "本次隔离批次",
    }

    def __init__(
        self,
        parent,
        production_line: Optional[ProductionLine],
        result=None,
    ):
        self.line = production_line
        self.result = result
        self.history = load_history()

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("KPI 历史趋势")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self._close())
        _place_dialog(self.dialog, 780, 660, min_w=640, min_h=500)
        self.dialog.wait_window()

    def _create_widgets(self) -> None:
        main = ttk.Frame(self.dialog, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(
            btn_frame, text="记录当前产线", command=self._record, style="Primary.TButton"
        ).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="刷新", command=self._refresh).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_frame, text="导出历史", command=self._export_history).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_frame, text="清空历史", command=self._clear_history).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_frame, text="关闭", command=self._close).pack(
            side=tk.RIGHT, padx=4
        )

        selector_frame = ttk.Frame(main)
        selector_frame.pack(fill=tk.X, pady=(0, 6))
        self._label_to_key = {
            label: key for key, label in self.KPI_LABELS.items()
        }
        ttk.Label(selector_frame, text="KPI:").pack(side=tk.LEFT, padx=(0, 4))
        self.kpi_var = tk.StringVar(value=self.KPI_LABELS["daily_output"])
        self.kpi_combo = ttk.Combobox(
            selector_frame,
            textvariable=self.kpi_var,
            values=list(self.KPI_LABELS.values()),
            state="readonly",
            width=24,
        )
        self.kpi_combo.pack(side=tk.LEFT)
        self.kpi_combo.bind("<<ComboboxSelected>>", lambda e: self._draw_chart())
        ttk.Label(selector_frame, text="对比KPI:").pack(side=tk.LEFT, padx=(20, 4))
        self.compare_var = tk.StringVar(value="无对比")
        self.compare_combo = ttk.Combobox(
            selector_frame,
            textvariable=self.compare_var,
            values=["无对比"] + list(self.KPI_LABELS.values()),
            state="readonly",
            width=24,
        )
        self.compare_combo.pack(side=tk.LEFT)
        self.compare_combo.bind("<<ComboboxSelected>>", lambda e: self._draw_chart())

        # 先固定底部说明，确保表和图在剩余高度内自适应且不溢出。
        HelpSection(
            main,
            "使用说明",
            describe_history_storage(),
        ).pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))

        table_frame = ttk.Frame(main)
        table_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
        columns = ("time", "line", "daily", "unit_cost", "balance", "upph")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=8)
        self.tree.column("#0", width=0, minwidth=0, stretch=False)
        for col, heading, width, anchor in (
            ("time", "时间", 140, tk.W),
            ("line", "产线", 140, tk.W),
            ("daily", "预计日产量", 90, tk.E),
            ("unit_cost", "本次单位人工成本", 125, tk.E),
            ("balance", "预计平衡率", 85, tk.E),
            ("upph", "预计 UPPH", 90, tk.E),
        ):
            self.tree.heading(col, text=heading, anchor=anchor)
            self.tree.column(col, width=width, anchor=anchor)
        tree_scroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.canvas = tk.Canvas(
            main,
            height=190,
            bg=COLORS['surface'],
            highlightthickness=1,
            highlightbackground=COLORS['border'],
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda e: self._draw_chart())
        self._refresh()
        self._draw_chart()

    def _refresh(self) -> None:
        self.history = load_history()
        for item in self.tree.get_children():
            self.tree.delete(item)
        for record in reversed(self.history):
            k = record.get("kpis", {})
            self.tree.insert("", tk.END, values=(
                record.get("timestamp", ""),
                record.get("line_name", ""),
                round(k.get("daily_output", 0), 1),
                history_actual_cost_text(k),
                f"{k.get('balance_rate', 0) * 100:.1f}%",
                round(k.get("upph", 0), 1),
            ))

    def _draw_chart(self) -> None:
        """Draw labeled axes; use independent scales when KPI units differ."""
        self.canvas.delete("all")
        kpi = self._label_to_key.get(self.kpi_var.get(), "daily_output")
        compare_kpi = self._label_to_key.get(self.compare_var.get(), "")
        chart_unit = (self.line.get_unit() if self.line else
                      (self.history[-1].get('unit') if self.history else None))
        chart_history = [record for record in self.history
                         if not chart_unit or record.get('unit') == chart_unit]
        series = kpi_series(chart_history, kpi)
        compare_series = kpi_series(chart_history, compare_kpi) if compare_kpi else []
        reference = (
            build_snapshot(self.line).get("kpis", {}).get(kpi)
            if self.line is not None else None
        )
        if not series:
            cw = self.canvas.winfo_width() if self.canvas.winfo_width() > 1 else 740
            ch = self.canvas.winfo_height() if self.canvas.winfo_height() > 1 else 190
            self.canvas.create_text(
                cw // 2, ch // 2, text="暂无记录，点击「记录当前产线」",
                fill=COLORS['chart_muted'],
            )
            return

        percent_kpis = {'balance_rate', 'batch_pass_rate', 'yield_rate', 'machine_oee'}
        if kpi in percent_kpis:
            series = [(label, value * 100) for label, value in series]
            if reference is not None:
                reference *= 100
        if compare_kpi in percent_kpis:
            compare_series = [(label, value * 100) for label, value in compare_series]

        unit = chart_unit or {
            'assembly': '颗', 'liquid_filling': '千克', 'pouch_packaging': '袋',
        }.get(self.history[-1].get('production_type'), '单位')
        units = {
            'bottleneck_capacity': f'{unit}/h', 'daily_output': unit,
            'total_cost': '元', 'unit_cost': f'元/{unit}',
            'actual_unit_cost': f'元/{unit}',
            'balance_rate': '%', 'upph': f'{unit}/人·h',
            'batch_cycle_min': '分钟', 'batch_pass_rate': '%',
            'yield_rate': '%', 'machine_oee': '%',
            'shippable_quantity': unit, 'rejected_batches': '批',
        }
        primary_unit = units.get(kpi, '')
        comparison_unit = units.get(compare_kpi, '')
        separate_scales = bool(compare_series and comparison_unit != primary_unit)
        primary_values = [value for _, value in series]
        if reference is not None:
            primary_values.append(reference)
        if compare_series and not separate_scales:
            primary_values.extend(value for _, value in compare_series)
        secondary_values = [value for _, value in compare_series] if separate_scales else primary_values

        width = self.canvas.winfo_width()
        if width <= 1:
            width = 740
        height = 200
        left, right, top, bottom = 70, width - (75 if separate_scales else 25), 52, 166
        primary_min, primary_max = min(primary_values), max(primary_values)
        secondary_min, secondary_max = min(secondary_values), max(secondary_values)

        def y_position(value, minimum, maximum):
            span = (maximum - minimum) or 1.0
            return bottom - (value - minimum) / span * (bottom - top)

        def x_position(index):
            return left + index * (right - left) / max(len(series) - 1, 1)

        self.canvas.create_text(
            8, 5, anchor=tk.NW,
            text=format_history_title(
                self.KPI_LABELS.get(kpi, kpi),
                self.KPI_LABELS.get(compare_kpi, compare_kpi) if compare_series else '',
                reference,
            ),
            fill=COLORS['chart_text'],
        )
        legend = [(kpi, COLORS['chart_primary'], primary_unit)]
        if compare_series:
            legend.append((compare_kpi, COLORS['chart_secondary'], comparison_unit))
        for index, (key, color, axis_unit) in enumerate(legend):
            legend_x = left + index * 230
            self.canvas.create_line(legend_x, 34, legend_x + 18, 34, fill=color, width=2)
            self.canvas.create_text(
                legend_x + 23, 34, anchor=tk.W,
                text=f"{self.KPI_LABELS.get(key, key)} ({axis_unit})",
                fill=COLORS['chart_text'],
            )

        self.canvas.create_line(left, top, left, bottom, right, bottom,
                                fill=COLORS['connection'])
        if separate_scales:
            self.canvas.create_line(right, top, right, bottom, fill=COLORS['connection'])
        for fraction in (0, 0.5, 1):
            tick_y = bottom - fraction * (bottom - top)
            self.canvas.create_line(left, tick_y, right, tick_y,
                                    fill=COLORS['border'], dash=(2, 3))
            primary_tick = primary_min + fraction * (primary_max - primary_min)
            self.canvas.create_text(
                left - 5, tick_y, anchor=tk.E, text=f"{primary_tick:.2f}",
                fill=COLORS['chart_text'],
            )
            if separate_scales:
                secondary_tick = secondary_min + fraction * (secondary_max - secondary_min)
                self.canvas.create_text(
                    right + 5, tick_y, anchor=tk.W, text=f"{secondary_tick:.2f}",
                    fill=COLORS['chart_secondary'],
                )
        for index in sorted({0, len(series) // 2, len(series) - 1}):
            self.canvas.create_text(
                x_position(index), bottom + 13, anchor=tk.N,
                text=series[index][0][5:16], fill=COLORS['chart_text'],
            )

        def draw_series(values, color, minimum, maximum):
            points = [
                (x_position(index), y_position(value, minimum, maximum))
                for index, (_, value) in enumerate(values)
            ]
            for (x1, y1), (x2, y2) in zip(points, points[1:]):
                self.canvas.create_line(x1, y1, x2, y2, fill=color, width=2)
            for x, y in points:
                self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color)

        draw_series(series, COLORS['chart_primary'], primary_min, primary_max)
        if compare_series:
            draw_series(compare_series, COLORS['chart_secondary'],
                        secondary_min, secondary_max)
        if reference is not None:
            ref_y = y_position(reference, primary_min, primary_max)
            self.canvas.create_line(
                left, ref_y, right, ref_y,
                fill=COLORS['chart_reference'], dash=(4, 3),
            )

    def _record(self) -> None:
        if self.line is None:
            messagebox.showwarning("警告", "没有当前产线")
            return
        record = build_snapshot(self.line, self.result)
        if append_snapshot(record):
            show_toast(self.dialog, "已记录本次 KPI 快照")
        else:
            messagebox.showerror("失败", "记录失败，请查看 logs/app.log")
        self._refresh()
        self._draw_chart()

    def _close(self) -> None:
        self.dialog.destroy()

    def _export_history(self) -> None:
        path = filedialog.asksaveasfilename(
            title="导出历史",
            defaultextension=".xlsx",
            initialfile="KPI历史.xlsx",
            filetypes=[("Excel 文件", "*.xlsx")],
        )
        if not path:
            return
        if export_history(path, self.history):
            messagebox.showinfo("成功", f"已导出：{path}")
        else:
            messagebox.showerror("失败", "无历史记录或导出失败")

    def _clear_history(self) -> None:
        if not messagebox.askyesno("确认", "确定清空全部 KPI 历史记录？"):
            return
        if clear_history():
            self._refresh()
            self._draw_chart()
            show_toast(self.dialog, "历史已清空")


class SweepDialog:
    """
    批量试算对话框（V3.2 P1）

    对同一参数的一组取值批量仿真对比（工人数/机台节拍/OEE/班次时长）。
    """

    PARAM_LABELS = {
        "worker_count": "工人数",
        "machine_count": "机台数量",
        "machine_takt": "机台节拍(秒)",
        "oee": "OEE",
        "shift_hours": "班次时长(小时)",
    }
    METRIC_LABELS = {
        "total_output": "本次总产出",
        "unit_cost": "本次单位人工成本",
        "upph": "预计 UPPH",
    }

    def __init__(self, parent, production_line: Optional[ProductionLine]):
        self.line = production_line
        self.rows = []
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("批量试算")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self._close())
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)
        _place_dialog(self.dialog, 700, 680, min_w=600, min_h=500)
        self.dialog.wait_window()

    def _create_widgets(self) -> None:
        main = scrollable_form(self.dialog, padding=14)

        ttk.Label(main, text="参数:").grid(row=0, column=0, sticky=tk.W, pady=4)
        self._param_label_to_key = {
            label: key for key, label in self.PARAM_LABELS.items()
        }
        self._metric_label_to_key = {
            label: key for key, label in self.METRIC_LABELS.items()
        }
        self.param_var = tk.StringVar(value=self.PARAM_LABELS["worker_count"])
        self.param_combo = ttk.Combobox(
            main,
            textvariable=self.param_var,
            values=list(self.PARAM_LABELS.values()),
            state="readonly",
            width=22,
        )
        self.param_combo.grid(row=0, column=1, sticky=tk.W, pady=4)
        self.param_combo.bind("<<ComboboxSelected>>", lambda e: self._on_param_change())

        ttk.Label(main, text="作用工序（空=瓶颈）:").grid(
            row=1, column=0, sticky=tk.W, pady=4
        )
        station_options = ["（空=瓶颈）"]
        if self.line:
            station_options += [
                f"{s.id} {s.name}" for s in self.line.stations
            ]
        self.station_var = tk.StringVar(value=station_options[0])
        self.station_combo = ttk.Combobox(
            main,
            textvariable=self.station_var,
            values=station_options,
            state="readonly",
            width=28,
        )
        self.station_combo.grid(row=1, column=1, sticky=tk.W, pady=4)

        ttk.Label(main, text="取值列表（逗号分隔）:").grid(
            row=2, column=0, sticky=tk.W, pady=4
        )
        self.values_var = tk.StringVar(value="1,2,3")
        ttk.Entry(main, textvariable=self.values_var, width=28).grid(
            row=2, column=1, sticky=tk.W, pady=4
        )
        ttk.Label(
            main,
            text="每个取值运行一次仿真，如 1,2,3 表示试三个档位",
            foreground=COLORS["text_secondary"],
        ).grid(row=3, column=0, columnspan=2, sticky=tk.W, pady=4)

        ttk.Label(main, text="仿真时长(小时):").grid(
            row=4, column=0, sticky=tk.W, pady=4
        )
        self.duration_var = tk.StringVar(
            value=str(self.line.shift_hours) if self.line else "8"
        )
        ttk.Entry(main, textvariable=self.duration_var, width=10).grid(
            row=4, column=1, sticky=tk.W, pady=4
        )

        controls = ttk.Frame(main)
        controls.grid(row=5, column=0, columnspan=2, sticky=tk.EW, pady=8)
        ttk.Button(
            controls, text="开始试算", command=self._run, style="Primary.TButton"
        ).pack(side=tk.LEFT)
        self.busy_bar = ttk.Progressbar(controls, mode="indeterminate", length=120)
        self.cancel_button = ttk.Button(controls, text="取消任务 / 关闭", command=self._close)
        self.cancel_button.allow_while_busy = True
        self.cancel_button.pack(side=tk.RIGHT, padx=4)

        table_frame = ttk.Frame(main)
        table_frame.grid(row=6, column=0, columnspan=2, sticky=tk.NSEW, pady=(4, 0))
        columns = ("label", "output", "daily", "unit_cost", "upph")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=5)
        self.tree.column("#0", width=0, minwidth=0, stretch=False)
        for col, heading, width in (
            ("label", "参数", 140),
            ("output", "本次总产出", 100),
            ("daily", "预计日产量", 100),
            ("unit_cost", "本次单位人工成本", 120),
            ("upph", "预计 UPPH", 95),
        ):
            anchor = tk.W if col == "label" else tk.E
            self.tree.heading(col, text=heading, anchor=anchor)
            self.tree.column(col, width=width, anchor=anchor)
        sweep_scroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sweep_scroll.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sweep_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        ttk.Label(main, text="图表指标:").grid(
            row=7, column=0, sticky=tk.W, pady=8
        )
        metric_controls = ttk.Frame(main)
        metric_controls.grid(row=7, column=1, sticky=tk.EW, pady=8)
        self.metric_var = tk.StringVar(value=self.METRIC_LABELS["total_output"])
        self.metric_combo = ttk.Combobox(
            metric_controls,
            textvariable=self.metric_var,
            values=list(self.METRIC_LABELS.values()),
            state="readonly",
            width=16,
        )
        self.metric_combo.pack(side=tk.LEFT)
        self.metric_combo.bind("<<ComboboxSelected>>", lambda e: self._draw_chart())
        ttk.Button(metric_controls, text="导出Excel", command=self._export_excel).pack(
            side=tk.RIGHT, padx=4
        )
        main.rowconfigure(6, weight=1)
        main.columnconfigure(1, weight=1)
        self.canvas = tk.Canvas(
            main,
            height=145,
            bg=COLORS['surface'],
            highlightthickness=1,
            highlightbackground=COLORS['border'],
        )
        self.canvas.grid(row=8, column=0, columnspan=2, sticky=tk.NSEW, pady=(4, 0))
        self.canvas.bind("<Configure>", lambda e: self._draw_chart())
        HelpSection(
            main,
            "使用说明",
            SWEEP_HELP,
        ).grid(row=9, column=0, columnspan=2, sticky=tk.EW, pady=(8, 0))

    def _run(self) -> None:
        if getattr(self, "_job_running", False):
            return
        try:
            param = self._param_label_to_key.get(
                self.param_var.get(), "worker_count"
            )
            station_text = self.station_var.get().strip()
            station_id = (
                None
                if not station_text or station_text.startswith("（空")
                else station_text.split(" ")[0]
            )
            values = [
                float(v.strip())
                for v in self.values_var.get().replace("，", ",").split(",")
                if v.strip()
            ]
            duration = float(self.duration_var.get())
            if not values:
                messagebox.showwarning("警告", "请填写取值列表")
                return
            if len(values) > 100:
                raise ValueError("一次最多试算 100 个取值")
            line = copy.deepcopy(self.line)
        except Exception as exc:
            messagebox.showerror("试算失败", str(exc))
            return

        self._job_running = True
        self._saved_states = set_dialog_busy(self.dialog, True)
        self.busy_bar.pack(side=tk.LEFT, padx=8)
        self.busy_bar.start(10)

        def work(progress):
            baseline_engine = SimulationEngine(copy.deepcopy(line))
            baseline_engine.random_seed = 42
            base = baseline_engine.run_sync(
                duration_hours=duration, cancel_event=progress.cancel_event
            )
            base_row = {
                "label": "基线（当前）",
                "total_output": base.total_output,
                "daily_output": round(base.kpis.get("daily_output", 0.0), 1),
                "unit_cost": base.kpis.get("actual_unit_cost"),
                "upph": base.kpis.get("upph", 0.0),
            }
            sweep_rows = run_sweep(
                line, param, values,
                station_id=station_id, duration_hours=duration, cancel_event=progress.cancel_event,
            )
            return [base_row] + sweep_rows

        def finish():
            self.busy_bar.stop()
            self.busy_bar.pack_forget()
            set_dialog_busy(self.dialog, False, self._saved_states)
            self._job_running = False

        def success(rows):
            finish()
            self.rows = rows
            for item in self.tree.get_children():
                self.tree.delete(item)
            for index, row in enumerate(self.rows):
                item = self.tree.insert("", tk.END, values=(
                    row["label"],
                    row["total_output"],
                    row["daily_output"],
                    format_actual_unit_cost(row["unit_cost"]),
                    round(row["upph"], 1),
                ))
                if index == 0:
                    self.tree.item(item, tags=("baseline",))
            self.tree.tag_configure("baseline", background=COLORS['chart_baseline'])
            self._draw_chart()

        def error(exc):
            finish()
            messagebox.showerror("试算失败", f"{exc}\n\n详细日志：logs/app.log")

        def cancelled():
            finish()
            self.dialog.destroy()

        self._job = BackgroundJob(self.dialog, work, success, error, on_cancel=cancelled)
        self._job.start()

    def _draw_chart(self) -> None:
        """批量试算折线图（V3.3；V3.5.2 适配实际画布宽度）"""
        self.canvas.delete("all")
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        if width <= 1:
            width = 620
        if height <= 1:
            height = 170
        if len(self.rows) < 2:
            self.canvas.create_text(
                width // 2, height // 2, text="运行试算后显示对比曲线",
                fill=COLORS['chart_muted'],
            )
            return
        metric = self._metric_label_to_key.get(
            self.metric_var.get(), "total_output"
        )
        series = [row.get(metric, 0.0) for row in self.rows[1:]]
        base_value = self.rows[0].get(metric, 0.0)
        values = [value for value in series + [base_value] if value is not None]
        if not values:
            self.canvas.create_text(
                width // 2, height // 2, text="零产出：单位人工成本无法计算",
                fill=COLORS['chart_muted'],
            )
            return
        vmin, vmax = min(values), max(values)
        span = (vmax - vmin) or 1.0
        pad = 34
        points = []
        for i, value in enumerate(series):
            if value is None:
                continue
            x = pad + i * (width - 2 * pad) / max(len(series) - 1, 1)
            y = height - pad - (value - vmin) / span * (height - 2 * pad)
            points.append((x, y))
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            self.canvas.create_line(x1, y1, x2, y2, fill=COLORS['chart_primary'], width=2)
        for x, y in points:
            self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=COLORS['chart_primary'])
        if base_value is not None:
            baseline_y = height - pad - (base_value - vmin) / span * (height - 2 * pad)
            self.canvas.create_line(
                pad, baseline_y, width - pad, baseline_y,
                fill=COLORS['chart_reference'], dash=(4, 3),
            )
        self.canvas.create_text(
            8, 6, anchor=tk.NW,
            text=(
                f"{self.METRIC_LABELS.get(metric, metric)} 曲线"
                f"（基线 {format_actual_unit_cost(base_value)}；无法计算的点不绘制）"
            ),
            fill=COLORS['chart_text'],
        )

    def _on_param_change(self) -> None:
        """切换参数时给出常用取值建议（V3.3.1）"""
        param = self._param_label_to_key.get(
            self.param_var.get(), "worker_count"
        )
        bottleneck = self.line.find_bottleneck() if self.line else None
        if param == "worker_count":
            n = bottleneck.worker_count if bottleneck else 1
            self.values_var.set(f"{max(1, n - 1)},{n},{n + 1}")
        elif param == "machine_count":
            n = bottleneck.machine_count if bottleneck else 1
            self.values_var.set(f"{max(1, n - 1)},{n},{n + 1}")
        elif param == "machine_takt":
            takt = bottleneck.machine_takt if bottleneck and bottleneck.machine_takt else 2.0
            self.values_var.set(f"{max(0.5, takt - 1):g},{takt:g},{takt + 1:g}")
        elif param == "oee":
            self.values_var.set("0.80,0.85,0.90")
        elif param == "shift_hours":
            self.values_var.set("8,10,12")

    def _export_excel(self) -> None:
        """导出试算结果（V3.3.1）"""
        try:
            import pandas as pd

            if not self.rows:
                messagebox.showinfo("提示", "请先点击「开始试算」")
                return
            path = filedialog.asksaveasfilename(
                title="导出批量试算结果",
                defaultextension=".xlsx",
                initialfile="批量试算结果.xlsx",
                filetypes=[("Excel 文件", "*.xlsx")],
            )
            if not path:
                return
            df = pd.DataFrame([
                {
                    "方案": row["label"],
                    "本次总产出": row["total_output"],
                    "预计日产量": row["daily_output"],
                    "本次单位人工成本": format_actual_unit_cost(row["unit_cost"]),
                    "预计UPPH": row["upph"],
                }
                for row in self.rows
            ])
            df.to_excel(path, index=False)
            messagebox.showinfo("成功", f"已导出：{path}")
        except Exception as e:
            messagebox.showerror("导出失败", f"{e}\n\n详细日志：logs/app.log")

    def _close(self) -> None:
        if getattr(self, "_job_running", False):
            self._job.cancel()
            self.cancel_button.config(state=tk.DISABLED, text="正在取消...")
            return
        self.dialog.destroy()


class OptimizeDialog:
    """
    智能优化对话框（V3.2 P2）

    以单位成本最小或总产出最大为目标，遗传算法搜索 TOP 方案。
    """

    OBJECTIVE_LABELS = {
        "unit_cost": "本次单位人工成本最小",
        "output": "本次总产出最大",
    }

    def __init__(
        self,
        parent,
        production_line: Optional[ProductionLine],
        on_apply=None,
        can_apply=None,
    ):
        self.line = production_line
        self.on_apply = on_apply
        self.can_apply = can_apply
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("智能优化（遗传算法）")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self._close())
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)
        _place_dialog(self.dialog, 620, 580, min_w=540, min_h=460)
        self.dialog.wait_window()

    def _create_widgets(self) -> None:
        main = scrollable_form(self.dialog, padding=16)
        main.columnconfigure(1, weight=1)

        ttk.Label(main, text="优化目标:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self._objective_label_to_key = {
            label: key for key, label in self.OBJECTIVE_LABELS.items()
        }
        self.objective_var = tk.StringVar(value=self.OBJECTIVE_LABELS["unit_cost"])
        self.objective_combo = ttk.Combobox(
            main,
            textvariable=self.objective_var,
            values=list(self.OBJECTIVE_LABELS.values()),
            state="readonly",
            width=22,
        )
        self.objective_combo.grid(row=0, column=1, sticky=tk.W, pady=5)

        ttk.Label(main, text="迭代代数:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.generations_var = tk.StringVar(value="8")
        ttk.Entry(main, textvariable=self.generations_var, width=12).grid(
            row=1, column=1, sticky=tk.W, pady=5
        )

        ttk.Label(main, text="种群大小:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.population_var = tk.StringVar(value="6")
        ttk.Entry(main, textvariable=self.population_var, width=12).grid(
            row=2, column=1, sticky=tk.W, pady=5
        )

        ttk.Label(main, text="仿真时长(小时):").grid(
            row=3, column=0, sticky=tk.W, pady=5
        )
        self.duration_var = tk.StringVar(
            value=str(self.line.shift_hours) if self.line else "8"
        )
        ttk.Entry(main, textvariable=self.duration_var, width=12).grid(
            row=3, column=1, sticky=tk.W, pady=5
        )

        ttk.Label(main, text="锁定工序（可多选，Cmd/Ctrl 点选）:").grid(
            row=4, column=0, sticky=tk.NW, pady=5
        )
        locked_wrap = ttk.Frame(main)
        locked_wrap.grid(row=4, column=1, sticky=tk.EW, pady=5)
        self.locked_listbox = tk.Listbox(
            locked_wrap, height=5, selectmode=tk.EXTENDED, exportselection=False
        )
        style_text_widget(self.locked_listbox)
        locked_scroll = ttk.Scrollbar(
            locked_wrap, orient=tk.VERTICAL, command=self.locked_listbox.yview
        )
        self.locked_listbox.configure(yscrollcommand=locked_scroll.set)
        if self.line:
            for station in self.line.stations:
                self.locked_listbox.insert(tk.END, f"{station.id} {station.name}")
        self.locked_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        locked_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        controls = ttk.Frame(main)
        controls.grid(row=5, column=0, columnspan=2, sticky=tk.EW, pady=10)
        ttk.Button(
            controls, text="开始优化", command=self._run, style="Primary.TButton"
        ).pack(side=tk.LEFT)
        self.busy_bar = ttk.Progressbar(controls, mode="indeterminate", length=120)
        self.cancel_button = ttk.Button(controls, text="取消任务 / 关闭", command=self._close)
        self.cancel_button.allow_while_busy = True
        self.cancel_button.pack(side=tk.RIGHT, padx=4)
        self.progress_var = tk.StringVar(value="")
        ttk.Label(main, textvariable=self.progress_var).grid(
            row=6, column=0, columnspan=2, sticky=tk.W
        )
        ttk.Label(
            main,
            text="搜索范围：工序人数 1-10、缓冲区 10-500、机台节拍 ±50%",
            foreground=COLORS["text_secondary"],
        ).grid(row=7, column=0, columnspan=2, sticky=tk.W, pady=(4, 0))

        HelpSection(
            main,
            "使用说明",
            "目标：让本次总产出最大，或本次单位人工成本最小。\n"
            "搜索参数：每道工序的人数（1-10）、缓冲区容量（10-500）、"
            "机台节拍（仅节拍工序，0.5s ~ 当前×1.5）。\n"
            "迭代代数：遗传算法进化的轮数；代数越多搜索越充分、越接近最优，"
            "但计算时间成倍增加（每代 = 种群大小次仿真）。\n"
            "种群大小：每一代同时评估的方案个数；越大搜索覆盖面越广，"
            "每代计算越慢。总仿真次数 ≈ 种群 × 代数。\n"
            "锁定工序：在列表中选中工序（可多选）后，该工序参数保持当前值"
            "不参与搜索，适合固定设备/不可变工位。\n"
            "结果口径：预计单位人工成本=预计日人工÷预计日产量；"
            "本次单位人工成本=本次人工费用÷末端良品，零产出不可计算。\n"
            "方案运用：在结果表选中某个 TOP 方案，点「应用选中方案」，"
            "该方案的人数/缓冲区/节拍会写入当前产线并刷新主界面，"
            "之后可保存方案或继续仿真验证。",
        ).grid(row=8, column=0, columnspan=2, sticky=tk.W, pady=(8, 0))

    def _run(self) -> None:
        if getattr(self, "_job_running", False):
            return
        try:
            objective = self._objective_label_to_key.get(
                self.objective_var.get(), "unit_cost"
            )
            generations = int(self.generations_var.get())
            population = int(self.population_var.get())
            if not 1 <= generations <= 100 or not 2 <= population <= 100:
                raise ValueError("迭代代数需在 1–100，种群大小需在 2–100")
            duration = float(self.duration_var.get())
            locked = [
                self.locked_listbox.get(index).split(" ")[0]
                for index in self.locked_listbox.curselection()
            ]
            line = copy.deepcopy(self.line)
            self._result_revision = self.line.configuration_revision()
        except Exception as exc:
            messagebox.showerror("优化失败", str(exc))
            return

        self._job_running = True
        self._saved_states = set_dialog_busy(self.dialog, True)
        self.busy_bar.pack(side=tk.LEFT, padx=8)
        self.busy_bar.start(10)
        self.progress_var.set("正在计算基线...")

        def work(progress):
            baseline_engine = SimulationEngine(copy.deepcopy(line))
            baseline_engine.random_seed = 42
            base = baseline_engine.run_sync(
                duration_hours=duration, cancel_event=progress.cancel_event
            )
            base_row = {
                "rank": "基线",
                "output": base.total_output,
                "unit_cost": format_cost(base.kpis.get("unit_cost")),
                "actual_unit_cost": format_cost(base.kpis.get("actual_unit_cost")),
                "total_cost": format_cost(base.kpis.get("actual_labor_cost"), 1),
                "params": "当前配置",
            }

            def _progress(generation, total, best):
                progress(f"正在优化：第 {generation}/{total} 代，当前最优得分 {best:.1f}")

            top = optimize(
                line,
                objective=objective,
                generations=generations,
                population=population,
                duration_hours=duration,
                locked_stations=locked,
                progress_callback=_progress,
                cancel_event=progress.cancel_event,
            )
            return base_row, top

        def finish():
            self.busy_bar.stop()
            self.busy_bar.pack_forget()
            set_dialog_busy(self.dialog, False, self._saved_states)
            self._job_running = False

        def success(result):
            finish()
            base_row, top = result
            if not top:
                messagebox.showwarning("提示", "未找到可行方案")
                return
            self._top = top

            rows = [base_row]
            for s in top:
                rows.append({
                    "rank": f"TOP{s['rank']}",
                    "output": s["total_output"],
                    "unit_cost": format_cost(s.get("theoretical_unit_cost")),
                    "actual_unit_cost": format_cost(s["actual_unit_cost"]),
                    "total_cost": format_cost(s["total_cost"], 1),
                    "params": _params_text(s["params"]),
                })
            columns = [
                ("rank", "方案", 60, tk.CENTER),
                ("output", "本次总产出", 90, tk.E),
                ("unit_cost", "预计单位人工成本", 130, tk.E),
                ("actual_unit_cost", "本次单位人工成本", 130, tk.E),
                ("total_cost", "本次人工成本", 110, tk.E),
                ("params", "参数", 420, tk.W),
            ]
            dialog = ResultTableDialog(
                self.dialog,
                f"智能优化结果（{self.OBJECTIVE_LABELS.get(objective, objective)}）",
                columns,
                rows,
                highlight_key="rank",
                highlight_value="基线",
                actions=[("应用选中方案", self._apply_selected)],
            )
            self.progress_var.set("优化完成")

        def error(exc):
            finish()
            messagebox.showerror("优化失败", f"{exc}\n\n详细日志：logs/app.log")

        def cancelled():
            finish()
            self.dialog.destroy()

        self._job = BackgroundJob(
            self.dialog, work, success, error,
            on_progress=lambda value: self.progress_var.set(value),
            on_cancel=cancelled,
        )
        self._job.start()

    def _apply_selected(self, dialog) -> None:
        """把选中的 TOP 方案应用到当前产线（V3.3.1）"""
        can_apply = getattr(self, "can_apply", None)
        if can_apply is not None and not can_apply():
            return
        if self.line.configuration_revision() != self._result_revision:
            messagebox.showwarning("结果已过期", "配置已变化，请重新优化。")
            return
        row = dialog.get_selected_row()
        if row is None:
            messagebox.showwarning("提示", "请先在结果表选中一个方案")
            return
        rank = row.get("rank", "")
        if rank == "基线":
            messagebox.showinfo("提示", "基线为当前配置，无需应用")
            return
        entry = next(
            (t for t in getattr(self, "_top", []) if f"TOP{t['rank']}" == rank),
            None,
        )
        if entry is None:
            return
        for station in self.line.stations:
            params = entry["params"].get(station.id)
            if not params:
                continue
            station.worker_count = params["worker_count"]
            station.buffer_capacity = params["buffer_capacity"]
            if station.machine_takt and params.get("machine_takt"):
                station.machine_takt = params["machine_takt"]
        if self.on_apply:
            self.on_apply()
        dialog._close()
        messagebox.showinfo(
            "已应用",
            f"已应用「{rank}」到当前产线，主界面工序配置已刷新；"
            "可保存为方案或继续仿真验证。",
        )

    def _close(self) -> None:
        if getattr(self, "_job_running", False):
            self._job.cancel()
            self.cancel_button.config(state=tk.DISABLED, text="正在取消...")
            return
        self.dialog.destroy()


class HelpSection:
    """折叠式「使用说明」区块（V3.3）"""

    def __init__(self, parent, title: str = "使用说明", text: str = ""):
        self._title = title
        self.frame = ttk.Frame(parent)
        self._expanded = False
        self.btn = ttk.Button(
            self.frame, text=f"▶ {title}", command=self._toggle
        )
        self.btn.pack(anchor=tk.W)
        # 说明区限高并可滚动，展开后不再被对话框底边裁掉。
        line_count = text.count("\n") + 1
        height = max(4, min(8, line_count))
        self.body_wrap = ttk.Frame(self.frame)
        self.body = tk.Text(
            self.body_wrap, height=height, wrap=tk.WORD,
            font=(resolve_font_family(), 10),
            state=tk.DISABLED,
        )
        style_text_widget(self.body, padx=8, pady=6)
        self.body.configure(fg=COLORS["text_secondary"])
        self.body_scroll = ttk.Scrollbar(
            self.body_wrap, orient=tk.VERTICAL, command=self.body.yview)
        self.body.configure(yscrollcommand=self.body_scroll.set)
        self.body.grid(row=0, column=0, sticky="nsew")
        self.body_scroll.grid(row=0, column=1, sticky="ns")
        self.body_wrap.columnconfigure(0, weight=1)
        self.body_wrap.rowconfigure(0, weight=1)
        self.body.configure(state=tk.NORMAL)
        self.body.insert("1.0", text)
        self.body.configure(state=tk.DISABLED)
        if line_count <= height:
            self.body_scroll.grid_remove()

    def pack(self, *args, **kwargs):
        self.frame.pack(*args, **kwargs)
        return self

    def grid(self, *args, **kwargs):
        self.frame.grid(*args, **kwargs)
        return self

    def _toggle(self) -> None:
        self._expanded = not self._expanded
        self.btn.config(text=("▼ " if self._expanded else "▶ ") + self._title)
        if self._expanded:
            self.body_wrap.pack(fill=tk.X, expand=False, padx=(16, 0), pady=(2, 6))
            self._grow_to_fit()
        else:
            self.body_wrap.pack_forget()

    def _grow_to_fit(self) -> None:
        """说明展开后如果超出窗口，就把对话框增高到屏幕范围内。"""
        top = self.frame.winfo_toplevel()
        try:
            top.update_idletasks()
            bottom = self.body_wrap.winfo_rooty() + self.body_wrap.winfo_reqheight()
            visible_bottom = top.winfo_rooty() + top.winfo_height()
            overflow = bottom - visible_bottom + 16
            if overflow <= 0:
                return
            screen_bottom = top.winfo_screenheight() - 40
            room = screen_bottom - top.winfo_rooty()
            new_height = min(top.winfo_height() + overflow, max(top.winfo_height(), room))
            if new_height > top.winfo_height():
                top.geometry(f"{top.winfo_width()}x{int(new_height)}")
        except tk.TclError:
            return


def build_result_rows(columns, rows, highlight_key=None, highlight_value=None):
    """
    生成结果表格行（V3.3.3 回归修复）

    Returns:
        List[(values, is_baseline)]，供 ResultTableDialog 插入。
    """
    keys = [c[0] for c in columns]
    result = []
    for row in rows:
        result.append((
            [row.get(key, "") for key in keys],
            highlight_key is not None
            and row.get(highlight_key) == highlight_value,
        ))
    return result


class ResultTableDialog:
    """
    通用结果表格对话框（V3.3）

    columns: [(key, 列名, 宽度, anchor)]；rows: [{key: value}]
    highlight_key/highlight_value：满足条件的行高亮为基线行。
    actions: [(按钮文字, 回调)]
    """

    def __init__(
        self,
        parent,
        title: str,
        columns,
        rows,
        highlight_key: Optional[str] = None,
        highlight_value=None,
        actions=None,
        help_text: Optional[str] = None,
    ):
        self.columns = list(columns)
        self.rows = list(rows)
        self.highlight_key = highlight_key
        self.highlight_value = highlight_value
        self.actions = actions or []
        self.help_text = help_text
        self._parent_dialog = parent

        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.geometry("820x520")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self._close())
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)
        self.dialog.after_idle(self.tree.focus_set)
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() // 2) - (self.dialog.winfo_width() // 2)
        y = (self.dialog.winfo_screenheight() // 2) - (self.dialog.winfo_height() // 2)
        self.dialog.geometry(f"+{x}+{y}")
        self.dialog.wait_window()

    def _create_widgets(self) -> None:
        main = ttk.Frame(self.dialog, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(btn_frame, text="导出Excel", command=self._export_excel).pack(
            side=tk.LEFT, padx=4
        )
        ttk.Button(btn_frame, text="复制文本", command=self._copy_text).pack(
            side=tk.LEFT, padx=4
        )
        for label, callback in self.actions:
            ttk.Button(btn_frame, text=label,
                       command=lambda callback=callback: callback(self)).pack(
                side=tk.LEFT, padx=4
            )
        ttk.Button(btn_frame, text="关闭", command=self._close).pack(
            side=tk.RIGHT, padx=4
        )

        keys = [c[0] for c in self.columns]
        tree_frame = ttk.Frame(main)
        tree_frame.pack(fill=tk.BOTH, expand=True)
        self.tree = ttk.Treeview(tree_frame, columns=keys, show="headings", height=16)
        self.tree.column("#0", width=0, minwidth=0, stretch=False)
        for key, label, width, anchor in self.columns:
            self.tree.heading(key, text=label, anchor=anchor)
            self.tree.column(key, width=width, anchor=anchor)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        horizontal = ttk.Scrollbar(main, orient=tk.HORIZONTAL, command=self.tree.xview)
        horizontal.pack(fill=tk.X)
        self.tree.configure(yscrollcommand=tree_scroll.set, xscrollcommand=horizontal.set)

        if self.help_text:
            HelpSection(self.dialog, "结果说明", self.help_text).pack(
                fill=tk.X, pady=(6, 0)
            )

        for values, is_baseline in build_result_rows(
            self.columns,
            self.rows,
            self.highlight_key,
            self.highlight_value,
        ):
            item = self.tree.insert("", tk.END, values=values)
            if is_baseline:
                self.tree.item(item, tags=("baseline",))
        self.tree.tag_configure("baseline", background=COLORS['chart_baseline'])
        items = self.tree.get_children()
        if items:
            self.tree.selection_set(items[0])
            self.tree.focus(items[0])
            self.tree.see(items[0])
        self.tree.focus_set()

    def get_selected_row(self):
        """返回当前选中行（V3.3.1）"""
        selection = self.tree.selection()
        if not selection:
            return None
        index = self.tree.index(selection[0])
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def _export_excel(self) -> None:
        try:
            import pandas as pd

            path = filedialog.asksaveasfilename(
                title="导出结果",
                defaultextension=".xlsx",
                initialfile="分析结果.xlsx",
                filetypes=[("Excel 文件", "*.xlsx")],
            )
            if not path:
                return
            df = pd.DataFrame([
                {label: row.get(key, "") for key, label, _, _ in self.columns}
                for row in self.rows
            ])
            df.to_excel(path, index=False)
            messagebox.showinfo("成功", f"已导出：{path}")
        except Exception as e:
            messagebox.showerror("导出失败", f"{e}\n\n详细日志：logs/app.log")

    def _copy_text(self) -> None:
        lines = ["\t".join(label for _, label, _, _ in self.columns)]
        for row in self.rows:
            lines.append("\t".join(str(row.get(key, "")) for key, _, _, _ in self.columns))
        text = "\n".join(lines)
        self.dialog.clipboard_clear()
        self.dialog.clipboard_append(text)
        show_toast(self.dialog, "已复制到剪贴板")

    def _close(self) -> None:
        self.dialog.destroy()
        if isinstance(self._parent_dialog, tk.Toplevel) and self._parent_dialog.winfo_exists():
            self._parent_dialog.grab_set()


class HelpDialog:
    """使用说明对话框（V3.3.3：与术语/分析指南一致的可滚动窗口）"""

    HELP_TEXT = f"""{PRODUCT_SCOPE_TEXT}

【操作步骤】
1. 打开配置：首次启动会自动打开「快速配置向导」；之后用
   「文件 → 快速配置向导」或「文件 → 打开配置」载入 JSON
   （如消费硬件示例），也可从「方案」导入已有方案
2. 左侧工序配置可改节拍、人数、OEE、人员效率、缓冲区。
   {DATA_FIELD_NOTE}
   工序 OEE：{OEE_INPUT_HINT}
   液体配方、收率、罐容和换型矩阵不能在主界面改，请用 Excel 模板再导入
3. 主路径：点「计算本班结果」，立刻算完本班，再看瓶颈、报警与报告。
   「开始仿真」是可选的墙钟动画，运行中可以改速度，不改变计算口径。
   离散工序运行中可用「停机切换（换型）」模拟更换型号或规格
   （如零件装配、功能测试）。液体换型不走这个按钮
4. 保存方案（主界面或「文件 → 保存方案」）；
   「方案」菜单用于方案管理 / 对比与 KPI 历史趋势。
   带「预计」的 KPI 来自配置公式，带「本次」的 KPI 来自仿真窗口
5. 分析试算：「分析」菜单提供敏感性试算、批量试算、
   智能优化、人力规划。试算回答加人、节拍、OEE 是否更扛得住，
   不回答这张单能不能交
6. 需要存档时用「报告 → 导出报告」（Excel / PDF）
7. 快捷键：Ctrl+S 保存方案、空格 开始/暂停演示仿真

【边界】
• 回答产能、瓶颈，以及加人 / 节拍 / OEE 试算
• 不回答订单、MPS 或交期承诺
• 完整本地运行，数据不出设备"""

    def __init__(self, parent):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("使用说明")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        main = ttk.Frame(self.dialog, padding=14)
        main.pack(fill=tk.BOTH, expand=True)
        footer = ttk.Frame(main)
        footer.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))
        ttk.Button(footer, text="关闭", command=self.dialog.destroy).pack(side=tk.RIGHT)
        body = ttk.Frame(main)
        body.pack(fill=tk.BOTH, expand=True)
        text = tk.Text(body, width=56, wrap=tk.WORD, font=(resolve_font_family(), 11), spacing2=3)
        style_text_widget(text, padx=10, pady=8)
        text.insert("1.0", self.HELP_TEXT)
        text.config(state=tk.DISABLED)
        scrollbar = ttk.Scrollbar(body, orient=tk.VERTICAL, command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        _place_dialog(self.dialog, 600, 560, min_w=480, min_h=400)


class AnalysisGuideDialog:
    """分析指南（V3.3）：何时用哪个分析功能"""

    GUIDE_TEXT = f"""{PRODUCT_SCOPE_TEXT}

【如何选择分析功能】

这些功能都是产线预评估试算，不判断订单能否交货。

1. 想看某个参数变化的影响 → 敏感性试算
   操作：分析 → 敏感性试算...；结果可一键应用最优建议。

2. 想看同一参数多档取值 → 批量试算
   操作：分析 → 批量试算...；填参数与取值列表（如 1,2,3），
   蓝色曲线为方案，红色虚线为当前基线。

3. 想同时调多个参数找最优组合 → 智能优化
   操作：分析 → 智能优化...；选目标（本次产出最大/本次单位成本最小），
   可锁定工序；TOP 方案与基线同表对比。

4. 想预估人力/成本/招聘 → 人力规划
   操作：分析 → 人力规划...；输入目标日产量与班次，
   结果含工种人数、成本、招聘缺口与达产天数，可导出。

5. 想看多次运行的趋势 → KPI 历史趋势
   停止仿真或点击“记录当前产线”后查看；可多 KPI 对比与导出。

6. 想对比几个保存方案 → 方案对比 / 方案管理
   先“保存方案”，再进入方案对比查看推荐。

7. 想要完整存档 → 导出报告
   自动仿真当前产线并导出 Excel（10+ Sheet）/ PDF。

【通用建议】
- 主路径是「计算本班结果」，再看报警与失衡；墙钟动画可选；
- 用敏感性/批量试算验证方向，用智能优化做组合寻优；
- 所有结果均可导出 Excel 或复制文本。"""

    def __init__(self, parent):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("分析指南")
        self.dialog.transient(parent)
        self.dialog.grab_set()

        main = ttk.Frame(self.dialog, padding=14)
        main.pack(fill=tk.BOTH, expand=True)
        text = tk.Text(main, width=56, wrap=tk.WORD, font=(resolve_font_family(), 11), spacing2=3)
        style_text_widget(text, padx=10, pady=8)
        text.insert("1.0", self.GUIDE_TEXT)
        text.config(state=tk.DISABLED)
        scrollbar = ttk.Scrollbar(main, orient=tk.VERTICAL, command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        _place_dialog(self.dialog, 580, 560, min_w=460, min_h=400)


class ChangeoverDialog:
    """
    停机切换对话框（V3.3.1）

    通过工序下拉选择要换型的工序，避免用户在画布/工序列表中寻找。
    """

    def __init__(self, parent, production_line: Optional[ProductionLine]):
        self.line = production_line
        self.result: Optional[Dict[str, Any]] = None
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("停机切换（换型）")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self._create_widgets()
        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        self.dialog.bind('<Return>', lambda e: self._confirm())
        _place_dialog(self.dialog, 540, 380, min_w=460, min_h=300)
        self.dialog.wait_window()

    def _create_widgets(self) -> None:
        main = ttk.Frame(self.dialog, padding=14)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="选择要停机的工序:").grid(
            row=0, column=0, sticky=tk.W, pady=5
        )
        station_options = []
        if self.line:
            station_options = [
                f"{s.id} {s.name}" for s in self.line.stations
            ]
        self.station_var = tk.StringVar(
            value=station_options[0] if station_options else ""
        )
        self.station_combo = ttk.Combobox(
            main,
            textvariable=self.station_var,
            values=station_options,
            state="readonly",
            width=30,
        )
        self.station_combo.grid(row=0, column=1, sticky=tk.W, pady=5)
        self.station_combo.bind("<<ComboboxSelected>>", lambda e: self._sync_default_minutes())

        ttk.Label(main, text="停机时长(分钟):").grid(
            row=1, column=0, sticky=tk.W, pady=5
        )
        first_station = self.line.stations[0] if self.line and self.line.stations else None
        self.minutes_var = tk.StringVar(value=default_changeover_minutes(first_station))
        self.minutes_entry = ttk.Entry(main, textvariable=self.minutes_var, width=10)
        self.minutes_entry.grid(row=1, column=1, sticky=tk.W, pady=5)
        ttk.Label(
            main,
            text="默认取所选工序的切换时间（未配置时取 45 分钟）；当前加工完成后开始换型。",
            foreground=COLORS["text_secondary"],
            wraplength=480,
            justify=tk.LEFT,
        ).grid(row=2, column=0, columnspan=2, sticky=tk.W, pady=5)

        btn_row = ttk.Frame(main)
        btn_row.grid(row=3, column=0, columnspan=2, sticky=tk.W, pady=10)
        ttk.Button(
            btn_row, text="提交换型请求", command=self._confirm, style="Primary.TButton"
        ).pack(side=tk.LEFT)
        ttk.Button(btn_row, text="取消", command=self.dialog.destroy).pack(
            side=tk.LEFT, padx=(8, 0)
        )
        HelpSection(
            main,
            "使用说明",
            CHANGEOVER_HELP,
        ).grid(row=4, column=0, columnspan=2, sticky=tk.EW, pady=(8, 0))
        main.columnconfigure(1, weight=1)

    def _sync_default_minutes(self) -> None:
        if not self.line:
            return
        text = self.station_var.get().strip()
        station_id = text.split(" ")[0] if text else ""
        station = self.line.get_station(station_id) if station_id else None
        self.minutes_var.set(default_changeover_minutes(station))

    def _confirm(self) -> None:
        text = self.station_var.get()
        if not text:
            messagebox.showwarning("警告", "请先选择工序")
            return
        try:
            value = float(self.minutes_var.get())
            if not math.isfinite(value) or not value.is_integer():
                raise ValueError("not an integer")
            minutes = int(value)
        except (TypeError, ValueError, OverflowError):
            messagebox.showerror("错误", "停机时长必须是整数分钟", parent=self.dialog)
            return
        if minutes <= 0:
            messagebox.showerror("错误", "停机时长必须大于 0", parent=self.dialog)
            return
        self.result = {
            "station_id": text.split(" ")[0],
            "station_name": text.split(" ", 1)[1] if " " in text else text,
            "minutes": minutes,
        }
        self.dialog.destroy()


class WizardDialog:
    """
    快速配置向导 - 分步引导新手完成产线配置

    步骤：
    1. 选择模板（简单/标准/复杂/空白）
    2. 选择数据来源（模板 / Excel 导入）
    3. 设置班次
    4. 完成（可选立即开始仿真）

    使用方式：
        dialog = WizardDialog(parent)
        if dialog.result:
            line = dialog.result['production_line']
            auto_start = dialog.result['auto_start']
    """

    from src.templates import ASSEMBLY_TEMPLATES as TEMPLATES
    AUTO_START_DEFAULT = False

    def __init__(self, parent):
        """初始化向导对话框"""
        self.result = None
        self.parent = parent
        self.step_index = 0
        self.production_line: Optional[ProductionLine] = None

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("快速配置向导")
        self.dialog.transient(parent)
        self.dialog.minsize(560, 360)
        # 打开时钉在正文顶部。用户滚动之后才放开，避免一打开就停在底部。
        self._stick_top = True

        self.template_var = tk.StringVar(value="standard")
        self.excel_path_var = tk.StringVar(value="")
        self.shift_hours_var = tk.StringVar(value="8")
        self.break_minutes_var = tk.StringVar(value="60")
        self.wage_var = tk.StringVar(value="20.0")
        self.auto_start_var = tk.BooleanVar(value=self.AUTO_START_DEFAULT)
        # V3.3.5：模板/类型变更追踪（Excel 导入保护 + 产线重建）
        self.excel_imported = False
        self._loading_template_var = False
        self._last_template = "standard"
        self._last_production_type = "assembly"

        self._create_widgets()
        self.template_var.trace_add("write", self._on_template_change)
        self.production_type_var.trace_add("write", self._on_template_change)
        self.dialog.bind('<Escape>', lambda e: self.dialog.destroy())
        self._show_step(0)
        self._place_dialog()
        self._pin_scroll_top()
        # Configure 会在映射后再改滚动区域，idle 和稍后各钉一次顶部。
        self.dialog.after_idle(self._pin_scroll_top)
        self.dialog.after(50, self._pin_scroll_top)
        try:
            self.dialog.grab_set()
        except tk.TclError:
            pass
        self.dialog.wait_window()

    def _create_widgets(self) -> None:
        """创建界面组件。底栏先占位，正文放进可滚动区域。"""
        self.main_frame = ttk.Frame(self.dialog, padding=(12, 10))
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # 先 pack 底栏，窗口变矮时取消/下一步不会被挤成一条缝。
        button_frame = ttk.Frame(self.main_frame)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
        self.btn_prev = ttk.Button(button_frame, text="上一步", command=self._prev)
        self.btn_prev.pack(side=tk.LEFT)
        self.btn_cancel = ttk.Button(button_frame, text="取消", command=self._cancel)
        self.btn_cancel.pack(side=tk.LEFT, padx=5)
        self.btn_next = ttk.Button(
            button_frame, text="下一步", command=self._next, style="Primary.TButton"
        )
        self.btn_next.pack(side=tk.RIGHT)

        self.step_label = ttk.Label(self.main_frame, style="Section.TLabel")
        self.step_label.pack(anchor=tk.W, pady=(0, 8))

        self._body_canvas = tk.Canvas(
            self.main_frame,
            height=400,
            highlightthickness=0,
            bg=COLORS["surface"],
            takefocus=False,
        )
        self._body_scroll = ttk.Scrollbar(
            self.main_frame, orient=tk.VERTICAL, command=self._body_canvas.yview
        )
        self._body_canvas.configure(yscrollcommand=self._body_scroll.set)
        self._body_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._body_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.step_container = ttk.Frame(self._body_canvas)
        self._body_window = self._body_canvas.create_window(
            (0, 0), window=self.step_container, anchor="nw"
        )
        self.step_container.bind("<Configure>", self._sync_body_scroll)
        self._body_canvas.bind("<Configure>", self._fit_body_width)

        self.page_template = ttk.Frame(self.step_container)
        self.page_source = ttk.Frame(self.step_container)
        self.page_shift = ttk.Frame(self.step_container)
        self.page_finish = ttk.Frame(self.step_container)

        self._build_page_template()
        self._build_page_source()
        self._build_page_shift()
        self._build_page_finish()
        self._bind_body_wheel(self._body_canvas)

    def _sync_body_scroll(self, _event=None) -> None:
        """内容变高时更新滚动范围；未手动滚动前保持在第一步顶部。"""
        canvas = getattr(self, "_body_canvas", None)
        if canvas is None:
            return
        try:
            canvas.configure(scrollregion=canvas.bbox("all") or (0, 0, 0, 0))
            if self._stick_top:
                canvas.yview_moveto(0)
        except tk.TclError:
            return

    def _fit_body_width(self, event) -> None:
        """正文跟视口同宽，避免向导内部再出现横向滚动。"""
        try:
            self._body_canvas.itemconfigure(self._body_window, width=event.width)
            if self._stick_top:
                self._body_canvas.yview_moveto(0)
        except tk.TclError:
            return

    def _pin_scroll_top(self) -> None:
        """把向导正文滚回顶部，让第一步选项和标题可见。"""
        self._stick_top = True
        canvas = getattr(self, "_body_canvas", None)
        if canvas is None:
            return
        try:
            canvas.update_idletasks()
            canvas.yview_moveto(0)
        except tk.TclError:
            return

    def _place_dialog(self) -> None:
        """按屏幕夹紧窗口，一次写上宽高和坐标，避免只改位置把尺寸丢掉。"""
        self.dialog.update_idletasks()
        req_w = max(self.dialog.winfo_reqwidth(), 680)
        req_h = min(max(self.dialog.winfo_reqheight(), 480), 560)
        width, height, x, y = place_dialog_on_screen(
            self.dialog.winfo_screenwidth(),
            self.dialog.winfo_screenheight(),
            req_w,
            req_h,
        )
        self.dialog.geometry(f"{width}x{height}+{x}+{y}")
        self.dialog.minsize(min(560, width), min(360, height))

    def _bind_body_wheel(self, widget) -> None:
        """正文超出视口时用滚轮滚动，并停止强制回顶。"""
        def wheel(event):
            canvas = self._body_canvas
            try:
                if self.step_container.winfo_reqheight() <= canvas.winfo_height():
                    return
            except tk.TclError:
                return
            number = getattr(event, "num", None)
            delta = getattr(event, "delta", 0) or 0
            if number == 4 or delta > 0:
                steps = -1
            elif number == 5 or delta < 0:
                steps = 1
            else:
                return
            self._stick_top = False
            canvas.yview_scroll(steps, "units")
            return "break"

        # 摘要文本自己有滚动条，不抢走它的滚轮。
        if not isinstance(widget, tk.Text):
            widget.bind("<MouseWheel>", wheel, add="+")
            widget.bind("<Button-4>", wheel, add="+")
            widget.bind("<Button-5>", wheel, add="+")
        for child in widget.winfo_children():
            self._bind_body_wheel(child)

    def _build_page_template(self) -> None:
        """步骤 1：模板选择"""
        ttk.Label(
            self.page_template,
            text="选择执行模型；离散装配也支持机台与质检；新手建议先选「标准产线」体验完整流程。",
            foreground="gray",
            wraplength=620,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 6))

        ttk.Label(self.page_template, text="选择生产类型：", font=(resolve_font_family(), 10)).pack(
            anchor=tk.W, pady=(0, 5)
        )
        self.production_type_var = tk.StringVar(value="assembly")
        type_hints = {
            "assembly": "离散装配，默认单位：件，可在产出单位中修改",
            "liquid_filling": "液体/批量生产，计量单位：千克。配方、收率、罐容和换型矩阵只读",
            "pouch_packaging": "高速机台包装，默认单位：件，可修改",
        }
        for key, label in [
            ("assembly", "通用离散装配"),
            ("liquid_filling", "液体批次（液体/批量）"),
            ("pouch_packaging", "机台包装（高速机台）"),
        ]:
            radio = ttk.Radiobutton(
                self.page_template,
                text=label,
                variable=self.production_type_var,
                value=key,
            )
            radio.pack(anchor=tk.W, pady=2)
            ToolTip(radio, type_hints[key])
        ttk.Separator(self.page_template, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=8)

        ttk.Label(self.page_template, text="选择产线模板：", font=(resolve_font_family(), 10)).pack(anchor=tk.W, pady=5)
        template_hints = {
            "simple": "3 工序快速体验，适合首次了解流程",
            "standard": "5 工序均衡示例，推荐新手（默认）",
            "complex": "8 工序合成示例，须按现场测时校准",
            "blank": "从零手动添加，适合已有明确配置",
        }
        self._template_radios = {}
        for key, label in [
            ("simple", "简单产线（3 工序）"),
            ("standard", "标准产线（5 工序）"),
            ("complex", "复杂产线（8 工序示例）"),
            ("blank", "空白产线（手动添加）"),
        ]:
            radio = ttk.Radiobutton(
                self.page_template,
                text=label,
                variable=self.template_var,
                value=key,
            )
            radio.pack(anchor=tk.W, pady=3)
            self._template_radios[key] = radio
            ToolTip(radio, template_hints[key])
        ttk.Button(
            self.page_template,
            text="术语速查",
            command=lambda: GlossaryDialog(self.dialog),
        ).pack(anchor=tk.W, pady=8)

    def _build_page_source(self) -> None:
        """步骤 2：数据来源"""
        ttk.Label(self.page_source, text="数据来源：", font=(resolve_font_family(), 10)).pack(anchor=tk.W, pady=5)
        ttk.Label(
            self.page_source,
            text="默认使用所选模板；也可以额外从 Excel 导入替换模板数据。",
            foreground="gray",
        ).pack(anchor=tk.W, pady=(0, 10))

        source_frame = ttk.Frame(self.page_source)
        source_frame.pack(fill=tk.X)
        ttk.Button(source_frame, text="选择 Excel 文件...", command=self._pick_excel).pack(side=tk.LEFT)
        self.excel_label = ttk.Label(source_frame, text="未选择", foreground="gray")
        self.excel_label.pack(side=tk.LEFT, padx=10)

    def _build_page_shift(self) -> None:
        """步骤 3：班次设置"""
        ttk.Label(self.page_shift, text="班次设置：", font=(resolve_font_family(), 10)).pack(anchor=tk.W, pady=5)
        ttk.Label(
            self.page_shift,
            text="以下参数用于计算日产能与人力成本。",
            foreground="gray",
        ).pack(anchor=tk.W, pady=(0, 6))
        form = ttk.Frame(self.page_shift)
        form.pack(fill=tk.X, pady=10)

        ttk.Label(form, text="班次时长(小时):").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.shift_hours_entry = ttk.Entry(form, textvariable=self.shift_hours_var, width=10)
        self.shift_hours_entry.grid(row=0, column=1, padx=10)
        ttk.Label(form, text="每班计划工作小时数", foreground="gray").grid(
            row=0, column=2, sticky=tk.W
        )

        ttk.Label(form, text="休息时间(分钟):").grid(row=1, column=0, sticky=tk.W, pady=5)
        ttk.Entry(form, textvariable=self.break_minutes_var, width=10).grid(row=1, column=1, padx=10)
        ttk.Label(form, text="班内休息总分钟（含用餐）", foreground="gray").grid(
            row=1, column=2, sticky=tk.W
        )

        ttk.Label(form, text="工人时薪(元/小时):").grid(row=2, column=0, sticky=tk.W, pady=5)
        ttk.Entry(form, textvariable=self.wage_var, width=10).grid(row=2, column=1, padx=10)
        ttk.Label(form, text="用于成本与人力规划估算", foreground="gray").grid(
            row=2, column=2, sticky=tk.W
        )

    def _build_page_finish(self) -> None:
        """步骤 4：完成"""
        ttk.Label(
            self.page_finish,
            text="完成后回到主界面，点「计算本班结果」看瓶颈与报告。"
                 "「开始仿真」只是可选的墙钟动画。",
            foreground="gray",
            wraplength=620,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 5))
        summary_frame = ttk.Frame(self.page_finish)
        summary_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        self.summary_text = tk.Text(
            summary_frame, height=12, width=70, wrap=tk.WORD, state=tk.DISABLED,
        )
        style_text_widget(self.summary_text, padx=8, pady=6)
        summary_scroll = ttk.Scrollbar(summary_frame, command=self.summary_text.yview)
        self.summary_text.configure(yscrollcommand=summary_scroll.set)
        self.summary_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        summary_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        ttk.Checkbutton(
            self.page_finish,
            text="可选：完成后播放墙钟动画（演示仿真，不改变计算口径）",
            variable=self.auto_start_var,
        ).pack(anchor=tk.W, pady=5)

    def _pick_excel(self) -> None:
        """选择并导入 Excel 配置"""
        from tkinter import filedialog
        from src.utils import import_from_excel

        path = filedialog.askopenfilename(
            title="导入 Excel 配置",
            filetypes=[("Excel 文件", "*.xlsx *.xls"), ("所有文件", "*.*")],
        )
        if not path:
            return
        line, error = import_from_excel(path)
        if line:
            self.production_line = line
            self.excel_imported = True
            self.excel_path_var.set(path)
            self.shift_hours_var.set(str(line.shift_hours))
            self.break_minutes_var.set(str(line.break_minutes))
            self.wage_var.set(str(line.worker_hourly_wage))
            self.excel_label.config(text=f"已导入：{path}（{len(line.stations)} 个工序）", foreground="green")
            # 同步第 1 步的选择状态，避免界面与实际产线不一致
            type_keys = {
                ProductionType.ASSEMBLY: "assembly",
                ProductionType.LIQUID_FILLING: "liquid_filling",
                ProductionType.POUCH_PACKAGING: "pouch_packaging",
            }
            self._loading_template_var = True
            try:
                self.production_type_var.set(type_keys.get(line.production_type, "assembly"))
                self.template_var.set("blank")
                self._last_production_type = self.production_type_var.get()
                self._last_template = "blank"
            finally:
                self._loading_template_var = False
        else:
            messagebox.showerror("导入失败", error or "未知错误")

    def _on_template_change(self, *_args) -> None:
        """模板/生产类型变更：重置已生成的产线，避免旧配置残留。

        若已导入 Excel，需用户确认后才会用新配置覆盖导入数据。
        """
        if self._loading_template_var:
            return
        if not resolve_template_reset(
            self.excel_imported,
            lambda: messagebox.askyesno(
                "切换模板",
                "已导入 Excel 产线。切换模板/生产类型将使用新配置并覆盖导入数据，是否继续？",
            ),
        ):
            # 用户取消：恢复变更前的选择
            self._loading_template_var = True
            try:
                self.template_var.set(self._last_template)
                self.production_type_var.set(self._last_production_type)
            finally:
                self._loading_template_var = False
            return
        self._last_template = self.template_var.get()
        self._last_production_type = self.production_type_var.get()
        if hasattr(self, '_template_radios'):
            is_assembly = self.production_type_var.get() == 'assembly'
            for key, radio in self._template_radios.items():
                radio.config(state=tk.NORMAL if is_assembly or key in ('standard', 'blank')
                             else tk.DISABLED)
            self._template_radios['standard'].config(
                text='标准产线（5 工序）' if is_assembly else '内置模板（3 工序）'
            )
            if not is_assembly and self.template_var.get() not in ('standard', 'blank'):
                self._loading_template_var = True
                self.template_var.set('standard')
                self._last_template = 'standard'
                self._loading_template_var = False
        self.excel_imported = False
        self.production_line = None
        if hasattr(self, "excel_label"):
            self.excel_label.config(text="未选择", foreground="gray")

    def _make_template_line(self) -> ProductionLine:
        """根据所选模板创建产线"""
        production_type = self.production_type_var.get()
        if self.template_var.get() == 'blank':
            return ProductionLine('新产线', production_type=ProductionType(production_type))
        if production_type == "liquid_filling":
            from src.templates import build_process_template
            return build_process_template("liquid_filling")
        if production_type == "pouch_packaging":
            from src.templates import build_process_template
            return build_process_template("pouch_packaging")
        return build_template_line(self.template_var.get())

    def _show_step(self, index: int) -> None:
        """切换步骤页面，并回到该步顶部。"""
        self.step_index = index
        self._stick_top = True
        pages = [self.page_template, self.page_source, self.page_shift, self.page_finish]
        titles = ["第 1 步 / 共 4 步：选择模板", "第 2 步 / 共 4 步：数据来源", "第 3 步 / 共 4 步：班次设置", "第 4 步 / 共 4 步：完成"]
        for i, page in enumerate(pages):
            page.pack_forget()
        pages[index].pack(fill=tk.BOTH, expand=True)
        self.step_label.config(text=titles[index])
        self.btn_prev.config(state=tk.NORMAL if index > 0 else tk.DISABLED)
        self.btn_next.config(text="完成" if index == len(pages) - 1 else "下一步")
        self._pin_scroll_top()
        if index == 2:
            # 页面切换后聚焦首个输入，同时使macOS刷新刚映射的表单控件。
            self.dialog.after_idle(self._focus_shift_hours)
        else:
            self.dialog.after_idle(self._pin_scroll_top)
        if index == len(pages) - 1:
            self._refresh_summary()

    def _focus_shift_hours(self) -> None:
        """聚焦班次时长，但仍把该步留在视口顶部。"""
        self._pin_scroll_top()
        try:
            self.shift_hours_entry.focus_set()
        except tk.TclError:
            return
        self._pin_scroll_top()

    def _refresh_summary(self) -> None:
        """刷新完成页摘要"""
        if self.production_line is None:
            self.production_line = self._make_template_line()
        line = self.production_line
        try:
            shift_hours, break_minutes, wage = parse_shift_params(
                self.shift_hours_var.get(), self.break_minutes_var.get(), self.wage_var.get()
            )
        except ValueError as exc:
            self.summary_text.config(state=tk.NORMAL)
            self.summary_text.delete('1.0', tk.END)
            self.summary_text.insert('1.0', f'班次参数需修正：{exc}\n请返回上一步修改。')
            self.summary_text.config(state=tk.DISABLED)
            return
        line.shift_hours = shift_hours
        line.break_minutes = break_minutes
        line.worker_hourly_wage = wage
        summary = (
            f"产线名称：{line.name}\n"
            f"工序数量：{len(line.stations)}\n"
            f"总人数：{sum(s.worker_count for s in line.stations)} 人\n"
            f"班次：{self.shift_hours_var.get()} 小时 / 休息 {self.break_minutes_var.get()} 分钟\n"
            f"时薪：{self.wage_var.get()} 元/小时\n"
        )
        if line.stations:
            unit = line.get_unit()
            summary += f"预计瓶颈产能：{line.get_bottleneck_capacity():.0f} {unit}/h\n"
            summary += f"预计日产量：{line.calculate_daily_output():.0f} {unit}\n"
        liquid_note = format_liquid_readonly_summary(line)
        if liquid_note:
            summary += "\n" + liquid_note + "\n"
        self.summary_text.config(state=tk.NORMAL)
        self.summary_text.delete("1.0", tk.END)
        self.summary_text.insert("1.0", summary)
        self.summary_text.config(state=tk.DISABLED)

    def _prev(self) -> None:
        if self.step_index > 0:
            self._show_step(self.step_index - 1)

    def _next(self) -> None:
        if self.step_index < 3:
            # 进入步骤 3 前确保产线已就绪
            if self.step_index == 1 and self.production_line is None:
                self.production_line = self._make_template_line()
            if self.step_index == 2:
                try:
                    parse_shift_params(self.shift_hours_var.get(), self.break_minutes_var.get(),
                                       self.wage_var.get())
                except ValueError as exc:
                    messagebox.showerror("参数错误", str(exc))
                    return
            self._show_step(self.step_index + 1)
            return

        # 完成：应用班次配置
        try:
            shift_hours, break_minutes, wage = parse_shift_params(
                self.shift_hours_var.get(),
                self.break_minutes_var.get(),
                self.wage_var.get(),
            )
        except ValueError as e:
            messagebox.showerror("参数错误", str(e))
            return

        if self.production_line is None:
            self.production_line = self._make_template_line()
        self.production_line.shift_hours = shift_hours
        self.production_line.break_minutes = break_minutes
        self.production_line.worker_hourly_wage = wage

        self.result = {
            "production_line": self.production_line,
            "auto_start": self.auto_start_var.get(),
        }
        self.dialog.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.dialog.destroy()
