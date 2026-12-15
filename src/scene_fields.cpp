#include "vehicle_scene.hpp"

#include <QThread>
#include <QTimer>
#include <atomic>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

void VehicleScene::clearPressure(const QString& reason) {
    pressure_.reset();
    pressureVertices_.clear();
    pressureScale_ = {};
    pressureStatus_ = reason;
    update();
}
void VehicleScene::checkPressureCompatibility() {
    if (!pressure_)
        return;
    const auto& s = extendedState ? extendedState->motion : state;
    if (!vehicle::pressure::matches(pressure_->field, bodyProfile, !neutralBody))
        clearPressure(QStringLiteral("局部压力已失效：外壳/几何声明不匹配，需重新导入"));
    else if (!std::isfinite(s.roadGrade) || s.roadGrade != 0 || !std::isfinite(s.timeS) || s.timeS < 0 || !std::isfinite(s.speedMps) ||
             !std::isfinite(s.positionM) || !std::isfinite(s.roadAngleRad) || !std::isfinite(s.wheelAngleRad) ||
             (extendedState && (!std::isfinite(extendedState->axles[0].wheelAngleRad) || !std::isfinite(extendedState->axles[1].wheelAngleRad))))
        clearPressure(QStringLiteral("局部压力已失效：坡度或快照无效，需重新导入"));
}
void VehicleScene::importPressure(const QString& path) {
    clearPressure(QStringLiteral("局部压力：读取中"));
    try {
        const auto imported = importPressureSurface(path);
        if (!vehicle::pressure::matches(imported->field, bodyProfile, !neutralBody))
            throw std::invalid_argument("bodyId/geometryVersion does not match selected public body");
        const auto scale = vehicle::display::scientific::makeScale(imported->result.minimumPa, imported->result.maximumPa);
        if (!scale.valid())
            throw std::invalid_argument("invalid pressure display range");
        std::vector<PressureVertex> vertices;
        vertices.reserve(imported->field.triangles.size() * 3);
        for (const auto& t : imported->field.triangles) {
            const auto mapped = vehicle::display::scientific::map(t.pressurePa, scale);
            if (mapped.status != vehicle::display::scientific::Status::Valid)
                throw std::invalid_argument("pressure face outside display range");
            const auto color = mapped.color;
            for (const auto p : {t.a, t.b, t.c})
                vertices.push_back({static_cast<float>(p.x), static_cast<float>(p.y), static_cast<float>(p.z), color.red, color.green, color.blue});
        }
        pressureVertices_ = std::move(vertices);
        pressureScale_ = scale;
        pressure_ = imported;
        pressureStatus_ = QStringLiteral("局部压力已载入 · 声明匹配 / 未验证");
        checkPressureCompatibility();
    } catch (const std::exception& e) {
        clearPressure(QStringLiteral("局部压力导入拒绝：") + QString::fromUtf8(e.what()));
    }
    update();
}
QString VehicleScene::pressureSummary() {
    checkPressureCompatibility();
    const QString missing = QStringLiteral("整车下压力 / Cp：缺失 · 当前模型未提供垂向气动力 · 黏性载荷/分子碰撞：缺失");
    if (!pressure_)
        return pressureStatus_ + '\n' + missing;
    const auto& f = pressure_->field;
    const auto& r = pressure_->result;
    return pressureStatus_ + QStringLiteral("\n导入静态工况 / 与当前求解工况独立：来流 (%1, %2) m/s · 记录 t=%3 s\n局部 Fbody=(%4, %5, %6) N · 导入局部压力向下分量 -Fz=%7 N\nM=(%8, %9, %10) N·m，关于显示基准点 (%11, %12, %13) m\n差压 %14 … %15 Pa · 参考绝对压 %16 Pa · %17 面元\n%18 / 未验证 · 几何声明，未经核验 · %19\n文件 %20 · SHA256 %21\n%22")
                                 .arg(f.flowXMps, 0, 'g', 6)
                                 .arg(f.flowYMps, 0, 'g', 6)
                                 .arg(f.recordedTimeS, 0, 'g', 6)
                                 .arg(r.forceN.x, 0, 'g', 6)
                                 .arg(r.forceN.y, 0, 'g', 6)
                                 .arg(r.forceN.z, 0, 'g', 6)
                                 .arg(-r.forceN.z, 0, 'g', 6)
                                 .arg(r.momentNm.x, 0, 'g', 6)
                                 .arg(r.momentNm.y, 0, 'g', 6)
                                 .arg(r.momentNm.z, 0, 'g', 6)
                                 .arg(f.referencePointM.x, 0, 'g', 6)
                                 .arg(f.referencePointM.y, 0, 'g', 6)
                                 .arg(f.referencePointM.z, 0, 'g', 6)
                                 .arg(r.minimumPa, 0, 'g', 6)
                                 .arg(r.maximumPa, 0, 'g', 6)
                                 .arg(f.gaugeReferencePa, 0, 'g', 6)
                                 .arg(f.triangles.size())
                                 .arg(QString::fromStdString(f.provenance), QString::fromStdString(f.sourceReference), pressure_->fileName, pressure_->sha256, missing);
}
std::optional<vehicle::display::scientific::Scale> VehicleScene::pressureScale() {
    checkPressureCompatibility();
    return pressure_ ? std::optional{pressureScale_} : std::nullopt;
}
std::optional<vehicle::display::scientific::Color> VehicleScene::pressureFaceColor(std::size_t face) {
    checkPressureCompatibility();
    if (!pressure_ || face >= pressureVertices_.size() / 3)
        return {};
    const auto& v = pressureVertices_[face * 3];
    return vehicle::display::scientific::Color{v.r, v.g, v.b};
}
std::shared_ptr<const ImportedPressure> VehicleScene::pressureField() const {
    return pressure_;
}

void VehicleScene::setTunnelMode(vehicle::display::TunnelMode mode) {
    if (mode != tunnelMode_) {
        playMeanFlow(false);
        tunnelMode_ = mode;
        roadFan_.reset();
        measuredFan_.reset();
        for (auto& hotspot : hotspots_)
            hotspot.visible = false;
    }
    update();
}
void VehicleScene::playMeanFlow(bool playing) {
    sliceClock_.playing = playing && windTunnel &&
                          tunnelMode_ == vehicle::display::TunnelMode::MeasuredSlice && selectedMeanFlow_ >= 0;
    if (!sliceTimer_) {
        sliceTimer_ = new QTimer(this);
        sliceTimer_->setInterval(33);
        connect(sliceTimer_, &QTimer::timeout, this, [this] {
            if (!windTunnel || tunnelMode_ != vehicle::display::TunnelMode::MeasuredSlice || !isVisible()) {
                playMeanFlow(false);
                return;
            }
            const auto now = std::chrono::steady_clock::now();
            // Assumed display slow motion; trace timestamps remain physical SI seconds.
            sliceClock_.advance(.05 * std::chrono::duration<double>(now - sliceLast_).count());
            sliceLast_ = now;
            const auto& field = *measuredSlices_[selectedMeanFlow_].field;
            measuredFanPhaseRad_ = measuredFan_.update(sliceClock_.timeS, field.maxSpeed, 0);
            update();
        });
    }
    if (sliceClock_.playing) {
        measuredFanPhaseRad_ = measuredFan_.update(sliceClock_.timeS, measuredSlices_[selectedMeanFlow_].field->maxSpeed, 0);
        sliceLast_ = std::chrono::steady_clock::now();
        sliceTimer_->start();
    } else {
        sliceTimer_->stop();
    }
    update();
}
void VehicleScene::resetMeanFlow() {
    playMeanFlow(false);
    sliceClock_.reset();
    measuredFan_.reset();
    measuredFanPhaseRad_ = 0;
    update();
}
void VehicleScene::clearMeanFlows() {
    cancelMeanFlowImport();
    resetMeanFlow();
    measuredSlices_.clear();
    selectedMeanFlow_ = -1;
    meanFlowDiagnostic_.clear();
    update();
    if (meanFlowChanged)
        meanFlowChanged();
}
QStringList VehicleScene::meanFlowSlices() const {
    QStringList result;
    for (const auto& slice : measuredSlices_)
        result.append(QStringLiteral("%1 · y=%2 m").arg(QString::fromStdString(slice.field->sourceMember)).arg(slice.field->yM));
    return result;
}
void VehicleScene::selectMeanFlow(int index) {
    if (index < 0 || index >= static_cast<int>(measuredSlices_.size()))
        return;
    resetMeanFlow();
    selectedMeanFlow_ = index;
    update();
}
void VehicleScene::invalidateMeanFlowImport() {
    ++meanFlowGeneration_;
    pendingMeanFlowPaths_.clear();
    if (meanFlowCancel_)
        meanFlowCancel_->store(true);
    if (meanFlowWorker_)
        meanFlowWorker_->requestInterruption();
}

void VehicleScene::cancelMeanFlowImport() {
    invalidateMeanFlowImport();
    meanFlowDiagnostic_ = QStringLiteral("导入已取消，保留原场");
    update();
    if (meanFlowChanged)
        meanFlowChanged();
}
void VehicleScene::importMeanFlows(const QStringList& paths) {
    if (paths.empty())
        return;
    invalidateMeanFlowImport();
    if (paths.size() > 24) {
        meanFlowDiagnostic_ = QStringLiteral("导入失败，保留原场：每批最多24个切片");
    } else {
        pendingMeanFlowPaths_ = paths;
        meanFlowDiagnostic_ = QStringLiteral("正在后台导入并准备切片；原场保持可用，可取消");
        if (!meanFlowWorker_)
            startMeanFlowImport();
    }
    update();
    if (meanFlowChanged)
        meanFlowChanged();
}
void VehicleScene::startMeanFlowImport() {
    // Only the GUI thread owns scheduling and the current scene. Workers never
    // capture this or access QObjects/widgets, except their own interruption flag.
    if (meanFlowWorker_ || pendingMeanFlowPaths_.empty())
        return;
    std::vector<std::filesystem::path> paths;
    for (const auto& path : pendingMeanFlowPaths_)
        paths.emplace_back(path.toStdWString());
    pendingMeanFlowPaths_.clear();
    const auto generation = meanFlowGeneration_;
    struct Result {
        std::vector<vehicle::desktop::MeasuredSlice> candidate;
        std::string error;
    };
    auto result = std::make_shared<Result>();
    auto cancel = std::make_shared<std::atomic_bool>(false);
    meanFlowCancel_ = cancel;
    auto* worker = QThread::create([result, cancel, paths = std::move(paths)] {
        // The atomic also covers cancellation before QThread has begun running.
        const auto cancelled = [&cancel] { return cancel->load() || QThread::currentThread()->isInterruptionRequested(); };
        try {
            for (const auto& path : paths) {
                if (cancelled())
                    return;
                auto field = std::make_shared<const vehicle::flow_io::MeanFlow>(
                    vehicle::flow_io::loadMeanFlow(path));
                if (cancelled())
                    return;
                auto slice = vehicle::desktop::prepareMeasuredSlice(field, cancelled);
                if (!slice)
                    return;
                result->candidate.push_back(std::move(*slice));
            }
        } catch (const std::exception& error) {
            result->error = error.what();
        }
    });
    meanFlowWorker_ = worker;
    worker->setParent(this); // GUI-thread object; destructor joins before child cleanup.
    connect(worker, &QThread::finished, this, [this, worker, result, generation] {
        // Explicit queued delivery and join publish all candidate writes before
        // GUI access. A cancelled/superseded generation never replaces old data.
        worker->wait();
        meanFlowWorker_=nullptr;
        meanFlowCancel_.reset();
        worker->deleteLater();
        if (generation==meanFlowGeneration_) {
            if (!result->error.empty())
                meanFlowDiagnostic_=QStringLiteral("导入失败，保留原场：")+QString::fromUtf8(result->error.c_str());
            else {
                resetMeanFlow();
                measuredSlices_=std::move(result->candidate);
                selectedMeanFlow_=0;
                meanFlowDiagnostic_.clear();
            }
        }
        if (!pendingMeanFlowPaths_.empty()) startMeanFlowImport();
        update();
        if (meanFlowChanged) meanFlowChanged(); }, Qt::QueuedConnection);
    worker->start();
}
QString VehicleScene::meanFlowSummary() const {
    QString text = QStringLiteral("measured · unvalidated · 1:4 参考模型\n源坐标：X 下游 / Z 向上，坐标 m，u/w m/s；v 缺失，不跨切片插值\n参考几何未加载 / 非当前车身流场\n试验来流速度：缺失；道路速度 / 轮速：不适用\n");
    if (selectedMeanFlow_ < 0)
        text += QStringLiteral("实测数据：缺失");
    else {
        const auto& f = *measuredSlices_[selectedMeanFlow_].field;
        text += QStringLiteral("%1\n%2\nSHA256 %3\nX [%4, %5] m · Z [%6, %7] m · y=%8 m\n局部速度模长上限 %9 m/s · 字节核验 %10\n显示示踪：二维平均场，固定地面；风机比例 assumed，非设备 RPM")
                    .arg(QString::fromStdString(f.sourceId), QString::fromStdString(f.bodyIdentity), QString::fromStdString(f.sourceHash))
                    .arg(f.x.front())
                    .arg(f.x.back())
                    .arg(f.z.front())
                    .arg(f.z.back())
                    .arg(f.yM)
                    .arg(f.maxSpeed)
                    .arg(f.sourceBytesVerified ? QStringLiteral("是") : QStringLiteral("否"));
        int budget = 0;
        for (const auto& trace : measuredSlices_[selectedMeanFlow_].traces)
            if (trace.status == vehicle::flow_io::TraceStatus::BudgetExceeded)
                ++budget;
        text += QStringLiteral("\n示踪预算耗尽 %1 条（已截停）").arg(budget);
        text += QStringLiteral("\n源X下游→场景-X，源Y→场景-Y，源Z→场景+Z（绕Z旋转180°）；仅整体展示缩放 %1× / 平移，源单位不变\n颜色：局部两分量模长，青低 / 橙高；红叉：采样遮罩节点\n独立示踪时间 %2 s；到末点停止，播放不循环，重置重新示踪")
                    .arg(measuredSlices_[selectedMeanFlow_].displayScale)
                    .arg(sliceClock_.timeS, 0, 'f', 3);
    }
    text += QStringLiteral("\n作者：Varney / Passmore / Wittmeier / Kuthada\n许可：CC-BY-NC-4.0\n来源：https://doi.org/10.17028/rd.lboro.12881213.v1");
    if (selectedMeanFlow_ >= 0) {
        const auto& f = *measuredSlices_[selectedMeanFlow_].field;
        text += QStringLiteral("\npackageHash（本次输入字节 SHA256）：%1\nsourceHash（源DAT身份声明）：%2\nsourceBytesVerified=%3；JSON源声明不等于本次重新验真DAT")
                    .arg(QString::fromStdString(f.packageHash), QString::fromStdString(f.sourceHash), f.sourceBytesVerified ? QStringLiteral("true") : QStringLiteral("false"));
    }
    if (!meanFlowDiagnostic_.isEmpty())
        text += '\n' + meanFlowDiagnostic_;
    return text;
}
