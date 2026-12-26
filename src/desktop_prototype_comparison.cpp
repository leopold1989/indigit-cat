#include "desktop_prototype.hpp"

#include "desktop_prototype_support.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"

#include <QDir>
#include <QFileDialog>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QSignalBlocker>
#include <QSlider>
#include <QTableWidget>
#include <QVBoxLayout>

#include <algorithm>
#include <charconv>
#include <cmath>
#include <iterator>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace vehicle::desktop {
namespace {
using app::PrototypeStepToken;
using app::PrototypeWorkerSnapshot;
using detail::fromBytes;
using detail::item;
using detail::number;
using detail::rejectMessage;
using detail::shortHash;

void require(bool condition, std::string_view message) {
    if (!condition)
        throw std::invalid_argument(std::string(message));
}

// DES-037 FullState: y[0] is total-CG world X, not speed. Project the
// horizontal total-CG velocity into the yaw-only (forward/left) frame;
// preserve its sign, as in the seven-vertical mechanical snapshot adapter.
double longitudinalSpeedMps(const component_suspension::FullState& state) {
    const double yawRad = state.y[2];
    return std::cos(yawRad) * state.y[14] + std::sin(yawRad) * state.y[15];
}

bool sameToken(const PrototypeStepToken& first,
               const PrototypeStepToken& second) {
    return first.sessionId == second.sessionId && first.epoch == second.epoch &&
           first.acceptedSteps == second.acceptedSteps &&
           first.parentSha256 == second.parentSha256 &&
           first.targetTimeS == second.targetTimeS;
}

bool isHash(std::string_view value) {
    return value.size() == 64 &&
           std::all_of(value.begin(), value.end(), [](char c) {
               return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
           });
}

std::uint64_t parseUnsigned(std::string_view value) {
    std::uint64_t result = 0;
    const auto parsed =
        std::from_chars(value.data(), value.data() + value.size(), result);
    require(parsed.ec == std::errc{} &&
                parsed.ptr == value.data() + value.size(),
            "journal integer is invalid");
    return result;
}

double parseNumber(std::string_view value) {
    double result = 0;
    const auto parsed =
        std::from_chars(value.data(), value.data() + value.size(), result);
    require(parsed.ec == std::errc{} &&
                parsed.ptr == value.data() + value.size() &&
                std::isfinite(result),
            "journal number is invalid");
    return result;
}

std::vector<std::string_view> splitRow(std::string_view line) {
    std::vector<std::string_view> result;
    std::size_t start = 0;
    while (start <= line.size()) {
        const auto comma = line.find(',', start);
        if (comma == std::string_view::npos) {
            result.push_back(line.substr(start));
            break;
        }
        result.push_back(line.substr(start, comma - start));
        start = comma + 1;
    }
    return result;
}

std::string decodeHex(std::string_view value) {
    const auto digit = [](char c) -> unsigned {
        if (c >= '0' && c <= '9')
            return static_cast<unsigned>(c - '0');
        if (c >= 'a' && c <= 'f')
            return static_cast<unsigned>(c - 'a' + 10);
        if (c >= 'A' && c <= 'F')
            return static_cast<unsigned>(c - 'A' + 10);
        throw std::invalid_argument("journal state_hex has an invalid digit");
    };
    if (value.size() % 2 != 0)
        throw std::invalid_argument("journal state_hex has odd length");
    std::string result(value.size() / 2, '\0');
    for (std::size_t i = 0; i < result.size(); ++i) {
        result[i] = static_cast<char>((digit(value[2 * i]) << 4) |
                                      digit(value[2 * i + 1]));
    }
    return result;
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
    auto* cursorRow = new QHBoxLayout;
    cursorEdit_ = new QLineEdit(QStringLiteral("0"));
    cursorEdit_->setObjectName(QStringLiteral("prototypeComparisonCursor"));
    cursorEdit_->setToolTip(QStringLiteral("时间游标，单位 s。只选择该时刻之前最近的已提交快照。"));
    cursorSlider_ = new QSlider(Qt::Horizontal);
    cursorSlider_->setObjectName(QStringLiteral("prototypeComparisonCursorSlider"));
    cursorSlider_->setRange(0, 0);
    auto* importButton = new QPushButton(QStringLiteral("导入运行日志…"));
    importButton->setObjectName(QStringLiteral("prototypeComparisonImportJournal"));
    cursorRow->addWidget(importButton);
    cursorRow->addWidget(cursorEdit_);
    cursorRow->addWidget(cursorSlider_, 1);
    root->addLayout(cursorRow);
    connect(cursorSlider_, &QSlider::valueChanged, this,
            [this](int value) { applyCursorFromSlider(value); });
    connect(cursorEdit_, &QLineEdit::editingFinished, this, [this] {
        bool parsed = false;
        const double timeS = cursorEdit_->text().trimmed().toDouble(&parsed);
        if (!parsed || !std::isfinite(timeS)) {
            diagnostic_->setText(QStringLiteral("时间游标必须是有限秒数；未移动。"));
            cursorEdit_->setText(number(cursorS_, 9));
            return;
        }
        setTimeCursor(timeS);
    });
    connect(importButton, &QPushButton::clicked, this, [this] {
        const auto selected = QFileDialog::getOpenFileName(
            this, QStringLiteral("导入原型运行日志"), QDir::currentPath(),
            QStringLiteral("Prototype journal (*.csv)"));
        if (selected.isEmpty())
            return;
        QString error;
        if (!importJournal(selected, &error))
            diagnostic_->setText(error);
    });
    table_ = new QTableWidget(0, 12);
    table_->setObjectName(QStringLiteral("prototypeComparisonTable"));
    table_->setHorizontalHeaderLabels(
        {QStringLiteral("候选"), QStringLiteral("快照"), QStringLiteral("t [s]"),
         QStringLiteral("步"), QStringLiteral("纵向车速 [m/s]"),
         QStringLiteral("侧倾 [deg]"), QStringLiteral("俯仰 [deg]"),
         QStringLiteral("驱动功 [J]"), QStringLiteral("SOC"),
         QStringLiteral("温度 [K]"), QStringLiteral("轮荷 FL/FR [N]"),
         QStringLiteral("轮荷 RL/RR [N]")});
    table_->horizontalHeaderItem(4)->setToolTip(QStringLiteral(
        "总质心世界水平速度在车辆 yaw 系前向轴上的投影，可为负。"));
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
            !std::isfinite(longitudinalSpeedMps(point.snapshot->mechanical())))
            return rejectMessage(error, QStringLiteral("比较序列包含无效快照。"));
    }
    std::stable_sort(points.begin(), points.end(),
                     [](const auto& first, const auto& second) {
                         return first.snapshot->timeS() < second.snapshot->timeS();
                     });
    points_ = std::move(points);
    journalSource_.clear();
    staleFrames_ = 0;
    refresh();
    return true;
}

bool PrototypeComparisonPanel::importJournal(const QString& path,
                                             QString* error) {
    try {
        const QFileInfo fileInfo(path);
        const auto candidateId = fileInfo.completeBaseName().toUtf8().toStdString();
        if (candidateId.empty())
            return rejectMessage(error, QStringLiteral("日志文件名不能作为候选 ID。"));
        for (const auto& point : points_) {
            if (point.candidateId == candidateId)
                return rejectMessage(
                    error, QStringLiteral("候选 %1 已导入；请先清空比较页。")
                               .arg(fileInfo.completeBaseName()));
        }
        const auto bytes = common::readFileBounded(
            detail::pathFromQt(path), common::tableByteLimit);
        constexpr std::string_view header =
            "accepted_step,time_s,snapshot_sha256,drive_work_j,aero_work_j,"
            "soc,temperature_k,state_hex";
        std::vector<std::string_view> lines;
        std::size_t start = 0;
        while (start < bytes.size()) {
            const auto end = bytes.find('\n', start);
            auto line = std::string_view(bytes).substr(
                start, end == std::string::npos ? bytes.size() - start
                                                : end - start);
            if (!line.empty() && line.back() == '\r')
                line.remove_suffix(1);
            lines.push_back(line);
            if (end == std::string::npos)
                break;
            start = end + 1;
        }
        require(lines.size() >= 4 &&
                    lines[0] == "# schema=prototype-session-journal-1",
                "journal schema/header is missing");
        constexpr std::string_view configurationPrefix =
            "# configuration_sha256=";
        require(lines[1].starts_with(configurationPrefix) &&
                    lines[1].size() ==
                        configurationPrefix.size() + 64 &&
                    isHash(lines[1].substr(configurationPrefix.size())),
                "journal configuration SHA-256 is invalid");
        require(lines[2] == header, "journal column header is invalid");
        std::vector<PrototypeComparisonPoint> imported;
        std::uint64_t expectedStep = 0;
        double previousTime = -1;
        for (std::size_t index = 3; index < lines.size(); ++index) {
            require(!lines[index].empty(), "journal contains an empty row");
            const auto columns = splitRow(lines[index]);
            require(columns.size() == 8, "journal row has the wrong column count");
            const auto step = parseUnsigned(columns[0]);
            require(step == expectedStep, "journal accepted steps are not contiguous");
            const auto time = parseNumber(columns[1]);
            require(time >= previousTime, "journal time moves backwards");
            require(isHash(columns[2]), "journal snapshot SHA-256 is invalid");
            const auto snapshot = app::PrototypeSnapshot::fromCanonicalBytes(
                decodeHex(columns[7]));
            require(snapshot->acceptedSteps() == step &&
                        snapshot->timeS() == time &&
                        snapshot->sha256() == columns[2],
                    "journal row and canonical snapshot identity differ");
            require(snapshot->workJ()[0] == parseNumber(columns[3]) &&
                        snapshot->workJ()[1] == parseNumber(columns[4]),
                    "journal work columns and canonical snapshot differ");
            const bool hasSoc = !columns[5].empty();
            const bool hasTemperature = !columns[6].empty();
            require(hasSoc == snapshot->hasElectrical() &&
                        hasTemperature == snapshot->hasThermal(),
                    "journal inventory presence and canonical snapshot differ");
            if (hasSoc)
                require(snapshot->electrical().soc == parseNumber(columns[5]),
                        "journal SOC and canonical snapshot differ");
            if (hasTemperature)
                require(snapshot->thermal().temperatureK ==
                            parseNumber(columns[6]),
                        "journal temperature and canonical snapshot differ");
            imported.push_back(
                {candidateId, candidateId, 0, 0, snapshot, std::nullopt});
            previousTime = time;
            ++expectedStep;
        }
        require(!imported.empty(), "journal has no data rows");
        points_.insert(points_.end(), std::make_move_iterator(imported.begin()),
                       std::make_move_iterator(imported.end()));
        journalSource_ = fileInfo.fileName();
        staleFrames_ = 0;
        std::stable_sort(points_.begin(), points_.end(),
                         [](const auto& first, const auto& second) {
                             return first.snapshot->timeS() <
                                    second.snapshot->timeS();
                         });
        refresh();
        return true;
    } catch (const std::exception& failure) {
        diagnostic_->setText(
            QStringLiteral("运行日志导入拒绝：%1")
                .arg(QString::fromUtf8(failure.what())));
        return rejectMessage(error, diagnostic_->text());
    }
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

void PrototypeComparisonPanel::applyCursorFromSlider(int value) {
    const int span = std::max(1, cursorSlider_->maximum());
    double latest = 0;
    for (const auto& point : points_)
        latest = std::max(latest, point.snapshot->timeS());
    setTimeCursor(latest * static_cast<double>(value) / static_cast<double>(span));
}

bool PrototypeComparisonPanel::setStudyDisposition(const QString& status,
                                                   int completedCases,
                                                   int unfinishedCases,
                                                   QString* error) {
    const auto normalized = status.trimmed().toLower();
    if (completedCases < 0 || unfinishedCases < 0 ||
        (normalized != QStringLiteral("complete") &&
         normalized != QStringLiteral("partial") &&
         normalized != QStringLiteral("cancelled") &&
         normalized != QStringLiteral("failed"))) {
        diagnostic_->setText(QStringLiteral("研究状态无效；比较表未改写。"));
        return rejectMessage(error, diagnostic_->text());
    }
    if (normalized == QStringLiteral("complete") && unfinishedCases != 0) {
        diagnostic_->setText(
            QStringLiteral("拒绝把仍有未完成 case 的研究标成 complete。"));
        return rejectMessage(error, diagnostic_->text());
    }
    studyStatus_ = normalized;
    completedCases_ = completedCases;
    unfinishedCases_ = unfinishedCases;
    refresh();
    return true;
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
        row.speedMps = longitudinalSpeedMps(state);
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
        table_->setItem(index, 3, item(QString::number(static_cast<qulonglong>(row.acceptedSteps))));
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
    if (cursorSlider_ && cursorEdit_) {
        double latest = 0;
        for (const auto& point : points_)
            latest = std::max(latest, point.snapshot->timeS());
        const int span = latest > 0 ? 10000 : 0;
        const QSignalBlocker blockSlider(cursorSlider_);
        const QSignalBlocker blockEdit(cursorEdit_);
        cursorSlider_->setRange(0, span);
        cursorSlider_->setValue(
            span == 0 ? 0
                      : static_cast<int>(std::llround(
                            std::min(1., cursorS_ / latest) * span)));
        cursorEdit_->setText(number(cursorS_, 9));
    }
    const auto statusText =
        studyStatus_ == QStringLiteral("complete")
            ? QStringLiteral("complete；已完成 %1；未完成 0")
                  .arg(completedCases_)
            : QStringLiteral("%1；已完成 %2；未完成 %3；不伪装完整")
                  .arg(studyStatus_)
                  .arg(completedCases_)
                  .arg(unfinishedCases_);
    const auto sourceText =
        journalSource_.isEmpty()
            ? QStringLiteral("source=memory")
            : QStringLiteral("source=%1").arg(journalSource_);
    diagnostic_->setText(
        QStringLiteral("游标 %1 s；%2；每行来自一个真实接受快照；stale 丢弃 %3；%4；未验证 / unvalidated。")
            .arg(number(cursorS_, 9))
            .arg(sourceText)
            .arg(static_cast<qulonglong>(staleFrames_))
            .arg(statusText));
}

} // namespace vehicle::desktop
