#include "desktop_prototype.hpp"

#include "desktop_prototype_support.hpp"

#include <QHeaderView>
#include <QLabel>
#include <QTableWidget>
#include <QVBoxLayout>

#include <algorithm>
#include <cmath>
#include <string>
#include <utility>

namespace vehicle::desktop {
namespace {
using app::PrototypeStepToken;
using app::PrototypeWorkerSnapshot;
using detail::fromBytes;
using detail::item;
using detail::number;
using detail::rejectMessage;
using detail::shortHash;

bool sameToken(const PrototypeStepToken& first,
               const PrototypeStepToken& second) {
    return first.sessionId == second.sessionId && first.epoch == second.epoch &&
           first.acceptedSteps == second.acceptedSteps &&
           first.parentSha256 == second.parentSha256 &&
           first.targetTimeS == second.targetTimeS;
}
} // namespace

PrototypeComparisonPanel::PrototypeComparisonPanel(QWidget* parent)
    : QWidget(parent) {
    setObjectName(QStringLiteral("prototypeComparisonPanel"));
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(8, 8, 8, 8);
    root->setSpacing(8);
    auto* title = new QLabel(
        QStringLiteral("候选 / 时间 / 姿态 / 动力 / 能量库存 · 未验证"));
    title->setWordWrap(true);
    root->addWidget(title);
    table_ = new QTableWidget(0, 12);
    table_->setObjectName(QStringLiteral("prototypeComparisonTable"));
    table_->setHorizontalHeaderLabels(
        {QStringLiteral("候选"), QStringLiteral("快照"), QStringLiteral("t [s]"),
         QStringLiteral("步"), QStringLiteral("车速 [m/s]"),
         QStringLiteral("侧倾 [deg]"), QStringLiteral("俯仰 [deg]"),
         QStringLiteral("驱动功 [J]"), QStringLiteral("SOC"),
         QStringLiteral("温度 [K]"), QStringLiteral("轮荷 FL/FR [N]"),
         QStringLiteral("轮荷 RL/RR [N]")});
    table_->horizontalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents);
    table_->verticalHeader()->hide();
    table_->setAlternatingRowColors(true);
    root->addWidget(table_, 1);
    diagnostic_ = new QLabel(
        QStringLiteral("仅消费已提交快照；迟到 worker 帧被丢弃，不影响科学 journal。"));
    diagnostic_->setObjectName(QStringLiteral("prototypeComparisonDiagnostic"));
    diagnostic_->setWordWrap(true);
    diagnostic_->setTextFormat(Qt::PlainText);
    root->addWidget(diagnostic_);
}

bool PrototypeComparisonPanel::setSeries(
    std::vector<PrototypeComparisonPoint> points, QString* error) {
    for (const auto& point : points) {
        if (!point.snapshot || !std::isfinite(point.snapshot->timeS()) ||
            !std::isfinite(point.snapshot->mechanical().y[0]))
            return rejectMessage(error, QStringLiteral("比较序列包含无效快照。"));
    }
    std::stable_sort(points.begin(), points.end(),
                     [](const auto& first, const auto& second) {
                         return first.snapshot->timeS() < second.snapshot->timeS();
                     });
    points_ = std::move(points);
    staleFrames_ = 0;
    refresh();
    return true;
}

bool PrototypeComparisonPanel::applyWorkerFrame(
    const PrototypeStepToken& expected, const PrototypeWorkerSnapshot& frame,
    std::string candidateId, std::string label,
    std::optional<component_suspension::FullStage> stage, QString* error) {
    if (!sameToken(expected, frame.token) || !frame.snapshot) {
        ++staleFrames_;
        diagnostic_->setText(
            QStringLiteral("丢弃迟到/不匹配 worker 帧 %1；既有快照与 journal 未改动。")
                .arg(staleFrames_));
        return rejectMessage(
            error,
            QStringLiteral("Worker 帧 stale；未提交到比较序列，科学 journal 未改动。"));
    }
    points_.push_back({std::move(candidateId), std::move(label),
                       frame.token.sessionId, frame.token.epoch,
                       frame.snapshot, std::move(stage)});
    std::stable_sort(points_.begin(), points_.end(),
                     [](const auto& first, const auto& second) {
                         return first.snapshot->timeS() < second.snapshot->timeS();
                     });
    refresh();
    return true;
}

void PrototypeComparisonPanel::setTimeCursor(double timeS) {
    if (!std::isfinite(timeS))
        return;
    cursorS_ = std::max(0., timeS);
    refresh();
}

void PrototypeComparisonPanel::refresh() {
    std::vector<std::string> candidates;
    for (const auto& point : points_)
        if (std::find(candidates.begin(), candidates.end(), point.candidateId) ==
            candidates.end())
            candidates.push_back(point.candidateId);
    rows_.clear();
    for (const auto& candidate : candidates) {
        const PrototypeComparisonPoint* selected = nullptr;
        for (const auto& point : points_) {
            if (point.candidateId != candidate ||
                point.snapshot->timeS() > cursorS_)
                continue;
            if (!selected ||
                point.snapshot->timeS() > selected->snapshot->timeS())
                selected = &point;
        }
        if (!selected)
            continue;
        const auto& snapshot = *selected->snapshot;
        const auto& state = snapshot.mechanical();
        PrototypeComparisonRow row;
        row.candidateId = selected->candidateId;
        row.label = selected->label;
        row.snapshotSha256 = snapshot.sha256();
        row.timeS = snapshot.timeS();
        row.acceptedSteps = snapshot.acceptedSteps();
        row.speedMps = state.y[0];
        row.rollRad = state.y[4];
        row.pitchRad = state.y[5];
        row.driveWorkJ = snapshot.workJ()[0];
        if (snapshot.hasElectrical())
            row.soc = snapshot.electrical().soc;
        if (snapshot.hasThermal())
            row.temperatureK = snapshot.thermal().temperatureK;
        if (selected->stage)
            for (std::size_t i = 0; i < 4; ++i)
                row.normalLoadN[i] = selected->stage->normalLoadN[i];
        rows_.push_back(std::move(row));
    }

    table_->setRowCount(static_cast<int>(rows_.size()));
    for (int index = 0; index < static_cast<int>(rows_.size()); ++index) {
        const auto& row = rows_[index];
        constexpr double radiansToDegrees = 57.295779513082320876;
        table_->setItem(index, 0,
                        item(row.label.empty() ? fromBytes(row.candidateId)
                                               : fromBytes(row.label)));
        table_->setItem(index, 1, item(shortHash(row.snapshotSha256)));
        table_->item(index, 1)->setToolTip(fromBytes(row.snapshotSha256));
        table_->setItem(index, 2, item(number(row.timeS, 9)));
        table_->setItem(index, 3, item(QString::number(
                                               static_cast<qulonglong>(row.acceptedSteps))));
        table_->setItem(index, 4, item(number(row.speedMps, 9)));
        table_->setItem(index, 5,
                        item(number(row.rollRad * radiansToDegrees, 6)));
        table_->setItem(index, 6,
                        item(number(row.pitchRad * radiansToDegrees, 6)));
        table_->setItem(index, 7, item(number(row.driveWorkJ, 6)));
        table_->setItem(index, 8,
                        item(row.soc ? number(*row.soc, 9)
                                     : QStringLiteral("MISSING")));
        table_->setItem(index, 9,
                        item(row.temperatureK ? number(*row.temperatureK, 4)
                                              : QStringLiteral("MISSING")));
        const auto loads = [&](std::size_t first, std::size_t second) {
            if (!row.normalLoadN[first] || !row.normalLoadN[second])
                return QStringLiteral("MISSING");
            return number(*row.normalLoadN[first], 3) + QStringLiteral(" / ") +
                   number(*row.normalLoadN[second], 3);
        };
        table_->setItem(index, 10, item(loads(0, 1)));
        table_->setItem(index, 11, item(loads(2, 3)));
    }
    diagnostic_->setText(
        QStringLiteral("游标 %1 s；每行来自一个真实接受快照；stale 丢弃 %2；未验证 / unvalidated。")
            .arg(number(cursorS_, 9))
            .arg(static_cast<qulonglong>(staleFrames_)));
}

} // namespace vehicle::desktop
