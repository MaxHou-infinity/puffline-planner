"""GUI 交互逻辑单元测试（不依赖显示环境）"""

from types import SimpleNamespace
from queue import Queue

from src.gui_main import MainWindow
from src.gui_jobs import BackgroundJob

from src.gui_canvas import compute_reorder_order
from src.gui_panels import (
    KPIDashboard, build_template_line, format_history_title, station_edit_fields,
)
from src.models import ProductionType


def test_compute_reorder_order_move_to_middle():
    order = ["s01", "s02", "s03"]
    positions = {"s01": (0, 0), "s02": (100, 0), "s03": (200, 0)}
    new_order = compute_reorder_order(order, "s03", positions, 150, 0)
    assert new_order == ["s01", "s03", "s02"]


def test_pause_exposes_mouse_resume_button():
    calls = []
    window = MainWindow.__new__(MainWindow)
    window.simulation_engine = SimpleNamespace(pause=lambda: calls.append("pause"))
    window.btn_start = SimpleNamespace(config=lambda **kwargs: calls.append(kwargs))
    window.btn_pause = SimpleNamespace(config=lambda **kwargs: calls.append(kwargs))
    window.status_bar = SimpleNamespace(config=lambda **kwargs: None)
    window.kpi_dashboard = SimpleNamespace(set_run_state=lambda state: calls.append(state))
    window._btn_pause_simulation()
    assert "pause" in calls
    assert {"state": "normal", "text": "继续仿真"} in calls
    assert "paused" in calls


def test_natural_completion_is_observed_on_tk_thread():
    window = MainWindow.__new__(MainWindow)
    engine = SimpleNamespace(is_running=False)
    window.simulation_engine = engine
    window._analysis_busy = False
    calls = []
    window._finalize_simulation = lambda completed: calls.append(completed)
    window._poll_simulation_completion(engine)
    assert calls == [True]


def test_stop_always_stops_engine_when_snapshot_fails(monkeypatch):
    from src import gui_main

    window = MainWindow.__new__(MainWindow)
    calls = []
    widget = SimpleNamespace(config=lambda **kwargs: None)
    window.simulation_engine = SimpleNamespace(
        total_output=7, build_result=lambda: SimpleNamespace(duration_seconds=10),
        stop=lambda: calls.append("stopped"),
    )
    window.production_line = SimpleNamespace(stations=[], configuration_revision=lambda: 'r1')
    window._run_line = None
    window._lock_configuration = lambda value: None
    window.logger = SimpleNamespace(exception=lambda *args: None)
    window.btn_start = window.btn_pause = window.btn_stop = widget
    window.btn_changeover = window.speed_combo = window.status_bar = widget
    window.config_panel = SimpleNamespace(set_editable=lambda value: None)
    window.kpi_dashboard = SimpleNamespace(
        set_run_state=lambda state: None, update_actual_output=lambda value: None,
        update_timestamp=lambda value: None,
    )
    window.canvas_view = SimpleNamespace(
        drag_enabled=False, update_production_line=lambda line: None
    )
    monkeypatch.setattr(gui_main, "build_snapshot", lambda *args: (_ for _ in ()).throw(ValueError("bad")))
    monkeypatch.setattr(gui_main.messagebox, "showwarning", lambda *args: calls.append("warned"))
    window._btn_stop_simulation()
    assert calls == ["stopped", "warned"]
    assert window.simulation_engine is None


def test_worker_states_are_coalesced_before_tk_update():
    window = MainWindow.__new__(MainWindow)
    engine = object()
    states = []
    window.simulation_engine = engine
    window._state_queue = Queue(maxsize=1)
    window.root = SimpleNamespace(after=lambda *args: None)
    window._update_simulation_state = states.append
    window._on_simulation_state_update(engine, "old")
    window._on_simulation_state_update(engine, "new")
    window._drain_simulation_states()
    assert states == ["new"]


def test_background_job_delivers_result_when_tk_polls():
    values = []
    owner = SimpleNamespace(winfo_exists=lambda: True, after=lambda *args: None)
    job = BackgroundJob(owner, lambda progress: 7, values.append, values.append)
    job.messages.put(("success", 7))
    job._poll()
    assert values == [7]


def test_actual_output_is_distinct_from_estimates():
    values = []
    dashboard = KPIDashboard.__new__(KPIDashboard)
    dashboard.current_unit = "袋"
    dashboard.actual_output_label = SimpleNamespace(config=lambda **kwargs: values.append(kwargs))
    dashboard.update_actual_output(1234)
    assert values == [{"text": "本次仿真产出：1,234 袋"}]


def test_history_title_without_reference_is_not_empty():
    assert format_history_title("日产量", "单位成本") == "日产量 vs 单位成本"
    assert format_history_title("日产量", reference=12.5).endswith("当前值 12.50）")


def test_compute_reorder_order_invalid():
    order = ["s01", "s02"]
    positions = {"s01": (0, 0), "s02": (100, 0)}
    assert compute_reorder_order(order, "missing", positions, 0, 0) is None
    assert compute_reorder_order(order, "s01", {"s01": (0, 0)}, 0, 0) is None


def test_build_template_line():
    assert len(build_template_line("simple").stations) == 3
    assert len(build_template_line("standard").stations) == 5
    assert len(build_template_line("complex").stations) == 8
    assert build_template_line("blank").stations == []
    assert build_template_line("complex").stations[0].name == "镭雕"


def test_dialog_handler_methods_exist():
    from src.gui_panels import (
        AlertPanel,
        SaveScenarioDialog,
        ScenarioCompareDialog,
        ScenarioManageDialog,
        ShiftConfigDialog,
        StationDialog,
        WizardDialog,
    )

    assert hasattr(ShiftConfigDialog, "_btn_ok")
    assert hasattr(ShiftConfigDialog, "_btn_cancel")
    assert hasattr(StationDialog, "_btn_ok")
    assert hasattr(StationDialog, "_btn_cancel")
    assert hasattr(SaveScenarioDialog, "_on_confirm")
    assert hasattr(SaveScenarioDialog, "_on_cancel")
    assert hasattr(WizardDialog, "_next")
    assert hasattr(WizardDialog, "_cancel")
    assert hasattr(ScenarioManageDialog, "_delete_selected")
    assert hasattr(ScenarioManageDialog, "_import_selected")
    assert hasattr(ScenarioManageDialog, "_toggle_compare")
    assert hasattr(ScenarioManageDialog, "_toggle_check")
    assert hasattr(ScenarioManageDialog, "_confirm_compare")
    assert hasattr(AlertPanel, "_copy_alerts")
    assert hasattr(SaveScenarioDialog, "_browse_path")
    assert hasattr(ScenarioCompareDialog, "_export_excel")
    assert hasattr(AlertPanel, "_apply_filter")
    assert hasattr(AlertPanel, "_clear")
    assert hasattr(AlertPanel, "_toggle_collapse")


def test_hr_planning_dialog_methods_exist():
    from src.gui_panels import HrPlanningDialog

    assert hasattr(HrPlanningDialog, "_compute")
    assert hasattr(HrPlanningDialog, "_export_excel")
    assert hasattr(HrPlanningDialog, "_export_pdf")
    assert hasattr(HrPlanningDialog, "_cancel")
    assert hasattr(HrPlanningDialog, "_parse_current")
    assert hasattr(HrPlanningDialog, "_parse_hiring")
    assert hasattr(HrPlanningDialog, "_fill_current")
    assert hasattr(HrPlanningDialog, "_open_result_table")


def test_history_dialog_methods_exist():
    from src.gui_panels import HistoryDialog

    assert hasattr(HistoryDialog, "_record")
    assert hasattr(HistoryDialog, "_refresh")
    assert hasattr(HistoryDialog, "_draw_chart")
    assert hasattr(HistoryDialog, "_close")
    assert hasattr(HistoryDialog, "_export_history")
    assert hasattr(HistoryDialog, "_clear_history")


def test_sweep_dialog_methods_exist():
    from src.gui_panels import SweepDialog

    assert hasattr(SweepDialog, "_run")
    assert hasattr(SweepDialog, "_close")
    assert hasattr(SweepDialog, "_draw_chart")


def test_optimize_dialog_methods_exist():
    from src.gui_panels import OptimizeDialog

    assert hasattr(OptimizeDialog, "_run")
    assert hasattr(OptimizeDialog, "_close")
    assert hasattr(OptimizeDialog, "_apply_selected")


def test_result_table_and_help_section_methods_exist():
    from src.gui_panels import HelpSection, ResultTableDialog

    assert hasattr(ResultTableDialog, "_export_excel")
    assert hasattr(ResultTableDialog, "_copy_text")
    assert hasattr(ResultTableDialog, "_close")
    assert hasattr(ResultTableDialog, "get_selected_row")
    assert hasattr(HelpSection, "_toggle")


def test_analysis_guide_dialog_exists():
    from src.gui_panels import AnalysisGuideDialog

    assert hasattr(AnalysisGuideDialog, "GUIDE_TEXT")
    assert len(AnalysisGuideDialog.GUIDE_TEXT) > 100


def test_changeover_dialog_methods_exist():
    from src.gui_panels import ChangeoverDialog

    assert hasattr(ChangeoverDialog, "_confirm")
    assert hasattr(ChangeoverDialog, "_create_widgets")


def test_build_result_rows_keeps_all_rows():
    """V3.3.3 回归：结果表格行插入逻辑不可丢失"""
    from src.gui_panels import build_result_rows

    columns = [("rank", "方案", 60, "center"), ("output", "总产出", 90, "e")]
    rows = [
        {"rank": "基线", "output": 100},
        {"rank": "TOP1", "output": 200},
    ]
    built = build_result_rows(columns, rows, highlight_key="rank", highlight_value="基线")

    assert len(built) == 2
    assert built[0] == (["基线", 100], True)
    assert built[1] == (["TOP1", 200], False)


def test_canvas_capacity_text_uses_dynamic_unit():
    from src.gui_canvas import format_capacity_text

    assert format_capacity_text(100, "袋") == "100 袋/h"
    assert format_capacity_text(100, "千克") == "100 千克/h"
    assert format_capacity_text(100, "颗") == "100 颗/h"


def test_station_edit_fields_mapping():
    assert station_edit_fields(ProductionType.ASSEMBLY) == {
        "machine_takt", "job_role", "sampling_rate", "defect_rate", "rework_minutes",
    }
    assert station_edit_fields(ProductionType.LIQUID_FILLING) == {
        "clean_time_minutes",
        "job_role",
        "sampling_rate",
        "defect_rate",
        "rework_minutes",
    }
    assert station_edit_fields(ProductionType.POUCH_PACKAGING) == {
        "machine_takt",
        "job_role",
        "sampling_rate",
        "defect_rate",
        "rework_minutes",
    }


def test_glossary_fuzzy_search():
    from src.gui_panels import fuzzy_contains

    assert fuzzy_contains("瓶颈", "瓶颈")
    assert fuzzy_contains("罐容约束", "罐容")
    assert fuzzy_contains("OEE分解", "oee")
    assert fuzzy_contains("本周新增需求", "新增需求")
    # 顺序包含（容忍缺字）：query 字符按顺序出现在文本中
    assert fuzzy_contains("批次排产序列", "批序")
    assert not fuzzy_contains("瓶颈", "OEE")


def test_glossary_dialog_search_methods_exist():
    from src.gui_panels import GlossaryDialog

    assert hasattr(GlossaryDialog, "_render")


def test_help_dialog_exists():
    from src.gui_panels import HelpDialog

    assert hasattr(HelpDialog, "HELP_TEXT")
    assert "停机切换" in HelpDialog.HELP_TEXT
    assert "Ctrl+S" in HelpDialog.HELP_TEXT
    assert "计算本班结果" in HelpDialog.HELP_TEXT
    assert "口味" not in HelpDialog.HELP_TEXT
    assert "不回答" in HelpDialog.HELP_TEXT
    assert "没有订单、MPS 或交期承诺" in HelpDialog.HELP_TEXT
    assert "数据字段，本版不参与派工/界面编辑" in HelpDialog.HELP_TEXT
    assert "经典可用×性能×质量" in HelpDialog.HELP_TEXT


def test_expected_versus_actual_labels_and_zero_output():
    from src.gui_panels import (
        CHANGEOVER_HELP,
        SCENARIO_COMPARE_HELP,
        SWEEP_HELP,
        SweepDialog,
        WizardDialog,
        describe_history_storage,
        format_actual_unit_cost,
        format_effective_takt,
        history_actual_cost_text,
    )
    from src.models import Station

    machine = Station("s01", "功能测试", 99, 1, machine_takt=20)
    manual = Station("s02", "零件装配", 25, 2)
    assert format_effective_takt(machine) == "20.0（机台）"
    assert format_effective_takt(manual) == "25.0"
    assert format_actual_unit_cost(None) == "无法计算"
    assert history_actual_cost_text({"unit_cost": 1.2}) == "无法计算"
    assert history_actual_cost_text({"unit_cost": 1.2, "actual_unit_cost": None}) == "无法计算"
    assert history_actual_cost_text({"actual_unit_cost": 0.5}) == "0.500"
    assert WizardDialog.AUTO_START_DEFAULT is False
    assert SweepDialog.METRIC_LABELS["total_output"] == "本次总产出"
    assert SweepDialog.METRIC_LABELS["unit_cost"] == "本次单位人工成本"
    assert SweepDialog.METRIC_LABELS["upph"] == "预计 UPPH"
    assert "2-5" not in SCENARIO_COMPARE_HELP
    assert "最多保存 5 个" in SCENARIO_COMPARE_HELP
    assert "3 个" in SCENARIO_COMPARE_HELP
    assert "镭雕" not in SWEEP_HELP
    assert "零件装配" in SWEEP_HELP
    assert "configs/run_history.json" not in describe_history_storage()
    assert "应用支持目录" in describe_history_storage()
    assert "口味" not in CHANGEOVER_HELP
    from src.gui_panels import OEE_INPUT_HINT, PRODUCT_SCOPE_TEXT
    assert "经典可用×性能×质量" in OEE_INPUT_HINT
    assert "不是随机停机" in OEE_INPUT_HINT
    assert "这条线理论上能不能扛" in PRODUCT_SCOPE_TEXT
    assert "这张单能不能交" in PRODUCT_SCOPE_TEXT


def test_station_editor_validation_covers_buffer_and_efficiency():
    from src.gui_panels import validate_station_in_line
    from src.models import Station

    line = build_template_line("simple")
    station = Station("s01", "零件装配", 25, 2, buffer_capacity=8, efficiency=0.9)
    assert validate_station_in_line(line, station, "s01")[0] is True
    station.buffer_capacity = 0
    assert validate_station_in_line(line, station, "s01")[0] is False
    station.buffer_capacity = 8
    station.efficiency = 1.4
    ok, message = validate_station_in_line(line, station, "s01")
    assert ok is False
    assert "人员效率" in message
    assert "efficiency" not in message


def test_about_dialog_class_and_urls():
    import os

    from src.gui_panels import AboutDialog
    from src.version import (
        BUG_REPORT_URL,
        PRODUCT_NAME,
        WECHAT_QR_PATH,
        WECHAT_QR_SMALL_PATH,
    )

    assert callable(AboutDialog)
    assert PRODUCT_NAME == "PuffLine Planner"
    assert BUG_REPORT_URL == "https://github.com/MaxHou-infinity/puffline-planner/issues"
    assert isinstance(WECHAT_QR_PATH, str)
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.exists(os.path.join(repo_root, WECHAT_QR_PATH))
    assert os.path.exists(os.path.join(repo_root, WECHAT_QR_SMALL_PATH))


def test_v352_chinese_formatting_and_canvas_helpers():
    import pytest
    from src.gui_canvas import (
        compute_canvas_overlay_layout,
        format_batch_status,
        truncate_station_name,
    )
    from src.gui_panels import (
        capacity_heading,
        default_changeover_minutes,
        format_alert_entry,
        parse_float_field,
        parse_int_field,
    )
    from src.models import Alert, BatchStatus, Station

    # 所有批次状态均有中文标签，不暴露英文枚举值
    for status in BatchStatus:
        label = format_batch_status(status)
        assert label != status.value
        assert any('\u4e00' <= ch <= '\u9fff' for ch in label)

    # 报警正文使用中文级别，不含英文 CRITICAL/WARNING/INFO
    for severity, expected in (('critical', '严重'), ('warning', '警告'), ('info', '信息')):
        entry = format_alert_entry(Alert(severity, severity, 's01', '测试消息', '检查瓶颈'))
        assert f'[{expected}]' in entry
        assert severity.upper() not in entry

    # 长工序名截断防溢出
    assert truncate_station_name('零件装配') == '零件装配'
    truncated = truncate_station_name('高精密自动化超声波焊接装配工位')
    assert truncated.endswith('…') and len(truncated) < 10

    # 窄画布图例自动换行，液体批次摘要不与图例同行重叠
    wide = compute_canvas_overlay_layout(900, 140, has_batch_summary=True)
    narrow = compute_canvas_overlay_layout(440, 220, has_batch_summary=True)
    assert wide['legend_y'] == 15 and wide['batch_y'] > wide['legend_y']
    assert narrow['legend_y'] > 15 and narrow['batch_y'] > narrow['legend_y']
    assert narrow['min_start_y'] > wide['min_start_y']

    # 中文数值解析直指字段名，不吐英文 ValueError
    assert parse_float_field(' 8.5 ', '单件加工时间') == 8.5
    assert parse_float_field('', '机台节拍', allow_empty=True) is None
    assert parse_int_field('3.0', '人员数量') == 3
    with pytest.raises(ValueError, match='单件加工时间'):
        parse_float_field('abc', '单件加工时间')
    with pytest.raises(ValueError, match='人员数量'):
        parse_int_field('2.5', '人员数量')

    # 停机切换默认时长优先取工序切换时间，0 时回退 45
    assert default_changeover_minutes(Station('s01', '装配', 20, 1, changeover_time=30)) == '30'
    assert default_changeover_minutes(Station('s02', '包装', 20, 1, changeover_time=0)) == '45'
    assert default_changeover_minutes(None) == '45'
    assert capacity_heading('') == '产能/件'
