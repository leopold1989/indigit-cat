# 索引入口与注册核对

基线 57de3ecedf66a86b331868b6159a65a25f015322。新文件/集成补丁 SHA 见同目录 validation.md；以下为源码核对，不是运行或独立复核结论。

逐项源码定义和测试注册核对。CTest 使用根 a344 已配置 headless CTestTestfile.cmake，只是枚举不是运行；Qt/Chrono/可选 Python 静态核对，不导入启动可选系统。

集成增量核对（2026-10-28，34 条）：APP04 保留 writeExperimentReport，报告产品未改，测试 report.paths/output 新增中文场景及能力日志，真实 symlink 失败见 blocked-c01.md；UI05 补 qml/CardPanel.qml，desktop.cpp:1815/1844/1867 创建桥并加载 QML；DATA01 新增 _pretty_json/plan_document/main 定义在 cli.py:20/24/36，CliOutputTests 在 test_cli_output.py:79，集成9项实际通过；TEST01 可选 design_study.python 的 CMake 注册位于 CMakeLists.txt:734—748，原生工具环境变量显式传递。

DATA06 新增：tools/body_geometry/package.py:146 export、:200 check_binding、:235 main；src/geometry_export.cpp main/共享 callback 已在 UI03/TEST02 核对；tools/export_scene_preview.py:78 export；tools/body_geometry/test_package.py:13 SurfaceTests，实际函数体包含拒绝过期执行器和独立几何 oracle，入口 unittest discover -s tools/body_geometry -p test_package.py。同目录其他 test_*.py 实际存在但本轮未执行；tests/body_geometry_tests.cpp 通过共享 visitNeutralBodyPatches，CMakeLists.txt:430 注册 scene.body_master_patches。几何身份匹配返回 mapEligible=false/solverReady=false，不推断 CFD 能力。

## CORE01 纵向 legacy
- 定义：include/vehicle/simulation.hpp:L109 `class Experiment {`
- 职责：隐式中点纵向状态、停车与能量；默认 CLI legacy，参数 assumed，未车辆标定。
- 次入口/调用/数据边界：src/simulation.cpp
- 测试：tests/simulation_tests.cpp
- 注册：CMakeLists.txt:L354 `add_test(NAME physics.${name} COMMAND vehicle_tests ${name})`；展开名 physics.constant_acceleration；headless 枚举 存在

## CORE02 扩展动力与热状态
- 定义：include/vehicle/extended.hpp:L201 `class ExtendedExperiment {`
- 职责：DP54 扩展轴滑移、热和换挡演示；固定前后扭矩分配并非真实控制器。
- 次入口/调用/数据边界：src/extended.cpp
- 测试：tests/extended_tests.cpp
- 注册：CMakeLists.txt:L367 `add_test(NAME extended.${name} COMMAND vehicle_extended_tests extended.${name})`；展开名 extended.energy；headless 枚举 存在

## CORE03 平面侧向
- 定义：src/lateral.cpp:L111 `State advance(const Parameters& p, const State& s, double speedMps, double steerRad,`
- 职责：线性自行车 RK4；速度/侧偏有效域有限，不能宣称全工况。
- 次入口/调用/数据边界：include/vehicle/lateral.hpp
- 测试：tests/lateral_tests.cpp
- 注册：CMakeLists.txt:L375 `add_test(NAME lateral.${name} COMMAND vehicle_lateral_tests ${name})`；展开名 lateral.steady_gain_understeer；headless 枚举 存在

## CORE04 轮胎和轮地接触
- 定义：src/tire.cpp:L164 `Forces evaluate(const TireModel& model, double Fz, double kappa, double alpha_public, double gamma) {`
- 职责：Magic Formula 纯/联合滑移和轮地适配；来源与有效域受检，缺实车标定。
- 次入口/调用/数据边界：src/wheel_contact.cpp
- 测试：tests/tire_tests.cpp
- 注册：CMakeLists.txt:L302 `add_test(NAME tire.${name} COMMAND vehicle_tire_tests ${name})`；展开名 tire.analytic；headless 枚举 存在

## CORE05 部件车辆与平面动力学
- 定义：include/vehicle/component_dynamics.hpp:L167 `class FourWheelPlanar final {`
- 职责：ComponentVehicle 定义来源/质量几何，FourWheelPlanar 拥有平面求解状态；未接入全部产品模式。
- 次入口/调用/数据边界：src/component_vehicle.cpp
- 测试：tests/component_dynamics_tests.cpp
- 注册：CMakeLists.txt:L226 `add_test(NAME component_dynamics.${name} COMMAND vehicle_component_dynamics_tests ${name})`；展开名 component_dynamics.straight_oracle；headless 枚举 存在

## CORE06 七垂向悬架
- 定义：include/vehicle/component_suspension.hpp:L285 `class SevenVerticalVehicle final {`
- 职责：导向车轮和七垂向原型；载荷单所有者、事件及拒绝步不提交。
- 次入口/调用/数据边界：src/component_suspension.cpp
- 测试：tests/component_suspension_tests.cpp
- 注册：CMakeLists.txt:L231 `add_test(NAME suspension.${name} COMMAND vehicle_component_suspension_tests ${name})`；展开名 suspension.static_load_oracle；headless 枚举 存在

## CORE07 燃油与固定后驱
- 定义：include/vehicle/fuel.hpp:L214 `class FuelLedger {`
- 职责：燃油模型/接受区间账本，固定 RWD 端口和油耗可用性；化学能闭合及车辆验证缺失。
- 次入口/调用/数据边界：src/rwd.cpp
- 测试：tests/fuel_tests.cpp
- 注册：CMakeLists.txt:L347 `add_test(NAME fuel.${name} COMMAND vehicle_fuel_tests ${name})`；展开名 fuel.hand_oracle；headless 枚举 存在

## CORE08 动态燃油状态
- 定义：src/dynamic_fuel.cpp:L65 `DynamicNumericalBound validateDynamicFuel(const DynamicFuelConfig& d) {`
- 职责：动态燃油 DP54 与 schema1/schema2 独立身份；直接率与合成 BSFC 不混用。
- 次入口/调用/数据边界：include/vehicle/dynamic_fuel.hpp
- 测试：tests/dynamic_fuel_tests.cpp
- 注册：CMakeLists.txt:L334 `add_test(NAME dynamic_fuel.${name} COMMAND vehicle_dynamic_fuel_tests ${name})`；展开名 dynamic_fuel.initial_oracle；headless 枚举 存在

## CORE09 气动映射与行驶循环
- 定义：src/cycle.cpp:L54 `CycleEnergy tractiveEnergy(const SpeedTrace& trace, const RoadLoad& roadLoad) {`
- 职责：规定速度循环牵引能量；气动查表属于有界降阶模型，不在物理步内运行 CFD。
- 次入口/调用/数据边界：src/aero.cpp
- 测试：tests/cycle_tests.cpp
- 注册：CMakeLists.txt:L412 `add_test(NAME cycle.${name} COMMAND vehicle_cycle_tests cycle.${name})`；展开名 cycle.constant_speed_analytic；headless 枚举 存在

## APP01 命令行组装
- 定义：src/headless.cpp:L332 `int main(int argc, char** argv) {`
- 职责：解析 CLI 并分派 legacy/extended/dynamic、回放、报告；缺输入显式失败。
- 次入口/调用/数据边界：include/vehicle/manifest.hpp
- 测试：tests/manifest_tests.cpp
- 注册：CMakeLists.txt:L694 `add_test(NAME cli.${name} COMMAND vehicle_manifest_tests cli.${name})`；展开名 cli.manifest_roundtrip；headless 枚举 存在

## APP02 记录与回放
- 定义：src/manifest.cpp:L469 `RunSummary runToCsv(const RunRequest& request, const std::filesystem::path& csv) {`
- 职责：冻结配置/身份输出 CSV+manifest，重新求解回放比较；重现性不等于准确性。
- 次入口/调用/数据边界：include/vehicle/manifest.hpp
- 测试：tests/manifest_tests.cpp
- 注册：CMakeLists.txt:L694 `add_test(NAME cli.${name} COMMAND vehicle_manifest_tests cli.${name})`；展开名 cli.replay_determinism；headless 枚举 存在

## APP03 动态运行与交互日志
- 定义：src/dynamic_recording.cpp:L438 `PreparedDynamicRun prepareDynamic(const fs::path& input) {`
- 职责：准备动态配置、不可变身份及单所有者交互会话；仅完整接受日志可导出。
- 次入口/调用/数据边界：src/dynamic_application.cpp
- 测试：tests/dynamic_session_tests.cpp
- 注册：CMakeLists.txt:L309 `add_test(NAME dynamic_session.${name} COMMAND vehicle_dynamic_session_tests ${name})`；展开名 dynamic_session.lifecycle；headless 枚举 存在

## APP04 实验报告与共享路径
- 定义：src/experiment_report.cpp:L533 `void writeExperimentReport(const ExperimentReportRequest& request) {`
- 职责：校验记录写 HTML；公共路径转换在 common::pathUtf8/common::utf8Path，保留壳文件和输入保护。
- 次入口/调用/数据边界：src/common/io.cpp
- 测试：tests/experiment_report_tests.cpp
- 注册：CMakeLists.txt:L278 `add_test(NAME report.${name} COMMAND vehicle_experiment_report_tests ${name})`；展开名 report.single；headless 枚举 存在

## APP05 配对实验
- 定义：include/vehicle/paired_experiment.hpp:L38 `class PairedExperiment {`
- 职责：配对同步步进、不可变帧与 bundle 导出；非自动标定器。
- 次入口/调用/数据边界：src/paired_experiment.cpp
- 测试：tests/paired_experiment_tests.cpp
- 注册：CMakeLists.txt:L265 `add_test(NAME paired.${name} COMMAND vehicle_paired_tests ${name})`；展开名 paired.equality；headless 枚举 存在

## ADAPTER01 动态配置与严格 JSON
- 定义：adapters/dynamic/dynamic_config.cpp:L348 `DynamicFuelConfig decodeConfig(const Json& j) {`
- 职责：边界层解析 JSON、来源和单位；不向领域层引入存储格式。
- 次入口/调用/数据边界：adapters/dynamic/strict_json.cpp
- 测试：tests/dynamic_production_tests.cpp
- 注册：CMakeLists.txt:L317 `add_test(NAME dynamic_config.${name} COMMAND vehicle_dynamic_production_tests ${name})`；展开名 dynamic_config.strict_json；headless 枚举 存在

## ADAPTER02 气动和循环导入
- 定义：adapters/aero/aero_import.cpp:L206 `AeroMap importAeroMap(const std::filesystem::path& path) {`
- 职责：导入版本化映射并做坐标/单位转换；规定循环由 importCycle 导入。
- 次入口/调用/数据边界：adapters/cycle/cycle_import.cpp
- 测试：tests/aero_tests.cpp
- 注册：CMakeLists.txt:L382 `add_test(NAME aero.${name} COMMAND vehicle_aero_tests aero.${name})`；展开名 aero.frame_conversion_equivalence；headless 枚举 存在

## ADAPTER03 基线参数
- 定义：adapters/params/baseline_params.cpp:L204 `BaselineParams loadBaselineParams(const std::filesystem::path& path) {`
- 职责：读取带来源的基线；未直接接入动力学，缺失不得默认为厂家值。
- 次入口/调用/数据边界：adapters/params/baseline_params.hpp
- 测试：tests/params_tests.cpp
- 注册：CMakeLists.txt:L423 `add_test(NAME params.${name} COMMAND vehicle_params_tests params.${name})`；展开名 params.baseline_files_valid；headless 枚举 存在

## ADAPTER04 Chrono 独立工程
- 定义：adapters/chrono/vehicle_backend.hpp:L83 `class ChronoVehicleBackend {`
- 职责：独立后端原型；SDK-free 契约与真实 Chrono 运行分开，不属于默认主应用。
- 次入口/调用/数据边界：adapters/chrono/vehicle_backend.cpp
- 测试：adapters/chrono/tests/contract_tests.cpp
- 注册：adapters/chrono/CMakeLists.txt:L41 `add_test(NAME chrono.contract.${case} COMMAND chrono_contract_tests ${case})`；展开名 chrono.contract.derivative；headless 枚举 未注册（条件项）

## ADAPTER05 Qt CFD 作业客户端
- 定义：src/cfd_job_client.hpp:L66 `class CfdJobClient final : public QObject {`
- 职责：Qt 展示线程读取作业状态并调用外部 Python 工具；非实时 CFD 双向耦合。
- 次入口/调用/数据边界：src/cfd_job_client.cpp
- 测试：tests/cfd_job_client_tests.cpp
- 注册：CMakeLists.txt:L461 `add_test(NAME cfd.qt_client COMMAND vehicle_cfd_job_client_tests`；展开名 cfd.qt_client；headless 枚举 未注册（条件项）

## UI01 桌面编排与求解线程
- 定义：src/desktop.cpp:L815 `class MainWindow : public QMainWindow {`
- 职责：MainWindow 编排窗口，SimulationSession 拥有求解状态；UI 消费快照与命令。
- 次入口/调用/数据边界：src/desktop_workbench.hpp
- 测试：tests/desktop_workbench_tests.cpp
- 注册：CMakeLists.txt:L506 `add_test(NAME desktop.workbench COMMAND vehicle_desktop_workbench_tests)`；展开名 desktop.workbench；headless 枚举 未注册（条件项）

## UI02 车辆场景与压力表面
- 定义：src/vehicle_scene.hpp:L35 `class VehicleScene : public QOpenGLWidget {`
- 职责：QOpenGLWidget 绘制原创壳体/显示部件/局部压力；局部积分不是全车 CFD。
- 次入口/调用/数据边界：src/pressure_surface_import.cpp
- 测试：tests/pressure_import_tests.cpp
- 注册：CMakeLists.txt:L621 `add_test(NAME pressure.qt_import_transaction COMMAND vehicle_pressure_import_tests)`；展开名 pressure.qt_import_transaction；headless 枚举 未注册（条件项）

## UI03 共享中性车身与离线导出
- 定义：include/vehicle/neutral_body.hpp:L12 `void visitNeutralBodyPatches(Visitor visit) {`
- 职责：中性 master callback 供 Qt 与 geometry_export 共同采样；body_geometry 检查，显示壳体非封闭 CFD 边界或厂家 CAD。
- 次入口/调用/数据边界：src/geometry_export.cpp
- 测试：tests/body_geometry_tests.cpp
- 注册：CMakeLists.txt:L430 `add_test(NAME scene.body_master_patches COMMAND vehicle_body_geometry_tests)`；展开名 scene.body_master_patches；headless 枚举 存在

## UI04 模型工作室与显示部件
- 定义：src/model_studio.cpp:L936 `QWidget* createModelStudio(QWidget* parent) {`
- 职责：独立展示工作室、内饰和部件变换；不影响动力学质量、接触或热状态。
- 次入口/调用/数据边界：include/vehicle/display_parts.hpp
- 测试：tests/studio_model_tests.cpp
- 注册：CMakeLists.txt:L209 `add_test(NAME scene.studio_model COMMAND vehicle_studio_model_tests)`；展开名 scene.studio_model；headless 枚举 存在

## UI05 Quick 卡片桥
- 定义：src/card_panel_bridge.hpp:L16 `class CardPanelBridge : public QObject {`
- 职责：Widgets/Quick 同窗口桥接与错误回退；GUI 线程与生命周期契约保留。
- 次入口/调用/数据边界：src/card_panel_host.cpp
- 测试：tests/card_panel_bridge_tests.cpp
- 注册：CMakeLists.txt:L571 `add_test(NAME desktop.card_bridge COMMAND vehicle_card_panel_bridge_tests)`；展开名 desktop.card_bridge；headless 枚举 未注册（条件项）

## UI06 气流烟迹
- 定义：include/vehicle/smoke_geometry.hpp:L770 `class SmokeCache {`
- 职责：确定性显示烟迹、缓存/避障；示意流线，不是求解器速度场。
- 次入口/调用/数据边界：tests/smoke_generation_tests.cpp
- 测试：tests/smoke_geometry_tests.cpp
- 注册：CMakeLists.txt:L433 `add_test(NAME scene.smoke_phase COMMAND smoke_geometry_tests phase)`；展开名 scene.smoke_phase；headless 枚举 存在

## DATA01 设计研究 CLI
- 定义：tools/design_study/cli.py:L32 `def main() -> int:`
- 职责：main 编排 template/validate/run；plan_document 保持冻结摘要，load_definition 解析定义，预算与失败不得变成功。
- 次入口/调用/数据边界：tools/design_study/definition.py
- 测试：tests/design_study/test_definition.py
- 注册：unittest 源入口 tests/design_study/test_definition.py；静态方法数 18；test_four_cases_when_two_candidates_cross_two_scenarios:L49, test_identity_when_key_order_or_number_notation_changes:L63, test_identity_when_a_physical_input_changes:L73, test_required_parameter_failures_have_precise_paths:L82, test_missing_baseline_and_metadata_reject:L89, test_grade_domain_and_range_endpoints_reject:L102, test_unknown_fields_schema_and_duplicate_ids_reject:L114, test_json_syntax_duplicate_keys_nesting_and_size_reject:L129, test_limits_reserve_run_and_replay_and_cap_rows:L138, test_unsupported_options_and_units_reject:L153, test_override_collision_and_undeclared_difference_reject:L166, test_target_metric_unit_and_reference_reject:L175, test_extended_bounds_are_narrower_than_legacy:L185, test_native_row_boundary_includes_initialization:L191, test_public_core_freezes_nested_parameters_and_options:L198, test_core_errors_survive_exception_context_managers:L207, test_bounded_identifiers_strings_and_collection_counts:L217, test_labels_change_study_identity_but_preserve_case_inputs:L228；不冒充执行/完整发现数。

## DATA02 研究执行与报告归档
- 定义：tools/design_study/execution.py:L52 `def run_study(input_path: Path, solver: Path, output: Path, build_receipt: Path, *,`
- 职责：受预算保护的研究调用；报告与 bundle 保留路径、哈希、权利及大小检查。
- 次入口/调用/数据边界：tools/design_study/report.py
- 测试：tests/design_study/test_execution.py
- 注册：unittest 源入口 tests/design_study/test_execution.py；静态方法数 15；test_existing_directory_sentinel_is_unchanged:L30, test_shell_field_rejects_before_any_output:L40, test_timeout_reaps_exact_started_process:L58, test_explicit_cancellation_reaps_process:L67, test_nonzero_exit_preserves_partial_files_and_stderr:L79, test_log_storage_failure_never_overwrites_or_reports_success:L86, test_log_flood_is_bounded_and_fails:L94, test_fast_exit_still_checks_csv_and_disk_limits:L100, test_budget_reserves_replay_calls_and_wall_time:L111, test_build_receipt_shell_field_is_rejected_as_data:L120, test_missing_solver_never_creates_output:L130, test_fake_native_output_presence_is_not_replay_validation:L137, test_fake_zero_exit_missing_manifest_is_failed:L158, test_cancelled_before_first_invocation_records_all_not_started:L171, test_slow_intent_storage_cannot_start_after_reserved_run_deadline:L183；不冒充执行/完整发现数。

## DATA03 CFD 作业与质量门
- 定义：tools/cfd/job.py:L702 `def execute(action: str, job_path: Path) -> tuple[int, Record]:`
- 职责：资源/身份/预算生命周期；configured_action start 仍可 blocked，不把调度外壳写成求解成功。
- 次入口/调用/数据边界：tools/cfd/quality.py
- 测试：tools/cfd/tests/test_job.py
- 注册：unittest 源入口 tools/cfd/tests/test_job.py；静态方法数 35；test_preflight_reports_valid_contract_but_real_missing_capabilities:L24, test_start_cannot_turn_inert_preparation_into_root_or_solver_launch:L34, test_command_injection_rejected_without_side_effect:L42, test_injection_reaches_actual_cli_boundary:L50, test_cancel_unknown_does_not_kill_unrelated_bounded_process:L77, test_unverified_complete_reopens_as_unknown_without_mutation:L92, test_continue_keeps_cumulative_failed_history_without_new_run:L100, test_explicit_parallel_request_is_not_silently_serial:L109, test_overbudget_refused_by_actual_cli:L116, test_success_looking_native_exit7_stays_failure:L123, test_zero_native_mesh_needs_actual_selected_version_parser:L133, test_encoded_bytes_journal_and_copy_overlap_are_charged:L145, test_budget_failure_is_before_target_creation:L155, test_concurrent_predebits_cannot_spend_same_remaining_bytes:L163, test_flush_failure_retains_written_bytes_and_unresolved_precharge:L180, test_tampered_data_is_unknown_on_reopen:L202, test_crash_journal_truncation_does_not_reset:L209, test_concurrent_claim_is_persistent_and_exclusive:L217, test_failed_owner_leaves_claim_and_does_not_reclaim_stale:L228, test_lifecycle_partial_or_missing_cleanup_never_completes:L238, test_exact_lifecycle_graph_matches_frozen_contract:L245, test_no_replace_publication_preserves_existing_bytes:L252, test_failed_native_launch_consumes_only_solver_slot:L274, test_all_phase_wall_includes_stop_and_seal_reserve:L284, test_aggregate_stdout_stderr_predebit_is_not_per_stream:L291, test_real_partial_manifest_reopens_with_bytes_verified_but_not_complete:L316, test_tamper_after_receipt_is_unknown:L322, test_artifact_tamper_despite_unchanged_manifest_is_rejected:L328, test_well_formed_binding_is_data_and_does_not_authorize_or_launch:L361, test_runtime_unknown_shell_field_rejected_by_actual_cli:L371, test_unapproved_runtime_cannot_start_manager_or_modify_case:L377, test_bool_storage_limit_refused_before_native_bridge:L384, test_other_checkout_helper_cannot_be_selected:L390, test_nested_stream_appends_count_exact_bytes_and_reopen:L398, test_failed_append_preserves_prefix_and_reservation:L409；不冒充执行/完整发现数。

## DATA04 CFD 气动映射构建
- 定义：tools/cfd/build_aeromap.py:L222 `def build(axes: dict[str, list[float]], height: dict, samples: list[dict], output: Path, map_id: str | None) -> dict:`
- 职责：验证工况/质量证据与权利后组装离线映射；真实求解需授权、工具链及独立验证。
- 次入口/调用/数据边界：tools/cfd/quality.py
- 测试：tools/cfd/tests/test_build_aeromap.py
- 注册：unittest 源入口 tools/cfd/tests/test_build_aeromap.py；静态方法数 19；test_single_point_fixture_map_has_no_admission:L140, test_complete_two_level_scan_builds_one_cell:L162, test_preexisting_artifact_directory_is_not_deleted:L176, test_preexisting_map_and_artifacts_are_preserved:L190, test_approval_reference_path_traversal_is_rejected_before_writes:L203, test_profile_approval_reference_must_match_declaration:L221, test_approved_sample_produces_eligible_map_with_file_artifacts:L234, test_missing_lattice_coordinate_is_rejected:L250, test_duplicate_coordinate_is_rejected:L257, test_sample_outside_declared_domain_is_rejected:L264, test_declared_source_hash_mismatch_is_rejected:L271, test_unadmitted_quality_gate_is_rejected:L277, test_proposed_profile_is_rejected:L282, test_quality_report_not_bound_to_result_is_rejected:L287, test_profile_hash_mismatch_is_rejected:L296, test_inconsistent_sample_identity_is_rejected:L305, test_existing_output_is_never_overwritten_and_artifacts_cleaned:L319, test_height_block_is_required_and_copied:L330, test_relative_sample_path_is_rejected:L343；不冒充执行/完整发现数。

## DATA05 可选 MCP 实验工具
- 定义：tools/mcp_lab/service.py:L21 `class Backend:`
- 职责：独立本地实验/编排服务和宿主隔离检查；非默认 C++ 路径，不自动发起模型或科学结论。
- 次入口/调用/数据边界：tools/mcp_lab/host_list.py
- 测试：tests/mcp_lab/test_host_list_user_level.py
- 注册：unittest 源入口 tests/mcp_lab/test_host_list_user_level.py；静态方法数 4；test_user_level_enumeration_rejected_with_pinned_text:L14, test_external_transport_categories_are_pinned:L28, test_project_target_only_listing_passes:L35, test_foreign_enabled_any_name_is_still_rejected:L44；不冒充执行/完整发现数。

## TEST01 核心注册与 CTest
- 定义：tests/simulation_tests.cpp:L554 `int main(int argc, char* argv[]) {`
- 职责：foreach 展开注册核心、记录/错误护栏；枚举不代表通过。
- 次入口/调用/数据边界：CMakeLists.txt
- 测试：tests/engineering_hardening_tests.cpp
- 注册：CMakeLists.txt:L257 `add_test(NAME hardening.${name} COMMAND vehicle_engineering_hardening_tests ${name})`；展开名 hardening.integers；headless 枚举 存在

## TEST02 安装打包与共享几何链
- 定义：src/geometry_export.cpp:L9 `int main(int argc, char** argv) {`
- 职责：导出来源指纹绑定 display_geometry/neutral_body/导出源码；package.install_layout 检查已安装 CLI/样例和回放，不安装或验收 geometry_export/共享头，非再分发许可验收。
- 次入口/调用/数据边界：tests/package_install_test.cmake
- 测试：tests/package_install_test.cmake
- 注册：CMakeLists.txt:L722 `add_test(NAME package.install_layout COMMAND "${CMAKE_COMMAND}"`；展开名 package.install_layout；headless 枚举 存在

## TEST03 索引契约反例
- 定义：tools/check_code_index.py:L167 `def main() -> int:`
- 职责：只读结构/本地链接检查与临时夹具反例；符号语义、真人导航和科学验收独立。
- 次入口/调用/数据边界：tests/test_code_index.py
- 测试：tests/test_code_index.py
- 注册：unittest 源入口 tests/test_code_index.py；静态方法数 17；test_valid_explicit_missing_test:L52, test_rejections:L56, test_empty:L71, test_field_whitespace:L74, test_duplicate_anchor:L77, test_local_file_anchor:L80, test_unicode_spaces_and_percent:L85, test_relative_cwd_and_index_relative_links:L89, test_external_only_cannot_supply_source:L93, test_external_reported_without_access:L96, test_directory_not_source:L100, test_unknown_markdown:L103, test_read_and_encoding_errors:L108, test_document_command_is_never_executed:L115, test_bad_arguments:L120, test_outside_index:L123, test_external_symlink:L126；不冒充执行/完整发现数。

## 补充符号与调用链核对

- APP01：src/headless.cpp:L328 `int wmain(int argc, wchar_t** argv) {`
- APP03：src/dynamic_application.cpp:L5 `DynamicMemoryRun runDynamicToMemory(DynamicFuelConfig config, std::size_t capacity) {`
- APP04：src/common/io.cpp:L9 `std::string pathUtf8(const std::filesystem::path& path) {`
- APP04：src/common/io.cpp:L13 `std::filesystem::path utf8Path(std::string_view text) {`
- CORE05：include/vehicle/component_vehicle.hpp:L175 `class ComponentVehicle final {`
- CORE07：include/vehicle/fuel.hpp:L149 `class FuelModel {`
- ADAPTER02：adapters/cycle/cycle_import.cpp:L142 `ImportedCycle importCycle(const std::filesystem::path& path) {`
- DATA01：tools/design_study/cli.py:L20 `def plan_document(plan: StudyPlan) -> str:`
- DATA01：tools/design_study/definition.py:L18 `def load_definition(path: Path) -> StudyDefinition:`
- DATA03：tools/cfd/job.py:L838 `def configured_action(action:str,value:Record,binding:Record,job_path:Path,*,block_started:float)->tuple[int,Record]:`
- UI03：src/vehicle_scene.cpp:L429 `vehicle::display::visitNeutralBodyPatches([&](const char*, int rows, int columns, auto surface, bool window = false, bool reverse = false) {`
- UI01：CMakeLists.txt:L627 `add_test(NAME desktop.workbench_native COMMAND "${CMAKE_COMMAND}"`
- UI04：CMakeLists.txt:L211 `add_test(NAME desktop.model_studio COMMAND vehicle_desktop --model-studio-qa-dir "${CMAKE_CURRENT_BINARY_DIR}/model-studio-qa")`

UI01 desktop.workbench 为控件测试；MainWindow 原生行为由条件 desktop.workbench_native 注册，未运行。UI04 scene.studio_model 为纯数学几何，Qt 工作室由 desktop.model_studio 条件注册，未运行。

UI03/TEST02 链：CMakeLists.txt:L56-67 注册导出器和三份源文件指纹；src/vehicle_scene.cpp:L429 消费共享 callback；tests/body_geometry_tests.cpp:L1 导入 neutral_body.hpp，CMakeLists.txt:L428-430 注册 body_master_patches。package.install_layout 实际只检查安装 CLI、数据/样例、manifest/回放，不验收或安装导出器/共享头，不夸大这条链的覆盖。
