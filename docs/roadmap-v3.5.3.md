# v3.5.3 收口与清理路线图

状态：**已审阅通过（2026-11-29 Asia/Shanghai）**。FaFa 复审通过，Mini 审阅通过。正式文件路径为 `docs/roadmap-v3.5.3.md`。创建日期：2026-11-29（Asia/Shanghai）。**docs-only 前置 D1–D4 已完成**，于 2026-11-29（Asia/Shanghai）合入 `main`，提交 `460e792`（全 SHA：`460e79209096f49999db56b39f9f64235ea5140f`）。`version.py` 仍为 3.5.2；注释标签 `v3.5.2` 未移动，仍指向 `16ef86e`。P1 / P2 尚未开始。

- **审阅基线**：
  - 审阅时分支与 `HEAD`：`main` @ `84578dacb438b1f5e272709af930d97547961918`（工作区干净）
  - 注释标签 `v3.5.2`（对象 `469229fc`）指向：`16ef86e12fd341abe12735b20c0ae885a7631ddf`（历史标签不移动）
  - 源码版本入口：`e_pod_line_simulator/src/version.py` 当时为 `__version__ = "3.5.2"`（本轮仍不升版本）
- **起草与审阅依据**：只读仓库核验 + 结构与文档审阅报告 + FaFa 逐文件交叉复核。本路线图所有条目均对应仓库内已证实的矛盾、产品级遗留污染或残余体验缺陷，**不是功能头脑风暴**。

---

## 一、产品定位约束（锁定，不重开）

本版继续严格维持既有产品定位与 IE 边界诚实口径，**不得弱化或改写**：

- PuffLine Planner 是面向 IE 的产线预评估工具，回答「**这条线理论上能不能扛**」（产能、瓶颈、平衡率、人力配置，以及加人 / 节拍 / OEE 试算）。
- **不回答**「这张单能不能交」：无订单、无 MPS、无交期承诺。
- 主路径保持「打开配置 → **计算本班结果** → 看瓶颈与报告」，「开始仿真」为可选墙钟动画演示；「预计」与「本次」、OEE 确定性折减、液体配方/换型矩阵只读摘要、技能矩阵与洁净区仅作数据字段等既有诚实声明维持原状。

---

## 二、非目标 / 不做清单（v3.5.3 明确排除）

以下内容**明确不在 v3.5.3 范围内**：

1. **不改产品定位与 IE 边界文案**：不重开 `README.md`、`docs/user-guide.md` 及内置帮助中已定型的「能不能扛 / 不回答能不能交」叙事。
2. **不改仿真物理与产能/成本/HR 计算公式**：当前审阅未发现需调整计算公式的已证实代码缺陷，核心模型与求解逻辑保持不变。
3. **不新增业务功能**：
   - 不做物料/BOM 齐套面板（kit-panel，v3.5.0/v3.5.2 均已明确排除，当前仓库与审阅亦无实证需求）；
   - 不做订单/MPS/交期、混线 SKU 路由、共享人机资源、分支/汇合工艺、独立返修路线、随机故障模型、液体配方或换型矩阵主界面编辑；
   - 不做深色主题。
4. **不做大规模架构重构**：不拆分 `gui_panels.py`，不替换 Tkinter/ttkbootstrap 技术栈。
5. **不将 macOS Apple 代码签名与公证作为必做交付物**：未签名/未公证 ad-hoc PyInstaller 打包属于已知残余事实，本版不重写打包与签名链路（仅可留作后续可选调研）。
6. **不扩张为大型人工 QA 项目**：v3.5.0 路线图遗留的 Windows 完整人工交互、Python 3.8 实机运行、真实工厂测时参数验收继续作为显式残余风险登记，不强行塞入 v3.5.3 必做验收。
7. **不删除历史记录、合规文件与历史行业示例**：不删除 `CHANGELOG.md` 任何历史版本、不删除 `docs/roadmap-v3.5.0.md` 与 `docs/roadmap-v3.5.2.md`、不删除被历史路线图引用的截图（如 `docs/images/v3.5.0-modern-main.png`）、不删除 `examples/` 下的历史烟弹案例、不删除 `LICENSE` / `OFL.txt` / `ttkbootstrap-LICENSE.txt`、不移动已发布的历史标签（含 `v3.5.2`）。
8. **本轮 docs-only 之外不启动代码实现或发布动作**：不升 `version.py`、不打 tag、不创建 Release、不移动已发布标签。P1 / P2 与随车 C1–C2（及可选 D5 / C3）按已决定节奏在文档前置落地后尽快跟进，但不在本文件入库的同一提交中动手。

---

## 三、建议工作项（按分组与优先级排序）

工作项分为三组。Mini 已决定采用选项 1：先将分组 A 的 D1–D4（含本路线图入库，并在同一提交中更新 `AGENTS.md` 指针）作为 **docs-only 前置** 合入 `main`；文档前置落地后不要停顿，随即推进分组 B 的 P1（方案污染）与 P2（日志路径），并随车处理 C1–C2，再切 `v3.5.3`。D5 与 C3 可做，但不是拦路项。

- **分组 A（文档与协作契约纠偏）**：docs-only 前置，立即消除对后续开发/外部用户的误导。
- **分组 B（产品级遗留与小范围已证实 UX 修复）**：少量代码/配置与回归测试，构成 `v3.5.3` 补丁发版的主体。
- **分组 C（低风险死资源与打包小清理）**：零业务风险的随车整理，不膨胀为独立主线。

### 总览表

| 编号 | 分组 | 优先级 | 主题 | 是否改代码/配置 | 状态 | 备注 |
|---|---|---|---|---|---|---|
| D1 | A 文档前置 | **P0** | 修正路线图与 Agent 协作导航指针（`AGENTS.md` / `README.md` / `roadmap-v3.5.2.md`） | 仅文档 | **已完成（`460e792`）** | 防后续会话误判版本的最高风险项 |
| D2 | A 文档前置 | **P0** | 消除 `README.md` Public Beta 标签与 `CHANGELOG.md` 错位 `[Unreleased]` | 仅文档 | **已完成（`460e792`）** | 不删任何历史；归位后必须在文件最上方新建 `[Unreleased]` 记录本次文档纠正 |
| D3 | A 文档前置 | **P0** | 修正 `docs/user-guide.md` 锁速自相矛盾、启动器确认差异与安装包示例说明 | 仅文档 | **已完成（`460e792`）** | 只改用户指南，不改 `启动.bat` / `启动.command`，不改运行期锁速行为 |
| P1 | B 产品遗留 | **P0** | 消除全新安装被 `configs/scenarios.json` 静默注入烟草测试方案的污染 | 配置/代码 + 单测 | **未开始** | 兑现 v3.5.0「新建默认无烟草工序」承诺 |
| D4 | A 文档前置 | **P1** | 对齐 `CONTRIBUTING.md`、Bug 模板、`ui-a-spec.md` 归档头与审慎处理 `logs.md` | 仅文档 | **已完成（`460e792`）** | `logs.md` 默认原地更新，不草率删除 |
| P2 | B 已证实 UX | **P1** | 错误弹窗与 `utils.py` 说明对齐真实用户目录日志路径（`LOG_FILE`）；`main.py` 兜底保留原生 `messagebox` | 少量代码 + 单测 | **未开始** | 修复打包版排障找不到日志的真实痛点；本轮 docs-only 不动代码 |
| C1 | C 随车清理 | **P2** | 清理 3 处无引用低风险死文件（旧合成截图、重复 JPG 二维码、死 `ui_config.json`） | 删除死资源 | **未开始** | 保留 `utils.py` 既有测试接口 |
| C2 | C 随车清理 | **P2** | 清理 `requirements.txt` 矛盾注释与 `.spec` 过时头部注释 | 注释清理 | **未开始** | 不改依赖约束与打包逻辑 |
| C3 | C 随车清理 | **P2（可选）** | `packaging.yml` 源码 zip 排除 `docs/design/` | CI 1 行调整 | **未开始（可选）** | 仅源码 zip 排除，仓库内保留历史设计稿 |
| D5 | A 文档前置 | **P2（可选）** | `README.md` 主截图替换为当前 `main` 新拍实机截图 | 新增截图 + 文档 | **未开始（可选）** | 保留 `v3.5.0-modern-main.png` 供旧路线图引用 |

---

### 分组 A：文档与协作契约纠偏（可作 docs-only 前置清理）

#### D1（P0）：修正路线图与 Agent 协作导航指针

- **状态：已完成，`460e792`，2026-11-29。**

- **依据与证据**：
  - `AGENTS.md:105-110` 的 `Active Development Roadmap` 仍写 `v3.5.0 scope, implementation status, validation and handoff: docs/roadmap-v3.5.0.md` 并要求继续前先读该文件；且 `AGENTS.md:33` 仅写 CI 跑 macOS、`AGENTS.md:61` 写核心覆盖率目标 80%（实际 `.github/workflows/ci.yml:15,37-41` 为 `macos-latest` + `windows-latest` 双平台、11 模块 `--cov-fail-under=85`）。
  - `README.md:67` 紧跟 v3.5.2 段落却写 `开发范围、阶段记录和验证见 [v3.5.0 路线图](docs/roadmap-v3.5.0.md)`。
  - `docs/roadmap-v3.5.2.md:3,175-178` 状态仍停留于 `分支 ux/v3.5.2……未推送、未合并到 main、未打 tag、未发 Release`，过程记录止于 `347 passed`，未补记合入 `v3.5.2`（`16ef86e`）的人力规划修复与正式发布事实。
- **建议改动**：
  - 更新 `AGENTS.md`：将 CI 说明同步为 macOS + Windows 双平台与 11 模块 85% 覆盖率门禁；将 `Active Development Roadmap` 指针改为 `docs/roadmap-v3.5.3.md`。本文件必须与该指针在同一提交中入库，避免断链。
  - 更新 `README.md:67`：移除过时的 v3.5.0 路线图作为「当前开发范围」的引导，改指 `CHANGELOG.md` 与 `docs/roadmap-v3.5.3.md`（v3.5.0 路线图可保留为历史链接）。
  - 更新 `docs/roadmap-v3.5.2.md`：**保留全部历史正文不删**，仅在顶部状态栏更新为「已合并并发布 `v3.5.2`」，并在文末追加收口记录（注明 `16ef86e` HR 修复、tag `v3.5.2` 与 `84578da` 文档同步事实）。若表 U3 或对应标题仍有错别字「修复制」，只改这一处，不改写其他历史叙事。
- **完成标准（Done）**：
  - 新接手开发者或 AI Agent 仅读 `AGENTS.md` 与 `README.md` 不会再误以为仍在开发 v3.5.0 或 v3.5.2 尚未发布；`AGENTS.md` 中 CI 平台与覆盖率门禁与 `ci.yml` 逐项一致。

#### D2（P0）：消除 `README.md` Public Beta 标签与 `CHANGELOG.md` 错位 `[Unreleased]`

- **状态：已完成，`460e792`，2026-11-29。**

- **依据与证据**：
  - `README.md:27` 仍写 `当前源码版本为 **v3.5.2 Public Beta**`，但同句后半段及 GitHub Releases 均已存在正式非预发布版 `v3.5.2`。
  - `CHANGELOG.md:31-59` 存在错位的 `## [Unreleased]` 区块，夹在 `## [3.5.2] - 2026-11-29`（L6）与 `## [3.5.1] - 2026-11-01`（L60）之间；其中条目（液体批次只读摘要、IE 边界、主界面计算本班结果、预计/本次、运行中可调速等）均属于已随 `v3.5.1` 发布的 PR #4 / PR #5。
- **建议改动**：
  - `README.md:27` 移除「Public Beta」字样，使版本状态与已正式发布的 Release 一致。
  - `CHANGELOG.md` 将夹在 `[3.5.2]` 与 `[3.5.1]` 之间的错位 `## [Unreleased]` 全部条目合并归属到 `## [3.5.1] - 2026-11-01` 对应分类（`Added` / `Changed` / `Fixed`）下；**不删除任何一条历史记录**。
  - 完成归位后，docs-only 提交**必须**在 `CHANGELOG.md` 最上方（`[3.5.2]` 之前）新建 `## [Unreleased]`，只记录本次文档纠正（本路线图入库、AGENTS/README 指针、去掉 Public Beta、用户指南矛盾、`logs.md` 错别字与过期下载声明、CONTRIBUTING/CI 对齐等）。切 `v3.5.3` 时，再把这些文档条目与 P1 / P2 一并移入 `[3.5.3]`。**禁止**再把新内容夹在已发布版本之间。
- **完成标准（Done）**：
  - `README.md` 不再出现过期「Public Beta」；`CHANGELOG.md` 严格符合 Keep a Changelog 版本倒序：所有 PR #4 / #5 / #6 条目完整保留在 `[3.5.1]` 下；文件最上方有且仅有一处 `[Unreleased]`，用于记录尚未随正式版本发布的改动。

#### D3（P0）：消除 `docs/user-guide.md` 内部及与代码的口径矛盾

- **状态：已完成，`460e792`，2026-11-29。**

- **依据与证据**：
  - **锁速自相矛盾**：`docs/user-guide.md:167`（FAQ「为什么不能编辑工序？」）写「`仿真运行时会锁定编辑、速度调整和画布拖拽`」，与同文件 L58（「`运行中可以改速度，不改变计算口径`」）及实际代码 `e_pod_line_simulator/src/gui_main.py:1272-1285`（`_lock_configuration` 不禁用速度控件）直接冲突。
  - **启动器确认差异**：`docs/user-guide.md:40` 写「`缺少依赖时，会在用户确认后联网安装`」。核对源码：`e_pod_line_simulator/启动.command:45` 确有 `osascript` 确认弹窗，但 `e_pod_line_simulator/启动.bat:16-19` 无确认直接执行 `python -m pip install -r requirements.txt`。
  - **独立安装包与 `examples/` 落差**：macOS（`.spec:22-25`）与 Windows（`packaging.yml:74-75`）桌面包未内置 `examples/`，代码 `utils.py:95-114` 在找不到示例时安全降级弹出文件选择框，而 `docs/user-guide.md:48-49` 未作区分说明；另 L214 仍以 `完整开发记录见 [v3.5.0 路线图]` 结尾。
- **建议改动**：
  - 仅修正 `docs/user-guide.md:167` FAQ，删除「速度调整」三字（不改运行期代码行为）。
  - 仅更新 `docs/user-guide.md` 启动器说明：如实写清「macOS 会弹窗确认后再联网安装，Windows 在控制台提示后直接安装、没有单独确认框」。**不改** `启动.bat` 或 `启动.command`。
  - 补充独立打包版若未附带 `examples/` 目录会回退到文件选择框的说明；更新仍把 v3.5.0 路线图当成现行开发记录的结尾指引，并简要补齐 v3.5.2 面向用户的关键变更（中文弹窗、主按钮置首、人力规划招培费与工种口径）。
- **完成标准（Done）**：
  - `docs/user-guide.md` 内部无自相矛盾，且锁速、启动器、示例入口与现行代码及打包产物完全吻合。

#### D4（P1）：对齐贡献指南、Issue 模板、历史设计稿归档头与审慎处理 `logs.md`

- **状态：已完成，`460e792`，2026-11-29。**

- **依据与证据**：
  - `CONTRIBUTING.md:35-41` 覆盖率示例仅列 5 个模块且无 `--cov-fail-under=85`，落后于 `ci.yml:37-41`（11 模块 + 85% 硬门禁）。
  - `.github/ISSUE_TEMPLATE/bug_report.yml:14` 占位符仍写 `placeholder: 例如 v3.3.2`。
  - `docs/design/ui-a-spec.md:3,14-16,42` 仍写「待所有者验收」「正式发布验收仍未完成」，字号/行高（14px / 36px / 行高 44px）与现行 `e_pod_line_simulator/src/theme.py:201,255`（`-13px`、`rowheight=28`）不一致。
  - `logs.md:8` 存在错别字「`修复制按钮文案跳动`」，`logs.md:13` 仍称「`已发布桌面安装包下载链接继续指向已上架的 v3.5.1 / latest`」（在 `84578da` 后已过时），且漏记 `16ef86e` HR 修复与 `84578da`。
- **建议改动**：
  - `CONTRIBUTING.md:35-41` 同步为与 `ci.yml` 一致的 11 模块覆盖率命令与 85% 门禁说明。
  - `.github/ISSUE_TEMPLATE/bug_report.yml:14` 更新为近期版本示例（如 `例如 v3.5.2` 或发版后的 `v3.5.3`）。
  - `docs/design/ui-a-spec.md` **仅在顶部追加一行历史归档标注**（声明为 v3.5.0 阶段视觉样稿约定，现行桌面样式以 `e_pod_line_simulator/src/theme.py` 为准），不改写历史正文、不删除文件，以保持 `docs/roadmap-v3.5.0.md` 链接完整。
  - **`logs.md` 原地更新，不默认删除**：修正错别字「修复制按钮」→「修复复制按钮」，更正已过时的 v3.5.1 下载声明，并补记 `16ef86e`（HR 修复，标签 `v3.5.2` 指向该提交）及 `84578da`（下载链接更新为 v3.5.2）。
- **完成标准（Done）**：
  - 贡献者复制 `CONTRIBUTING.md` 命令即可复现 CI 覆盖率门禁；Bug 模板版本示例不过时；`ui-a-spec.md` 不会再被误当作现行视觉规范；`logs.md` 无错别字与过期下载陈述，文件保留。

#### D5（P2 / 可选）：更新 `README.md` 主界面截图

- **依据与证据**：
  - `README.md:29` 仍展示 `docs/images/v3.5.0-modern-main.png`（2026-10-19 截取），未反映 v3.5.1/v3.5.2 的「计算本班结果」置首、双标题去重、紧凑工序表与中文提醒栏。
- **建议改动**：
  - 在当前 `main`（或 3.5.3 实现后）使用隔离 `PUFFLINE_DATA_DIR` 加载通用消费硬件示例重新截取一张桌面主界面图（例如 `docs/images/v3.5.3-main.png` 或 `v3.5.2-main.png`）并替换 `README.md:29` 引用；**保留 `docs/images/v3.5.0-modern-main.png` 不删**（`docs/roadmap-v3.5.0.md:179` 仍引用）。
- **完成标准（Done）**：
  - `README.md` 展示的主界面与当前代码视觉一致，且 `docs/roadmap-v3.5.0.md` 内所有历史截图链接依然有效。

---

### 分组 B：产品级遗留污染与小范围已证实 UX 修复

#### P1（P0）：消除全新安装的 `configs/scenarios.json` 烟草测试方案静默迁移污染

- **依据与证据**：
  - `e_pod_line_simulator/src/utils.py:90-92` 的 `get_scenarios_path()` 调用 `get_user_data_path("scenarios.json", migrate=True)`；当用户数据目录尚无 `scenarios.json` 时，`utils.py:81-86` 会读取随包分发的 `e_pod_line_simulator/configs/scenarios.json` 并复制到用户数据目录。
  - 实查 `e_pod_line_simulator/configs/scenarios.json`：内含 2026-08-11 遗留的 `"测试方案-1"`（L2，工序包含 L26 `"镭雕"`、L48 `"注油"` 等）与 `"烟油方案"`（L203，产线名 L207 `"烟油灌装线"`）。
  - 这直接违背 v3.5.0 承诺（「新建默认无烟草工序，历史配置可读」，`docs/roadmap-v3.5.0.md:16`），导致所有全新下载用户首次进入方案管理即可见旧烟草测试数据。
  - 同时，实查 `e_pod_line_simulator/src/scenario_manager.py:201-212`：`load_from_file(path)` 在目标文件不存在时已安全返回 `False`（空方案集），无需任何预置方案即可正常运行；既有老用户的用户数据目录已存在 `scenarios.json`，不受停止拷贝内置样本影响。
- **建议改动**（产品行为修复，而非随手删文档）：
  - 不再随仓库和安装包分发含烟草测试方案的 `e_pod_line_simulator/configs/scenarios.json`（移除该文件，或在需要占位文件时改为 `{}`，并/或将 `get_scenarios_path()` 中对该内置污染文件的迁移拷贝收口——同时**完整保留**对既有用户数据目录 `scenarios.json` 的读写，不破坏老用户数据；如源码树老用户仍依赖 `configs/scenarios.json` 迁移机制，优先采用移除仓库内污染种子文件并保留 `migrate=True` 兼容逻辑，或按测试明确约束边界）。
  - **明确保留** `examples/烟弹装配线-方案一.json` 与 `examples/烟弹装配线-方案二.json`（显式历史案例，非首次运行默认值）。
  - 新增自动化回归测试：在全新隔离 `PUFFLINE_DATA_DIR` 下调用 `get_scenarios_path()` 与 `ScenarioManager.load_from_file()`，断言不会出现 `测试方案-1` / `烟油方案` / `镭雕` / `注油`；同时覆盖「用户数据目录已有历史 `scenarios.json` 时完整可读且不被覆盖」。
- **完成标准（Done）**：
  - 全新安装启动后方案列表为空（无任何预置烟草测试方案）；老用户既有数据目录中的方案（含历史烟弹方案）读取与保存不受影响；新增回归测试在 macOS + Windows CI 通过。

#### P2（P1）：错误弹窗日志路径对齐真实 `LOG_FILE`；`main.py` 兜底保留原生 `messagebox`

- **依据与证据**：
  - `e_pod_line_simulator/src/utils.py:917-918` 与 `docs/user-guide.md:197` 自 v3.4.0 起已将日志写入用户数据目录（macOS：`~/Library/Application Support/PuffLinePlanner/logs/app.log`；Windows：`%APPDATA%/PuffLinePlanner/logs/app.log`，并支持 `PUFFLINE_DATA_DIR`）。
  - 但全仓仍有 **12 处用户可见报错弹窗**硬编码相对路径 `logs/app.log`：
    - `e_pod_line_simulator/src/main.py:66`
    - `e_pod_line_simulator/src/gui_main.py:1021, 1213`
    - `e_pod_line_simulator/src/gui_panels.py:2140, 2993, 3220, 3237, 3533, 3802, 3916, 4158, 4435`
    - 另 `utils.py:763,770` docstring 与 `gui_main.py:155` 注释（`写入 configs/scenarios.json`）同样滞后。
  - 在只读 `.app` / 独立 EXE 场景下，用户按弹窗在程序目录里找不到 `logs/app.log`，直接抬高排障成本。
  - 此外，`e_pod_line_simulator/src/main.py:78-79` 在顶层启动异常兜底时直接调用原生 `tkinter.messagebox.showerror`（macOS 下按钮显示英文 `OK`）。
- **建议改动**（后续实现，不在 docs-only 提交中动手）：
  - 在 `utils.py` 提供单一权威日志路径访问（确保与 `setup_logger()` 默认写入路径及 `PUFFLINE_DATA_DIR` 口径一致），将上述 12 处弹窗报错文案改为展示实际日志文件路径。
  - 同步修正 `utils.py` 中其余两处相对路径 `logs/app.log` 的 docstring / 示例说明（约 L763、L770），以及 `gui_main.py:155` 仍写「写入 `configs/scenarios.json`」的滞后注释。
  - `main.py:78-79` 启动异常兜底**保留**原生 `tkinter.messagebox.showerror`，以确保主题层尚未初始化时仍能可靠弹窗；只修正其错误文本中的真实 `LOG_FILE` 路径，不换成自定义中文对话框。
  - 新增单测验证日志路径解析与格式化提示指向用户数据目录而非相对 `logs/app.log`。
- **完成标准（Done）**：
  - 全仓 `src/` 面向用户的报错文案，以及 `utils.py` 中相关 docstring / 示例，不再出现写死的相对路径 `logs/app.log`；打包应用和源码运行均提示用户可实际打开的日志文件绝对路径；`main.py` 启动兜底仍为原生 `messagebox`；回归测试通过。

---

### 分组 C：低风险死资源、注释与打包小清理（随车清理，不膨胀为主线）

#### C1（P2）：清理 3 处无引用死资源

- **依据与证据**：
  - `docs/images/screenshot-main-synthetic.png`（249KB）：v3.3.3 合成截图，全仓零引用，仍被 `packaging.yml:36` 打入源码包。
  - `e_pod_line_simulator/assets/wechat_qr.jpg`（71KB）：全仓零引用（`src/version.py:14-15` 仅引用 `wechat_qr.png` 与 `wechat_qr_small.png`），却随 `assets/` 打入三类安装包。
  - `e_pod_line_simulator/configs/ui_config.json`（`{"theme": "light"}`）：`utils.py:921` 使用 `migrate=False`，GUI 运行时已无任何主题切换调用。注：`utils.py:275-295` 的 `load_ui_config` / `save_ui_config` 有单测 `tests/test_utils.py:241-248` 覆盖，**保留函数与测试不变**，仅清理不再使用的仓库静态配置文件即可。
- **完成标准（Done）**：
  - 上述 3 个死文件移除，全仓 grep 无残留死引用，全套 `pytest`（含 `test_ui_config_roundtrip`）保持通过。

#### C2（P2）：清理配置文件过时注释

- **依据与证据**：
  - `e_pod_line_simulator/requirements.txt:18` 残留 `# pillow>=9.0.0 # 图像处理 - 用于图标显示（可选）`，与同文件 L11 必填 `pillow>=9.1.0` 直接矛盾。
  - `e_pod_line_simulator/packaging/e_pod_line_simulator.spec:3` 头部注释仍写 `PyInstaller 打包配置（V3.2 P2）`。
- **完成标准（Done）**：
  - 删除 `requirements.txt:18` 矛盾注释；更新 `.spec:3` 为去版本号的准确说明，**不改动任何依赖版本与 PyInstaller 构建参数**。

#### C3（P2 / 可选）：源码发布包排除 `docs/design/`

- **依据与证据**：
  - `.github/workflows/packaging.yml:36` 执行 `cp -R docs examples "${STAGE}/"`，会把已落后于 v3.5.1/v3.5.2 的 v3.5.0 网页静态样稿（`docs/design/ui-a-preview.html`，主按钮仍为「开始仿真」）打包进面向终端用户的源码 zip。
- **建议改动**：
  - 将 `docs` 拷贝改为排除 `docs/design/`（例如使用 `rsync -a --exclude 'design' docs "${STAGE}/"`），**仓库内 `docs/design/` 原样保留**，不改动 Windows/macOS PyInstaller 打包与未签名策略。
- **完成标准（Done）**：
  - `PuffLine-Planner-<tag>.zip` 仍包含 `docs/user-guide.md` 与主要文档，但不再包含 `docs/design/` 历史样稿；仓库内 `docs/roadmap-v3.5.0.md` 指向 `design/` 的链接完好。

---

## 四、过期文档与规则资产处置方案

下表汇总过期文档与规则的处理策略。**D1–D4（含本路线图入库）已完成**，已随 docs-only 前置提交 `460e792`（全 SHA：`460e79209096f49999db56b39f9f64235ea5140f`）合入 `main`；P1 / P2 与随车清理按已决定节奏在其后跟进，**尚未开始**。

| 路径 | 处置方式 | 具体边界与注意事项 |
|---|---|---|
| `AGENTS.md` | **原地更新（P0）** | 修正 CI 为 macOS+Windows、11 模块 85% 门禁；移除过时的 `v3.5.0` 活跃路线图指针，改指 `docs/roadmap-v3.5.3.md`（与本文件同一提交入库） |
| `README.md` | **原地更新（P0）** | 去 L27「Public Beta」；替换 L67 旧路线图链接；可选在 D5 替换 L29 主截图（**保留产品定位与 IE 边界原文不动**） |
| `CHANGELOG.md` | **原地更新（P0）** | 将错位 `[Unreleased]` 合并归位至 `[3.5.1]`（**严禁删除任何历史记录**）；然后在文件最上方新建 `[Unreleased]` 只记录本次文档纠正，供切 `v3.5.3` 时再迁入 |
| `docs/user-guide.md` | **原地更新（P0）** | 修「锁定速度调整」矛盾；如实写清 macOS 确认、Windows 无确认的启动器差异（不改脚本）；补独立安装包示例降级与 v3.5.2 用户摘要；更正过时路线图指引 |
| `docs/roadmap-v3.5.2.md` | **追加收口（P0）** | **保留历史正文不删**；仅更新顶部状态并文末补记 `16ef86e` HR 修复、合并 `main`、tag `v3.5.2` 与 `84578da` 事实 |
| `CONTRIBUTING.md` | **原地更新（P1）** | L35–41 覆盖率示例命令同步为 `ci.yml` 的 11 模块 + `--cov-fail-under=85` |
| `.github/ISSUE_TEMPLATE/bug_report.yml` | **原地更新（P1）** | L14 版本占位符从 `例如 v3.3.2` 更新为当前近期版本 |
| `docs/design/ui-a-spec.md` | **仅加归档头（P1）** | 顶部加一行「v3.5.0 历史归档，现行样式以 `theme.py` 为准」；**不重写历史正文，不删除文件** |
| `logs.md` | **原地更新（P1）** | 已决定保留并原地修正：错别字「修复制」→「修复复制」，更正过期的 v3.5.1 下载声明，并补记 `16ef86e` / `84578da`。不默认删除 |
| `docs/roadmap-v3.5.0.md` | **保持原样（保留）** | 历史完整档案，禁止删除或改写历史叙事 |
| `docs/images/v3.5.0-*.png` / `v3.4.0-*.png` | **保持原样（保留）** | 均被 `roadmap-v3.5.0.md` 与 `ui-a-spec.md` 引用，禁止删除 |
| `examples/烟弹装配线-*.json` | **保持原样（保留）** | 显式历史行业参考案例，非首次运行默认污染，保留供兼容与回顾 |

---

## 五、验证与验收方案

### 1. 必跑自动化回归与覆盖率（涉及分组 B/C 或发版时必跑）

```bash
cd e_pod_line_simulator
# 全套单元测试与 CI 同口径 11 模块 85% 覆盖率门禁
python -m pytest tests -q \
  --cov=src.models --cov=src.simulation --cov=src.hr_planning \
  --cov=src.optimizer --cov=src.sensitivity --cov=src.scenario_manager \
  --cov=src.history --cov=src.reporting --cov=src.utils \
  --cov=src.glossary --cov=src.version \
  --cov-report=term --cov-fail-under=85
```

- **发版计数纪律（强制）**：若 v3.5.3 打 tag 发版，必须在 **tag 指向的最终提交**上实跑上述测试并记录**当次真实 `passed / skipped` 数量与覆盖率百分比**，**严禁复用**早期记录中的「358 passed, 1 skipped」。

### 2. 本版新增定向回归测试（仅针对有实证的代码/配置改动）

- **针对 `P1`（首启无烟草方案污染）**：
  - 使用 `monkeypatch.setenv("PUFFLINE_DATA_DIR", str(tmp_path / "fresh"))` 模拟全新安装，验证 `get_scenarios_path()` 与 `ScenarioManager.load_from_file()` 不会加载出 `测试方案-1`、`烟油方案` 或含 `镭雕`/`注油` 的工序；
  - 使用预置用户数据目录 `scenarios.json` 验证老用户已有方案可正常加载且不被清空或覆盖。
- **针对 `P2`（日志路径弹窗对齐）**：
  - 验证日志路径获取函数/错误文案包含用户数据目录下的 `app.log`（响应 `PUFFLINE_DATA_DIR`），不再硬编码相对路径 `logs/app.log`；
  - 确认 `main.py` 启动兜底仍走原生 `tkinter.messagebox`，且提示文案使用真实 `LOG_FILE` 路径；不因主题层未初始化而二次抛错。

### 3. 文档与静态核验（docs-only 前置清理阶段即可执行）

- 校验所有 Markdown 相对路径链接可达，移除 `C1` 死文件后全仓无悬空引用。
- 运行 `git diff --check` 确认无空白/换行异常。

### 4. 按需桌面核验（仅在涉及 GUI 变更或 `D5` 换图时执行）

- `PUFFLINE_GUI_TESTS=1 PUFFLINE_DATA_DIR=<临时隔离目录> python -m pytest tests/test_desktop_theme.py -q`
- 若执行 `D5`，在隔离数据目录启动 `python run.py` 加载 `examples/consumer-hardware-demo.json` 截取新主界面图并人工检查无裁切/叠字。

### 5. 若最终授权切 `v3.5.3` Release 的附加核验

- 等待 GitHub Actions `ci.yml`（macOS + Windows）全绿后再打注释标签 `v3.5.3`；
- 核验 `packaging.yml` 产出的 3 个压缩包（源码 zip、macOS `.app` zip、Windows `.exe` zip）完整性、版本号、`configs/` 内无污染烟草方案（以及若选 `C3`，源码 zip 不含 `docs/design/`），再公开 Release。

---

## 六、残余风险与已决定事项

### 已知残余风险（显式登记，不默认扩张为 v3.5.3 必做项）

1. **macOS 未签名 / 未公证**：仍需用户在访达右键「打开」绕过 Gatekeeper；引入 Apple Developer 证书与公证流程属于外部账户/成本决策，本版不纳入必做。
2. **跨平台人工验收与低版本实测缺口**：沿自 `docs/roadmap-v3.5.0.md` 的三项未完成项——Windows 完整人工交互走查、Python 3.8 实际运行环境测试、真实消费硬件工厂测时参数验收——CI 仅覆盖 macOS/Windows Python 3.12 自动化测试与 Windows EXE 10 秒启动冒烟，不等同于人工全交互验收。
3. **独立打包版未内置 `examples/`**：桌面包用户点「打开示例配置」将回退至文件选择框；通过 `D3` 文档说明降低困惑，不建议为了内置示例而修改两套打包结构（除非后续有明确需求）。
4. **`gui_panels.py` 单文件体量较大（5,199 行）**：维护成本偏高，但短期无拆分的实证收益，继续延后。

### 已决定（Mini 审阅，2026-11-29 Asia/Shanghai）

1. **交付节奏：选项 1。** 先做一次 **docs-only 前置** 合入 `main`（完成 D1–D4，包括将本路线图存为 `docs/roadmap-v3.5.3.md`，并在同一提交中更新 `AGENTS.md` 指针），立刻消除过时文档与规则的误导。随后推进 P1（方案污染）+ P2（日志路径）及随车 C1–C2，再切 `v3.5.3`。docs-only 落地后不要停顿——仅完成文档前置的话，新安装仍会被注入「测试方案-1 / 烟油方案」。P1 / P2 属于代码与产品改动，须另获授权后再实现。
2. **`logs.md` 原地更新，不默认删除。** 修正错别字「修复制」→「修复复制」，更正过期的下载声明，并补记 `16ef86e` / `84578da`。
3. **启动器：只改用户指南，不改 `启动.bat`。** 文档须写清 macOS 安装依赖前会确认，Windows 在控制台提示后直接安装、没有单独确认框。
4. **D5（新截图）与 C3（源码 zip 排除 `docs/design/`）可做，但不是拦路项。**
5. **`main.py` 启动异常兜底保留原生 `tkinter.messagebox`，只修正提示文案中的真实 `LOG_FILE` 路径。** 同时在后续 P2 中修正 `utils.py` 里其余两处相对路径 `logs/app.log` 的 docstring / 示例。

---

## 七、过程记录

- 2026-11-29（Asia/Shanghai）：由 `agy` 基于只读仓库核验（`main` `84578da`，tag `v3.5.2` `16ef86e`，工作区干净）、结构与文档审阅报告及逐文件独立复核，草拟 v3.5.3 路线图提案。当时尚未写入仓库、未变更源码或版本文件。
- 2026-11-29（Asia/Shanghai）：FaFa 复审通过（收紧「删除 `logs.md`」与把 `scenarios.json` 当成死文档随手删除等建议）；Mini 审阅通过，并作出第六节五项决定。正式文件定为 `docs/roadmap-v3.5.3.md`。
- 2026-11-29（Asia/Shanghai）：按选项 1 将本路线图与 D1–D4 文档清理一并写入 `main`（不升版本、不打 tag、不移动 `v3.5.2`，不启动 P1 / P2 代码改动）。P1 应在文档前置落地后尽快跟进。
- 2026-11-29（Asia/Shanghai）：**D1–D4 已完成**。docs-only 前置合入 `main`，提交全 SHA `460e79209096f49999db56b39f9f64235ea5140f`（短 SHA `460e792`），父提交 `84578dacb438b1f5e272709af930d97547961918`（`84578da`）。该提交包含 10 个文件：新增 `docs/roadmap-v3.5.3.md`，并修改 `AGENTS.md`、`README.md`、`CHANGELOG.md`、`docs/roadmap-v3.5.2.md`、`docs/user-guide.md`、`CONTRIBUTING.md`、`.github/ISSUE_TEMPLATE/bug_report.yml`、`docs/design/ui-a-spec.md`、`logs.md`。`e_pod_line_simulator/src/version.py` 仍为 `3.5.2`；注释标签 `v3.5.2` 仍指向 `16ef86e12fd341abe12735b20c0ae885a7631ddf`。未改源码、启动器、打包或测试。P1 / P2 尚未开始。
- 2026-11-29（Asia/Shanghai）：在本路线图中明确标注 **D1–D4 已完成**，状态标注提交为 `5e35a07bb0e63c4ecfb27e98996c32759bd04147`（`5e35a07`）。
