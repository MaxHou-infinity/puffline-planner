# v3.5.2 交互 / 视觉 / 体验优化路线图

状态：已合并到 `main` 并正式发布为 **v3.5.2**。创建日期：2026-11-29。发布代码提交为 `16ef86e`（人力规划工种解析、Excel 表头、取整容差与口径展示）；注释标签 `v3.5.2` 指向该提交，未再移动。随后 `84578da` 将 README 与用户指南的安装包下载链接更新为 v3.5.2。

## 定位与范围边界

- 本版定位：**纯交互、视觉与体验打磨**，不增加新功能，不改变产品 IE 产线预评估定位，不改变仿真物理与产能计算公式。
- 评估依据：基于 `v3.5.1`（`30bb3cf`）实际源码审查 + 真实 macOS Tkinter 界面探针测量（`1280×800`、`1000×620` 及全部高频对话框实际几何尺寸、事件绑定与渲染文本）。

## 体验问题清单与实施方案

| 编号 | 优先级 | 主题 | 状态 |
|---|---|---|---|
| U1 | P0 | 中文自定义消息/确认/输入对话框，消除英文按钮与子窗遮挡 | 已完成并验证 |
| U2 | P0 | 主控制栏主次按钮重排、视觉分组、字号统一与锁定一致性 | 已完成并验证 |
| U3 | P0 | 分析提醒栏去残余英文、补滚动条与空态引导、修复复制按钮跳动 | 已完成并验证 |
| U4 | P1 | 画布顶栏防重叠、批次状态中文化、长名称防溢出与 macOS 右键兼容 | 已完成并验证 |
| U5 | P1 | 过期结果视觉提示、班次修改同步副标题与表单中文报错 | 已完成并验证 |
| U6 | P1 | 高频对话框裁切/滚动/焦点/键盘与列表双击编辑修复 | 已完成并验证 |
| U7 | P2 | ToolTip 与 Toast 屏幕边界防裁切与销毁安全 | 已完成并验证 |

---

### U1（P0）：中文自定义消息 / 确认 / 输入对话框

- **问题与证据**：
  - `e_pod_line_simulator/src/gui_main.py:692, 860, 868, 1267, 1685, 1760` 与 `e_pod_line_simulator/src/gui_panels.py:1080, 2210, 3160, 4602` 调用原生 `messagebox.askyesno` / `askyesnocancel`，以及全仓共 118 处 `messagebox` 调用；在 macOS Tk 下按钮默认显示英文 `Yes / No / Cancel / OK`。
  - `e_pod_line_simulator/src/gui_main.py:1542`「产出单位」调用 `simpledialog.askstring`，按钮固定为英文 `OK / Cancel`，与浅色圆角控件视觉割裂。
  - 多处嵌套对话框内的弹窗（如 `gui_panels.py:2210` 删除方案、`3160` 清空历史、`4602` 向导切换模板）未传 `parent`，易被模态子窗遮挡或关闭后丢失父窗 grab。
- **改什么**：
  - 在 `e_pod_line_simulator/src/ui_controls.py` 实现与 `puffline` 主题一致的中文模态对话框门面 `cn_messagebox`（`askyesno` / `askyesnocancel` / `showinfo` / `showwarning` / `showerror`，按钮分别为「是 / 否」「是 / 否 / 取消」「确定」）与 `cn_simpledialog`（`askstring`，按钮「确定 / 取消」）。
  - 自动解析当前活跃父窗（优先 `grab_current()`，其次活跃顶层窗，最后根窗口），设置 `transient`、`lift`、`grab_set` 与屏幕夹紧居中，关闭时自动恢复父窗 grab。
  - 保留完整键盘与默认按钮行为：`Return` 触发默认/当前聚焦按钮，`Escape` 触发取消/否/关闭，`Tab` 与左右方向键切换按钮；`askstring` 自动聚焦并全选输入框。
  - `gui_main.py` 与 `gui_panels.py` 切到 `cn_messagebox` / `cn_simpledialog`（保留 `messagebox` / `simpledialog` 属性名以兼容现有单测 mock）。
- **为什么改**：消除所有确认、提示、报错、输入弹窗中的英文系统按钮，并彻底避免子窗遮挡与焦点丢失。
- **如何验证**：
  - 桌面测试实测打开 `askyesno`、`askyesnocancel`、`showinfo`、`askstring`，断言按钮文字全部为中文、Enter/Esc 返回值正确、嵌套关闭后恢复父窗 grab。
  - 运行全套 `pytest` 确认所有既有工作流单测通过。

---

### U2（P0）：主控制栏主次按钮重排、视觉分组、字号统一与锁定一致性

- **问题与证据**：
  - `e_pod_line_simulator/src/gui_main.py:368-385` 中可选动画按钮「开始仿真」（`Secondary.TButton`，实测 `x=405`）位于最左，主路径按钮「计算本班结果」（`Accent.TButton`，实测 `x=492`）排在第二位，与主路径文案「打开配置 → 计算本班结果 → 看瓶颈与报告」顺序倒置。
  - `gui_main.py:368-436` 主操作与演示动画按钮混排无分隔；实测 `1000×620` 窗口下 `control_frame` 需求宽 442px、可用宽 456px，接近右缘溢出阈值。
  - `e_pod_line_simulator/src/theme.py:211` `Primary.TButton` 使用正数 pt 字号 `(family, 11)`，与 `TButton` / `Accent.TButton` / `Secondary.TButton` 的负数 px 字号 `(family, -13)` 不一致，导致同排按钮字号与高度不齐平。
  - `gui_main.py:926-929, 1248-1250` 在仿真运行或后台分析期间未同步禁用 `btn_output_unit`；空产线点「产出单位」静默返回无提示，液体批次点「产出单位」需先填完再报错。
- **改什么**：
  - 控制栏将「计算本班结果」放在最左侧（主按钮样式），右侧加轻量竖向分隔线再排可选演示动画组（「开始仿真」「暂停」「停止」「速度:」）；宽度不足时将「速度」折至下一行防止裁切。
  - 统一 `theme.py` 按钮字号为 `(family, -13)`（主按钮加粗 `(family, -13, 'bold')`，保持等高）。
  - 将 `btn_output_unit` 加入 `_lock_configuration` 与 `_set_analysis_busy` 锁定清单；空产线或液体批次点击「产出单位」时直接弹出清晰中文说明。
- **为什么改**：让主路径成为视觉第一落点，统一全应用按钮比例，避免窄屏裁切与“看似可点实则无效/报错”的困惑。
- **如何验证**：
  - 桌面测试断言 `btn_compute.winfo_rootx() < btn_start.winfo_rootx()`、`Primary.TButton` 与普通按钮字号口径一致、`1000×620` 所有按钮可见不裁切。
  - 单测验证运行锁定时 `btn_output_unit` 状态同步及空产线/液体产线提示。

---

### U3（P0）：分析提醒栏（AlertPanel）去残余英文、补滚动条与空态、修复复制按钮跳动

- **问题与证据**：
  - `e_pod_line_simulator/src/gui_panels.py:1054` 报警正文直接输出英文 `[CRITICAL]` / `[WARNING]` / `[INFO]`，与筛选下拉中文「严重 / 警告 / 信息」不统一。
  - `gui_panels.py:1019-1024` `AlertPanel.text_widget` 缺少垂直滚动条，多条报警时无法直观查看滚动位置。
  - `gui_panels.py:1040-1067` 无报警或筛选 0 命中时显示整块空白，无引导文案，也无条数统计。
  - `gui_panels.py:1107-1108` 复制按钮初始文字为「复制」，点击后变为「✅ 已复制」，1.2 秒后变为「📋 复制」（与初始文字不一致且导致按钮变宽跳动），且 `after` 回调未检查控件是否存在。
- **改什么**：
  - 级别显示统一改为中文「严重 / 警告 / 信息」。
  - 为报警文本区增加垂直滚动条，放入独立可折叠容器。
  - 增加清晰空态提示（区分「尚无提醒，请先点击计算本班结果」与「当前筛选下暂无提醒」）与顶部筛选旁轻量条数显示；`_copy_alerts` 基于过滤后真实报警数据构建剪贴板内容，绝不复制占位文案。
  - 复制按钮文案统一为「复制」→「已复制」→「复制」，并加 `winfo_exists()` 保护。
- **为什么改**：消除主界面最显眼的英文残留，改善多条报警阅读与零报警初见体验。
- **如何验证**：
  - 单测验证报警格式化不含 `CRITICAL/WARNING/INFO`、空态不误复制占位文本、复制按钮文字前后一致。
  - 桌面测试验证滚动条可见、折叠/展开不破坏布局。

---

### U4（P1）：画布顶栏防重叠、批次状态中文化、长名称防溢出与 macOS 右键兼容

- **问题与证据**：
  - `e_pod_line_simulator/src/gui_canvas.py:342-380, 742-753` 实测画布宽 443px（`1000×620` 窗口）时，`type_badge`（x=11..229, y=12..28）与 `status_legend`（x=103..433, y=11..20）直接文字重叠；液体批次模式下右上角 `batch_summary`（x=371..432, y=12）更与 `status_legend` 重叠。
  - `gui_canvas.py:368, 388` 液体批次状态直接展示英文枚举值 `b.status.value`（`queued` / `mixing` / `aging` / `filling` / `qc` / `rework` / `released` / `rejected`）。
  - `gui_canvas.py:466-473` 卡片宽 120px，超长工序名无截断保护会超出卡片边框；`gui_canvas.py:617-618` 跨行曲线箭头方向取错下标 `points[-2]`（即 `end_x` 自身导致水平分量为 0）。
  - `gui_canvas.py:186` 仅绑定 `<Button-3>`，macOS Aqua Tk 下双指/右键常发送 `<Button-2>` 或 `<Control-Button-1>`。
  - `gui_canvas.py:487, 673, 721, 735` 与 `gui_panels.py:108, 129, 752-757, 846` 空产线兜底单位仍残留旧版「颗」，未对齐 v3.5 默认「件」。
- **改什么**：
  - 动态排布画布顶栏：画布宽度不足以并排放下类型徽标与状态图例时，图例自动落到第二行（`y=34`），同时按顶栏实际高度调整 `start_y`；液体批次摘要排在图例下方靠右，避免重叠。
  - 将 `BatchStatus` 全部映射为中文（排队中 / 调配中 / 陈化中 / 灌装中 / 质检中 / 返工中 / 已放行 / 已隔离）。
  - 为画布工序名增加长度截断保护（超长加 `…`）；修正跨行曲线箭头方向坐标为 `points[-4], points[-3]`。
  - 画布补绑 `<Button-2>` 与 `<Control-Button-1>` 弹出工序右键菜单。
  - 空界面默认展示单位统一为「件」（不改动旧 JSON/Excel 兼容逻辑）。
- **为什么改**：消除窄窗与液体模式的明显叠字与英文枚举泄露，修复 macOS 画布右键菜单无法呼出的问题。
- **如何验证**：
  - 单测验证批次状态中文化映射、长名称截断、顶栏布局防重叠纯函数。
  - 桌面测试在窄窗与液体模式下断言 `type_badge`、`status_legend`、`batch_summary` 三者外接框互不相交。

---

### U5（P1）：过期结果视觉提示、班次修改同步副标题与表单中文报错

- **问题与证据**：
  - `e_pod_line_simulator/src/gui_main.py:1203-1205` 与 `gui_panels.py:822-849` 中「本次仿真产出」在有效结果、尚未仿真、以及「配置已变化，需重新仿真」三种状态下均用同一灰色，用户编辑参数后容易忽视旧结果已失效。
  - `gui_main.py:1580-1590` 修改班次后未调用 `_update_status_meta()`，页眉副标题仍显示修改前的班次时长。
  - `gui_panels.py:1527-1528` `ShiftConfigDialog._btn_ok` 使用 `int()` 解析班次与休息时间，加载 `8.0` 后点击确定会报英文 `invalid literal for int() with base 10: '8.0'`。
  - `gui_panels.py:1319-1348, 1416` `StationDialog._btn_ok` 遇到非法数字时直接弹出 Python 英文 `ValueError`（如 `could not convert string to float`）。
  - `gui_panels.py:926` 扩展 KPI 摘要行批次周期仍使用英文单位 `min`。
- **改什么**：
  - `KPIDashboard.actual_output_label` 按状态分色：尚未仿真用次要灰、配置变化过期用醒目警示琥珀色、有效实绩用深色加粗。
  - `_btn_config_shift` 更新班次后同步调用 `_update_status_meta()`。
  - `ShiftConfigDialog._btn_ok` 复用 `parse_shift_params` 支持小数并给出指明字段的中文错误；`StationDialog._btn_ok` 使用中文数值解析辅助，报错直指具体字段。
  - `update_v13_kpis` 将 `min` 统一改为 `分钟`。
- **为什么改**：让“配置已改→结果已过期→需重算”的状态反馈一目了然，杜绝面向用户的英文异常文本。
- **如何验证**：
  - 单测验证过期/空/实绩配色、班次保存刷新副标题、`ShiftConfigDialog` 接收 `"8.0"` 及中文报错、`StationDialog` 非法输入报错不含英文异常栈词。

---

### U6（P1）：高频对话框裁切、滚动条、表头对齐、焦点与列表交互修复

- **问题与证据**（均经真实桌面探针复现）：
  - `ShiftConfigDialog`（`gui_panels.py:1456`）：固定 `360×230`，实测内容需求高 `236px`，底部日成本说明被轻微裁切。
  - `GlossaryDialog`（`gui_panels.py:2229-2286`）：未绑定 `<Escape>`；未聚焦搜索框；实测需求高 `685px` > 窗口 `520px` 且关闭按钮排在列表后易被挤压；长释义列（440px）被截断无完整阅读方式。
  - `HistoryDialog`（`gui_panels.py:2897, 2956-2979`）：实测需求高 `709px` > 窗口 `620px`；历史表格缺少垂直滚动条；折线图不随窗口缩放重绘；数值列表头未与单元格对齐。
  - `SweepDialog`（`gui_panels.py:3193, 3267-3314, 3422`）：实测「导出Excel」「▶ 使用说明」初始超出视口（+75/+125px）；结果表无垂直滚动条；折线图写死宽 640px 造成裁切且不响应缩放；「开始试算」无主按钮样式。
  - `OptimizeDialog`（`gui_panels.py:3546, 3588, 3598`）：锁定工序列表仅 4 行且无滚动条（5~8 工序模板后排工序看不见）；表单不可滚动；「开始优化」无主按钮样式。
  - `ChangeoverDialog`（`gui_panels.py:4193, 4203`）：停机时长写死 `"45"`，未按用户指南默认带入所选工序的 `changeover_time`；缺少「取消」按钮且主按钮无强调样式。
  - `SaveScenarioDialog`（`gui_panels.py:1607, 1656`）：在多行「方案描述」框按 Enter 会误提交整个对话框。
  - `HelpDialog`（`4061`）与 `AnalysisGuideDialog`（`4122`）：`tk.Text` 默认宽度导致水平需求 `613px` > 窗口宽 `560/520px`。
  - 白底浅色主题下多个 `tk.Text` / `tk.Listbox` 无边框，视觉上与背景融为一体；多个对话框未做屏幕边界夹紧。
  - `ConfigPanel.tree`（`gui_panels.py:553-602`）：双击/回车工序行无法进入编辑；编辑保存后丢失原选中行。
- **改什么**：
  - 为上述对话框统一应用 `place_dialog_on_screen` 夹紧居中；为白底 `tk.Text`/`tk.Listbox` 统一加 1px 浅边框（`COLORS['border']`）与聚焦高亮色。
  - 逐项修复：`ShiftConfigDialog` 高度调至 270；`GlossaryDialog` 补 `<Escape>`、聚焦搜索框、固定底栏并增加 3 行只读选中释义预览区；`HistoryDialog` 收紧表高、补表格垂直滚动条、对齐表头并支持折线图随 `<Configure>` 重绘；`SweepDialog` 补表格垂直滚动条、折线图按实际宽度自适应重绘、调整初始高度与主按钮样式；`OptimizeDialog` 外层接入 `scrollable_form`、锁定列表补滚动条与主按钮样式；`ChangeoverDialog` 默认时长联动所选工序 `changeover_time`（>0 时取其值否则 45）并补「取消」与主按钮样式；`SaveScenarioDialog` 焦点在描述框内按 Enter 正常换行不误提交；`HelpDialog` / `AnalysisGuideDialog` 设定合理文本列宽与内边距。
  - `ConfigPanel.tree` 支持双击与 Enter 编辑选中工序，并在 `update_stations` 刷新后按 ID 保留当前选中项。
- **为什么改**：消除所有高频子窗口中的可见裁切、失焦、误提交、滚动缺失与低对比度输入区问题。
- **如何验证**：
  - 桌面探针重测全部对话框（无按钮裁切、无负坐标/超屏、`GlossaryDialog` 响应 Esc 且聚焦搜索框、`SaveScenarioDialog` 在描述框 Enter 不误提交、`ConfigPanel` 双击可编辑且刷新保留选中）。

---

### U7（P2）：ToolTip 与 Toast 屏幕边界防裁切与生命周期安全

- **问题与证据**：
  - `e_pod_line_simulator/src/theme.py:326-350` `ToolTip._show` 未检查 `widget.winfo_exists()`，缺少 `<Destroy>` 清理，也未按屏幕宽高夹紧位置，右侧报警栏按钮的 Tooltip 容易裁出屏幕右缘。
  - `theme.py:369-388` `Toast` 未按屏幕边界夹紧，且定时销毁未防御窗口提前关闭导致的 `TclError`。
- **改什么**：
  - 为 `ToolTip` 补齐 `winfo_exists()` 防御、`<Destroy>` 清理，以及基于屏幕宽高的坐标夹紧纯函数 `clamp_popup_position`（右/下溢出时自动左移或翻转到控件上方）。
  - 为 `Toast` 补齐屏幕边界夹紧、细边框增强白底辨识度及安全销毁回调。
- **为什么改**：避免边缘悬停提示裁出屏幕以及快速关闭对话框时的偶发回调异常。
- **如何验证**：
  - 单测验证 `clamp_popup_position` 右下边界夹紧逻辑；桌面测试验证控件销毁后无 Tk 回调异常。

---

## 不做清单（v3.5.2 明确排除）

以下能力与改动**明确不在 v3.5.2 范围内**：

1. **不新增业务功能**：不做物料/BOM 齐套面板、订单/交期/MPS、混线 SKU 路由、共享人机资源、滚动排程、随机故障模型、分支/汇合工艺、独立返修路线、液体配方/换型矩阵主界面编辑。
2. **不做深色主题**：维持现有统一浅色视觉体系。
3. **不做大规模重构**：不一次性拆分 `gui_panels.py`，不替换 Tkinter/ttkbootstrap 技术栈。
4. **不改产品定位与 IE 边界诚实口径**：保留「回答这条线理论上能不能扛，不回答这张单能不能交」、预计 vs 本次、OEE 确定性折减、液体只读摘要、技能矩阵/洁净区数据字段说明，不回退任何已有诚实文案。
5. **不改仿真物理与产能公式**：核心仿真引擎、产能与成本模型保持不变。
6. **不重复返工 v3.5.1 已落地项**：PR #4（本班计算、预计/本次、缓冲区与效率、打开配置）、PR #5（IE 边界与液体诚实摘要）、PR #6（双标题去重、主界面密度、向导可关可点、工序表头对齐、横幅标签）维持原语义，只处理仍存在的体验残余。
7. **不执行发布动作**：本阶段不切换 `main`、不合并到 main、不推送、不打 tag、不构建/上传安装包、不修改 `docs/roadmap-v3.5.0.md` 的历史叙事。本地功能分支可以 commit 以保留改动。

---

## 过程记录

- 2026-11-29：基于 `ux/v3.5.2`（`30bb3cf`）完成全量 GUI 代码审阅、342 项单元测试基线验证（+1 项真实桌面验收通过），以及实机 Tkinter 几何/焦点/溢出探针排查；形成本路线图。
- 2026-11-29：按路线图完成 U1–U7 全部实现，并同步版本号至 `3.5.2`（`version.py`、`CHANGELOG.md`、`logs.md`、`README.md`、`docs/user-guide.md`，未改动 `docs/roadmap-v3.5.0.md` 与下载链接）。
- 2026-11-29：验证结果：
  - 常规回归：`pytest tests -q` → **347 passed, 1 skipped in 7.73s**（新增 5 项单测，无弱化既有断言）。
  - 真实桌面验收：`PUFFLINE_GUI_TESTS=1 pytest tests/test_desktop_theme.py -q` → **1 passed in 1.88s**（含中文确认框/输入框、主按钮顺序、报警面板空态/滚动条/去英文、术语 Esc/释义区、保存方案回车防误提交、窄画布防重叠等验收）。
  - 全量 11 个高频对话框实机几何探针复测：全部 `overflow=(False,False)` 且 `clipped_btns=[]`。
  - 源码 `python3 run.py` 冒烟启动正常并已关闭进程；agy 实现阶段未提交。随后由开发会话在 `ux/v3.5.2` 做本地 commit 以保留改动，仍未推送、未合并、未发布。

- 2026-11-29（发布收口，后补）：体验改动与人力规划修复已合并到 `main` 并正式发布。发布代码为 `16ef86e`（`fix: 人力规划工种解析、Excel 表头、取整容差与口径展示`）；注释标签 `v3.5.2` 指向该提交，未再移动。随后 `84578da` 将 README 与用户指南的安装包下载链接从 v3.5.1 更新为 v3.5.2。本收口不改写上方既有实现过程记录。
