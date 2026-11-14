#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle/experiment_report.hpp"
#include "vehicle/dynamic_recording.hpp"
#include "vehicle_scene.hpp"
#include "model_studio.hpp"
#include "paired_window.hpp"
#include "vehicle/road.hpp"
#include "baseline_params.hpp"
#include "desktop_font.hpp"
#include "desktop_prototype.hpp"
#include "desktop_theme.hpp"
#include "desktop_workbench.hpp"
#include "cfd_job_client.hpp"
#include "card_panel_bridge.hpp"
#include "card_panel_host.hpp"

#include <QApplication>
#if defined(Q_OS_MACOS)
#include <objc/message.h>
#include <objc/runtime.h>
#endif
#include <QComboBox>
#include <QCryptographicHash>
#include <QCheckBox>
#include <QClipboard>
#include <QDateTime>
#include <QDialog>
#include <QDesktopServices>
#include <QDir>
#include <QDoubleSpinBox>
#include <QElapsedTimer>
#include <QEnterEvent>
#include <QFile>
#include <QFileDialog>
#include <QFormLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QJsonDocument>
#include <QJsonArray>
#include <QEventLoop>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QMainWindow>
#include <QMessageBox>
#include <QMimeData>
#include <QMouseEvent>
#include <QOpenGLWidget>
#include <QOpenGLContext>
#include <QQmlContext>
#include <QQmlError>
#include <QQuickItem>
#include <QQuickWidget>
#include <QQuickWindow>
#include <QSGRendererInterface>
#include <QPlainTextEdit>
#include <QPointer>
#include <QWindow>
#include <QPainter>
#include <QPushButton>
#include <QSaveFile>
#include <QResizeEvent>
#include <QScrollArea>
#include <QScrollBar>
#include <QScreen>
#include <QSet>
#include <QStyle>
#include <QSignalBlocker>
#include <QShortcut>
#include <QSlider>
#include <QSurfaceFormat>
#include <QSplitter>
#include <QStackedLayout>
#include <QTabWidget>
#include <QTabBar>
#include <QTemporaryFile>
#include <QTextEdit>
#include <QFileInfo>
#include <QTimer>
#include <QUrl>
#include <QVBoxLayout>
#include <QWheelEvent>
#if VEHICLE_DESKTOP_NATIVE_QA
#include <QtTest/QTest>
#endif
#include <QtGui/qopengl.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <deque>
#include <initializer_list>
#include <memory>
#include <limits>
#include <mutex>
#include <numbers>
#include <thread>
#include <type_traits>
#include <vector>

using vehicle::Config;
using vehicle::RunStatus;
using vehicle::Snapshot;
using namespace std::chrono_literals;

class SimulationSession {
  public:
    enum class Command { Start,
                         Pause,
                         Step,
                         Reset };
    struct Frame {
        Snapshot motion;
        std::optional<vehicle::ExtendedSnapshot> extended;
        std::optional<vehicle::app::DynamicSessionState> dynamic;
    };
    struct Recording {
        Frame frame;
        std::vector<Snapshot> records;
        std::vector<vehicle::ExtendedSnapshot> extendedRecords;
        std::vector<vehicle::app::AuditEvent> events;
    };
    explicit SimulationSession(Config config, std::optional<vehicle::ExtendedConfig> extended = {})
        : config_(config), extendedConfig_(std::move(extended)) {
        if (extendedConfig_)
            publish(vehicle::ExtendedExperiment(*extendedConfig_).snapshot(), true);
        else
            publish(vehicle::Experiment(config).snapshot(), true);
        // Reset creates a new frozen experiment and a new audit timeline.
        events_.push_back({0, 0, "Reset"});
        worker_ = std::jthread([this](std::stop_token stop) { run(stop); });
    }
    explicit SimulationSession(vehicle::app::PreparedDynamicRun&& prepared, std::size_t capacity = 60002,
                               const vehicle::app::testing::DynamicJournalHook& hook = {})
        : dynamic_(std::make_unique<vehicle::app::DynamicInteractiveSession>(std::move(prepared), capacity, hook)) {
        publishDynamic();
        worker_ = std::jthread([this](std::stop_token stop) { run(stop); });
    }
    ~SimulationSession() {
        worker_.request_stop();
        wake_.notify_all();
        worker_.join();
    }
    void command(Command command) {
        std::unique_lock lock(mutex_, std::defer_lock);
        if (command == Command::Reset) {
            if (!lock.try_lock())
                throw std::runtime_error("Reset rejected: command/solver in flight");
        } else
            lock.lock();
        if (workerStopped_)
            throw std::runtime_error("Worker stopped: replace session; reset cannot be processed");
        if (dynamic_ && command != Command::Reset && latest_.motion.status == RunStatus::Failed)
            throw std::runtime_error("Failed dynamic session: only reset is allowed");
        if (dynamic_ && command == Command::Step &&
            (latest_.motion.status == RunStatus::Running || !commands_.empty() || commandsInFlight_))
            throw std::runtime_error("Single step requires a stable non-running boundary");
        if (command == Command::Reset &&
            (latest_.motion.status == RunStatus::Running || !commands_.empty() || commandsInFlight_))
            throw std::runtime_error("Reset rejected: running/queued/in-flight commands");
        if (commands_.size() >= 32)
            throw std::runtime_error("Command queue full");
        commands_.push_back({command, std::chrono::steady_clock::now()});
        wake_.notify_all();
    }
    // Smoke-only queue scheduling seam: one mutex batch, no solver/state override.
    // Deliberately permits commands that become invalid after an earlier command.
    void queueBatchForSmoke(std::initializer_list<Command> batch) {
        std::lock_guard lock(mutex_);
        if (!dynamic_ || workerStopped_ || latest_.motion.status == RunStatus::Running ||
            !commands_.empty() || commandsInFlight_ || batch.size() > 32)
            throw std::runtime_error("Smoke batch requires a stable dynamic boundary");
        for (const auto command : batch)
            commands_.push_back({command, std::chrono::steady_clock::now()});
        wake_.notify_all();
    }
    Snapshot snapshot() const {
        std::lock_guard lock(mutex_);
        return latest_.motion;
    }
    Frame frame() const {
        std::lock_guard lock(mutex_);
        return latest_;
    }
    struct PresentationView {
        Frame frame;
        std::string error;
        bool stable;
    };
    // Desktop-only read of already published values; the worker retains all
    // solver/recording ownership. A busy journal never blocks GUI refresh.
    std::optional<PresentationView> tryPresentation() const {
        std::unique_lock lock(mutex_, std::try_to_lock);
        if (!lock.owns_lock())
            return std::nullopt;
        return PresentationView{latest_, error_, latest_.motion.status != RunStatus::Running && commands_.empty() && !commandsInFlight_};
    }
    std::string error() const {
        std::lock_guard lock(mutex_);
        return error_;
    }
    const Config& config() const {
        if (dynamic_)
            throw std::runtime_error("Dynamic session has no demo solver configuration");
        return config_;
    }
    const std::optional<vehicle::ExtendedConfig>& extendedConfig() const { return extendedConfig_; }
    bool isDynamic() const { return bool(dynamic_); }
    const vehicle::DynamicFuelConfig& dynamicConfig() const { return dynamic_->configuration(); }
    const vehicle::app::DynamicFrozenIdentity& dynamicIdentity() const { return dynamic_->identity(); }
    bool stable() const {
        std::unique_lock lock(mutex_, std::try_to_lock);
        if (!lock.owns_lock())
            return false;
        return latest_.motion.status != RunStatus::Running && commands_.empty() && !commandsInFlight_;
    }
    void exportDynamic(const std::filesystem::path& path) {
        std::unique_lock lock(mutex_, std::try_to_lock);
        if (!lock.owns_lock())
            throw std::runtime_error("Dynamic export rejected: command/solver in flight");
        if (!dynamic_ || latest_.motion.status == RunStatus::Running || !commands_.empty() || commandsInFlight_)
            throw std::runtime_error("Dynamic export rejected: running/queued/in-flight commands");
        if (latest_.motion.status != RunStatus::Completed || !error_.empty())
            throw std::runtime_error("Dynamic export rejected: worker is not successfully Completed");
        dynamic_->exportCompleted(path);
    }
    std::vector<Snapshot> records() const {
        std::lock_guard lock(mutex_);
        return records_;
    }
    std::vector<vehicle::ExtendedSnapshot> extendedRecords() const {
        std::lock_guard lock(mutex_);
        return extendedRecords_;
    }
    Recording recording() const {
        std::lock_guard lock(mutex_);
        if (latest_.motion.status == RunStatus::Running || !commands_.empty() || commandsInFlight_)
            throw std::runtime_error("Export requires a stable paused/terminal boundary with no pending commands");
        if (latest_.motion.status == RunStatus::Failed || !error_.empty())
            throw std::runtime_error("Cannot export a failed solver session as replayable");
        return {latest_, records_, extendedRecords_, events_};
    }
    // Opt-in operation-feedback instrumentation (ACCEPTANCE §3): for every
    // applied command, ms from command() enqueue to the publish of the state
    // at the next safe public-step boundary. Measurement only; never feeds
    // the solver.
    void setLatencyRecording(bool enabled) {
        std::lock_guard lock(mutex_);
        recordLatency_ = enabled;
        latenciesMs_.clear();
    }
    std::vector<double> latenciesMs() const {
        std::lock_guard lock(mutex_);
        return latenciesMs_;
    }

  private:
    // Called by the single worker with mutex held (constructor has no worker).
    void publishDynamic() {
        const auto s = dynamic_->state();
        latest_ = Frame{s.snapshot.motion, s.snapshot, s};
        error_ = s.diagnostic;
    }
    void runDynamic(std::stop_token stop) {
        std::unique_lock lock(mutex_);
        while (!stop.stop_requested()) {
            if (latest_.motion.status != RunStatus::Running && commands_.empty())
                wake_.wait(lock, [&] { return stop.stop_requested() || !commands_.empty(); });
            if (stop.stop_requested())
                return;
            while (!commands_.empty()) {
                const auto [command, issued] = commands_.front();
                commands_.pop_front();
                ++commandsInFlight_;
                bool commandFailed = false;
                try {
                    switch (command) {
                    case Command::Start:
                        dynamic_->start();
                        break;
                    case Command::Pause:
                        dynamic_->pause();
                        break;
                    case Command::Step:
                        if (latest_.motion.status == RunStatus::Running)
                            throw std::runtime_error("Single step requires non-running boundary");
                        dynamic_->step();
                        break;
                    case Command::Reset:
                        dynamic_->reset();
                        break;
                    }
                } catch (const std::exception& e) {
                    commandFailed = true;
                    // A rejected command must not kill the worker that owns Reset.
                    // Publish actual domain/journal state before marking bridge failure.
                    publishDynamic();
                    if (latest_.motion.status == RunStatus::Running) {
                        dynamic_->pause();
                        publishDynamic();
                    }
                    error_ = std::string("Dynamic command failed: ") + e.what() +
                             (error_.empty() ? "" : "; " + error_);
                    latest_.motion.status = RunStatus::Failed;
                    latest_.extended->motion.status = RunStatus::Failed;
                    latest_.dynamic->snapshot.motion.status = RunStatus::Failed;
                    latest_.dynamic->recordingComplete = false;
                    latest_.dynamic->diagnostic = error_;
                }
                // A command exception already published its failure; never overwrite it
                // with a success-shaped domain control state.
                if (!commandFailed)
                    publishDynamic();
                --commandsInFlight_;
                if (latest_.motion.status == RunStatus::Failed)
                    std::erase_if(commands_, [](const auto& queued) { return queued.first != Command::Reset; });
                if (recordLatency_)
                    latenciesMs_.push_back(std::chrono::duration<double, std::milli>(
                                               std::chrono::steady_clock::now() - issued)
                                               .count());
            }
            if (latest_.motion.status == RunStatus::Running) {
                const auto deadline = std::chrono::steady_clock::now() + 10ms;
                for (int i = 0; i < 10 && latest_.motion.status == RunStatus::Running; ++i) {
                    dynamic_->step();
                    publishDynamic();
                }
                wake_.wait_until(lock, deadline, [&] { return stop.stop_requested() || !commands_.empty(); });
            }
        }
    }
    void audit(const Snapshot& snapshot, std::optional<Command> applied) {
        if (!applied)
            return;
        if (events_.size() >= 60002)
            throw std::runtime_error("Scientific audit recording capacity exceeded");
        constexpr const char* names[]{"Start", "Pause", "Step"};
        const auto size = extendedConfig_ ? extendedRecords_.size() : records_.size();
        events_.push_back({snapshot.timeS, static_cast<std::uint64_t>(size - 1),
                           names[static_cast<unsigned>(*applied)]});
        --commandsInFlight_;
    }
    void publish(const Snapshot& snapshot, bool record, std::optional<Command> applied = {}) {
        std::lock_guard lock(mutex_);
        latest_.motion = snapshot;
        if (record) {
            if (records_.size() >= 60002)
                throw std::runtime_error("Scientific recording capacity exceeded");
            records_.push_back(snapshot);
        }
        audit(snapshot, applied);
    }
    void publish(const vehicle::ExtendedSnapshot& snapshot, bool record, std::optional<Command> applied = {}) {
        std::lock_guard lock(mutex_);
        latest_ = Frame{snapshot.motion, snapshot};
        if (record) {
            if (extendedRecords_.size() >= 60002)
                throw std::runtime_error("Scientific recording capacity exceeded");
            extendedRecords_.push_back(snapshot);
        }
        audit(snapshot.motion, applied);
    }
    template <class Backend>
    void runBackend(Backend experiment, std::stop_token stop) {
        const auto motion = [&] {
            if constexpr (std::is_same_v<Backend, vehicle::Experiment>)
                return experiment.snapshot();
            else
                return experiment.snapshot().motion;
        };
        while (!stop.stop_requested()) {
            std::deque<std::pair<Command, std::chrono::steady_clock::time_point>> commands;
            {
                std::unique_lock lock(mutex_);
                if (motion().status != RunStatus::Running && commands_.empty())
                    wake_.wait(lock, [&] { return stop.stop_requested() || !commands_.empty(); });
                commands.swap(commands_);
                commandsInFlight_ += commands.size();
            }
            if (stop.stop_requested())
                break;
            for (const auto& [command, issued] : commands) {
                if (command == Command::Start)
                    experiment.start();
                else if (command == Command::Pause) {
                    if (motion().status == RunStatus::Running)
                        experiment.pause();
                } else if (motion().status != RunStatus::Running && motion().status != RunStatus::Completed) {
                    experiment.step();
                    publish(experiment.snapshot(), true);
                }
                publish(experiment.snapshot(), false, command);
                std::lock_guard lock(mutex_);
                if (recordLatency_)
                    latenciesMs_.push_back(std::chrono::duration<double, std::milli>(
                                               std::chrono::steady_clock::now() - issued)
                                               .count());
            }
            if (motion().status == RunStatus::Running) {
                const auto deadline = std::chrono::steady_clock::now() + 10ms;
                for (int i = 0; i < 10 && motion().status == RunStatus::Running; ++i) {
                    experiment.step();
                    publish(experiment.snapshot(), true);
                }
                std::unique_lock lock(mutex_);
                wake_.wait_until(lock, deadline, [&] { return stop.stop_requested() || !commands_.empty(); });
            }
        }
    }
    void run(std::stop_token stop) {
        try {
            if (dynamic_)
                runDynamic(stop);
            else if (extendedConfig_)
                runBackend(vehicle::ExtendedExperiment(*extendedConfig_), stop);
            else
                runBackend(vehicle::Experiment(config_), stop);
        } catch (const std::exception& error) {
            std::lock_guard lock(mutex_);
            // If publication/resources themselves fail, do not retry in a busy loop
            // or accept commands on a dead worker. A stable replacement is still safe.
            workerStopped_ = true;
            commands_.clear();
            commandsInFlight_ = 0;
            latest_.motion.status = RunStatus::Failed;
            if (latest_.extended)
                latest_.extended->motion.status = RunStatus::Failed;
            if (latest_.dynamic) {
                latest_.dynamic->snapshot.motion.status = RunStatus::Failed;
                latest_.dynamic->recordingComplete = false;
                latest_.dynamic->diagnostic = error.what();
            }
            error_ = error.what();
        }
    }
    const Config config_{};
    const std::optional<vehicle::ExtendedConfig> extendedConfig_;
    std::unique_ptr<vehicle::app::DynamicInteractiveSession> dynamic_;
    mutable std::mutex mutex_;
    std::condition_variable wake_;
    Frame latest_;
    std::vector<Snapshot> records_;
    std::vector<vehicle::ExtendedSnapshot> extendedRecords_;
    std::vector<vehicle::app::AuditEvent> events_;
    std::size_t commandsInFlight_ = 0;
    std::deque<std::pair<Command, std::chrono::steady_clock::time_point>> commands_;
    bool recordLatency_ = false;
    bool workerStopped_ = false;
    std::vector<double> latenciesMs_;
    std::string error_;
    std::jthread worker_;
};

class SpeedPlot : public QWidget {
  public:
    std::deque<QPointF> samples;
    std::deque<std::array<double, 4>> temperatures;
    bool engineAvailable = false;
    double windowS = 20;
    bool showSpeed = true, showTemperature = true;
    explicit SpeedPlot(QWidget* parent = nullptr)
        : QWidget(parent) { setMinimumHeight(180); }
    void append(const Snapshot& state, const std::optional<vehicle::ExtendedSnapshot>& extended = {}, bool ice = false) {
        if (!samples.empty() && state.timeS < samples.back().x()) {
            samples.clear();
            temperatures.clear();
        }
        if (!samples.empty() && state.timeS == samples.back().x())
            return;
        samples.emplace_back(state.timeS, state.speedMps * 3.6);
        while (samples.size() > 600)
            samples.pop_front();
        if (extended) {
            temperatures.push_back({state.timeS, extended->axles[0].tireTemperatureK - 273.15,
                                    extended->axles[1].tireTemperatureK - 273.15, extended->engineTemperatureK - 273.15});
            while (temperatures.size() > 600)
                temperatures.pop_front();
        }
        engineAvailable = ice;
        update();
    }

  protected:
    void paintEvent(QPaintEvent*) override {
        QPainter painter(this);
        painter.setRenderHint(QPainter::Antialiasing);
        painter.fillRect(rect(), vehicle::desktop::tokens::panelBackground.color());
        const int lineHeight = painter.fontMetrics().lineSpacing();
        const int labelWidth = painter.fontMetrics().horizontalAdvance(QStringLiteral("−180")) + 8;
        const QRectF area(labelWidth, lineHeight * 3, width() - labelWidth * 2, height() - lineHeight * 5);
        if (area.width() <= 0 || area.height() <= 0)
            return;
        const double left = samples.empty() ? 0 : std::max(0.0, samples.back().x() - windowS);
        double maximum = 40;
        for (const auto& sample : samples)
            if (sample.x() >= left)
                maximum = std::max(maximum, sample.y() * 1.1);
        painter.setPen(vehicle::desktop::tokens::chartGrid.color());
        for (int i = 0; i <= 4; ++i) {
            const double y = area.bottom() - area.height() * i / 4;
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y));
            painter.setPen(vehicle::desktop::tokens::mutedText.color());
            painter.drawText(QRectF(0, y - lineHeight / 2., labelWidth - 8, lineHeight), Qt::AlignRight | Qt::AlignVCenter, QString::number(maximum * i / 4, 'f', 0));
            painter.setPen(vehicle::desktop::tokens::chartGrid.color());
        }
        painter.setPen(vehicle::desktop::tokens::secondaryText.color());
        painter.drawText(8, painter.fontMetrics().ascent() + 4, QStringLiteral("显示抽样 · 最多 600 点"));
        painter.drawText(8, painter.fontMetrics().ascent() + lineHeight + 4, QStringLiteral("左 km/h · 右 °C · 时间 s"));
        if (!showSpeed && !showTemperature) {
            painter.drawText(area, Qt::AlignCenter, QStringLiteral("请选择显示通道"));
            return;
        }
        if (!samples.empty()) {
            QPolygonF line;
            for (const auto& sample : samples)
                if (sample.x() >= left)
                    line << QPointF(area.left() + (sample.x() - left) / windowS * area.width(),
                                    area.bottom() - sample.y() / maximum * area.height());
            painter.setPen(QPen(vehicle::desktop::tokens::chartSpeed.color(), 2));
            painter.save();
            painter.setClipRect(area);
            if (showSpeed)
                painter.drawPolyline(line);
            painter.restore();
            if (showTemperature && !temperatures.empty()) {
                const QColor colors[] = {vehicle::desktop::tokens::chartFrontTemperature.color(), vehicle::desktop::tokens::chartRearTemperature.color(), vehicle::desktop::tokens::chartEngineTemperature.color()};
                const double tempMinimum = -40, tempMaximum = 180;
                for (int channel = 1; channel <= (engineAvailable ? 3 : 2); ++channel) {
                    QPolygonF thermal;
                    for (const auto& sample : temperatures)
                        if (sample[0] >= left)
                            thermal << QPointF(area.left() + (sample[0] - left) / windowS * area.width(),
                                               area.bottom() - (sample[channel] - tempMinimum) / (tempMaximum - tempMinimum) * area.height());
                    const Qt::PenStyle styles[] = {Qt::DashLine, Qt::DotLine, Qt::DashDotLine};
                    painter.setPen(QPen(colors[channel - 1], 1.5, styles[channel - 1]));
                    painter.save();
                    painter.setClipRect(area);
                    painter.drawPolyline(thermal);
                    painter.restore();
                }
                painter.setPen(vehicle::desktop::tokens::chartSecondaryAxis.color());
                for (int i = 0; i <= 4; ++i)
                    painter.drawText(QRectF(area.right() + 5, area.bottom() - area.height() * i / 4 - lineHeight / 2., labelWidth - 5, lineHeight),
                                     Qt::AlignLeft | Qt::AlignVCenter, QString::number(tempMinimum + (tempMaximum - tempMinimum) * i / 4, 'f', 0));
            }
            painter.setPen(vehicle::desktop::tokens::mutedText.color());
            painter.drawText(labelWidth, height() - 8, QStringLiteral("%1 – %2 s").arg(left, 0, 'f', 1).arg(left + windowS, 0, 'f', 1));
        }
    }
};

namespace {
struct CfdJobPanelSetup {
    bool ready = false;
    QString diagnostic;
    vehicle::desktop::CfdJobClientOptions options;
};

CfdJobPanelSetup resolveCfdJobSetup() {
    CfdJobPanelSetup setup;
    const QString python = qEnvironmentVariable("VEHICLE_CFD_PYTHON");
    const QString service = qEnvironmentVariable("VEHICLE_CFD_SERVICE_DIR");
    QStringList missing;
    if (python.isEmpty() || !QFileInfo(python).isAbsolute() || !QFileInfo(python).isFile())
        missing << QStringLiteral("VEHICLE_CFD_PYTHON");
    if (service.isEmpty() || !QFileInfo(service).isAbsolute() || !QFileInfo(service).isDir())
        missing << QStringLiteral("VEHICLE_CFD_SERVICE_DIR");
    if (!missing.isEmpty()) {
        setup.diagnostic = QStringLiteral("CFD 作业环境未就绪：缺少或无效 %1。不会启动求解器，须配置显式 Python 与本地服务目录。")
                               .arg(missing.join(QStringLiteral("、")));
        return setup;
    }
    setup.options.pythonExecutable = python;
    setup.options.serviceDirectory = service;
    setup.options.requestTimeoutMs = 30000;
    setup.options.stdoutLimitBytes = 1024 * 1024;
    setup.options.stderrLimitBytes = 1024 * 1024;
    setup.ready = true;
    setup.diagnostic = QStringLiteral("环境就绪：请求只读取本地服务的 CLI 报告，不启动求解器。");
    return setup;
}

QString cfdActionText(vehicle::desktop::CfdJobAction action) {
    switch (action) {
    case vehicle::desktop::CfdJobAction::Preflight:
        return QStringLiteral("预检");
    case vehicle::desktop::CfdJobAction::Start:
        return QStringLiteral("启动");
    case vehicle::desktop::CfdJobAction::Status:
        return QStringLiteral("状态");
    case vehicle::desktop::CfdJobAction::Cancel:
        return QStringLiteral("取消");
    case vehicle::desktop::CfdJobAction::Continue:
        return QStringLiteral("继续");
    }
    return {};
}

QString cfdOutcomeText(vehicle::desktop::CfdJobReply::Outcome outcome) {
    using Outcome = vehicle::desktop::CfdJobReply::Outcome;
    switch (outcome) {
    case Outcome::Report:
        return QStringLiteral("报告");
    case Outcome::FailedToStart:
        return QStringLiteral("无法启动");
    case Outcome::ProcessFailure:
        return QStringLiteral("进程失败");
    case Outcome::OutputLimit:
        return QStringLiteral("输出超限");
    case Outcome::Timeout:
        return QStringLiteral("观察超时");
    case Outcome::MalformedProtocol:
        return QStringLiteral("协议错误");
    case Outcome::IdentityMismatch:
        return QStringLiteral("身份不匹配");
    }
    return {};
}
} // namespace

// Presentation-only panel: it starts the explicit Python CLI through CfdJobClient
// and never launches a solver, WSL or cleanup. A Report is an observation.
class CfdJobPanel final : public QWidget {
  public:
    explicit CfdJobPanel(CfdJobPanelSetup setup, QWidget* parent = nullptr)
        : QWidget(parent), setup_(std::move(setup)) {
        setObjectName(QStringLiteral("cfdJobPanel"));
        auto* layout = new QVBoxLayout(this);
        layout->setContentsMargins(8, 8, 8, 8);
        layout->setSpacing(8);
        auto* jobRow = new QHBoxLayout;
        jobPath_ = new QLineEdit;
        jobPath_->setObjectName(QStringLiteral("cfdJobPath"));
        jobPath_->setReadOnly(true);
        jobPath_->setPlaceholderText(QStringLiteral("选择 cfd-job-2 JSON"));
        choose_ = new QPushButton(QStringLiteral("选择作业文件…"));
        choose_->setObjectName(QStringLiteral("cfdJobChoose"));
        jobRow->addWidget(jobPath_, 1);
        jobRow->addWidget(choose_);
        layout->addLayout(jobRow);
        identity_ = new QLabel(QStringLiteral("未选择作业"));
        identity_->setObjectName(QStringLiteral("cfdJobIdentity"));
        identity_->setWordWrap(true);
        layout->addWidget(identity_);
        auto* actionRow = new QHBoxLayout;
        preflight_ = addAction(actionRow, QStringLiteral("预检"), QStringLiteral("cfdJobPreflight"));
        start_ = addAction(actionRow, QStringLiteral("启动"), QStringLiteral("cfdJobStart"));
        statusButton_ = addAction(actionRow, QStringLiteral("状态"), QStringLiteral("cfdJobStatusRequest"));
        cancel_ = addAction(actionRow, QStringLiteral("取消"), QStringLiteral("cfdJobCancel"));
        continue_ = addAction(actionRow, QStringLiteral("继续"), QStringLiteral("cfdJobContinue"));
        layout->addLayout(actionRow);
        statusLabel_ = new QLabel(QStringLiteral("无请求"));
        statusLabel_->setObjectName(QStringLiteral("cfdJobStatus"));
        statusLabel_->setWordWrap(true);
        layout->addWidget(statusLabel_);
        log_ = new QPlainTextEdit;
        log_->setObjectName(QStringLiteral("cfdJobLog"));
        log_->setReadOnly(true);
        log_->setMaximumBlockCount(200);
        layout->addWidget(log_, 1);
        environment_ = new QLabel(setup_.diagnostic);
        environment_->setObjectName(QStringLiteral("cfdJobEnvironment"));
        environment_->setWordWrap(true);
        layout->addWidget(environment_);
        connect(choose_, &QPushButton::clicked, this, [this] {
            const auto path = QFileDialog::getOpenFileName(
                this, QStringLiteral("选择 cfd-job-2 JSON"),
                jobFile_.isEmpty() ? QDir::currentPath() : QFileInfo(jobFile_).absolutePath(),
                QStringLiteral("JSON (*.json)"));
            if (!path.isEmpty()) {
                QString error;
                if (!selectJobFile(path, &error))
                    log_->appendPlainText(QStringLiteral("选择失败：%1").arg(error));
            }
        });
        connect(preflight_, &QPushButton::clicked, this, [this] { request(vehicle::desktop::CfdJobAction::Preflight); });
        connect(start_, &QPushButton::clicked, this, [this] { request(vehicle::desktop::CfdJobAction::Start); });
        connect(statusButton_, &QPushButton::clicked, this, [this] { request(vehicle::desktop::CfdJobAction::Status); });
        connect(cancel_, &QPushButton::clicked, this, [this] { request(vehicle::desktop::CfdJobAction::Cancel); });
        connect(continue_, &QPushButton::clicked, this, [this] { request(vehicle::desktop::CfdJobAction::Continue); });
        if (setup_.ready) {
            try {
                client_ = new vehicle::desktop::CfdJobClient(setup_.options, this);
                connect(client_, &vehicle::desktop::CfdJobClient::requestStarted, this,
                        [this](vehicle::desktop::CfdJobReply reply) { auditStarted(reply); });
                connect(client_, &vehicle::desktop::CfdJobClient::requestSettled, this,
                        [this](vehicle::desktop::CfdJobReply reply) { audit(QStringLiteral("settled"), reply); });
                connect(client_, &vehicle::desktop::CfdJobClient::replyReady, this,
                        [this](vehicle::desktop::CfdJobReply reply) { showReply(reply); });
            } catch (const std::exception& error) {
                setup_.ready = false;
                setup_.diagnostic = QStringLiteral("CFD 作业客户端未就绪：%1").arg(QString::fromUtf8(error.what()));
                environment_->setText(setup_.diagnostic);
            }
        }
        updateActions();
    }
    ~CfdJobPanel() override { closeClient(); }
    bool environmentReady() const { return client_ != nullptr; }
    QString environmentText() const { return environment_->text(); }
    vehicle::desktop::CfdJobClient* client() const { return client_; }
    QString jobPath() const { return jobFile_; }
    quint64 lastRequestId() const { return lastRequestId_; }
    bool selectJobFile(const QString& path, QString* error = nullptr) {
        const auto fail = [error](const QString& message) {
            if (error)
                *error = message;
            return false;
        };
        QFile file(path);
        if (!file.open(QIODevice::ReadOnly))
            return fail(QStringLiteral("无法读取作业文件"));
        QJsonParseError parse{};
        const auto document = QJsonDocument::fromJson(file.readAll(), &parse);
        if (parse.error != QJsonParseError::NoError || !document.isObject())
            return fail(QStringLiteral("作业文件不是 JSON 对象"));
        const auto job = document.object();
        const auto jobId = job.value(QStringLiteral("jobId")).toString();
        const auto runId = job.value(QStringLiteral("runId")).toString();
        const auto generation = job.value(QStringLiteral("generation")).toInteger(-1);
        if (job.value(QStringLiteral("schema")).toString() != QStringLiteral("cfd-job-2") || jobId.isEmpty() ||
            runId.isEmpty() || generation < 0)
            return fail(QStringLiteral("需要 cfd-job-2 且含 jobId/runId/generation"));
        if (client_) {
            QString selectError;
            if (!client_->selectJob(vehicle::desktop::CfdJobSelection{path, jobId, runId, generation}, &selectError))
                return fail(selectError);
        }
        jobFile_ = path;
        jobPath_->setText(path);
        identity_->setText(QStringLiteral("jobId %1 · runId %2 · generation %3").arg(jobId, runId).arg(generation));
        log_->appendPlainText(QStringLiteral("已选择作业：%1").arg(path));
        updateActions();
        return true;
    }
    quint64 request(vehicle::desktop::CfdJobAction action) {
        if (!client_) {
            log_->appendPlainText(QStringLiteral("环境未就绪，拒绝请求：%1").arg(setup_.diagnostic));
            return 0;
        }
        QString error;
        const auto id = client_->request(action, &error);
        lastRequestId_ = id;
        if (id == 0) {
            log_->appendPlainText(QStringLiteral("%1 请求被拒绝：%2").arg(cfdActionText(action), error));
            return 0;
        }
        log_->appendPlainText(QStringLiteral("请求 #%1 %2 已提交").arg(id).arg(cfdActionText(action)));
        return id;
    }
    void closeClient() {
        if (!client_)
            return;
        client_->close();
        QElapsedTimer timer;
        timer.start();
        while (client_->pendingRequests() > 0 && timer.elapsed() < 5000) {
            QEventLoop loop;
            QTimer::singleShot(10, &loop, &QEventLoop::quit);
            loop.exec();
        }
        client_ = nullptr;
    }

  private:
    QPushButton* addAction(QHBoxLayout* row, const QString& text, const QString& name) {
        auto* button = new QPushButton(text);
        button->setObjectName(name);
        button->setEnabled(false);
        row->addWidget(button);
        return button;
    }
    void updateActions() {
        const bool enabled = client_ != nullptr && !jobFile_.isEmpty();
        for (auto* button : {preflight_, start_, statusButton_, cancel_, continue_})
            button->setEnabled(enabled);
    }
    void auditStarted(const vehicle::desktop::CfdJobReply& reply) {
        // Started is an in-flight observation: exit/outcome defaults are not results.
        log_->appendPlainText(QStringLiteral("started #%1 %2 stale=%3 pid=%4 (in flight)")
                                  .arg(reply.requestId)
                                  .arg(cfdActionText(reply.action))
                                  .arg(reply.stale ? QStringLiteral("true") : QStringLiteral("false"))
                                  .arg(reply.processId));
    }
    void audit(const QString& phase, const vehicle::desktop::CfdJobReply& reply) {
        log_->appendPlainText(QStringLiteral("%1 #%2 %3 stale=%4 pid=%5 exit=%6 outcome=%7")
                                  .arg(phase)
                                  .arg(reply.requestId)
                                  .arg(cfdActionText(reply.action))
                                  .arg(reply.stale ? QStringLiteral("true") : QStringLiteral("false"))
                                  .arg(reply.processId)
                                  .arg(reply.exitCode)
                                  .arg(cfdOutcomeText(reply.outcome)));
    }
    void showReply(const vehicle::desktop::CfdJobReply& reply) {
        statusLabel_->setText(QStringLiteral("最新：%1 #%2 · exit %3 · %4")
                                  .arg(cfdActionText(reply.action))
                                  .arg(reply.requestId)
                                  .arg(reply.exitCode)
                                  .arg(cfdOutcomeText(reply.outcome)));
        const auto report = QJsonDocument(reply.report).toJson(QJsonDocument::Compact);
        log_->appendPlainText(QStringLiteral("reply #%1：%2").arg(reply.requestId).arg(QString::fromUtf8(report.left(1200))));
    }
    CfdJobPanelSetup setup_;
    vehicle::desktop::CfdJobClient* client_ = nullptr;
    QString jobFile_;
    quint64 lastRequestId_ = 0;
    QLineEdit* jobPath_ = nullptr;
    QLabel* identity_ = nullptr;
    QLabel* environment_ = nullptr;
    QLabel* statusLabel_ = nullptr;
    QPlainTextEdit* log_ = nullptr;
    QPushButton *choose_ = nullptr, *preflight_ = nullptr, *start_ = nullptr, *statusButton_ = nullptr, *cancel_ = nullptr,
                *continue_ = nullptr;
};

class MainWindow : public QMainWindow {
    static constexpr int configPage = 0, viewPage = 1, resultPage = 2, evidencePage = 3;

  public:
    explicit MainWindow(bool classic = false, bool failCardSource = false) {
        setWindowTitle(QStringLiteral("数字汽车 / VEHICLE LAB · 未校准研究原型"));
        setMinimumSize(1200, 760);
        resize(1496, 999);
        auto* root = new QWidget;
        setCentralWidget(root);
        auto* layout = new QVBoxLayout(root);
        layout->setContentsMargins(16, 12, 16, 8);
        layout->setSpacing(10);
        auto* header = new QWidget;
        header->setObjectName("workspaceHeader");
        auto* brand = new QHBoxLayout(header);
        brand->setContentsMargins(16, 12, 16, 12);
        brand->setSpacing(8);
        auto* identity = new QVBoxLayout;
        identity->setSpacing(3);
        auto* title = new QLabel(QStringLiteral("数字汽车  /  VEHICLE LAB"));
        title->setObjectName("brand");
        identity->addWidget(title);
        auto* subtitle = new QLabel(QStringLiteral("原型设计工作台 · PROTOTYPE WORKSPACE"));
        subtitle->setObjectName("brandCaption");
        identity->addWidget(subtitle);
        brand->addLayout(identity);
        brand->addStretch();
        auto* modelStudio = new QPushButton(QStringLiteral("造型与发动机"));
        modelStudio->setObjectName("openModelStudio");
        modelStudio->setToolTip(QStringLiteral("查看原创流线车身、开启机盖及四缸教学结构；不修改当前实验。"));
        brand->addWidget(modelStudio);
        connect(modelStudio, &QPushButton::clicked, this, [this] {
            if (!modelStudio_)
                modelStudio_ = createModelStudio(this);
            modelStudio_->show();
            modelStudio_->raise();
            modelStudio_->activateWindow();
        });
        auto* prototypeDesign = new QPushButton(QStringLiteral("原型设计"));
        prototypeDesign->setObjectName("openPrototypeDesign");
        prototypeDesign->setToolTip(QStringLiteral(
            "编辑组件位置并比较已提交快照；编辑生成新定义，不修改当前运行配置。"));
        brand->addWidget(prototypeDesign);
        connect(prototypeDesign, &QPushButton::clicked, this, [this] {
            if (!prototypeDesktop_) {
                prototypeDesktop_ = new vehicle::desktop::PrototypeDesktopWindow(this);
                prototypeDesktop_->setWindowFlag(Qt::Window);
            }
            prototypeDesktop_->editor()->setSolverRunning(
                session_ && !session_->stable());
            prototypeDesktop_->show();
            prototypeDesktop_->raise();
            prototypeDesktop_->activateWindow();
        });
        overviewButton_ = new QPushButton(QStringLiteral("实验概览"));
        overviewButton_->setObjectName("toggleCardPanel");
        overviewButton_->setToolTip(QStringLiteral("打开工作台概览；配置、视图、结果与证据在工作区导航中。"));
        brand->addWidget(overviewButton_);
        panelToggle_ = new QPushButton(QStringLiteral("工作区"));
        panelToggle_->setObjectName("toggleSidePanel");
        panelToggle_->setCheckable(true);
        panelToggle_->setChecked(true);
        panelToggle_->setToolTip(QStringLiteral("折叠 / 恢复工作区；保留宽度、草稿与冻结实验。也可拖动分隔条调整宽度。"));
        brand->addWidget(panelToggle_);
        auto* validation = new QLabel(QStringLiteral("研究原型 · 未验证 / UNVALIDATED"));
        validation->setObjectName("validationBadge");
        brand->addWidget(validation);
        layout->addWidget(header);
        auto* modelNotice = new QWidget;
        modelNotice->setObjectName("modelNotice");
        auto* summaryRow = new QHBoxLayout(modelNotice);
        summaryRow->setContentsMargins(8, 4, 8, 4);
        auto* summary = new QLabel(QStringLiteral("未验证 / 非 CFD · 整车下压力 / Cp / 实车数据：缺失"));
        summary->setObjectName("validationSummary");
        summary->setWordWrap(true);
        summaryRow->addWidget(summary, 1);
        auto* details = new QPushButton(QStringLiteral("详情"));
        details->setObjectName("validationDetails");
        details->setToolTip(QStringLiteral("展开完整模型假设、限制与当前冻结配置；不改变实验。"));
        summaryRow->addWidget(details);
        layout->addWidget(modelNotice);
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        auto* warning = new QLabel(QStringLiteral("默认中性演示车身 / 非厂家 CAD；内部原创外形仅限非商业。燃油扩展为假设四驱8挡固定扭矩分配（非任何厂家控制器标定）。全部物理参数 assumed、未校准。气流不是 CFD；热源非燃油模型。基线参数未接入动力学。"));
#else
        auto* warning = new QLabel(QStringLiteral("仅中性演示车身 / 非厂家 CAD。燃油扩展为假设四驱8挡固定扭矩分配（非任何厂家控制器标定）。全部物理参数 assumed、未校准。气流不是 CFD；热源非燃油模型。基线参数未接入动力学。"));
#endif
        warning->setWordWrap(true);
        warning_ = warning;
        demoWarning_ = warning->text();
        warning->setObjectName("warning");
        warning->setTextInteractionFlags(Qt::TextSelectableByMouse);

        frozen_ = new QLabel;
        frozen_->setWordWrap(true);
        frozen_->setObjectName("frozen");

        notice_ = new QLabel;
        notice_->setWordWrap(true);
        notice_->setObjectName("notice");
        notice_->setTextInteractionFlags(Qt::TextSelectableByMouse);
        notice_->hide();
        layout->addWidget(notice_);

        auto* body = new QSplitter(Qt::Horizontal);
        body->setObjectName("mainContent");
        bodySplitter_ = body;
        body->setChildrenCollapsible(false);
        body->setHandleWidth(8);
        layout->addWidget(body, 1);
        auto* leftPanel = new QWidget;
        auto* left = new QVBoxLayout(leftPanel);
        left->setContentsMargins(4, 2, 8, 2);
        left->setSpacing(12);
        auto* scroll = new QScrollArea;
        scroll->setFrameShape(QFrame::NoFrame);
        scroll->setWidgetResizable(true);
        scroll->setWidget(leftPanel);
        sidePanel_ = new QTabWidget;
        sidePanel_->setObjectName("workbenchPages");
        sidePanel_->setMinimumWidth(320);
        sidePanel_->setMaximumWidth(420);
        sidePanel_->addTab(scroll, QStringLiteral("配置"));
        const auto workspacePage = [this](const QString& title) {
            auto* page = new QWidget;
            auto* contents = new QVBoxLayout(page);
            contents->setContentsMargins(4, 2, 8, 2);
            contents->setSpacing(12);
            auto* area = new QScrollArea;
            area->setFrameShape(QFrame::NoFrame);
            area->setWidgetResizable(true);
            area->setWidget(page);
            sidePanel_->addTab(area, title);
            return contents;
        };
        auto* view = workspacePage(QStringLiteral("视图"));
        auto* results = workspacePage(QStringLiteral("结果"));
        auto* dataPanel = new QWidget;
        auto* data = new QVBoxLayout(dataPanel);
        data->setContentsMargins(4, 2, 8, 2);
        auto* dataScroll = new QScrollArea;
        dataScroll->setFrameShape(QFrame::NoFrame);
        dataScroll->setWidgetResizable(true);
        dataScroll->setWidget(dataPanel);
        sidePanel_->addTab(dataScroll, QStringLiteral("证据"));
        sidePanelHost_ = new QWidget;
        sidePanelHost_->setObjectName("sidePanelHost");
        sidePanelHost_->setMinimumWidth(320);
        sidePanelHost_->setMaximumWidth(420);
        auto* panelLayout = new QVBoxLayout(sidePanelHost_);
        panelLayout->setContentsMargins(0, 0, 0, 0);
        panelLayout->setSpacing(0);
        panelNavigation_ = new QTabBar;
        panelNavigation_->setObjectName("workbenchNavigation");
        panelNavigation_->setAccessibleName(QStringLiteral("工作台功能导航"));
        panelNavigation_->setExpanding(true);
        panelNavigation_->setDrawBase(false);
        for (const auto& title : {QStringLiteral("概览"), QStringLiteral("配置"), QStringLiteral("视图"), QStringLiteral("结果"), QStringLiteral("证据")})
            panelNavigation_->addTab(title);
        for (int page = 1; page <= 4; ++page)
            panelNavigation_->setTabToolTip(page, QStringLiteral("%1 · Ctrl+%2").arg(panelNavigation_->tabText(page)).arg(page));
        panelLayout->addWidget(panelNavigation_);
        sidePanel_->tabBar()->hide();
        panelStack_ = new QStackedLayout;
        panelLayout->addLayout(panelStack_, 1);
        panelStack_->setContentsMargins(0, 0, 0, 0);
        panelStack_->addWidget(sidePanel_);
        body->addWidget(sidePanelHost_);
        connect(overviewButton_, &QPushButton::clicked, this, [this] {
            showOverview(true);
        });
        connect(panelNavigation_, &QTabBar::currentChanged, this, [this](int page) {
            if (page > 0)
                sidePanel_->setCurrentIndex(page - 1);
            showOverview(page == 0);
        });
        connect(sidePanel_, &QTabWidget::currentChanged, this, [this](int page) {
            if (panelStack_->currentWidget() == sidePanel_) {
                const QSignalBlocker blocker(panelNavigation_);
                panelNavigation_->setCurrentIndex(page + 1);
            }
        });
        connect(panelToggle_, &QPushButton::toggled, this, [this](bool visible) {
            if (!visible && sidePanelHost_->isVisible())
                sidebarWidth_ = sidePanelHost_->width();
            sidePanelHost_->setVisible(visible);
            if (visible)
                fitSidebar(true);
            panelToggle_->setAccessibleName(visible ? QStringLiteral("折叠工作区") : QStringLiteral("恢复工作区"));
        });
        connect(body, &QSplitter::splitterMoved, this, [this] {
            fitSidebar(false);
            if (sidePanelHost_->isVisible())
                sidebarWidth_ = sidePanelHost_->width();
        });
        connect(details, &QPushButton::clicked, this, [this, dataScroll] {
            showOverview(false);
            panelToggle_->setChecked(true);
            sidePanel_->setCurrentIndex(evidencePage);
            dataScroll->ensureWidgetVisible(warning_);
            warning_->setFocus();
        });
        data->addWidget(warning);
        data->addWidget(frozen_);
        capabilities_ = new QLabel;
        capabilities_->setObjectName("capabilitySummary");
        capabilities_->setTextFormat(Qt::PlainText);
        capabilities_->setWordWrap(true);
        capabilities_->setTextInteractionFlags(Qt::TextSelectableByMouse);
        capabilities_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        data->addWidget(capabilities_);
        sceneDetails_ = new QLabel;
        sceneDetails_->setObjectName("sceneDisplayDetails");
        sceneDetails_->setTextFormat(Qt::PlainText);
        sceneDetails_->setWordWrap(true);
        sceneDetails_->setTextInteractionFlags(Qt::TextSelectableByMouse);
        sceneDetails_->hide();
        data->addWidget(sceneDetails_);
        thermalScale_ = new QLabel;
        thermalScale_->setObjectName("thermalTeachingScale");
        thermalScale_->hide();
        data->addWidget(thermalScale_);
        auto* drivaerReference = new QPushButton(QStringLiteral("DrivAer 实测基准 · 独立查看"));
        drivaerReference->setObjectName("drivaerReference");
        drivaerReference->setToolTip(QStringLiteral("EVD-032：非商业 DrivAer 载荷/二维平均尾流，不改变当前车辆参数或求解。"));
        data->addWidget(drivaerReference);
        connect(drivaerReference, &QPushButton::clicked, this, [this] {
            const QDir review(QDir::current().filePath("external-cfd/drivaer/review"));
            const auto index = review.filePath("index.html");
            if (!QFileInfo::exists(index) || !QFileInfo::exists(review.filePath("COMPLETE"))) {
                notice_->setText(QStringLiteral("DrivAer 本地资料未就绪：请按 tools/cfd/drive-integration.md 完成 EVD-032 接入；当前会话保持。"));
                return;
            }
            if (!QDesktopServices::openUrl(QUrl::fromLocalFile(index))) {
                notice_->setText(QStringLiteral("无法打开 DrivAer 本地基准页面；当前会话保持。"));
                return;
            }
            notice_->setText(QStringLiteral("已打开独立 DrivAer 基准：measured 来源 / unvalidated / CC BY-NC；不参与当前车辆求解。"));
        });
        auto* cfdJobOpen = new QPushButton(QStringLiteral("CFD 作业（本地服务）…"));
        cfdJobOpen->setObjectName("cfdJobOpen");
        cfdJobOpen->setToolTip(QStringLiteral("只启动显式 Python CLI 的本地服务请求；不启动求解器，不替代科学验证。"));
        data->addWidget(cfdJobOpen);
        connect(cfdJobOpen, &QPushButton::clicked, this, [this] { showCfdJobPanel(); });
        draftStatus_ = new QLabel;
        draftStatus_->setObjectName("draftStatus");
        draftStatus_->setWordWrap(true);
        draftStatus_->setTextFormat(Qt::PlainText);
        left->addWidget(draftStatus_);
        discardDraft_ = new QPushButton(QStringLiteral("撤销草稿 · 恢复已应用值"));
        discardDraft_->setObjectName("discardDraft");
        left->addWidget(discardDraft_);
        connect(discardDraft_, &QPushButton::clicked, this, [this] {
            if (!session_ || session_->isDynamic() || !session_->stable() || session_->snapshot().status != RunStatus::Ready)
                return;
            draft_.restore();
            updateModelControls();
            updateDraftStatus();
        });
        auto* group = new QGroupBox(QStringLiteral("新实验配置 · SI 单位"));
        auto* groupLayout = new QVBoxLayout(group);
        parameterSearch_ = new QLineEdit;
        parameterSearch_->setObjectName("parameterSearch");
        parameterSearch_->setAccessibleName(QStringLiteral("按参数名称或单位筛选"));
        parameterSearch_->setPlaceholderText(QStringLiteral("搜索参数 / 单位 · Ctrl+F"));
        parameterSearch_->setClearButtonEnabled(true);
        groupLayout->addWidget(parameterSearch_);
        auto* searchSummary = new QLabel;
        searchSummary->setObjectName("parameterSearchSummary");
        searchSummary->setWordWrap(true);
        groupLayout->addWidget(searchSummary);
        auto* parameterTabs = new QTabWidget;
        groupLayout->addWidget(parameterTabs);
        const auto parameterPage = [parameterTabs](const QString& name) {
            auto* page = new QWidget;
            auto* pageLayout = new QFormLayout(page);
            pageLayout->setRowWrapPolicy(QFormLayout::WrapAllRows);
            pageLayout->setFieldGrowthPolicy(QFormLayout::AllNonFixedFieldsGrow);
            pageLayout->setVerticalSpacing(12);
            parameterTabs->addTab(page, name);
            return pageLayout;
        };
        auto* form = parameterPage(QStringLiteral("实验"));
        auto* environment = parameterPage(QStringLiteral("环境"));
        auto* thermalForm = parameterPage(QStringLiteral("热 / 载荷"));
        powertrain_ = new QComboBox;
        powertrain_->addItems({QStringLiteral("电动 · 假设扭矩/功率"), QStringLiteral("燃油 · 假设直六/增压")});
        powertrain_->setItemData(0, QStringLiteral("电动 · 假设恒扭矩/恒功率"), Qt::ToolTipRole);
        powertrain_->setItemData(1, QStringLiteral("燃油 · 假设直六/增压响应"), Qt::ToolTipRole);
        powertrain_->setCurrentIndex(1);
        model_ = new QComboBox;
        model_->addItems({QStringLiteral("扩展：滑移 / 热反馈 / 换挡"), QStringLiteral("旧版：固定挡 / 无热状态")});
        road_ = new QComboBox;
        road_->addItems({QStringLiteral("干燥"), QStringLiteral("湿润"), QStringLiteral("积雪"), QStringLiteral("结冰")});
        scenario_ = new QComboBox;
        scenario_->addItems({QStringLiteral("直线加速"), QStringLiteral("滑行"), QStringLiteral("制动"),
                             QStringLiteral("恒定半径转弯"), QStringLiteral("侧风")});
        mass_ = spin(300, 5000, 1600, 50, " kg");
        throttle_ = spin(0, 1, 0.65, 0.05, "");
        brake_ = spin(0, 1, 0, 0.05, "");
        wind_ = spin(-30, 30, 0, 1, " m/s");
        grade_ = spin(-30, 30, 0, 1, " %");
        grade_->setToolTip(QStringLiteral("assumed 恒坡 rise/run，正值上坡，支持 ±30%。非零坡只支持直线，无转向/侧风/AeroMap；dynamic 不支持。只在 Ready 编辑；暂停后先点重置回 Ready，再修改坡度并应用配置/运行。"));
        initial_ = spin(0, 60, 0, 1, " m/s");
        steer_ = spin(-45, 45, 0, 1, " °");
        crosswind_ = spin(-40, 40, 0, 1, " m/s");
        payload_ = spin(0, 800, 0, 25, " kg");
        ambient_ = spin(-30, 45, 20, 1, " °C");
        altitude_ = spin(0, 4000, 0, 100, " m");
        pressure_ = spin(150, 350, 240, 10, " kPa");
        accessory_ = spin(0, 8000, 1000, 500, " W");
        engineInitial_ = spin(-20, 140, 40, 5, " °C");
        tireInitial_ = spin(-20, 120, 20, 5, " °C");
        form->addRow(QStringLiteral("求解模型"), model_);
        form->addRow(QStringLiteral("动力类型"), powertrain_);
        form->addRow(QStringLiteral("场景预设"), scenario_);
        form->addRow(QStringLiteral("质量"), mass_);
        form->addRow(QStringLiteral("油门 [0,1]"), throttle_);
        form->addRow(QStringLiteral("制动 [0,1]"), brake_);
        environment->addRow(QStringLiteral("顺风 +t（沿道路）"), wind_);
        environment->addRow(QStringLiteral("恒坡（上坡为正）"), grade_);
        form->addRow(QStringLiteral("初速"), initial_);
        form->addRow(QStringLiteral("前轮转角（左正，非方向盘角）"), steer_);
        // Qt's wrapped size hint rounds one pixel short for this two-line
        // CJK label on the reference font. Reserve both full glyph boxes.
        form->labelForField(steer_)->setMinimumHeight(steer_->fontMetrics().height() * 2 + 4);
        environment->addRow(QStringLiteral("侧风 +Y"), crosswind_);
        environment->addRow(QStringLiteral("路面附着"), road_);
        thermalForm->addRow(QStringLiteral("载荷"), payload_);
        environment->addRow(QStringLiteral("环境 / 路温"), ambient_);
        environment->addRow(QStringLiteral("海拔"), altitude_);
        environment->addRow(QStringLiteral("胎压（固定）"), pressure_);
        thermalForm->addRow(QStringLiteral("附件轴功率"), accessory_);
        thermalForm->addRow(QStringLiteral("引擎初温"), engineInitial_);
        thermalForm->addRow(QStringLiteral("轮胎初温"), tireInitial_);
        for (auto* fields : {form, environment, thermalForm})
            vehicle::desktop::describeForm(*fields);
        for (auto* combo : {model_, powertrain_, scenario_, road_}) {
            draft_.watch(combo);
            connect(combo, &QComboBox::currentIndexChanged, this, [this] { updateDraftStatus(); });
        }
        for (auto* number : {mass_, throttle_, brake_, wind_, grade_, initial_, steer_, crosswind_, payload_,
                             ambient_, altitude_, pressure_, accessory_, engineInitial_, tireInitial_}) {
            draft_.watch(number);
            connect(number, &QDoubleSpinBox::valueChanged, this, [this] { updateDraftStatus(); });
        }
        connect(parameterSearch_, &QLineEdit::textChanged, this,
                [parameterTabs, form, environment, thermalForm, searchSummary](const QString& query) {
                    const int counts[] = {vehicle::desktop::filterForm(*form, query),
                                          vehicle::desktop::filterForm(*environment, query),
                                          vehicle::desktop::filterForm(*thermalForm, query)};
                    const QStringList names{QStringLiteral("实验"), QStringLiteral("环境"), QStringLiteral("热 / 载荷")};
                    for (int i = 0; i < 3; ++i)
                        parameterTabs->setTabText(i, query.trimmed().isEmpty() ? names[i] : names[i] + QStringLiteral(" (%1)").arg(counts[i]));
                    const int total = counts[0] + counts[1] + counts[2];
                    searchSummary->setText(query.trimmed().isEmpty() ? QString{} : total == 0 ? QStringLiteral("没有匹配参数。清空搜索可恢复全部；值未改变。")
                                                                                              : QStringLiteral("匹配 %1 项；仅筛选显示，灰色项由模型限制。参数值未改变。").arg(total));
                    searchSummary->setVisible(!query.trimmed().isEmpty());
                    if (total && !counts[parameterTabs->currentIndex()]) {
                        for (int i = 0; i < 3; ++i)
                            if (counts[i]) {
                                parameterTabs->setCurrentIndex(i);
                                break;
                            }
                    }
                });
        searchSummary->hide();
        bodyGroup_ = group;
        left->addWidget(group);
        auto* start = startButton_ = new QPushButton(QStringLiteral("运行 / 继续"));
        auto* pause = pauseButton_ = new QPushButton(QStringLiteral("暂停"));
        auto* step = stepButton_ = new QPushButton(QStringLiteral("单步 1 ms"));
        auto* reset = resetButton_ = new QPushButton(QStringLiteral("应用 / 重置"));
        auto* save = saveButton_ = new QPushButton(QStringLiteral("导出 CSV"));
        start->setObjectName("primaryAction");
        for (auto* button : {start, pause, step, reset, save}) {
            button->setMinimumHeight(button->fontMetrics().height() + 20);
        }
        auto* actions = new vehicle::desktop::ActionBar({start, pause, step, reset, save});
        actions->setObjectName("experimentActions");
        layout->addWidget(actions);
        auto* transfer = new QGroupBox(QStringLiteral("比较与报告"));
        auto* transferLayout = new QVBoxLayout(transfer);
        comparisonContext_ = new QLabel;
        comparisonContext_->setWordWrap(true);
        comparisonContext_->setTextFormat(Qt::PlainText);
        comparisonContext_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        transferLayout->addWidget(comparisonContext_);
        results->addWidget(transfer);
        auto* report = new QPushButton(QStringLiteral("已导出记录 → HTML 报告…"));
        report->setToolTip(QStringLiteral("读取本地 legacy / extended 清单与 CSV；不执行重算或科学验证，不改变当前实验。"));
        transferLayout->addWidget(report);
        auto* compare = compareButton_ = new QPushButton(QStringLiteral("双车对比 · 当前冻结配置…"));
        compare->setObjectName("openPairedComparison");
        compare->setToolTip(QStringLiteral("从已应用的冻结配置新建独立 A/B 实验；原实验继续保持。仅手动假设 CdA 可不同。"));
        transferLayout->addWidget(compare);
        connect(compare, &QPushButton::clicked, this, [this] { guarded([this] { openPaired(); }); });
        connect(report, &QPushButton::clicked, this, [this] {
            const auto a = QFileDialog::getOpenFileName(this, QStringLiteral("选择已导出的实验 A（必选；manifest 1/2）"), {}, QStringLiteral("Experiment manifest (*.manifest.json);;JSON (*.json)"));
            if (a.isEmpty())
                return;
            const auto b = QFileDialog::getOpenFileName(this, QStringLiteral("选择实验 B（可选；取消则生成单实验报告）"), {}, QStringLiteral("Experiment manifest (*.manifest.json);;JSON (*.json)"));
            const auto output = QFileDialog::getSaveFileName(this, QStringLiteral("保存新离线报告（已有文件不可覆盖）"), QStringLiteral("experiment-report.html"), QStringLiteral("HTML (*.html)"));
            if (output.isEmpty())
                return;
            try {
                vehicle::app::ExperimentReportRequest request;
                request.manifestA = std::filesystem::path(a.toStdWString());
                if (!b.isEmpty())
                    request.manifestB = std::filesystem::path(b.toStdWString());
                request.outputHtml = std::filesystem::path(output.toStdWString());
                vehicle::app::writeExperimentReport(request);
                QMessageBox::information(this, QStringLiteral("离线报告已保存"), QStringLiteral("已生成记录查看报告（仅支持 legacy / extended）。\n仅核查记录完整性与显示，未执行重算，未执行科学验证。\n当前实验保持原有运行状态。"));
            } catch (const std::exception& error) {
                QMessageBox::warning(this, QStringLiteral("离线报告失败"), QStringLiteral("未生成新的完整报告；已有文件保持原样。\n原因：%1").arg(QString::fromUtf8(error.what())));
            }
        });
        auto* import = new QPushButton(QStringLiteral("打开合成动态 JSON…"));
        auto* demo = new QPushButton(QStringLiteral("返回演示 · 保留控件配置"));
        left->addWidget(import);
        left->addWidget(demo);
        connect(import, &QPushButton::clicked, this, [this] {
            const auto path = QFileDialog::getOpenFileName(this, QStringLiteral("显式选择合成动态配置"),
                                                           {}, "JSON (*.json);;All files (*)");
            if (!path.isEmpty())
                loadDynamic(path);
        });
        connect(demo, &QPushButton::clicked, this, [this] {
            guarded([this] {
                if (!session_->stable())
                    throw std::runtime_error("Return to demo rejected: running/queued/in-flight commands");
                resetSession(true);
            });
        });
        auto* ledger = new QPushButton(QStringLiteral("数据来源账本"));
        data->addWidget(ledger);
        auto* copyLedger = new QPushButton(QStringLiteral("复制当前冻结配置与来源"));
        copyLedger->setObjectName("copyFrozenLedger");
        copyLedger->setToolTip(QStringLiteral("复制当前会话的来源、单位、假设与配置；不使用未应用草稿，不上传数据。动态配置包含本地原件路径。"));
        data->addWidget(copyLedger);
        connect(copyLedger, &QPushButton::clicked, this, [this] {
            QApplication::clipboard()->setText(provenanceLedger());
            notice_->setText(QStringLiteral("已复制冻结配置与来源到本机剪贴板；未上传数据，科学状态仍未验证。"));
            notice_->show();
        });
        connect(ledger, &QPushButton::clicked, this, [this] {
            QDialog dialog(this);
            dialog.setWindowTitle(QStringLiteral("数据来源账本 · 当前冻结配置 · unvalidated"));
            auto* contents = new QVBoxLayout(&dialog);
            auto* text = new QTextEdit(&dialog);
            text->setReadOnly(true);
            text->setPlainText(provenanceLedger());
            contents->addWidget(text);
            dialog.resize(850, 650);
            dialog.exec();
        });
        auto* views = new QVBoxLayout;
        auto* viewModes = new QVBoxLayout;
        auto* viewToggles = new QVBoxLayout;
        views->addLayout(viewModes);
        views->addLayout(viewToggles);
        bodyProfile_ = new QComboBox;
        bodyProfile_->addItems({QStringLiteral("COUPE · 独立后肩"), QStringLiteral("FASTBACK · 连续快背"), QStringLiteral("TRACK · 宽肩 / 分流片")});
        bodyProfile_->setCurrentIndex(1);
        bodyProfile_->setToolTip(QStringLiteral("原创 assumed 显示外壳；共用内部组件，不改变动力总成、质量、气动系数或冻结实验"));
        viewModes->addWidget(bodyProfile_);
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        auto* bodyLabel = new QLabel(QStringLiteral("车身："));
        bodyStyle_ = new QComboBox;
        bodyStyle_->addItems({QStringLiteral("原创概念外壳（默认）"), QStringLiteral("内部原创外形（非商业）")});
        viewModes->addWidget(bodyLabel);
        viewModes->addWidget(bodyStyle_);
#else
        viewModes->addWidget(new QLabel(QStringLiteral("车身：原创概念外壳")));
#endif
        sceneMode_ = new QComboBox;
        sceneMode_->addItems({QStringLiteral("道路视图"), QStringLiteral("参数化风洞 · 非 CFD")});
        sceneMode_->setToolTip(QStringLiteral("仅切换展示；车速与风速来自同一冻结实验和接受快照。来流变更使用环境页风速，再应用配置/重置。"));
        viewModes->addWidget(sceneMode_);
        auto* tunnelControls = new QPushButton(QStringLiteral("风洞工况与实测数据…"));
        viewModes->addWidget(tunnelControls);
        connect(tunnelControls, &QPushButton::clicked, this, [this] { showTunnelControls(); });
        flowDensity_ = new QComboBox;
        flowDensity_->addItems({QStringLiteral("风洞气流：疏"), QStringLiteral("风洞气流：中"), QStringLiteral("风洞气流：密")});
        flowDensity_->setToolTip(QStringLiteral("仅显示密度，不改变动力学气动力或 CFD 网格"));
        viewToggles->addWidget(flowDensity_);
        auto* air = new QCheckBox(QStringLiteral("风洞气流"));
        air->setToolTip(QStringLiteral("显示确定性的风洞烟流 / 道路示意流线；非 CFD，不生成压力或下压力。"));
        auto* forceAnnotations = new QCheckBox(QStringLiteral("受力标注"));
        forceAnnotations->setToolTip(QStringLiteral("叠加接受快照的力箭头与数值。小视口自动收起标注，完整读数始终在数据侧栏。"));
        viewToggles->addWidget(forceAnnotations);
        auto* smokeOnly = new QCheckBox(QStringLiteral("仅烟雾"));
        smokeOnly->setObjectName("smokeOnly");
        smokeOnly->setToolTip(QStringLiteral("切换到风洞，隐藏车体、网格、热图和压力覆盖；保留原避碰几何与压力数据。仅改变显示，不是 CFD。"));
        viewToggles->addWidget(smokeOnly);
        auto* thermal = new QCheckBox(QStringLiteral("热图"));
        auto* structure = new QCheckBox(QStringLiteral("结构透视"));
        structureToggle_ = structure;
        auto* inspector = new QCheckBox(QStringLiteral("内部观察窗"));
        viewToggles->addWidget(inspector);
        air->setChecked(true);
        thermal->setChecked(true);
        for (auto* checkbox : {air, thermal, structure})
            viewToggles->addWidget(checkbox);
        detail_ = new QLabel;
        detail_->setWordWrap(true);
        detail_->setObjectName("detail");
        results->addWidget(detail_);
        left->addStretch();
        auto* rightPanel = new QWidget;
        auto* right = new QVBoxLayout(rightPanel);
        right->setContentsMargins(0, 0, 0, 0);
        right->setSpacing(6);
        rightPanel->setMinimumWidth(320);
        body->addWidget(rightPanel);
        body->setStretchFactor(0, 0);
        body->setStretchFactor(1, 1);
        body->setSizes({360, 1080});
        auto* cards = new QVBoxLayout;
        speed_ = new QLabel;
        time_ = new QLabel;
        distance_ = new QLabel;
        const QStringList cardTitles{QStringLiteral("车速 / SPEED"), QStringLiteral("物理时间 / TIME"), QStringLiteral("纵向位置 / POSITION")};
        int cardIndex = 0;
        for (auto* value : {speed_, time_, distance_}) {
            auto* card = new QGroupBox(cardTitles[cardIndex++]);
            auto* cardLayout = new QVBoxLayout(card);
            value->setObjectName("metricValue");
            cardLayout->addWidget(value);
            cards->addWidget(card, 1);
        }
        results->insertLayout(0, cards);
        auto* displayGroup = new QGroupBox(QStringLiteral("显示 · 不改变求解"));
        displayGroup->setLayout(views);
        view->addWidget(displayGroup);
        auto* inspectionGroup = new QGroupBox(QStringLiteral("三维检查 · 显示专用"));
        inspectionGroup->setToolTip(QStringLiteral("分解、剖切、热点、测距、功率流与环绕仅改变显示；不写入冻结配置、记录或物理状态。"));
        auto* inspection = new QVBoxLayout(inspectionGroup);
        inspection->setSpacing(8);
        const auto inspectionHeading = [inspection](const QString& title) {
            auto* label = new QLabel(title);
            label->setObjectName("inspectionHeading");
            inspection->addWidget(label);
        };
        inspectionHeading(QStringLiteral("几何检查"));
        auto* explodeRow = new QHBoxLayout;
        explodedToggle_ = new QCheckBox(QStringLiteral("分解视图"));
        explodedToggle_->setObjectName("explodedView");
        explodedToggle_->setToolTip(QStringLiteral("把车身、座舱和车轮分开显示，并显示内部结构示意；不改变车辆几何或求解。"));
        explodeSlider_ = new QSlider(Qt::Horizontal);
        explodeSlider_->setObjectName("explodeSlider");
        explodeSlider_->setRange(0, 100);
        explodeSlider_->setValue(65);
        explodeSlider_->setEnabled(false);
        explodeSlider_->setAccessibleName(QStringLiteral("分解距离百分比"));
        inspection->addWidget(explodedToggle_);
        explodeRow->addWidget(explodeSlider_, 1);
        auto* explodeValue = new QLabel(QStringLiteral("65%"));
        explodeValue->setObjectName("inspectionValue");
        explodeValue->setMinimumWidth(explodeValue->fontMetrics().horizontalAdvance(QStringLiteral("100%")) + 8);
        explodeValue->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
        connect(explodeSlider_, &QSlider::valueChanged, explodeValue,
                [explodeValue](int value) { explodeValue->setText(QString::number(value) + QStringLiteral("%")); });
        inspection->addLayout(explodeRow);
        inspection->addWidget(explodeValue);
        auto* sectionRow = new QHBoxLayout;
        sectionToggle_ = new QCheckBox(QStringLiteral("剖切面"));
        sectionToggle_->setObjectName("sectionPlane");
        sectionToggle_->setToolTip(QStringLiteral("沿车体 X/Y/Z 轴裁剪显示；开启时建议配合结构透视。"));
        sectionAxisCombo_ = new QComboBox;
        sectionAxisCombo_->setObjectName("sectionAxis");
        sectionAxisCombo_->setAccessibleName(QStringLiteral("剖切轴，车体坐标"));
        sectionAxisCombo_->addItems({QStringLiteral("X 前后"), QStringLiteral("Y 左右"), QStringLiteral("Z 上下")});
        sectionAxisCombo_->setEnabled(false);
        sectionOffset_ = spin(-3, 3, .6, .1, " m");
        sectionOffset_->setObjectName("sectionOffset");
        sectionOffset_->setAccessibleName(QStringLiteral("剖切位置，米"));
        sectionOffset_->setDecimals(2);
        sectionOffset_->setEnabled(false);
        sectionOffset_->setToolTip(QStringLiteral("剖切位置，单位 m；默认保留坐标 ≤ 该值的一侧，翻转后保留 ≥ 侧。仅影响显示。"));
        sectionFlipToggle_ = new QCheckBox(QStringLiteral("翻转"));
        sectionFlipToggle_->setObjectName("sectionRetainPositive");
        sectionFlipToggle_->setEnabled(false);
        sectionFlipToggle_->setToolTip(QStringLiteral("翻转保留侧；只改变显示裁剪方向。"));
        sectionRow->addWidget(sectionToggle_);
        sectionRow->addWidget(sectionAxisCombo_, 1);
        inspection->addLayout(sectionRow);
        auto* sectionDetailRow = new QHBoxLayout;
        auto* sectionPositionLabel = new QLabel(QStringLiteral("位置"));
        sectionPositionLabel->setBuddy(sectionOffset_);
        sectionDetailRow->addWidget(sectionPositionLabel);
        sectionDetailRow->addWidget(sectionOffset_);
        sectionDetailRow->addWidget(sectionFlipToggle_);
        sectionDetailRow->addStretch();
        inspection->addLayout(sectionDetailRow);
        inspectionHeading(QStringLiteral("部件与测量 · 显示坐标"));
        auto* inspectActions = new QHBoxLayout;
        partHotspotsToggle_ = new QCheckBox(QStringLiteral("部件热点"));
        partHotspotsToggle_->setObjectName("partHotspots");
        partHotspotsToggle_->setToolTip(QStringLiteral("在车体上显示六个显示部件锚点；点击查看非物理说明。"));
        measureToggle_ = new QCheckBox(QStringLiteral("两点测量"));
        measureToggle_->setObjectName("measureMode");
        measureToggle_->setToolTip(QStringLiteral("点击车体表面或热点取两点；显示局部坐标下距离，非工程测量。"));
        clearMeasureButton_ = new QPushButton(QStringLiteral("清除测量"));
        clearMeasureButton_->setObjectName("clearMeasurement");
        inspectActions->addWidget(partHotspotsToggle_);
        inspectActions->addWidget(measureToggle_);
        inspectActions->addStretch();
        inspection->addLayout(inspectActions);
        inspection->addWidget(clearMeasureButton_);
        inspectionHeading(QStringLiteral("演示与截图"));
        auto* displayActions = new QHBoxLayout;
        powerFlowToggle_ = new QCheckBox(QStringLiteral("功率流"));
        powerFlowToggle_->setObjectName("powerFlow");
        powerFlowToggle_->setToolTip(QStringLiteral("轮端功率流示意；不是电池功率、燃油功率或能量闭合。"));
        turntableToggle_ = new QCheckBox(QStringLiteral("自动环绕"));
        turntableToggle_->setObjectName("turntable");
        turntableToggle_->setToolTip(QStringLiteral("相机约 9°/s 自动环绕；拖动、缩放或切换视角时自动停止。"));
        orientationToggle_ = new QCheckBox(QStringLiteral("方向标"));
        orientationToggle_->setObjectName("orientationGizmo");
        orientationToggle_->setChecked(true);
        displayActions->addWidget(powerFlowToggle_);
        displayActions->addWidget(turntableToggle_);
        inspection->addLayout(displayActions);
        auto* captureRow = new QHBoxLayout;
        hideHudToggle_ = new QCheckBox(QStringLiteral("精简 HUD"));
        hideHudToggle_->setObjectName("hideHud");
        hideHudToggle_->setToolTip(QStringLiteral("F2：收起详细读数，保留未验证 / 非 CFD / 缺失标识，以及检查热点、测量和方向标。"));
        saveViewportButton_ = new QPushButton(QStringLiteral("保存视口 PNG…"));
        saveViewportButton_->setObjectName("saveViewport");
        saveViewportButton_->setToolTip(QStringLiteral("保存当前视口 PNG 和未验证元数据 sidecar；不改变实验。"));
        captureRow->addWidget(hideHudToggle_);
        captureRow->addWidget(orientationToggle_);
        inspection->addLayout(captureRow);
        inspection->addWidget(saveViewportButton_);
        view->addWidget(inspectionGroup);
        view->addStretch();
        fuelPanel_ = new QLabel;
        fuelPanel_->setWordWrap(true);
        fuelPanel_->setObjectName("warning");
        results->addWidget(fuelPanel_);
        scene_ = new VehicleScene;
        scene_->sculptedBody = true;
        scene_->setObjectName("mainViewport");
        scene_->setMinimumSize(280, 160);
        scene_->explodeFraction = explodeSlider_->value() / 100.;
        scene_->sectionAxis = sectionAxisCombo_->currentIndex();
        scene_->sectionOffsetM = sectionOffset_->value();
        connect(forceAnnotations, &QCheckBox::toggled, this, [this](bool enabled) { scene_->showForces=enabled;scene_->update(); });
        scene_->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
        connect(smokeOnly, &QCheckBox::toggled, this, [this, air](bool enabled) {
            if (enabled) {
                sceneMode_->setCurrentIndex(1);
                air->setChecked(true);
            }
            scene_->smokeOnly = enabled;
            scene_->update();
        });
        connect(sceneMode_, &QComboBox::currentIndexChanged, this, [smokeOnly](int mode) {
            if (mode == 0)
                smokeOnly->setChecked(false);
        });
        connect(air, &QCheckBox::toggled, this, [smokeOnly](bool enabled) {
            if (!enabled)
                smokeOnly->setChecked(false);
        });
        connect(bodyProfile_, &QComboBox::currentIndexChanged, this, [this](int index) {
            scene_->bodyProfile = static_cast<vehicle::display::BodyProfile>(index);
            scene_->clearPressure(QStringLiteral("局部压力：外壳已切换，需重新导入"));
            pressureReadout_->setText(scene_->pressureSummary());
        });
        connect(inspector, &QCheckBox::toggled, this, [this](bool value) { scene_->showPowerInspector=value;scene_->update(); });
        connect(sceneMode_, &QComboBox::currentIndexChanged, this, [this](int index) {scene_->windTunnel=index==1;if(index!=1)scene_->playMeanFlow(false);scene_->update(); });
        connect(flowDensity_, &QComboBox::currentIndexChanged, this, [this](int index) {scene_->airflowDensity=index+1;scene_->update(); });
        connect(explodedToggle_, &QCheckBox::toggled, this, [this](bool enabled) {
            scene_->explodedView = enabled;
            explodeSlider_->setEnabled(enabled);
            if (enabled) {
                sectionToggle_->setChecked(false);
                scene_->clearMeasurements();
                powerFlowToggle_->setChecked(false);
            }
            scene_->update();
        });
        connect(explodeSlider_, &QSlider::valueChanged, this, [this](int value) {
            scene_->explodeFraction = value / 100.;
            scene_->update();
        });
        connect(sectionToggle_, &QCheckBox::toggled, this, [this, structure](bool enabled) {
            scene_->sectionEnabled = enabled;
            sectionAxisCombo_->setEnabled(enabled);
            sectionOffset_->setEnabled(enabled);
            sectionFlipToggle_->setEnabled(enabled);
            if (enabled) {
                explodedToggle_->setChecked(false);
                structure->setChecked(true);
            }
            scene_->update();
        });
        connect(sectionAxisCombo_, &QComboBox::currentIndexChanged, this, [this](int index) {
            scene_->sectionAxis = std::clamp(index, 0, 2);
            scene_->update();
        });
        connect(sectionOffset_, &QDoubleSpinBox::valueChanged, this, [this](double value) {
            scene_->sectionOffsetM = value;
            scene_->update();
        });
        connect(sectionFlipToggle_, &QCheckBox::toggled, this, [this](bool enabled) {
            scene_->sectionRetainPositive = enabled;
            scene_->update();
        });
        connect(partHotspotsToggle_, &QCheckBox::toggled, this, [this](bool enabled) {
            scene_->showPartHotspots = enabled;
            scene_->update();
        });
        connect(measureToggle_, &QCheckBox::toggled, this, [this](bool enabled) {
            scene_->measureMode = enabled;
            if (enabled) {
                if (explodedToggle_->isChecked())
                    explodedToggle_->setChecked(false);
                partHotspotsToggle_->setChecked(true);
                scene_->clearMeasurements();
                scene_->setCursor(Qt::CrossCursor);
            } else
                scene_->setCursor(Qt::ArrowCursor);
            scene_->update();
        });
        connect(clearMeasureButton_, &QPushButton::clicked, this, [this] { scene_->clearMeasurements(); });
        connect(powerFlowToggle_, &QCheckBox::toggled, this, [this](bool enabled) { scene_->showPowerFlow=enabled;scene_->update(); });
        connect(turntableToggle_, &QCheckBox::toggled, this, [this](bool enabled) { scene_->setTurntable(enabled); });
        scene_->turntableChanged = [this](bool enabled) {
            QSignalBlocker blocker(turntableToggle_);
            turntableToggle_->setChecked(enabled);
        };
        scene_->inspectionStateChanged = [this, explodeValue] {
            const auto check = [](QCheckBox* box, bool value) {
                QSignalBlocker blocker(box);
                box->setChecked(value);
            };
            check(explodedToggle_, scene_->explodedView);
            check(sectionToggle_, scene_->sectionEnabled);
            check(partHotspotsToggle_, scene_->showPartHotspots);
            check(measureToggle_, scene_->measureMode);
            check(powerFlowToggle_, scene_->showPowerFlow);
            check(turntableToggle_, scene_->turntable());
            check(orientationToggle_, scene_->showOrientation);
            check(hideHudToggle_, !scene_->showHud);
            check(structureToggle_, scene_->showStructure);
            check(sectionFlipToggle_, scene_->sectionRetainPositive);
            {
                QSignalBlocker blocker(explodeSlider_);
                explodeSlider_->setEnabled(scene_->explodedView);
                explodeSlider_->setValue(qRound(scene_->explodeFraction * 100));
                explodeValue->setText(QString::number(explodeSlider_->value()) + QStringLiteral("%"));
            }
            {
                QSignalBlocker blocker(sectionAxisCombo_);
                sectionAxisCombo_->setEnabled(scene_->sectionEnabled);
                sectionAxisCombo_->setCurrentIndex(std::clamp(scene_->sectionAxis, 0, 2));
            }
            {
                QSignalBlocker blocker(sectionOffset_);
                sectionOffset_->setEnabled(scene_->sectionEnabled);
                sectionOffset_->setValue(scene_->sectionOffsetM);
            }
            scene_->setCursor(scene_->measureMode ? Qt::CrossCursor : Qt::ArrowCursor);
            sectionFlipToggle_->setEnabled(scene_->sectionEnabled);
        };
        connect(orientationToggle_, &QCheckBox::toggled, this, [this](bool enabled) { scene_->showOrientation=enabled;scene_->update(); });
        connect(hideHudToggle_, &QCheckBox::toggled, this, [this](bool hidden) { scene_->showHud=!hidden;scene_->update(); });
        connect(saveViewportButton_, &QPushButton::clicked, this, [this] {
            QString path = QFileDialog::getSaveFileName(this, QStringLiteral("保存视口截图"), QStringLiteral("viewport.png"), QStringLiteral("PNG (*.png)"));
            if (path.isEmpty())
                return;
            if (!path.endsWith(QStringLiteral(".png"), Qt::CaseInsensitive))
                path += QStringLiteral(".png");
            if (QFileInfo::exists(path) || QFileInfo::exists(path + QStringLiteral(".json"))) {
                const auto answer = QMessageBox::question(this, QStringLiteral("覆盖现有视口证据"),
                                                          QStringLiteral("目标 PNG 或元数据 sidecar 已存在。覆盖会替换这两个文件，是否继续？"),
                                                          QMessageBox::Yes | QMessageBox::No, QMessageBox::No);
                if (answer != QMessageBox::Yes)
                    return;
            }
            QString error;
            if (scene_->saveViewportImage(path, &error)) {
                notice_->setText(QStringLiteral("视口截图已保存：PNG + 未验证元数据 sidecar。"));
                notice_->show();
            } else {
                notice_->setText(QStringLiteral("视口截图失败：") + error);
                notice_->show();
            }
        });
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        connect(bodyStyle_, &QComboBox::currentIndexChanged, this, [this](int index) {
            scene_->neutralBody = index == 0;
            scene_->clearPressure(QStringLiteral("局部压力：内部/公开外形已切换，需重新导入"));
            pressureReadout_->setText(scene_->pressureSummary());
            scene_->update();
        });
#endif
        auto* stage = new QGroupBox(QStringLiteral("AERO STUDIO · 原创概念外壳"));
        stage->setObjectName("sceneStage");
        stage->setToolTip(QStringLiteral("拖动旋转 / 滚轮缩放；研究原型，非 CFD。"));
        auto* stageLayout = new QVBoxLayout(stage);
        stageLayout->setContentsMargins(10, 10, 10, 10);
        auto* cameraBar = new QHBoxLayout;
        cameraBar->setSpacing(4);
        const auto cameraButton = [&](const QString& label, const char* name, const QString& tip, auto action) {
            auto* button = new QPushButton(label);
            button->setObjectName(QString::fromLatin1(name));
            button->setProperty("cameraControl", true);
            button->setToolTip(tip);
            button->setAccessibleName(tip);
            cameraBar->addWidget(button);
            connect(button, &QPushButton::clicked, this, [this, action] { action();scene_->setFocus(Qt::OtherFocusReason); });
        };
        cameraButton(QStringLiteral("前斜"), "cameraFront", QStringLiteral("前斜视角 · 视口快捷键 1"), [this] { scene_->setInspectionView(0); });
        cameraButton(QStringLiteral("后斜"), "cameraRear", QStringLiteral("后斜视角 · 视口快捷键 2"), [this] { scene_->setInspectionView(1); });
        cameraButton(QStringLiteral("俯视"), "cameraTop", QStringLiteral("高位俯视 · 视口快捷键 3"), [this] { scene_->setInspectionView(2); });
        cameraButton(QStringLiteral("侧视"), "cameraSide", QStringLiteral("侧视 · 视口快捷键 4"), [this] { scene_->setInspectionView(3); });
        cameraButton(QStringLiteral("近车"), "cameraNear", QStringLiteral("近车检查 · 停止自动环绕"), [this] { auto c=scene_->cameraState();c.distanceM=5.9;scene_->setCameraState(c, true); });
        cameraButton(QStringLiteral("风洞总览"), "cameraOverview", QStringLiteral("查看入口涡轮、整车与尾迹 · 展示示意，非 CFD · 停止自动环绕"), [this] { scene_->setCameraState({-38, 18, 18}, true); });
        cameraButton(QStringLiteral("复位"), "cameraReset", QStringLiteral("相机复位 · R / Home；不重置实验"), [this] { scene_->setInspectionView(0); });
        cameraButton(QStringLiteral("帮助"), "cameraHelp", QStringLiteral("显示 / 隐藏视口快捷键帮助"), [this] { scene_->showCameraHelp=!scene_->showCameraHelp;scene_->update(); });
        auto* displayDetails = new QPushButton(QStringLiteral("显示详情"));
        displayDetails->setObjectName("displayDetails");
        displayDetails->setProperty("cameraControl", true);
        displayDetails->setCheckable(true);
        displayDetails->setToolTip(QStringLiteral("展开模型、气流与热读数说明；未验证 / 非 CFD / 数据缺失摘要始终保留。仅改变显示。"));
        cameraBar->addWidget(displayDetails);
        thermalScale_->setPixmap(QPixmap::fromImage(scene_->thermalLegendImage()));
        connect(displayDetails, &QPushButton::toggled, this, [this, dataScroll](bool shown) {
            scene_->showDisplayDetails = shown;
            sceneDetails_->setText(scene_->displayDetailsText());
            sceneDetails_->setVisible(shown);
            thermalScale_->setVisible(shown);
            if (shown) {
                showOverview(false);
                panelToggle_->setChecked(true);
                sidePanel_->setCurrentIndex(evidencePage);
                dataScroll->ensureWidgetVisible(sceneDetails_);
            }
            scene_->update();
        });
        cameraBar->addStretch();
        stageLayout->addLayout(cameraBar);
        // The scene owns the central stretch. Only side-panel contents scroll.
        stageLayout->addWidget(scene_, 1);
        right->addWidget(stage, 1);
        auto* pressureGroup = new QGroupBox(QStringLiteral("局部压力 · 只读 / 不参与求解"));
        auto* pressureLayout = new QVBoxLayout(pressureGroup);
        auto* pressureActions = new QHBoxLayout;
        auto* importPressure = new QPushButton(QStringLiteral("导入压力 JSON…"));
        auto* clearPressure = new QPushButton(QStringLiteral("清除"));
        auto* pressureOverlay = new QCheckBox(QStringLiteral("显示输入面元 / Pa 色标"));
        pressureOverlay->setChecked(true);
        pressureActions->addWidget(importPressure);
        pressureActions->addWidget(clearPressure);
        pressureActions->addStretch();
        pressureLayout->addLayout(pressureActions);
        pressureLayout->addWidget(pressureOverlay);
        pressureReadout_ = new QLabel(scene_->pressureSummary());
        pressureReadout_->setTextFormat(Qt::PlainText);
        pressureReadout_->setWordWrap(true);
        pressureReadout_->setTextInteractionFlags(Qt::TextSelectableByMouse);
        pressureReadout_->setObjectName("forceReadout");
        pressureReadout_->setToolTip(QStringLiteral("车体显示基准：轴距中点在路面的投影，X前/Y左/Z上，m；并非质心。法向由面元绕序声明向外，未经核验。面元可含任意偏差，不自动贴壳。"));
        pressureLayout->addWidget(pressureReadout_);
        data->addWidget(pressureGroup);
        connect(importPressure, &QPushButton::clicked, this, [this] {
            const auto path = QFileDialog::getOpenFileName(this, QStringLiteral("导入局部差压面元（静态工况 / 未验证）"), {}, QStringLiteral("Pressure JSON (*.json)"));
            if (path.isEmpty())
                return;
            scene_->importPressure(path);
            pressureReadout_->setText(scene_->pressureSummary());
        });
        connect(clearPressure, &QPushButton::clicked, this, [this] { scene_->clearPressure();pressureReadout_->setText(scene_->pressureSummary()); });
        connect(pressureOverlay, &QCheckBox::toggled, this, [this](bool checked) { scene_->showPressure=checked;scene_->update(); });
        forces_ = new QLabel;
        forces_->setWordWrap(true);
        forces_->setObjectName("forceReadout");
        results->addWidget(forces_);
        auto* legend = structureLegend_ = new QLabel;
        legend->setWordWrap(true);
        legend->setObjectName("detail");
        data->addWidget(legend);
        plot_ = new SpeedPlot;
        auto* plotGroup = new QGroupBox(QStringLiteral("状态曲线 · 显示抽样"));
        plotGroup->setToolTip(QStringLiteral("GUI 抽样的接受步快照，最多 600 点；窗口仅过滤显示，不保证每个接受步都出现在图中。CSV 保留完整记录。"));
        auto* plotLayout = new QVBoxLayout(plotGroup);
        auto* plotControls = new QHBoxLayout;
        auto* plotRange = new QComboBox;
        plotRange->setObjectName("plotTimeWindow");
        plotRange->setAccessibleName(QStringLiteral("曲线显示时间窗"));
        plotRange->addItem(QStringLiteral("5 s"), 5);
        plotRange->addItem(QStringLiteral("10 s"), 10);
        plotRange->addItem(QStringLiteral("20 s"), 20);
        plotRange->setCurrentIndex(2);
        auto* speedChannel = new QCheckBox(QStringLiteral("车速"));
        auto* heatChannel = new QCheckBox(QStringLiteral("温度"));
        speedChannel->setObjectName("plotShowSpeed");
        heatChannel->setObjectName("plotShowTemperature");
        speedChannel->setChecked(true);
        heatChannel->setChecked(true);
        plotControls->addWidget(plotRange);
        plotControls->addWidget(speedChannel);
        plotControls->addWidget(heatChannel);
        plotLayout->addLayout(plotControls);
        connect(plotRange, &QComboBox::currentIndexChanged, this, [this, plotRange] { plot_->windowS=plotRange->currentData().toDouble();plot_->update(); });
        connect(speedChannel, &QCheckBox::toggled, this, [this](bool value) { plot_->showSpeed=value;plot_->update(); });
        connect(heatChannel, &QCheckBox::toggled, this, [this](bool value) { plot_->showTemperature=value;plot_->update(); });
        auto* plotLegend = new QLabel(QStringLiteral("车速：实线；前胎：虚线；后胎：点线；引擎：点划线（仅热模型支持时）。温度范围 −40…180°C，超出部分裁剪；精确值见读数/CSV。"));
        plotLegend->setWordWrap(true);
        plotLegend->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        plotLayout->addWidget(plotLegend);
        plotLayout->addWidget(plot_);
        results->addWidget(plotGroup);
        results->addStretch();
        data->addStretch();
        // Long hashes, units and warnings wrap inside the drawer rather than
        // imposing a horizontal minimum width on the entire scroll content.
        for (auto* label : {warning_, frozen_, fuelPanel_, pressureReadout_, forces_, structureLegend_}) {
            auto policy = label->sizePolicy();
            policy.setHorizontalPolicy(QSizePolicy::Ignored);
            label->setSizePolicy(policy);
        }
        status_ = new QLabel;
        status_->setWordWrap(false);
        status_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        status_->setObjectName("statusLine");
        status_->setMinimumHeight(status_->fontMetrics().height() + 12);
        layout->addWidget(status_);
        connect(start, &QPushButton::clicked, this, [this] {
            guarded([this] { advanceExperiment(SimulationSession::Command::Start); });
        });
        connect(pause, &QPushButton::clicked, this, [this] {
            guarded([this] {
                if (pauseRequested_ || session_->snapshot().status != RunStatus::Running)
                    return;
                session_->command(SimulationSession::Command::Pause);
                pauseRequested_ = true;
                refresh();
            });
        });
        connect(step, &QPushButton::clicked, this, [this] { guarded([this] { advanceExperiment(SimulationSession::Command::Step); }); });
        connect(reset, &QPushButton::clicked, this, [this] { guarded([this] { resetSession(); }); });
        connect(save, &QPushButton::clicked, this, [this] {
            if (session_->isDynamic() && !dynamicExportAllowed()) {
                notice_->setText(QStringLiteral("动态保存拒绝：仅 Completed、完整记录且无排队/在途命令可封存；Ready / Paused / Failed 不可保存。"));
                return;
            }
            if (session_->snapshot().status == RunStatus::Running) {
                QMessageBox::warning(this, QStringLiteral("先暂停"), QStringLiteral("请暂停后导出，保证记录边界一致。"));
                return;
            }
            const QString path = QFileDialog::getSaveFileName(this, QStringLiteral("导出未校准实验记录"), "experiment.csv", "CSV (*.csv)");
            if (!path.isEmpty())
                guarded([&] { exportCsv(path); });
        });
        connect(air, &QCheckBox::toggled, this, [this](bool value) { scene_->showAirflow=value; scene_->update(); });
        connect(thermal, &QCheckBox::toggled, this, [this](bool value) { scene_->showThermal=value; scene_->update(); });
        connect(structure, &QCheckBox::toggled, this, [this](bool value) { scene_->showStructure=value; scene_->update(); });
        auto* presets = new QGroupBox(QStringLiteral("检查入口 · 仅显示"));
        auto* presetsLayout = new QVBoxLayout(presets);
        const auto preset = [this, presetsLayout, smokeOnly, structure, thermal](const QString& title, const char* name, int mode) {
            auto* button = new QPushButton(title);
            button->setObjectName(QString::fromLatin1(name));
            button->setToolTip(QStringLiteral("只调整显示图层；不更改外形身份、压力数据、参数或实验记录。"));
            presetsLayout->addWidget(button);
            connect(button, &QPushButton::clicked, this, [this, smokeOnly, structure, thermal, mode] {
                smokeOnly->setChecked(false);
                explodedToggle_->setChecked(false);
                sectionToggle_->setChecked(false);
                measureToggle_->setChecked(false);
                structure->setChecked(mode != 0);
                partHotspotsToggle_->setChecked(mode != 0);
                powerFlowToggle_->setChecked(mode == 2);
                thermal->setChecked(mode == 2);
                turntableToggle_->setChecked(false);
                scene_->setTurntable(false);
                scene_->update();
            });
        };
        preset(QStringLiteral("表面检查"), "viewPresetSurface", 0);
        preset(QStringLiteral("结构与部件"), "viewPresetStructure", 1);
        preset(QStringLiteral("动力流与温度"), "viewPresetPower", 2);
        auto* stopMotion = new QPushButton(QStringLiteral("停止相机环绕"));
        stopMotion->setObjectName("stopViewMotion");
        stopMotion->setToolTip(QStringLiteral("只停止自动相机；不会暂停求解。暂停实验使用底部“暂停”。"));
        presetsLayout->addWidget(stopMotion);
        connect(stopMotion, &QPushButton::clicked, this, [this] {
            turntableToggle_->setChecked(false);
            scene_->setTurntable(false);
        });
        view->insertWidget(0, presets);
        connect(scenario_, &QComboBox::currentIndexChanged, this, [this](int index) {
            throttle_->setValue(index == 0 ? 0.65 : index == 4 ? 0.35
                                                               : 0);
            brake_->setValue(index == 2 ? 0.7 : 0);
            initial_->setValue(index == 0 ? 0 : index == 2 ? 27.7777777778
                                            : index == 3   ? 18
                                                           : 0);
            steer_->setValue(index == 3 ? 4.0 : 0);
            crosswind_->setValue(index == 4 ? 12.0 : 0);
        });
        connect(model_, &QComboBox::currentIndexChanged, this, [this] { updateModelControls(); });
        connect(powertrain_, &QComboBox::currentIndexChanged, this, [this] { updateModelControls(); });
        for (int page = configPage; page <= evidencePage; ++page) {
            auto* shortcut = new QShortcut(QKeySequence(QStringLiteral("Ctrl+%1").arg(page + 1)), this);
            shortcut->setAutoRepeat(false);
            connect(shortcut, &QShortcut::activated, this, [this, page] {
                showOverview(false);
                panelToggle_->setChecked(true);
                sidePanel_->setCurrentIndex(page);
                sidePanel_->setFocus(Qt::ShortcutFocusReason);
            });
        }
        auto* searchShortcut = new QShortcut(QKeySequence::Find, this);
        searchShortcut->setAutoRepeat(false);
        connect(searchShortcut, &QShortcut::activated, this, [this] {
            showOverview(false);
            panelToggle_->setChecked(true);
            sidePanel_->setCurrentIndex(configPage);
            if (parameterSearch_->isEnabled()) {
                parameterSearch_->setFocus(Qt::ShortcutFocusReason);
                parameterSearch_->selectAll();
            } else {
                notice_->setText(QStringLiteral("当前参数被冻结或来自导入配置。演示参数需先暂停并重置；动态配置请查看证据页。"));
                notice_->show();
            }
        });
        auto* shortcutsHelp = new QPushButton(QStringLiteral("键盘"));
        shortcutsHelp->setObjectName("workbenchKeyboardHelp");
        summaryRow->insertWidget(1, shortcutsHelp);
        connect(shortcutsHelp, &QPushButton::clicked, this, [this] {
            QMessageBox::information(this, QStringLiteral("工作台键盘操作"),
                                     QStringLiteral("Ctrl+1 配置 · Ctrl+2 视图 · Ctrl+3 结果 · Ctrl+4 证据\n"
                                                    "Ctrl+F 搜索参数；Tab / Shift+Tab 移动焦点；Enter 确认数值草稿。\n"
                                                    "仅视口获焦时：1–6 视角，方向键旋转，+/− 缩放，R/Home 相机复位，F1 视口帮助。\n"
                                                    "没有全局运行/重置快捷键，避免编辑数值时误启动实验。相机复位不重置实验。"));
        });
        updateModelControls();
        for (auto* label : sidePanel_->findChildren<QLabel*>()) {
            label->setWordWrap(true);
            // QFormLayout uses label size hints to allocate its label column,
            // including WrapAllRows. Ignored would allocate a zero-width label.
            label->setSizePolicy(qobject_cast<QFormLayout*>(label->parentWidget()->layout())
                                     ? QSizePolicy::Preferred
                                     : QSizePolicy::Ignored,
                                 QSizePolicy::Preferred);
        }
        for (auto* combo : sidePanel_->findChildren<QComboBox*>()) {
            combo->setSizeAdjustPolicy(QComboBox::AdjustToMinimumContentsLengthWithIcon);
            combo->setMinimumContentsLength(1);
            combo->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Fixed);
        }
        wall_.start();
        cardLifetime_ = new QObject(this);
        const QPointer<QObject> alive(cardLifetime_);
        vehicle::desktop::CardPanelBridge::Bindings bindings;
        bindings.host = cardLifetime_;
        bindings.start = start;
        bindings.pause = pause;
        bindings.step = step;
        bindings.reset = reset;
        bindings.wind = wind_;
        bindings.crosswind = crosswind_;
        bindings.mass = mass_;
        bindings.throttle = throttle_;
        bindings.brake = brake_;
        bindings.grade = grade_;
        bindings.density = flowDensity_;
        bindings.tunnel = sceneMode_;
        bindings.showTunnelControls = [this, alive] { if (alive) showTunnelControls(); };
        bindings.airflow = air;
        bindings.smokeOnly = smokeOnly;
        bindings.structure = structure;
        bindings.thermal = thermal;
        bindings.partCommand = [this, alive](const QString& action, const QString& id, const QVariantMap& values) {
            if (!alive)
                return false;
            const bool accepted = scene_->displayPartCommand(action, id, values);
            refresh();
            return accepted;
        };
        bindings.showClassic = [this, alive] {
            if (alive) {
                showOverview(false);
                sidePanel_->setCurrentIndex(configPage);
            }
        };
        cardBridge_ = new vehicle::desktop::CardPanelBridge(std::move(bindings), this);
        resetSession();
        cardQuick_ = new QQuickWidget;
        cardQuick_->setObjectName("cardQuickWidget");
        cardQuick_->setFormat(QSurfaceFormat::defaultFormat());
        cardQuick_->setResizeMode(QQuickWidget::SizeRootObjectToView);
        cardQuick_->setFocusPolicy(Qt::StrongFocus);
        cardQuick_->setAccessibleName(QStringLiteral("实验控制卡片"));
        cardQuick_->rootContext()->setContextProperty("cardBridge", cardBridge_);
        cardQuick_->rootContext()->setContextProperty("uiTheme", vehicle::desktop::qmlTheme());
        panelStack_->addWidget(cardQuick_);
        connect(cardQuick_, &QQuickWidget::statusChanged, this, [this, alive](QQuickWidget::Status status) {
            if (!alive || status != QQuickWidget::Error)
                return;
            QStringList messages;
            for (const auto& error : cardQuick_->errors())
                messages.append(error.toString());
            cardFallback(QStringLiteral("QML 加载失败：\n") + messages.join('\n'));
        });
        connect(cardQuick_, &QQuickWidget::sceneGraphError, this,
                [this, alive](QQuickWindow::SceneGraphError error, const QString& message) {
                    if (alive)
                        cardFallback(QStringLiteral("卡片图形初始化失败（%1）：%2").arg(static_cast<int>(error)).arg(message));
                });
        cardQuick_->setSource(QUrl(failCardSource ? QStringLiteral("qrc:/qml/MissingCardPanel.qml")
                                                  : QStringLiteral("qrc:/qml/CardPanel.qml")));
        connect(qApp, &QApplication::focusChanged, this, [this](QWidget*, QWidget* now) {
            if (now && sidePanel_->isAncestorOf(now))
                pageFocus_[sidePanel_->currentIndex()] = now;
        });
        connect(cardQuick_->quickWindow(), &QQuickWindow::activeFocusItemChanged, this, [this] {
            auto* item = cardQuick_->quickWindow()->activeFocusItem();
            if (item && item != cardQuick_->rootObject() && item->isVisible() && item->isEnabled())
                cardFocus_ = item;
        });
        showOverview(!classic);
        QTimer::singleShot(0, this, [this] {
            // Native decorations are known after show(). Keep the complete
            // window on the monitor even when DPI reduces its logical area.
            fitAvailableScreen();
            fitSidebar(true);
        });
        refreshTimer_ = new QTimer(this);
        connect(refreshTimer_, &QTimer::timeout, this, [this] { refresh(); });
        refreshTimer_->setTimerType(Qt::PreciseTimer);
        refreshTimer_->start(33);
    }
    ~MainWindow() override {
        // QObject base destruction is after session_ destruction. Invalidate
        // closures and destroy Quick/controls while the session still exists.
        for (auto* timer : findChildren<QTimer*>())
            timer->stop();
        delete cardLifetime_;
        cardLifetime_ = nullptr;
        delete cardQuick_;
        cardQuick_ = nullptr;
        delete cardBridge_;
        cardBridge_ = nullptr;
        delete takeCentralWidget();
        scene_ = nullptr;
    }
#if VEHICLE_DESKTOP_NATIVE_QA
    void cardUiQa(const QString& directory, bool explode, bool expectFallback, const QString& dynamicPath) {
        const QFileInfo output(directory);
        QDir parent(output.absolutePath());
        if (QFileInfo::exists(directory) || !QDir().mkpath(parent.absolutePath()) || !parent.mkdir(output.fileName()))
            throw std::runtime_error("Card QA requires a NEW output directory");
        QTimer::singleShot(600, this, [this, directory, explode, expectFallback, dynamicPath] {
            QJsonObject report{{"passed", false}, {"scientificStatus", "unvalidated"}, {"strict21OnlyHardwareTested", false}, { "qtVersion",
                                                                                                                                qVersion() }};
            QJsonArray checks, actions, captures, layouts;
            report["qaKind"] = expectFallback ? "fallback" : explode ? "explode"
                                                                     : "cards";
            report["dpr"] = devicePixelRatioF();
            // Decimal strings preserve the complete native identities in JSON,
            // including 64-bit window handles beyond the exact double range.
            const auto applicationPid = QCoreApplication::applicationPid();
            const auto nativeWindowId = static_cast<qulonglong>(winId());
            report["applicationPid"] = QString::number(applicationPid);
            report["winId"] = QString::number(nativeWindowId);
            report["nativeCaptureMethod"] = "QScreen::grabWindow(winId())";
            report["functionalityPassed"] = false;
            bool layoutsPassed = expectFallback;
            report["layoutsRequired"] = !expectFallback;
            int result = 0;
            const auto check = [&checks, &actions, &captures, &directory](bool ok, const QString& name) {
                checks.append(QJsonObject{{"name", name}, { "passed",
                                                            ok }});
                QFile progress(QDir(directory).filePath("qa-progress.jsonl"));
                const auto entry = QJsonDocument(QJsonObject{{"check", name}, {"passed", ok}, {"actions", actions.size()}, { "captures",
                                                                                                                             captures.size() }})
                                       .toJson(QJsonDocument::Compact) +
                                   '\n';
                if (!progress.open(QIODevice::WriteOnly | QIODevice::Append) || progress.write(entry) != entry.size())
                    throw std::runtime_error("Native QA progress write failed");
                if (!ok)
                    throw std::runtime_error(name.toStdString());
            };
            const auto capture = [&](const QString& name) {
                const auto path = QDir(directory).filePath(name + ".png");
                check(grab().save(path), "capture " + name);
                captures.append(path);
                // Let the native compositor present the Qt/Quick frame before
                // reading screen pixels; QWidget::grab alone is synchronous.
                QTest::qWait(60);
                const auto nativePath = QDir(directory).filePath(name + ".native.png");
                check(screen()->grabWindow(winId()).save(nativePath), "native capture " + name);
                captures.append(nativePath);
            };
            try {
                check(applicationPid > 0 && nativeWindowId > 0, "actual application PID and native window ID are positive");
                check(expectFallback || explode || QFileInfo(dynamicPath).isFile(), "complete card QA requires an existing dynamic config fixture");
                raise();
                activateWindow();
                QTest::qWait(100);
                report["windowExposed"] = QTest::qWaitForWindowExposed(this);
                check(report["windowExposed"].toBool(), "native host exposed");
                report["binarySha256"] = fileSha256(QCoreApplication::applicationFilePath());
                report["qmlStatus"] = static_cast<int>(cardQuick_->status());
                report["graphicsError"] = cardError_;
                check(panelNavigation_->isVisible() && panelNavigation_->count() == 5 && !sidePanel_->tabBar()->isVisible(), "single five-page workbench navigation");
                if (expectFallback) {
                    check(!cardError_.isEmpty() && sidePanel_->isVisible() && !cardQuick_->isVisible(), "visible functional fallback");
                    check(notice_->isVisible() && notice_->text().contains(cardError_), "readable fallback diagnostic");
                    QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                    check(sidePanel_->isVisible() && overviewButton_->isEnabled(), "fallback keeps navigation and controls available");
                    check(mass_->isEnabled() && startButton_->isEnabled(), "fallback retains real controls");
                    capture("fallback");
                } else {
                    check(cardQuick_->status() == QQuickWidget::Ready && cardError_.isEmpty() && cardQuick_->isVisible(), "QML Ready and visible");
                    check(!sidePanel_->isVisible() && cardQuick_->focusPolicy() == Qt::StrongFocus, "overview visible and Quick StrongFocus");
                    report["renderer"] = cardRendererInfo();
                    check(scene_->isValid() && cardQuick_->quickWindow()->rendererInterface()->graphicsApi() == QSGRendererInterface::OpenGL,
                          "actual scene and Quick OpenGL");
                    layoutsPassed = true;
                    for (const auto size : {QSize(1920, 1080), QSize(1200, 760)}) {
                        resize(size);
                        QTest::qWait(160);
                        const QRect panel(cardQuick_->mapTo(this, QPoint{}), cardQuick_->size());
                        const QRect view(scene_->mapTo(this, QPoint{}), scene_->size());
                        const bool exact = this->size() == size;
                        layouts.append(QJsonObject{{"requestedWidth", size.width()}, {"requestedHeight", size.height()}, {"actualWidth", width()}, {"actualHeight", height()}, {"exactSize", exact}, {"viewportNoOverlap", !panel.intersects(view)}, { "dpr",
                                                                                                                                                                                                                                                       devicePixelRatioF() }});
                        const auto available = screen()->availableGeometry();
                        auto layout = layouts.last().toObject();
                        layout["availableWidth"] = available.width();
                        layout["availableHeight"] = available.height();
                        layout["frameWidth"] = frameGeometry().width();
                        layout["frameHeight"] = frameGeometry().height();
                        layouts.replace(layouts.size() - 1, layout);
                        checks.append(QJsonObject{{"name", "requested logical window size honored"}, { "passed",
                                                                                                       exact }});
                        layoutsPassed = layoutsPassed && exact;
                        check(!panel.intersects(view), "cards never overlay viewport");
                        capture(QStringLiteral("layout-%1").arg(size.width()));
                    }
                    const QRect cards(cardQuick_->mapTo(this, QPoint{}), cardQuick_->size());
                    const QRect navigation(panelNavigation_->mapTo(this, QPoint{}), panelNavigation_->size());
                    const QRect host(sidePanelHost_->mapTo(this, QPoint{}), sidePanelHost_->size());
                    const QRect viewport(scene_->mapTo(this, QPoint{}), scene_->size());
                    check(!cards.intersects(viewport) && !navigation.intersects(viewport) && !cards.intersects(navigation) &&
                              cards.united(navigation) == host && cards.height() + navigation.height() == host.height(),
                          "navigation and content fill host without gaps or viewport overlap");
                    capture("cards-initial");
                    const auto native = screen()->grabWindow(winId()).toImage();
                    check(!native.isNull() && native.save(QDir(directory).filePath("native-co-render.png")), "native co-render capture");
                    captures.append(QDir(directory).filePath("native-co-render.png"));
                    report["nativeCardColors"] = nativeColorCount(native, cards);
                    report["nativeSceneColors"] = nativeColorCount(native, viewport);
                    check(nativeColorCount(native, cards) > 24 && nativeColorCount(native, viewport) > 24, "native card and scene have nonuniform pixels");
                    const auto pendingState = [this] {
                        return QJsonObject{{"stable", session_->stable()}, {"ui", QJsonObject::fromVariantMap(cardBridge_->ui())}, {"lastAccepted", QJsonObject { {"status", static_cast<int>(scene_->state.status)},
                                                                                                                                                                  {"timeS", scene_->state.timeS},
                                                                                                                                                                  {"speedMps", scene_->state.speedMps},
                                                                                                                                                                  { "positionM",
                                                                                                                                                                    scene_->state.positionM } }},
                                           {"canonicalSha256", QString::fromStdString(session_->dynamicIdentity().canonicalSha256)},
                                           { "resetPending",
                                             dynamicResetPending_ }};
                    };
                    const auto click = [&](const QString& name, bool pending = false) {
                        const auto before = cardQaState();
                        auto* item = revealCardItem(name);
                        check(item->isEnabled(), "enabled visible item " + name);
                        const QPointer<QQuickItem> target(item);
                        const auto bounds = item->mapRectToScene(QRectF(0, 0, item->width(), item->height()));
                        const auto point = item->mapToScene(QPointF(item->width() / 2, item->height() / 2)).toPoint();
                        QTest::mouseClick(cardQuick_, Qt::LeftButton, Qt::NoModifier, point);
                        QTest::qWait(45);
                        refresh();
                        actions.append(QJsonObject{{"objectName", name}, {"event", "QTest::mouseClick(QQuickWidget)"}, {"bounds", QJsonObject { {"x", bounds.x()},
                                                                                                                                                {"y", bounds.y()},
                                                                                                                                                {"width", bounds.width()},
                                                                                                                                                { "height",
                                                                                                                                                  bounds.height() } }},
                                                   {"x", point.x()},
                                                   {"y", point.y()},
                                                   {"targetRecreated", !target},
                                                   {"before", before},
                                                   { "after",
                                                     pending ? pendingState() : cardQaState() }});
                    };
                    const auto disabledClick = [&](const QString& name, bool pending = false) {
                        const auto before = pending ? pendingState() : cardQaState();
                        auto* item = revealCardItem(name);
                        check(!item->isEnabled(), "actual QML target is disabled " + name);
                        const auto bounds = item->mapRectToScene(QRectF(0, 0, item->width(), item->height()));
                        QTest::mouseClick(cardQuick_, Qt::LeftButton, Qt::NoModifier, bounds.center().toPoint());
                        QTest::qWait(10);
                        refresh();
                        const auto after = pending ? pendingState() : cardQaState();
                        check(pending ? (!before.value("stable").toBool() && !after.value("stable").toBool() &&
                                         before.value("lastAccepted") == after.value("lastAccepted") && before.value("canonicalSha256") == after.value("canonicalSha256"))
                                      : before.value("experiment") == after.value("experiment"),
                              "disabled visible item preserves experiment " + name);
                        actions.append(QJsonObject{{"objectName", name}, {"event", "QTest::mouseClick(QQuickWidget) disabled"}, {"bounds", QJsonObject { {"x", bounds.x()},
                                                                                                                                                         {"y", bounds.y()},
                                                                                                                                                         {"width", bounds.width()},
                                                                                                                                                         { "height",
                                                                                                                                                           bounds.height() } }},
                                                   {"before", before},
                                                   { "after",
                                                     after }});
                    };
                    const auto edit = [&](const QString& name, const QString& value) {
                        const auto before = cardQaState();
                        auto* item = revealCardItem(name);
                        check(item->isEnabled(), "enabled editor " + name);
                        const auto bounds = item->mapRectToScene(QRectF(0, 0, item->width(), item->height()));
                        const auto point = item->mapToScene(QPointF(item->width() / 2, item->height() / 2)).toPoint();
                        QTest::mouseClick(cardQuick_, Qt::LeftButton, Qt::NoModifier, point);
                        QTest::keyClick(cardQuick_, Qt::Key_A, Qt::ControlModifier);
                        QTest::keyClicks(cardQuick_, value);
                        QTest::keyClick(cardQuick_, Qt::Key_Return);
                        QTest::qWait(45);
                        refresh();
                        check(before.value("camera") == cardQaState().value("camera"), "editor keys do not reach viewport");
                        actions.append(QJsonObject{{"objectName", name}, {"event", "QTest mouse and editor keys"}, {"input", value}, {"bounds", QJsonObject { {"x", bounds.x()},
                                                                                                                                                              {"y", bounds.y()},
                                                                                                                                                              {"width", bounds.width()},
                                                                                                                                                              { "height",
                                                                                                                                                                bounds.height() } }},
                                                   {"before", before},
                                                   { "after",
                                                     cardQaState() }});
                    };
                    if (explode) {
                        const auto frozen = cardQaState().value("experiment");
                        const auto parts = scene_->partStateJson().value("parts").toArray();
                        QStringList ids, instances;
                        int independent = 0;
                        for (const auto& value : parts) {
                            const auto part = value.toObject();
                            const auto id = part.value("canonicalPart").toString();
                            if (!ids.contains(id)) {
                                ids.append(id);
                                independent += part.value("separable").toBool();
                            }
                            if (!part.value("instance").toString().isEmpty())
                                instances.append(part.value("instance").toString());
                            check(part.contains("separable") && part.contains("mergedInto") &&
                                      part.value("pivot").toArray().size() == 3 && part.value("offsetM").toArray().size() == 3,
                                  "actual part metadata " + id);
                        }
                        check(ids == QStringList{"body", "cabin", "wheels", "engine", "drivetrain", "suspension", "aeroTrim", "interior"} &&
                                  instances == QStringList{"FL", "FR", "RL", "RR"} && independent >= 6,
                              "eight canonical IDs four instances and six separable groups");
                        report["initialParts"] = scene_->partStateJson();
                        const auto part = [this](const QString& id, const QString& instance = QString{}) {
                            for (const auto& value : scene_->partStateJson().value("parts").toArray()) {
                                const auto row = value.toObject();
                                if (row.value("canonicalPart") == id && row.value("instance").toString() == instance)
                                    return row;
                            }
                            throw std::runtime_error("required part row missing");
                        };
                        // Measurement enters via the visible view-page control, then
                        // native mouse events hit the actual rendered hotspots.
                        QTest::keyClick(this, Qt::Key_2, Qt::ControlModifier);
                        for (auto* ancestor = measureToggle_->parentWidget(); ancestor; ancestor = ancestor->parentWidget())
                            if (auto* area = qobject_cast<QScrollArea*>(ancestor))
                                area->ensureWidgetVisible(measureToggle_);
                        QTest::qWait(80);
                        check(measureToggle_->isVisible(), "view measurement entry visible");
                        QTest::mouseClick(measureToggle_, Qt::LeftButton);
                        check(scene_->measureMode && scene_->showPartHotspots, "measurement enabled through real view control");
                        QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                        const auto hotspot = [this](const QString& id) {
                            scene_->repaint();
                            if (scene_->grabFramebuffer().isNull())
                                throw std::runtime_error("fresh measurement projection frame unavailable");
                            for (const auto& value : scene_->partHotspots()) {
                                const auto h = value.toObject();
                                if (h.value("id") == id)
                                    return QPoint(qRound(h.value("x").toDouble()), qRound(h.value("y").toDouble()));
                            }
                            throw std::runtime_error("required visible measurement hotspot missing");
                        };
                        for (const auto& id : {"front-axle", "rear-axle"}) {
                            const auto point = hotspot(id);
                            const auto before = cardQaState();
                            QTest::mouseClick(scene_, Qt::LeftButton, Qt::NoModifier, point);
                            QTest::qWait(30);
                            actions.append(QJsonObject{{"objectName", id}, {"event", "QTest::mouseClick(VehicleScene)"}, {"x", point.x()}, {"y", point.y()}, {"before", before}, { "after",
                                                                                                                                                                                   cardQaState() }});
                        }
                        const auto source = scene_->inspectionState();
                        const double distanceM = source.value("measureDistanceM").toDouble(-1);
                        check(std::abs(distanceM - 2.8) < 1e-12 && source.value("measureAnchors").toArray().size() == 2,
                              "native measurement retains original axle geometry distance");
                        report["sourceMeasurement"] = source;
                        click("partExpand");
                        QTest::qWait(180);
                        click("partPause");
                        const auto paused = scene_->partStateJson();
                        QTest::qWait(120);
                        check(!scene_->partStateJson().value("timelinePlaying").toBool() &&
                                  scene_->partStateJson().value("explodeProgress") == paused.value("explodeProgress"),
                              "display pause holds progress");
                        click("partContinue");
                        cardQaWait([this] { return scene_->partStateJson().value("explodeProgress").toDouble() == 1; });
                        const auto expanded = scene_->inspectionState();
                        check(expanded.value("measureDistanceM").toDouble() == distanceM &&
                                  expanded.value("measureAnchors") != source.value("measureAnchors"),
                              "transformed anchors move but source distance stays invariant");
                        report["expandedMeasurement"] = expanded;
                        capture("parts-expanded");
                        edit("partProgressEditor", "45");
                        check(!scene_->partStateJson().value("timelinePlaying").toBool() &&
                                  std::abs(scene_->partStateJson().value("explodeProgress").toDouble() - .45) < 1e-12,
                              "manual progress pauses timeline");
                        QTest::qWait(120);
                        check(std::abs(scene_->partStateJson().value("explodeProgress").toDouble() - .45) < 1e-12,
                              "manual progress remains stopped");
                        click("partCollapse");
                        cardQaWait([this] { return scene_->partStateJson().value("explodeProgress").toDouble() == 0; });
                        check(scene_->inspectionState().value("measureDistanceM").toDouble() == distanceM, "collapse preserves source distance");
                        click("partExpand");
                        QTest::qWait(120);
                        click("partCollapse");
                        cardQaWait([this] { return scene_->partStateJson().value("explodeProgress").toDouble() == 0; });
                        for (const auto& value : parts) {
                            const auto row = value.toObject();
                            const auto id = row.value("canonicalPart").toString();
                            const auto instance = row.value("instance").toString();
                            const auto camera = scene_->cameraState();
                            click("partSelect_" + id + (instance.isEmpty() ? "" : "_" + instance));
                            QTest::qWait(450);
                            check(scene_->partStateJson().value("selectedPart") == id &&
                                      scene_->partStateJson().value("selectedInstance").toString() == instance,
                                  "visible part selection readback " + id + instance);
                            click("partClear");
                            QTest::qWait(450);
                            check(scene_->partStateJson().value("selectedPart").toString().isEmpty() && scene_->cameraState() == camera,
                                  "clear restores operation camera " + id + instance);
                        }
                        click("partSelect_body");
                        QTest::qWait(500);
                        const auto vectorBefore = part("body").value("offsetM");
                        click("partVectorBegin");
                        edit("partVectorXEditor", "0.2");
                        edit("partVectorYEditor", "0.1");
                        edit("partVectorZEditor", "0.3");
                        click("partVectorCancel");
                        check(part("body").value("offsetM") == vectorBefore, "visible vector cancel restores original");
                        click("partVectorBegin");
                        edit("partVectorXEditor", "0.2");
                        edit("partVectorYEditor", "0.1");
                        edit("partVectorZEditor", "0.3");
                        click("partVectorApply");
                        check(part("body").value("offsetM").toArray() == QJsonArray{.2, .1, .3}, "visible vector apply reaches Scene");
                        click("partVectorDefault");
                        check(part("body").value("offsetM") == part("body").value("defaultOffsetM"), "visible vector default restores authored value");
                        for (const auto& axis : {"X", "Y", "Z"}) {
                            click(QStringLiteral("partAxis") + axis);
                            check(part("body").value("spinAxis").toInt() == QStringLiteral("XYZ").indexOf(axis), "visible spin axis readback");
                        }
                        edit("partSpinRateEditor", "60");
                        click("partSpinRateApply");
                        check(part("body").value("spinRateDegPerSec").toDouble() == 60, "per-part rate readback");
                        click("partSpin");
                        const auto angle = part("body").value("spinAngleRad").toDouble();
                        QTest::qWait(120);
                        check(part("body").value("spinEnabled").toBool() && part("body").value("spinAngleRad").toDouble() != angle,
                              "native spin advances display angle");
                        click("partSpin");
                        const auto rejected = scene_->partStateJson().value("parts");
                        check(!cardBridge_->partCommand("select", "unknown", {}) &&
                                  !cardBridge_->partCommand("vector", "body", {{"x", 0.}, {"y", 0.}, { "z",
                                                                                                       0. }}) &&
                                  !cardBridge_->partCommand("progress", {}, {{ "value",
                                                                               std::numeric_limits<double>::quiet_NaN() }}) &&
                                  scene_->partStateJson().value("parts") == rejected,
                              "invalid ID vector and nonfinite progress preserve Scene");
                        click("partReset");
                        check(scene_->partStateJson().value("explodeProgress").toDouble() == 0 &&
                                  cardQaState().value("experiment") == frozen,
                              "display reset preserves full experiment identity");
                        report["finalParts"] = scene_->partStateJson();
                        capture("parts-reset");
                    } else {
                        const double originalMass = session_->config().massKg;
                        edit("parameterMassEditor", "");
                        check(mass_->value() == originalMass, "empty visible editor preserves draft");
                        check(!cardBridge_->number("mass", std::numeric_limits<double>::quiet_NaN()) &&
                                  !cardBridge_->command("unknown"),
                              "nonfinite and unknown bridge inputs rejected");
                        const std::array<std::pair<const char*, const char*>, 6> edits{{ {"parameterWindEditor", "-4"},
                                                                                         {"parameterCrosswindEditor", "2"},
                                                                                         {"parameterMassEditor", "1700"},
                                                                                         {"parameterThrottleEditor", "0.4"},
                                                                                         {"parameterBrakeEditor", "0.1"},
                                                                                         { "parameterGradeEditor",
                                                                                           "2" } }};
                        for (const auto& [name, value] : edits)
                            edit(name, value);
                        check(wind_->value() == -4 && crosswind_->value() == 2 && mass_->value() == 1700 &&
                                  throttle_->value() == .4 && brake_->value() == .1 && grade_->value() == 2,
                              "six visible editors reach real draft controls");
                        check(session_->config().massKg == originalMass && cardBridge_->ui().value("draftPending").toBool(), "draft does not mutate frozen experiment");
                        edit("parameterCrosswindEditor", "0"); // Nonzero grade rejects crosswind in the real model.
                        click("setupApply");
                        check(session_->config().massKg == 1700 && session_->config().windMps == -4 &&
                                  session_->config().roadGrade == .02 && session_->snapshot().status == RunStatus::Ready,
                              "Ready applies SI draft");
                        for (const auto& name : {"flagTunnel", "flagAirflow", "flagSmokeOnly", "flagStructure", "flagThermal"}) {
                            const auto before = cardQaState().value("display");
                            click(name);
                            check(cardQaState().value("display") != before, "flag reaches scene " + QString(name));
                            click(name);
                        }
                        edit("densityEditor", "3");
                        check(scene_->airflowDensity == 3 && flowDensity_->currentIndex() == 2, "density reaches scene");
                        click("runStep");
                        cardQaWait([this] { return session_->stable() && session_->snapshot().status == RunStatus::Paused; });
                        refresh();
                        const auto paused = session_->snapshot();
                        check(!cardBridge_->ui().value("parametersEnabled").toBool(), "Paused parameters frozen");
                        disabledClick("setupApply");
                        check(!cardBridge_->number("mass", 1800) && !cardBridge_->command("apply"), "Paused edits and apply rejected");
                        click("runStart");
                        cardQaWait([this, paused] { return session_->snapshot().status == RunStatus::Running && session_->snapshot().timeS > paused.timeS; });
                        refresh();
                        check(!resetButton_->isEnabled() && !cardBridge_->command("reset"), "running reset rejected");
                        click("runPause");
                        cardQaWait([this] { return session_->stable() && session_->snapshot().status == RunStatus::Paused; });
                        check(session_->config().massKg == 1700 && session_->snapshot().timeS > paused.timeS, "resume preserves frozen configuration");
                        capture("cards-paused");
                        click("runReset");
                        check(session_->snapshot().status == RunStatus::Ready && session_->snapshot().timeS == 0, "experiment reset Ready");
                        check(QTest::qWaitForWindowActive(this), "native workbench active before keyboard navigation");
                        const auto frozen = cardQaState().value("experiment");
                        for (int page = 0; page != 4; ++page) {
                            QTest::keyClick(QApplication::focusWidget(), static_cast<Qt::Key>(Qt::Key_1 + page), Qt::ControlModifier);
                            QTest::qWait(60);
                            check(sidePanel_->isVisible() && sidePanel_->currentIndex() == page && panelNavigation_->currentIndex() == page + 1, "workbench page shortcut " + QString::number(page));
                            capture("workbench-" + QString::number(page));
                            auto* area = qobject_cast<QScrollArea*>(sidePanel_->widget(page));
                            qInfo("workbench page=%d width=%d viewport=%d content=%d minimum=%d horizontal=%d visible=%d",
                                  page, sidePanel_->width(), area->viewport()->width(), area->widget()->width(),
                                  area->widget()->minimumSizeHint().width(), area->horizontalScrollBar()->maximum(),
                                  area->horizontalScrollBar()->isVisible());
                            check(area->horizontalScrollBar()->maximum() == area->horizontalScrollBar()->minimum(),
                                  "functional page has no horizontal overflow " + QString::number(page));
                            QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                            check(cardQuick_->isVisible(), "navigation returns to overview");
                            check(panelNavigation_->rect().contains(panelNavigation_->tabRect(page + 1)), "functional navigation target fits");
                            QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(page + 1).center());
                            check(sidePanel_->isVisible() && sidePanel_->currentIndex() == page, "visible functional navigation " + QString::number(page));
                            QTest::mouseClick(overviewButton_, Qt::LeftButton);
                            check(cardQuick_->isVisible() && panelNavigation_->currentIndex() == 0, "overview entry opens overview");
                        }
                        click("panelClassic");
                        check(sidePanel_->isVisible(), "overview configuration entry");
                        QTest::keyClick(this, Qt::Key_F, Qt::ControlModifier);
                        check(parameterSearch_->hasFocus(), "Ctrl+F configuration search focus");
                        QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                        check(cardQaState().value("experiment") == frozen, "navigation preserves experiment");
                        QJsonArray focus;
                        overviewButton_->setFocus();
                        for (int i = 0; i != 64; ++i) {
                            QTest::keyClick(QApplication::focusWidget(), Qt::Key_Tab);
                            QTest::qWait(10);
                            auto* widget = QApplication::focusWidget();
                            check(widget && widget->isVisible() && !sidePanel_->isAncestorOf(widget), "Tab never enters hidden functional pages");
                            focus.append(QJsonObject{{"widget", widget->objectName()},
                                                     { "item",
                                                       cardQuick_->quickWindow()->activeFocusItem() ? cardQuick_->quickWindow()->activeFocusItem()->objectName() : QString {} }});
                            if (i >= 11 && widget == cardQuick_)
                                break;
                        }
                        report["tabPath"] = focus;
                        check(std::any_of(focus.begin(), focus.end(), [](const auto& entry) {
                                  return entry.toObject().value("widget").toString() == "cardQuickWidget";
                              }),
                              "Tab enters actual Quick widget");
                        auto* editor = revealCardItem("parameterMassEditor");
                        QTest::mouseClick(cardQuick_, Qt::LeftButton, Qt::NoModifier,
                                          editor->mapToScene(QPointF(editor->width() / 2, editor->height() / 2)).toPoint());
                        QTest::keyClick(cardQuick_, Qt::Key_Home);
                        QTest::keyClick(cardQuick_, Qt::Key_End);
                        const auto camera = scene_->cameraState();
                        QTest::keyClick(cardQuick_, Qt::Key_Left);
                        check(scene_->cameraState() == camera, "editing arrow never changes camera");
                        QTest::qWait(60);
                        const auto overviewScroll = cardItem("cardScroll")->property("contentY").toDouble();
                        const auto draftMass = mass_->value();
                        QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                        QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                        QTest::qWait(60);
                        check(cardQuick_->quickWindow()->activeFocusItem() == editor, "Quick operation focus restored");
                        check(std::abs(cardItem("cardScroll")->property("contentY").toDouble() - overviewScroll) < 1 && mass_->value() == draftMass, "overview scroll and draft retained");
                        scene_->setFocus();
                        QTest::keyClick(scene_, Qt::Key_Left);
                        check(scene_->cameraState() != camera, "viewport key works only at viewport focus");
                        scene_->setCameraState(camera);
                        QTest::keyClick(this, Qt::Key_F, Qt::ControlModifier);
                        QTest::keyClicks(parameterSearch_, "mass");
                        QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                        QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                        check(parameterSearch_->hasFocus() && parameterSearch_->text() == "mass", "configuration search context restored");
                        parameterSearch_->clear();
                        QTest::mouseClick(panelNavigation_, Qt::LeftButton, Qt::NoModifier, panelNavigation_->tabRect(panelStack_->currentWidget() == cardQuick_ ? sidePanel_->currentIndex() + 1 : 0).center());
                        QTest::keyClick(QApplication::focusWidget(), Qt::Key_Backtab);
                        check(QApplication::focusWidget()->isVisible(), "Shift+Tab visible focus");
                        if (!dynamicPath.isEmpty()) {
                            edit("parameterGradeEditor", "0");
                            click("setupApply");
                            struct JournalGate {
                                std::mutex mutex;
                                std::condition_variable ready;
                                bool armed = false, released = false;
                                std::atomic_llong entered{0}, exited{0};
                                void arm() {
                                    std::lock_guard lock(mutex);
                                    armed = true;
                                    released = false;
                                    entered = 0;
                                    exited = 0;
                                }
                                void release() {
                                    std::lock_guard lock(mutex);
                                    armed = false;
                                    released = true;
                                    ready.notify_all();
                                }
                            };
                            const auto gate = std::make_shared<JournalGate>();
                            const auto clockNs = [] { return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); };
                            check(loadDynamic(dynamicPath, 60002, [gate, clockNs](std::uint64_t) {
                                      std::unique_lock lock(gate->mutex);
                                      if (!gate->armed)
                                          return;
                                      gate->entered = clockNs();
                                      if (!gate->ready.wait_for(lock, 5s, [&] { return gate->released; }))
                                          throw std::runtime_error("Controlled QA journal gate timed out");
                                      gate->exited = clockNs();
                                  }),
                                  "real dynamic import");
                            gate->arm();
                            refresh();
                            const auto identity = session_->dynamicIdentity().canonicalSha256;
                            check(!cardBridge_->ui().value("parametersEnabled").toBool() && !cardBridge_->number("mass", 1800), "dynamic controls reject edits");
                            click("runStep", true);
                            cardQaWait([gate] { return gate->entered.load() != 0; });
                            report["pendingObservation"] = QJsonObject{{"journalEnteredNs", QString::number(gate->entered.load())}, {"journalExitedNs", QString::number(gate->exited.load())}, {"clickReturnedNs", QString::number(clockNs())}, {"stableAfterClick", session_->stable()}, {"startEnabledAfterClick", startButton_->isEnabled()}, { "resetEnabledAfterClick",
                                                                                                                                                                                                                                                                                                                                                   resetButton_->isEnabled() }};
                            report["dynamicInFlight"] = pendingState();
                            check(gate->entered.load() != 0 && gate->exited.load() == 0 && !session_->stable() && !startButton_->isEnabled() && !resetButton_->isEnabled() &&
                                      !cardBridge_->command("start"),
                                  "real dynamic in-flight commands rejected");
                            disabledClick("runStart", true);
                            gate->release();
                            cardQaWait([this] { return session_->stable() && session_->snapshot().timeS > 0; });
                            gate->arm();
                            click("runReset", true);
                            cardQaWait([gate] { return gate->entered.load() != 0; });
                            check(dynamicResetPending_ && !session_->stable() && !cardBridge_->command("reset"), "dynamic reset awaits worker confirmation");
                            report["dynamicResetPending"] = pendingState();
                            gate->release();
                            cardQaWait([this] { return session_->stable() && session_->snapshot().status == RunStatus::Ready; });
                            refresh();
                            check(session_->dynamicIdentity().canonicalSha256 == identity && session_->snapshot().timeS == 0, "dynamic reset preserves frozen identity");
                            report["dynamic"] = cardQaState();
                            click("runStart");
                            cardQaWait([this] { return session_->stable() && session_->snapshot().status == RunStatus::Completed; });
                            refresh();
                            check(!startButton_->isEnabled() && !stepButton_->isEnabled() && resetButton_->isEnabled(), "Completed requires reset");
                            report["completed"] = cardQaState();
                            disabledClick("runStart");
                            disabledClick("runStep");
                            click("runReset");
                            cardQaWait([this] { return session_->stable() && session_->snapshot().status == RunStatus::Ready; });
                            const auto failJournal = std::make_shared<std::atomic_bool>(false);
                            check(loadDynamic(dynamicPath, 60002, [failJournal](std::uint64_t) {
                                      if (failJournal->load())
                                          throw std::runtime_error("native QA journal failure");
                                  }),
                                  "real journal failure fixture import");
                            failJournal->store(true);
                            bool failureDialogObserved = false;
                            QTimer failureDialog;
                            failureDialog.setInterval(10);
                            connect(&failureDialog, &QTimer::timeout, this, [&] {
                                auto* dialog = qobject_cast<QMessageBox*>(QApplication::activeModalWidget());
                                if (!dialog || !dialog->isVisible() || !dialog->text().contains("native QA journal failure"))
                                    return;
                                report["journalFailureDialog"] = dialog->text();
                                failureDialogObserved = true;
                                QTest::keyClick(dialog, Qt::Key_Return);
                            });
                            failureDialog.start();
                            refresh();
                            click("runStep");
                            failureDialog.stop();
                            check(failureDialogObserved, "actual journal failure dialog acknowledged by QtTest");
                            cardQaWait([this] { return session_->stable() && session_->snapshot().status == RunStatus::Failed; });
                            refresh();
                            check(!startButton_->isEnabled() && !stepButton_->isEnabled() && resetButton_->isEnabled() &&
                                      !cardBridge_->ui().value("diagnostic").toString().isEmpty(),
                                  "Failed retains diagnostic and requires reset");
                            report["failed"] = cardQaState();
                            disabledClick("runStart");
                            disabledClick("runStep");
                            failJournal->store(false);
                            click("runReset");
                            cardQaWait([this] { return session_->stable() && session_->snapshot().status == RunStatus::Ready; });
                            refresh();
                        }
                        capture("cards-final");
                    }
                }
                report["functionalityPassed"] = true;
                report["passed"] = layoutsPassed;
                if (!layoutsPassed) {
                    report["error"] = "requested logical window size honored";
                    report["pending"] = "Required logical client size not honored; functional QA continued at the actual window sizes.";
                    result = 6;
                }
            } catch (const std::exception& error) {
                report["error"] = QString::fromUtf8(error.what());
                qCritical("Card QA failed: %s", error.what());
                grab().save(QDir(directory).filePath("failure.png"));
                result = 6;
            }
            report["checks"] = checks;
            report["actions"] = actions;
            report["captures"] = captures;
            report["layouts"] = layouts;
            report["layoutsPassed"] = layoutsPassed;
            report["layoutDiagnostic"] = layoutsPassed ? QString{} : QStringLiteral("Required logical client size not honored; see actual/available/frame geometry. This dimension gate remains failed.");
            try {
                report["finalState"] = cardQaState();
            } catch (const std::exception& error) {
                report["stateReadError"] = QString::fromUtf8(error.what());
                report["passed"] = false;
                result = 6;
            }
            const auto name = expectFallback ? "fallback.json" : explode ? "explode.json"
                                                                         : "card-ui.json";
            QSaveFile file(QDir(directory).filePath(name));
            const auto bytes = QJsonDocument(report).toJson();
            if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit()) {
                qCritical("Cannot commit native QA JSON: %s", qPrintable(file.errorString()));
                result = 7;
            }
            QApplication::exit(result);
        });
    }
#endif
    bool loadDynamic(const QString& path, std::size_t capacity = 60002,
                     const vehicle::app::testing::DynamicJournalHook& hook = {}) {
        try {
            if (!session_->stable())
                throw std::runtime_error("Import rejected: running/queued/in-flight commands");
            if (grade_->value() != 0)
                throw std::invalid_argument("dynamic does not support nonzero roadGrade; set demo grade to 0 before importing strict flat-road JSON");
            auto prepared = vehicle::app::prepareDynamic(std::filesystem::path(path.toStdWString()));
            auto next = std::make_unique<SimulationSession>(std::move(prepared), capacity, hook);
            if (!session_->stable())
                throw std::runtime_error("Import rejected: boundary changed");
            session_ = std::move(next);
            clearDisplay();
            notice_->setText(QStringLiteral("合成配置导入成功；unvalidated（不代表车型验证）。"));
            refresh();
            return true;
        } catch (const std::exception& e) {
            notice_->setText(QStringLiteral("导入失败 / 旧会话保持：") + QString::fromUtf8(e.what()));
            return false;
        }
    }
    void autostart() { session_->command(SimulationSession::Command::Start); }
    PairedWindow* openPaired() {
        if (session_->isDynamic())
            throw std::invalid_argument("双车对比目前只支持 legacy / extended 直线模型；dynamic 不支持。原会话保持原样。");
        vehicle::app::RunRequest frozen;
        frozen.config = session_->config();
        if (const auto& extended = session_->extendedConfig()) {
            frozen.extendedModel = true;
            frozen.extended = *extended;
        }
        // Copy only immutable applied configuration. No form controls or
        // commands cross the window boundary; original worker is unaffected.
        auto* comparison = new PairedWindow(std::move(frozen), this);
        comparison->setAttribute(Qt::WA_DeleteOnClose);
        comparison->show();
        return comparison;
    }
    void pairedSmoke(const QString& directory) {
        const auto before = session_->snapshot();
        // Deliberately leave unapplied edits. The child must still inherit
        // the existing session configuration, and must never start its parent.
        const double mass = session_->config().massKg;
        mass_->setValue(mass + 123);
        auto* child = openPaired();
        auto* check = new QTimer(this);
        connect(check, &QTimer::timeout, this, [this, before, mass, directory] {
            const auto after = session_->snapshot();
            if (after.timeS != before.timeS || after.speedMps != before.speedMps || after.status != before.status ||
                session_->config().massKg != mass) {
                qCritical("paired smoke changed original single-car experiment");
                QApplication::exit(4);
            }
            const auto manifestPath = std::filesystem::path(directory.toStdWString()) / "A.csv.manifest.json";
            if (std::filesystem::exists(std::filesystem::path(directory.toStdWString()) / "comparison.json")) {
                try {
                    const auto child = vehicle::app::parseOptions(vehicle::app::readManifest(manifestPath).options);
                    if (child.config.massKg != mass)
                        throw std::runtime_error("comparison inherited unapplied mass edit");
                } catch (const std::exception& error) {
                    qCritical("paired original-session smoke: %s", error.what());
                    QApplication::exit(4);
                }
            }
        });
        check->start(10);
        child->smoke(directory);
    }
    void useLegacy() {
        model_->setCurrentIndex(1);
        resetSession();
    }
    void useElectric() {
        powertrain_->setCurrentIndex(0);
        resetSession();
    }
    void useScenario(int index) {
        scenario_->setCurrentIndex(std::clamp(index, 0, scenario_->count() - 1));
        resetSession();
    }
    void hotInitialCondition() {
        engineInitial_->setValue(125);
        tireInitial_->setValue(95);
        resetSession();
    }
    void useTunnel() { sceneMode_->setCurrentIndex(1); }
    void showTunnelControls() {
        if (tunnelDialog_) {
            tunnelDialog_->raise();
            tunnelDialog_->activateWindow();
            return;
        }
        auto* dialog = new QDialog(this);
        tunnelDialog_ = dialog;
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        dialog->setWindowTitle(QStringLiteral("风洞工况与实测数据"));
        dialog->resize(680, 640);
        auto* layout = new QVBoxLayout(dialog);
        auto* mode = new QComboBox(dialog);
        mode->setObjectName("tunnelCondition");
        mode->setAccessibleName(QStringLiteral("风洞工况"));
        mode->addItems({QStringLiteral("道路模拟 · 接受快照 / assumed 烟流"), QStringLiteral("实测切片 · 1:4 参考模型 / unvalidated")});
        mode->setCurrentIndex(scene_->tunnelMode() == vehicle::display::TunnelMode::MeasuredSlice ? 1 : 0);
        layout->addWidget(mode);
        auto* slices = new QComboBox(dialog);
        slices->setAccessibleName(QStringLiteral("已导入源坐标切片，不插值 v"));
        layout->addWidget(slices);
        auto* summary = new QLabel(dialog);
        summary->setWordWrap(true);
        summary->setTextInteractionFlags(Qt::TextSelectableByMouse | Qt::TextSelectableByKeyboard);
        summary->setFocusPolicy(Qt::StrongFocus);
        auto* sourceScroll = new QScrollArea(dialog);
        sourceScroll->setWidgetResizable(true);
        sourceScroll->setAccessibleName(QStringLiteral("实测来源与显示边界详情"));
        sourceScroll->setWidget(summary);
        layout->addWidget(sourceScroll, 1);
        auto* import = new QPushButton(QStringLiteral("导入 DAT / flow.json（可多选）…"), dialog);
        auto* clear = new QPushButton(QStringLiteral("清除实测数据"), dialog);
        auto* play = new QPushButton(QStringLiteral("播放切片"), dialog);
        auto* pause = new QPushButton(QStringLiteral("暂停切片"), dialog);
        auto* reset = new QPushButton(QStringLiteral("重置显示时钟"), dialog);
        auto* cancel = new QPushButton(QStringLiteral("取消导入"), dialog);
        layout->addWidget(new vehicle::desktop::ActionBar({import, clear, play, pause, reset, cancel}, dialog));
        const auto refreshPanel = [this, slices, summary, play, pause, reset, mode, cancel] {
            const QSignalBlocker blocker(slices);
            slices->clear();
            slices->addItems(scene_->meanFlowSlices());
            slices->setCurrentIndex(scene_->selectedMeanFlow());
            const bool measured = mode->currentIndex() == 1;
            summary->setText((measured ? QString{} : QStringLiteral("道路模拟：轮转取接受快照，地面带取道路位移。\n来流、道路速度与轮转速分开显示；不修改实验状态。\n风机固定安装，转速为有界 assumed 视觉比例；横风不移动硬件。\n切片播放时钟独立于车辆求解时钟。\n\n实测资料：\n")) + scene_->meanFlowSummary());
            play->setEnabled(measured && slices->count() > 0 && !scene_->meanFlowPlaying());
            pause->setEnabled(scene_->meanFlowPlaying());
            reset->setEnabled(measured && slices->count() > 0);
            cancel->setEnabled(scene_->meanFlowImportBusy());
        };
        scene_->meanFlowChanged = [guard = QPointer<QDialog>(dialog), refreshPanel] {if(guard)refreshPanel(); };
        connect(mode, &QComboBox::currentIndexChanged, dialog, [this, refreshPanel](int index) {
            sceneMode_->setCurrentIndex(1);
            scene_->setTunnelMode(index == 1 ? vehicle::display::TunnelMode::MeasuredSlice : vehicle::display::TunnelMode::RoadSimulation);
            refreshPanel();
        });
        connect(slices, &QComboBox::currentIndexChanged, dialog, [this, refreshPanel](int index) {scene_->selectMeanFlow(index);refreshPanel(); });
        connect(import, &QPushButton::clicked, dialog, [this, dialog, refreshPanel] {
            const auto paths = QFileDialog::getOpenFileNames(dialog, QStringLiteral("导入登记的实测流场"), {}, QStringLiteral("实测流场 (*.dat *.DAT *.json)"));
            if (!paths.empty())
                scene_->importMeanFlows(paths);
            refreshPanel();
        });
        connect(clear, &QPushButton::clicked, dialog, [this, refreshPanel] {scene_->clearMeanFlows();refreshPanel(); });
        connect(play, &QPushButton::clicked, dialog, [this, refreshPanel] {scene_->playMeanFlow(true);refreshPanel(); });
        connect(pause, &QPushButton::clicked, dialog, [this, refreshPanel] {scene_->playMeanFlow(false);refreshPanel(); });
        connect(reset, &QPushButton::clicked, dialog, [this, refreshPanel] {scene_->resetMeanFlow();refreshPanel(); });
        connect(cancel, &QPushButton::clicked, dialog, [this] { scene_->cancelMeanFlowImport(); });
        connect(dialog, &QDialog::finished, this, [this] {
            scene_->meanFlowChanged = {};
            scene_->cancelMeanFlowImport();
            scene_->playMeanFlow(false);
        });
        auto* close = new QPushButton(QStringLiteral("关闭"), dialog);
        connect(close, &QPushButton::clicked, dialog, &QDialog::accept);
        layout->addWidget(close);
        sceneMode_->setCurrentIndex(1);
        refreshPanel();
        dialog->show();
    }
    void useView(int view) { scene_->setInspectionView(view); }
    void useWind(double value) {
        wind_->setValue(std::clamp(value, -30., 30.));
        resetSession();
    }
    void useDensity(int density) { flowDensity_->setCurrentIndex(std::clamp(density, 1, 3) - 1); }
    void dynamicSmoke(const QString& configPath, const QString& directory) {
        dynamicSmokeActive_ = true;
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create dynamic smoke directory");
        auto phase = std::make_shared<int>(0);
        auto report = std::make_shared<QJsonObject>();
        auto poll = new QTimer(this);
        auto clock = std::make_shared<QElapsedTimer>();
        clock->start();
        connect(poll, &QTimer::timeout, this, [this, configPath, directory, phase, report, clock, poll] {
            const auto check = [](bool b, const char* text) {
                if (!b)
                    throw std::runtime_error(text);
            };
            const auto screenshot = [&](const char* name) {
                refresh();
                centralWidget()->layout()->activate();
                repaint();
                scene_->repaint();
                check(grab().save(QDir(directory).filePath(QString::fromLatin1(name))), "Dynamic screenshot save failed");
            };
            try {
                check(clock->elapsed() < 15000, "Dynamic smoke timed out (bounded, not performance acceptance)");
                if (*phase == 0) {
                    check(loadDynamic(configPath), "Dynamic GUI import failed");
                    refresh();
                    const auto before = session_->frame();
                    const auto hash = session_->dynamicIdentity().rawSha256;
                    check(before.dynamic && before.dynamic->recordedSamples == 1 &&
                              before.motion.timeS == 0 && before.motion.status == RunStatus::Ready,
                          "Import t0 missing");
                    check(!bodyGroup_->isEnabled() && !mass_->isEnabled() && !engineInitial_->isEnabled() &&
                              bodyGroup_->isHidden() && !saveButton_->isEnabled() && !plot_->engineAvailable,
                          "Dynamic capability/config controls not gated");
                    (*report)["config_controls_disabled"] = !bodyGroup_->isEnabled();
                    (*report)["demo_config_hidden"] = bodyGroup_->isHidden();
                    (*report)["structure_legend"] = structureLegend_->text();
                    (*report)["engine_plot_available"] = plot_->engineAvailable;
                    (*report)["initial_panel"] = fuelPanel_->text();
                    (*report)["frozen_text"] = frozen_->text();
                    check(status_->toolTip() == status_->text(), "Dynamic status tooltip is stale");
                    screenshot("initial.png");
                    check(fuelPanel_->grab().save(QDir(directory).filePath("fuelpanel.png")), "Fuel panel screenshot failed");
                    // Explicit, non-secret temporary bad JSON; same GUI load path.
                    QSaveFile bad(QDir(directory).filePath("invalid synthetic.json"));
                    const QByteArray bytes("{\"unknown\":true}\n");
                    check(bad.open(QIODevice::WriteOnly) && bad.write(bytes) == bytes.size() && bad.commit(), "Bad fixture write failed");
                    check(!loadDynamic(bad.fileName()) &&
                              session_->dynamicIdentity().rawSha256 == hash &&
                              std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(session_->frame().dynamic->snapshot.fuel) ==
                                  std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(before.dynamic->snapshot.fuel),
                          "Bad import replaced old session");
                    (*report)["bad_import_notice"] = notice_->text();
                    (*report)["bad_import_preserved"] = session_->dynamicIdentity().rawSha256 == hash;
                    screenshot("bad-import.png");
                    bool rejected = false;
                    try {
                        exportCsv(QDir(directory).filePath("premature.csv"));
                    } catch (const std::exception&) {
                        rejected = true;
                    }
                    check(rejected && !QFile::exists(QDir(directory).filePath("premature.csv")), "Ready export not rejected");
                    (*report)["ready_export_rejected"] = rejected;
                    stepButton_->click();
                    *phase = 1;
                    return;
                }
                if (!session_->stable())
                    return;
                refresh();
                const auto frame = session_->frame();
                check(frame.dynamic.has_value() && frame.motion.status != RunStatus::Failed, "Dynamic worker failed");
                if (*phase == 1) {
                    check(frame.motion.timeS == session_->dynamicConfig().chassis.base.stepS &&
                              frame.motion.status == RunStatus::Paused && frame.dynamic->recordedSamples == 2,
                          "Manual public step missing");
                    (*report)["single_step_time_s"] = frame.motion.timeS;
                    (*report)["single_step_panel"] = fuelPanel_->text();
                    screenshot("single-step.png");
                    pauseButton_->click();
                    *phase = 2;
                } else if (*phase == 2) {
                    check(frame.motion.timeS == session_->dynamicConfig().chassis.base.stepS, "Pause advanced solver");
                    (*report)["pause_time_s"] = frame.motion.timeS;
                    screenshot("paused.png");
                    resetButton_->click();
                    *phase = 3;
                } else if (*phase == 3) {
                    check(frame.motion.timeS == 0 && frame.motion.status == RunStatus::Ready &&
                              frame.dynamic->recordedSamples == 1 &&
                              notice_->text().contains(QStringLiteral("重置完成")),
                          "Frozen reset failed");
                    (*report)["reset_time_s"] = frame.motion.timeS;
                    (*report)["reset_panel"] = fuelPanel_->text();
                    screenshot("reset.png");
                    startButton_->click();
                    // Running/queued boundary must refuse replacement, reset and export.
                    check(!loadDynamic(configPath), "Running/queued import not rejected");
                    (*report)["running_import_notice"] = notice_->text();
                    bool resetRejected = false, exportRejected = false;
                    try {
                        resetSession();
                    } catch (const std::exception&) {
                        resetRejected = true;
                    }
                    try {
                        exportCsv(QDir(directory).filePath("running.csv"));
                    } catch (const std::exception&) {
                        exportRejected = true;
                    }
                    check(resetRejected && exportRejected, "Running/queued reset/export not rejected");
                    (*report)["running_reset_rejected"] = resetRejected;
                    (*report)["running_export_rejected"] = exportRejected;
                    pauseButton_->click();
                    *phase = 4;
                } else if (*phase == 4) {
                    check(frame.motion.status == RunStatus::Paused, "Pause command not applied");
                    stepButton_->click();
                    *phase = 5;
                } else if (*phase == 5) {
                    check(frame.motion.status == RunStatus::Paused, "Mixed manual schedule not paused");
                    startButton_->click();
                    *phase = 6;
                } else if (*phase == 6) {
                    if (frame.motion.status != RunStatus::Completed)
                        return;
                    check(frame.dynamic->recordingComplete && saveButton_->isEnabled() &&
                              scene_->isValid() && scene_->frameCount > 0,
                          "Completed Qt record/GL not ready");
                    const auto a = std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(frame.extended->fuel);
                    const auto f = std::get<vehicle::fuel::AvailableFuel>(a->endpoint.fuel);
                    bool fileRejected = false;
                    try {
                        exportCsv(QDir(directory).filePath("missing directory/result.csv"));
                    } catch (const std::exception&) {
                        fileRejected = true;
                    }
                    check(fileRejected && notice_->text().contains(QStringLiteral("封存失败")), "File failure not visible");
                    (*report)["file_failure_notice"] = notice_->text();
                    screenshot("file-failure.png");
                    const auto out = QDir(directory).filePath("desktop.csv");
                    exportCsv(out); // Identical GUI export handler, recorded journal only.
                    const auto after = std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(session_->frame().extended->fuel);
                    check(after == a && after->stageEvaluations == a->stageEvaluations, "Export reran solver");
                    screenshot("completed.png");
                    scene_->showStructure = true;
                    screenshot("structure.png");
                    scene_->showStructure = false;
                    (*report)["passed"] = frame.dynamic->recordingComplete && after == a && scene_->isValid();
                    (*report)["opengl_valid"] = scene_->isValid();
                    (*report)["frames"] = static_cast<int>(scene_->frameCount);
                    (*report)["time_s"] = frame.motion.timeS;
                    (*report)["generation"] = static_cast<qint64>(a->generation);
                    (*report)["stage_evaluations"] = static_cast<qint64>(a->stageEvaluations);
                    (*report)["recorded_samples"] = static_cast<qint64>(frame.dynamic->recordedSamples);
                    (*report)["fuel_rate_kg_s"] = f.fuelRateKgS;
                    (*report)["consumed_fuel_kg"] = a->consumedFuelKg;
                    (*report)["remaining_fuel_kg"] = a->remainingFuelKg;
                    (*report)["shaft_W"] = a->endpoint.mechanical.shaftPowerW;
                    (*report)["rear_W"] = a->endpoint.mechanical.rearPowerW;
                    (*report)["engine_thermal_boost_supported"] = frame.extended->engineThermalAndBoostSupported;
                    (*report)["gear_index_applicable"] = frame.extended->gearIndexApplicable;
                    (*report)["completed_panel"] = fuelPanel_->text();
                    (*report)["export_notice"] = notice_->text();
                    (*report)["csv"] = out;
                    (*report)["validation"] = "unvalidated";
                    QSaveFile file(QDir(directory).filePath("dynamic-smoke.json"));
                    const auto bytes = QJsonDocument(*report).toJson();
                    check(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "Dynamic smoke report write failed");
                    poll->stop();
                    QApplication::exit(0);
                }
            } catch (const std::exception& e) {
                poll->stop();
                qCritical("Dynamic Qt smoke failed: %s", e.what());
                QApplication::exit(4);
            }
        });
        poll->start(50);
    }
    void dynamicFailureSmoke(const QString& configPath, const QString& directory) {
        dynamicFailureSmokeActive_ = true;
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create failure smoke directory");
        auto phase = std::make_shared<int>(0);
        auto report = std::make_shared<QJsonObject>();
        auto failReset = std::make_shared<std::atomic_bool>(false);
        auto identity = std::make_shared<std::string>();
        auto poll = new QTimer(this);
        auto clock = std::make_shared<QElapsedTimer>();
        clock->start();
        connect(poll, &QTimer::timeout, this, [this, configPath, directory, phase, report, failReset, identity, poll, clock] {
            const auto check = [](bool b, const char* text) {
                if (!b)
                    throw std::runtime_error(text);
            };
            const auto fuel = [](const vehicle::ExtendedSnapshot& s) -> const vehicle::DynamicFuelAvailable& {
                return *std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(s.fuel);
            };
            const auto screenshot = [&](const char* name) {
                refresh();
                centralWidget()->layout()->activate();
                scene_->showStructure = true;
                scene_->repaint();
                check(grab().save(QDir(directory).filePath(QString::fromLatin1(name))), "Failure smoke screenshot failed");
            };
            try {
                check(clock->elapsed() < 15000, "Failure recovery smoke timed out");
                if (*phase == 0) {
                    // Existing application journal seam: legal t0, next true accepted
                    // step exceeds capacity. Hook only injects a later reset failure.
                    check(loadDynamic(configPath, 1, [failReset](std::uint64_t g) {
                              if (g == 0 && failReset->load())
                                  throw std::runtime_error("smoke reset t0 journal failure");
                          }),
                          "Failure fixture import failed");
                    const auto initial = session_->frame();
                    check(initial.motion.status == RunStatus::Ready && initial.dynamic->recordedSamples == 1 &&
                              fuel(initial.dynamic->snapshot).generation == 0,
                          "Failure fixture t0 invalid");
                    *identity = session_->dynamicIdentity().rawSha256;
                    session_->queueBatchForSmoke({SimulationSession::Command::Step, SimulationSession::Command::Pause,
                                                  SimulationSession::Command::Start});
                    *phase = 1;
                    return;
                }
                if (!session_->stable())
                    return;
                refresh();
                const auto f = session_->frame();
                if (*phase == 1) {
                    check(f.motion.status == RunStatus::Failed && f.dynamic->recordingFailed &&
                              !f.dynamic->recordingComplete && !session_->error().empty() &&
                              fuel(f.dynamic->lastAccepted).generation == 1 &&
                              fuel(*f.dynamic->lastRecorded).generation == 0 &&
                              fuel(f.dynamic->snapshot).consumedFuelKg == fuel(f.dynamic->lastAccepted).consumedFuelKg &&
                              f.dynamic->recordedSamples == 1 && !saveButton_->isEnabled(),
                          "Failed batch lost state/record boundary or did not drain");
                    (*report)["failed_status"] = static_cast<int>(f.motion.status);
                    (*report)["failed_stable"] = session_->stable();
                    (*report)["last_accepted"] = static_cast<qint64>(fuel(f.dynamic->lastAccepted).generation);
                    (*report)["last_recorded"] = static_cast<qint64>(fuel(*f.dynamic->lastRecorded).generation);
                    (*report)["accepted_consumed_kg"] = fuel(f.dynamic->lastAccepted).consumedFuelKg;
                    (*report)["diagnostic"] = QString::fromStdString(session_->error());
                    bool rejected = false;
                    try {
                        exportCsv(QDir(directory).filePath("failed.csv"));
                    } catch (const std::exception&) {
                        rejected = true;
                    }
                    check(rejected && !QFile::exists(QDir(directory).filePath("failed.csv")), "Failed export was success-shaped");
                    (*report)["failed_export_rejected"] = rejected;
                    screenshot("failed-recording.png");
                    *failReset = true;
                    resetSession();
                    check(notice_->text().contains(QStringLiteral("已请求")) &&
                              !notice_->text().contains(QStringLiteral("重置完成")),
                          "Reset enqueue announced success");
                    (*report)["reset_requested_notice"] = notice_->text();
                    *phase = 2;
                } else if (*phase == 2) {
                    check(f.motion.status == RunStatus::Failed && f.dynamic->recordingFailed &&
                              notice_->text().contains(QStringLiteral("重置失败")) &&
                              !notice_->text().contains(QStringLiteral("重置完成")),
                          "Reset recording failure announced success");
                    (*report)["reset_failure_notice"] = notice_->text();
                    screenshot("reset-failed.png");
                    *failReset = false;
                    resetSession();
                    *phase = 3;
                } else if (*phase == 3 || *phase == 5) {
                    check(f.motion.status == RunStatus::Ready && f.dynamic->recordedSamples == 1 &&
                              fuel(f.dynamic->snapshot).generation == 0 && session_->error().empty() &&
                              session_->dynamicIdentity().rawSha256 == *identity &&
                              notice_->text().contains(QStringLiteral("重置完成")),
                          "Live worker reset did not establish frozen Ready generation 0");
                    if (*phase == 3) {
                        (*report)["reset_status"] = static_cast<int>(f.motion.status);
                        (*report)["reset_generation"] = static_cast<qint64>(fuel(f.dynamic->snapshot).generation);
                        (*report)["reset_stable"] = session_->stable();
                        (*report)["reset_completed_notice"] = notice_->text();
                        screenshot("recovered-ready.png");
                        check(loadDynamic(configPath), "Import after failed recovery rejected");
                        (*report)["import_after_recovery"] = session_->dynamicIdentity().rawSha256 == *identity;
                        // Exercise the per-command exception, not just step()'s
                        // internally captured solver/recording failure.
                        session_->queueBatchForSmoke({SimulationSession::Command::Start, SimulationSession::Command::Step,
                                                      SimulationSession::Command::Pause});
                        *phase = 4;
                    } else {
                        (*report)["command_exception_reset_notice"] = notice_->text();
                        check(loadDynamic(configPath), "Import after command failure recovery rejected");
                        resetSession(true);
                        check(!session_->isDynamic() && session_->snapshot().status == RunStatus::Ready &&
                                  !bodyGroup_->isHidden() && bodyGroup_->isEnabled(),
                              "Return demo after recovery failed");
                        (*report)["returned_demo"] = !session_->isDynamic();
                        screenshot("returned-demo.png");
                        (*report)["passed"] = true; // Only after all real worker/UI checks.
                        (*report)["validation"] = "unvalidated";
                        QSaveFile file(QDir(directory).filePath("failure-recovery-smoke.json"));
                        const auto bytes = QJsonDocument(*report).toJson();
                        check(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(),
                              "Failure smoke report write failed");
                        poll->stop();
                        QApplication::exit(0);
                    }
                } else if (*phase == 4) {
                    check(f.motion.status == RunStatus::Failed &&
                              session_->error().find("Single step requires non-running boundary") != std::string::npos &&
                              fuel(f.dynamic->lastAccepted).generation == 0 &&
                              fuel(*f.dynamic->lastRecorded).generation == 0 &&
                              f.dynamic->recordedSamples == 1 && !saveButton_->isEnabled(),
                          "Command exception killed worker or fabricated/advanced state");
                    (*report)["command_exception_diagnostic"] = QString::fromStdString(session_->error());
                    (*report)["command_exception_stable"] = session_->stable();
                    screenshot("failed-command.png");
                    resetSession();
                    *phase = 5;
                }
            } catch (const std::exception& e) {
                poll->stop();
                qCritical("Dynamic failure recovery smoke failed: %s", e.what());
                QApplication::exit(4);
            }
        });
        poll->start(50);
    }
    void smoke(const QString& directory) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create smoke directory");
        QTimer::singleShot(600, this, [this] { autostart(); });
        QTimer::singleShot(2200, this, [this] { session_->command(SimulationSession::Command::Pause); });
        QTimer::singleShot(2500, this, [this] {
            smokePaused_ = session_->snapshot();
            scene_->repaint();
            pausedFrame_ = scene_->grab().toImage();
        });
        QTimer::singleShot(2600, this, [this] {
            scene_->repaint();
            pauseFrozen_ = session_->snapshot().timeS == smokePaused_.timeS && scene_->grab().toImage() == pausedFrame_;
        });
        QTimer::singleShot(2700, this, [this] {
            session_->command(SimulationSession::Command::Step);
        });
        QTimer::singleShot(2900, this, [this, directory] {
            try {
                const auto state = session_->snapshot();
                const bool advanced = std::abs(state.timeS - smokePaused_.timeS - 0.001) < 1e-9;
                const bool okay = scene_->isValid() && scene_->frameCount > 0 && state.timeS > 0 && pauseFrozen_ && state.status == RunStatus::Paused && advanced && session_->error().empty();
                exportCsv(QDir(directory).filePath("desktop.csv"));
                if (!grab().save(QDir(directory).filePath("desktop.png")))
                    throw std::runtime_error("Screenshot save failed");
                scene_->showStructure = true;
                scene_->repaint();
                if (!grab().save(QDir(directory).filePath("structure.png")))
                    throw std::runtime_error("Structure screenshot save failed");
                scene_->showStructure = false;
                scene_->showThermal = false;
                scene_->showAirflow = false;
                scene_->repaint();
                if (!grab().save(QDir(directory).filePath("bodywork.png")))
                    throw std::runtime_error("Bodywork screenshot save failed");
                if (!grab().save(QDir(directory).filePath("neutral-body.png")))
                    throw std::runtime_error("Neutral body screenshot save failed");
#if VEHICLE_INTERNAL_ORIGINAL_BODY
                bodyStyle_->setCurrentIndex(1);
                scene_->repaint();
                if (!grab().save(QDir(directory).filePath("original-body.png")))
                    throw std::runtime_error("Original body screenshot save failed");
                bodyStyle_->setCurrentIndex(0);
                scene_->repaint();
#endif
                // Software evidence of the displayed ledger, not a data/model validation.
                QSaveFile ledger(QDir(directory).filePath("provenance-ledger.txt"));
                const auto ledgerBytes = provenanceLedger().toUtf8();
                if (!ledger.open(QIODevice::WriteOnly) || ledger.write(ledgerBytes) != ledgerBytes.size() || !ledger.commit())
                    throw std::runtime_error("Provenance ledger save failed");
                scene_->setInspectionView(1);
                scene_->repaint();
                if (!grab().save(QDir(directory).filePath("rear.png")))
                    throw std::runtime_error("Rear screenshot save failed");
                scene_->showStructure = true;
                scene_->setInspectionView(2);
                scene_->repaint();
                if (!grab().save(QDir(directory).filePath("interior.png")))
                    throw std::runtime_error("Interior screenshot save failed");
                scene_->setInspectionView(0);
                QJsonObject report{{"passed", okay}, {"opengl_valid", scene_->isValid()}, {"frames", static_cast<int>(scene_->frameCount)}, {"time_s", state.timeS}, {"speed_m_s", state.speedMps}, {"single_step_verified", advanced}, {"pause_frame_frozen", pauseFrozen_}, {"validation", "unvalidated"}, {"error", QString::fromStdString(session_->error())}};
                report.insert("original_body_available", bool(VEHICLE_INTERNAL_ORIGINAL_BODY));
                if (const auto e = session_->frame().extended) {
                    report.insert("model", "extended");
                    report.insert("front_tire_K", e->axles[0].tireTemperatureK);
                    report.insert("rear_tire_K", e->axles[1].tireTemperatureK);
                    report.insert("relative_air_m_s", e->relativeAirSpeedMps);
                    report.insert("front_drive_torque_Nm", e->axles[0].driveTorqueNm);
                    report.insert("rear_drive_torque_Nm", e->axles[1].driveTorqueNm);
                    report.insert("front_drive_fraction", e->frontDriveTorqueFraction);
                    report.insert("mechanical_residual_J", e->mechanicalEnergyResidualJ);
                    report.insert("thermal_residual_J", e->thermalEnergyResidualJ);
                    if (!scene_->electric)
                        report.insert("engine_K", e->engineTemperatureK);
                } else
                    report.insert("model", "legacy");
                QSaveFile file(QDir(directory).filePath("desktop-smoke.json"));
                if (!file.open(QIODevice::WriteOnly) || file.write(QJsonDocument(report).toJson()) < 0 || !file.commit())
                    throw std::runtime_error("Smoke report write failed");
                QApplication::exit(okay ? 0 : 4);
            } catch (const std::exception& error) {
                qCritical("Desktop smoke failed: %s", error.what());
                QApplication::exit(4);
            }
        });
    }
    // Native layout regression and screenshots. This changes only test inputs
    // through the same controls as a user; captures are never scientific evidence.
    void checkWorkbenchViews() {
        const auto before = session_->snapshot();
        const auto pressure = scene_->pressureSummary();
        const auto mass = session_->config().massKg;
        const auto recordCount = [this] { return session_->extendedConfig() ? session_->extendedRecords().size() : session_->records().size(); };
        const auto records = recordCount();
        const char* names[] = {"viewPresetStructure", "viewPresetPower", "viewPresetSurface", "stopViewMotion"};
        for (const auto* name : names) {
            auto* button = findChild<QPushButton*>(QString::fromLatin1(name));
            if (!button)
                throw std::runtime_error("Workbench view preset missing");
            button->click();
            if (session_->snapshot().timeS != before.timeS || session_->config().massKg != mass ||
                recordCount() != records || scene_->pressureSummary() != pressure)
                throw std::runtime_error("View preset modified experiment/pressure identity");
        }
        if (scene_->showStructure || scene_->showPowerFlow || scene_->turntable())
            throw std::runtime_error("Surface preset or stop motion did not apply");
    }
    void checkWorkbenchPlot() {
        SpeedPlot probe;
        Snapshot sample{};
        for (int i = 0; i <= 600; ++i) {
            sample.timeS = i * .01;
            sample.speedMps = 10;
            probe.append(sample);
        }
        const auto before = probe.samples;
        probe.windowS = 5;
        probe.showSpeed = false;
        probe.showTemperature = false;
        probe.append(sample);
        if (probe.samples != before || probe.samples.size() != 600)
            throw std::runtime_error("Plot filters changed samples or duplicate was appended");
        sample.timeS = 0;
        probe.append(sample);
        if (probe.samples.size() != 1)
            throw std::runtime_error("Plot rewind did not clear previous timeline");
        auto* range = findChild<QComboBox*>(QStringLiteral("plotTimeWindow"));
        auto* speed = findChild<QCheckBox*>(QStringLiteral("plotShowSpeed"));
        auto* heat = findChild<QCheckBox*>(QStringLiteral("plotShowTemperature"));
        if (!range || !speed || !heat)
            throw std::runtime_error("Plot controls missing");
        const auto sessionTime = session_->snapshot().timeS;
        range->setCurrentIndex(0);
        speed->setChecked(false);
        heat->setChecked(false);
        if (plot_->windowS != 5 || plot_->showSpeed || plot_->showTemperature || session_->snapshot().timeS != sessionTime)
            throw std::runtime_error("Plot control wiring changed simulation or failed");
        range->setCurrentIndex(2);
        speed->setChecked(true);
        heat->setChecked(true);
    }
    void checkWorkbenchEvidence() {
        const auto before = session_->snapshot();
        auto* button = findChild<QPushButton*>(QStringLiteral("copyFrozenLedger"));
        if (!button || !capabilities_->text().contains(QStringLiteral("侧倾")) ||
            !capabilities_->text().contains(QStringLiteral("不参与求解")))
            throw std::runtime_error("Capability boundaries or source action missing");
        auto saved = std::make_unique<QMimeData>();
        auto* clipboard = QApplication::clipboard();
        if (const auto* original = clipboard->mimeData())
            for (const auto& format : original->formats())
                saved->setData(format, original->data(format));
        button->click();
        const bool copied = clipboard->text() == provenanceLedger();
        clipboard->setMimeData(saved.release());
        if (!copied || session_->snapshot().timeS != before.timeS)
            throw std::runtime_error("Copy must use frozen source ledger without changing experiment");
    }
    void workbenchQa(const QString& directory) {
        if (QFileInfo::exists(directory) || !QDir().mkpath(directory))
            throw std::runtime_error("Workbench QA requires a new output directory");
        QTimer::singleShot(400, this, [this, directory] {
            QJsonObject report{{"passed", false}, {"scientificStatus", "unvalidated"}};
            int exitCode = 0;
            try {
                const auto check = [](bool ok, const char* message) {
                    if (!ok)
                        throw std::runtime_error(message);
                };
                const auto waitFor = [](const auto& predicate) {
                    QElapsedTimer elapsed;
                    elapsed.start();
                    while (!predicate()) {
                        if (elapsed.elapsed() > 5000)
                            throw std::runtime_error("Workbench QA stable-boundary timeout");
                        QEventLoop loop;
                        QTimer::singleShot(5, &loop, &QEventLoop::quit);
                        loop.exec();
                    }
                };
                check(scene_->isValid(), "OpenGL context unavailable");
                check(sidePanel_->count() == 4, "Expected four workflow pages");
                const double original = mass_->value();
                mass_->setValue(original + 50);
                check(draft_.changedCount() > 0 && session_->config().massKg == original, "Draft leaked into frozen config");
                parameterSearch_->setText("kg");
                check(!mass_->isHidden() && initial_->isHidden(), "Parameter filter not applied");
                parameterSearch_->clear();
                discardDraft_->click();
                check(mass_->value() == original && draft_.changedCount() == 0, "Discard did not restore applied values");
                report["draftRestored"] = true;
                mass_->setValue(original + 50);
                stepButton_->click();
                waitFor([this] { return session_->stable() && session_->snapshot().timeS > 0; });
                refresh();
                check(session_->config().massKg == original + 50 && draft_.changedCount() == 0,
                      "Ready Step did not apply current draft");
                check(session_->extendedRecords().size() == 2, "Single step must preserve initialization and one accepted step");
                report["readyStepApplied"] = true;
                const double firstTime = session_->snapshot().timeS;
                stepButton_->click();
                waitFor([this, firstTime] { return session_->stable() && session_->snapshot().timeS > firstTime; });
                refresh();
                check(session_->extendedRecords().size() == 3 && session_->config().massKg == original + 50,
                      "Paused Step reset the frozen experiment");
                report["pausedStepPreserved"] = true;
                exportCsv(QDir(directory).filePath("accepted.csv"));
                checkWorkbenchViews();
                report["viewIsolation"] = true;
                checkWorkbenchPlot();
                report["plotControls"] = true;
                checkWorkbenchEvidence();
                report["sourceCopy"] = true;
                resetSession();
                resize(1200, 800);
                panelToggle_->setChecked(true);
                QJsonArray frames;
                for (int page = configPage; page <= evidencePage; ++page) {
                    sidePanel_->setCurrentIndex(page);
                    QEventLoop settle;
                    QTimer::singleShot(80, &settle, &QEventLoop::quit);
                    settle.exec();
                    const auto name = QStringLiteral("workspace-%1.png").arg(page + 1);
                    check(grab().save(QDir(directory).filePath(name)), "Workspace capture failed");
                    frames.append(name);
                }
                report["frames"] = frames;
                report["openGLValid"] = scene_->isValid();
                report["passed"] = true;
            } catch (const std::exception& error) {
                report["error"] = QString::fromUtf8(error.what());
                qCritical("Workbench QA failed: %s", error.what());
                exitCode = 6;
            }
            QSaveFile file(QDir(directory).filePath("workbench.json"));
            const auto bytes = QJsonDocument(report).toJson();
            if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
                exitCode = 7;
            QApplication::exit(exitCode);
        });
    }
    CfdJobPanel* showCfdJobPanel() {
        if (cfdJobPanel_) {
            if (cfdJobPanel_->environmentReady()) {
                if (cfdJobDialog_) {
                    cfdJobDialog_->show();
                    cfdJobDialog_->raise();
                }
                return cfdJobPanel_;
            }
            // A closed panel is replaced explicitly; pending deletions are safe
            // because QPointer clears on destruction.
            if (cfdJobDialog_) {
                cfdJobDialog_->close();
                cfdJobDialog_->deleteLater();
            }
            cfdJobDialog_.clear();
            cfdJobPanel_.clear();
        }
        auto* dialog = new QDialog(this);
        dialog->setObjectName(QStringLiteral("cfdJobDialog"));
        dialog->setWindowTitle(QStringLiteral("CFD 作业（本地服务）"));
        dialog->resize(780, 580);
        auto* layout = new QVBoxLayout(dialog);
        auto* panel = new CfdJobPanel(resolveCfdJobSetup(), dialog);
        layout->addWidget(panel);
        dialog->setAttribute(Qt::WA_DeleteOnClose);
        cfdJobDialog_ = dialog;
        cfdJobPanel_ = panel;
        dialog->show();
        return panel;
    }
    void cfdJobQa(const QString& directory) {
        if (QFileInfo::exists(directory) || !QDir().mkpath(directory))
            throw std::runtime_error("CFD job QA requires a new output directory");
        const auto first = qEnvironmentVariable("VEHICLE_CFD_QA_JOB");
        const auto second = qEnvironmentVariable("VEHICLE_CFD_QA_JOB2");
        if (first.isEmpty() || second.isEmpty())
            throw std::runtime_error("CFD job QA requires VEHICLE_CFD_QA_JOB and VEHICLE_CFD_QA_JOB2");
        QTimer::singleShot(400, this, [this, directory, first, second] {
            struct Capture {
                QJsonArray actions, audit;
                int started = 0, settled = 0, ready = 0, ticks = 0;
            };
            const auto capture = std::make_shared<Capture>();
            QJsonObject report{{"passed", false}, {"scientificStatus", "unvalidated"}, {"nativeSolverLaunches", 0}, {"externalTools", "explicit python -m tools.cfd.job; no solver/WSL"}};
            QJsonArray checks;
            int exitCode = 0;
            try {
                const auto check = [&checks](bool ok, const QString& name) {
                    checks.append(QJsonObject{{"name", name}, {"passed", ok}});
                    if (!ok)
                        throw std::runtime_error(name.toStdString());
                };
                const auto pump = [](int ms) {
                    QEventLoop loop;
                    QTimer::singleShot(ms, &loop, &QEventLoop::quit);
                    loop.exec();
                };
                const auto waitFor = [&pump](const auto& predicate, int limitMs) {
                    QElapsedTimer timer;
                    timer.start();
                    while (!predicate()) {
                        if (timer.elapsed() > limitMs)
                            return false;
                        pump(5);
                    }
                    return true;
                };
                const auto readBytes = [](const QString& path) {
                    QFile file(path);
                    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray{};
                };
                QTimer heartbeat;
                connect(&heartbeat, &QTimer::timeout, this, [capture] { ++capture->ticks; });
                heartbeat.start(10);
                const auto attach = [this, capture](CfdJobPanel* target) {
                    auto* client = target->client();
                    connect(client, &vehicle::desktop::CfdJobClient::requestStarted, this,
                            [capture](vehicle::desktop::CfdJobReply reply) {
                                ++capture->started;
                                capture->audit.append(QJsonObject{{"phase", "started"},
                                                                  {"requestId", qint64(reply.requestId)},
                                                                  {"action", int(reply.action)},
                                                                  {"stale", reply.stale}});
                            });
                    connect(client, &vehicle::desktop::CfdJobClient::requestSettled, this,
                            [capture](vehicle::desktop::CfdJobReply reply) {
                                ++capture->settled;
                                capture->audit.append(QJsonObject{{"phase", "settled"},
                                                                  {"requestId", qint64(reply.requestId)},
                                                                  {"action", int(reply.action)},
                                                                  {"stale", reply.stale},
                                                                  {"exit", reply.exitCode},
                                                                  {"outcome", int(reply.outcome)}});
                            });
                    connect(client, &vehicle::desktop::CfdJobClient::replyReady, this,
                            [capture](vehicle::desktop::CfdJobReply reply) {
                                ++capture->ready;
                                capture->actions.append(QJsonObject{{"requestId", qint64(reply.requestId)},
                                                                    {"action", int(reply.action)},
                                                                    {"exit", reply.exitCode},
                                                                    {"outcome", int(reply.outcome)},
                                                                    {"report", reply.report}});
                            });
                };
                auto* panel = showCfdJobPanel();
                check(panel != nullptr, "cfd-job panel opened");
                check(panel->environmentReady(), "explicit python/service environment ready");
                attach(panel);
                QString error;
                check(panel->selectJobFile(first, &error), QStringLiteral("select first job: %1").arg(error));
                const auto firstBytes = readBytes(first);
                const auto run = [&](CfdJobPanel* target, vehicle::desktop::CfdJobAction action, const QString& label) {
                    const int before = capture->actions.size();
                    const auto id = target->request(action);
                    check(id != 0, label + QStringLiteral(" request accepted"));
                    check(waitFor([capture, before] { return capture->actions.size() > before; }, 40000),
                          label + QStringLiteral(" reply delivered"));
                    const auto reply = capture->actions.last().toObject();
                    check(reply.value("requestId").toInteger() == qint64(id), label + QStringLiteral(" reply bound to id"));
                    check(reply.value("outcome").toInt() == int(vehicle::desktop::CfdJobReply::Outcome::Report),
                          label + QStringLiteral(" report outcome"));
                    return reply;
                };
                using Action = vehicle::desktop::CfdJobAction;
                auto* preflightButton = panel->findChild<QPushButton*>(QStringLiteral("cfdJobPreflight"));
                check(preflightButton != nullptr, "preflight button found");
                const int preflightBefore = capture->actions.size();
                preflightButton->click();
                check(waitFor([capture, preflightBefore] { return capture->actions.size() > preflightBefore; }, 40000),
                      "preflight button reply delivered");
                const auto preflight = capture->actions.last().toObject();
                check(panel->lastRequestId() != 0 &&
                          preflight.value("requestId").toInteger() == qint64(panel->lastRequestId()),
                      "button reply equals the request id returned by request()");
                check(preflight.value("outcome").toInt() == int(vehicle::desktop::CfdJobReply::Outcome::Report),
                      "preflight report outcome");
                check(preflight.value("exit").toInt() == 3 &&
                          preflight.value("report").toObject().value("status").toString() == "blocked",
                      "preflight blocked through the real button");
                bool preflightStartedAudited = false, preflightSettledAudited = false;
                for (const auto& value : capture->audit) {
                    const auto entry = value.toObject();
                    if (entry.value("requestId").toInteger() != preflight.value("requestId").toInteger())
                        continue;
                    preflightStartedAudited =
                        preflightStartedAudited || entry.value("phase").toString() == "started";
                    preflightSettledAudited =
                        preflightSettledAudited || entry.value("phase").toString() == "settled";
                }
                check(preflightStartedAudited && preflightSettledAudited,
                      "button-driven preflight reply bound to its request id");
                const auto startReply = run(panel, Action::Start, "start");
                check(startReply.value("exit").toInt() == 3 &&
                          startReply.value("report").toObject().value("status").toString() == "blocked",
                      "start cannot bypass authority gate");
                const auto statusReply = run(panel, Action::Status, "status");
                check(statusReply.value("report").toObject().contains("execution") &&
                          statusReply.value("report").toObject().contains("recording"),
                      "status reports execution/recording separately");
                const auto cancelReply = run(panel, Action::Cancel, "cancel");
                if (auto* dialog = qobject_cast<QDialog*>(panel->window()))
                    check(dialog->grab().save(QDir(directory).filePath("cfd-job-panel-after-cancel.png")),
                          "cancel-state capture");
                const auto cancelReport = cancelReply.value("report").toObject();
                check(cancelReply.value("exit").toInt() == 8 && cancelReport.value("execution").toString() == "unknown" &&
                          cancelReport.value("signalsSent").toInt(-1) == 0 && !cancelReport.contains("cleanupConfirmed"),
                      "cancel stays unknown without owned cleanup proof");
                const auto continueReply = run(panel, Action::Continue, "continue");
                check(continueReply.value("exit").toInt() == 3 &&
                          continueReply.value("report").toObject().value("newRunCreated").toBool(true) == false,
                      "continue does not create an unauthorized run");
                check(readBytes(first) == firstBytes, "frozen job bytes preserved by all actions");
                check(capture->ticks > 0, "event loop responsive while CLI children ran");
                const auto rapidSettledStart = capture->settled;
                const auto rapidActionsStart = capture->actions.size();
                check(panel->request(Action::Status) != 0 && panel->request(Action::Cancel) != 0,
                      "rapid same-run requests accepted");
                check(waitFor([capture, rapidSettledStart] {
                          return capture->settled >= rapidSettledStart + 2 && capture->ready >= 1;
                      },
                              30000),
                      "rapid requests settle");
                QJsonObject statusSettled, cancelSettled;
                for (const auto& value : capture->audit) {
                    const auto entry = value.toObject();
                    if (entry.value("phase").toString() == "settled" && entry.value("requestId").toInteger() > 0) {
                        if (entry.value("action").toInt() == int(Action::Status))
                            statusSettled = entry;
                        if (entry.value("action").toInt() == int(Action::Cancel))
                            cancelSettled = entry;
                    }
                }
                check(statusSettled.value("stale").toBool(false) && cancelSettled.contains("stale") &&
                          !cancelSettled.value("stale").toBool(true),
                      "superseded status is stale; newest cancel is current");
                check(capture->actions.size() == rapidActionsStart + 1,
                      "only newest rapid reply is delivered to the panel");
                check(capture->actions.last().toObject().value("action").toInt() == int(Action::Cancel),
                      "newest rapid reply is the cancel");
                const auto switchSettledStart = capture->settled;
                const auto switchReadyStart = capture->ready;
                check(panel->selectJobFile(first, &error), "reselect first job for case switch");
                check(panel->request(Action::Preflight) != 0, "case-switch request submitted");
                check(panel->selectJobFile(second, &error), "switch to second job");
                const auto secondBytes = readBytes(second);
                check(waitFor([capture, switchSettledStart] { return capture->settled >= switchSettledStart + 1; }, 30000),
                      "old-case request settles");
                check(capture->ready == switchReadyStart, "stale old-case reply never reaches the panel");
                panel->closeClient();
                if (auto* dialog = qobject_cast<QDialog*>(panel->window()))
                    dialog->close();
                pump(150);
                auto* reopened = showCfdJobPanel();
                check(reopened != nullptr && reopened->environmentReady(), "panel reopens with a fresh client");
                attach(reopened);
                check(reopened->selectJobFile(second, &error), "select second job after reopen");
                const auto reopenedReply = run(reopened, Action::Status, "reopened status");
                check(reopenedReply.value("outcome").toInt() == int(vehicle::desktop::CfdJobReply::Outcome::Report),
                      "reopened panel still issues real requests");
                check(readBytes(second) == secondBytes, "second job bytes preserved across reopened actions");
                CfdJobPanelSetup missingSetup;
                missingSetup.diagnostic = QStringLiteral("CFD 作业环境未就绪：缺少或无效 VEHICLE_CFD_PYTHON。");
                CfdJobPanel missingPanel(missingSetup);
                missingPanel.resize(720, 320);
                missingPanel.show();
                pump(80);
                check(!missingPanel.environmentReady(), "missing environment panel is disabled");
                check(missingPanel.request(Action::Status) == 0, "missing environment refuses requests");
                check(missingPanel.grab().save(QDir(directory).filePath("cfd-job-missing-environment.png")),
                      "missing environment capture");
                const auto malformed = QDir(directory).filePath("malformed-job.json");
                {
                    QFile file(malformed);
                    check(file.open(QIODevice::WriteOnly) && file.write("{not json") == 9 && file.flush(),
                          "malformed job fixture written");
                }
                QString malformedError;
                check(!reopened->selectJobFile(malformed, &malformedError) && !malformedError.isEmpty(),
                      "malformed job rejected by panel");
                const double beforeStep = session_->snapshot().timeS;
                stepButton_->click();
                check(waitFor([this, beforeStep] { return session_->stable() && session_->snapshot().timeS > beforeStep; }, 15000),
                      "simulation session remains usable after CFD panel");
                if (auto* dialog = qobject_cast<QDialog*>(reopened->window())) {
                    check(dialog->grab().save(QDir(directory).filePath("cfd-job-panel.png")), "panel capture");
                    reopened->closeClient();
                    dialog->close();
                    pump(100);
                }
                report["checks"] = checks;
                report["actions"] = capture->actions;
                report["audit"] = capture->audit;
                report["timerTicksWhileChildrenRunning"] = capture->ticks;
                report["passed"] = true;
                report["note"] = "software Qt panel + real local CLI reports only; no solver, no science admission";
            } catch (const std::exception& error) {
                report["error"] = QString::fromUtf8(error.what());
                report["checks"] = checks;
                qCritical("CFD job QA failed: %s", error.what());
                exitCode = 6;
            }
            QSaveFile file(QDir(directory).filePath("cfd-job.json"));
            const auto bytes = QJsonDocument(report).toJson();
            if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
                exitCode = 7;
            QApplication::exit(exitCode);
        });
    }
    void cfdFieldQa(const QString& directory) {
        if (QFileInfo::exists(directory) || !QDir().mkpath(directory))
            throw std::runtime_error("CFD field QA requires a new output directory");
        const auto fieldPath = qEnvironmentVariable("VEHICLE_CFD_QA_FIELD");
        const auto invalidPath = qEnvironmentVariable("VEHICLE_CFD_QA_INVALID");
        const auto loadsPath = qEnvironmentVariable("VEHICLE_CFD_QA_LOADS");
        const bool fixture = qEnvironmentVariableIsSet("VEHICLE_CFD_QA_FIXTURE");
        QTimer::singleShot(400, this, [this, directory, fieldPath, invalidPath, loadsPath, fixture] {
            QJsonObject report{{"passed", false}, {"scientificStatus", "unvalidated"}, {"solverRun", false}, {"wrenchApplied", false}, {"fixture", false}, {"fixtureDeclared", fixture}, {"nativeSolverLaunches", 0}};
            QJsonArray checks, samples, actions;
            int exitCode = 0;
            try {
                const auto check = [&checks](bool ok, const QString& name) {
                    checks.append(QJsonObject{{"name", name}, {"passed", ok}});
                    if (!ok)
                        throw std::runtime_error(name.toStdString());
                };
                check(!fieldPath.isEmpty(), "VEHICLE_CFD_QA_FIELD frozen surface path required");
                scene_->importPressure(fieldPath);
                const auto field = scene_->pressureField();
                check(field != nullptr && !field->field.triangles.empty(), "frozen pressure surface loaded");
                check(!field->sha256.isEmpty() && !field->fileName.isEmpty(), "surface file name/SHA256 present");
                check(vehicle::pressure::matches(field->field, scene_->bodyProfile, false),
                      "surface geometry matches the displayed shell");
                check(field->field.provenance == "assumed" || field->field.provenance == "estimated" ||
                          field->field.provenance == "calibrated" || field->field.provenance == "measured" ||
                          field->field.provenance == "official_spec",
                      "declared provenance known");
                check(std::isfinite(field->field.triangles.front().pressurePa) &&
                          field->result.minimumPa <= field->result.maximumPa,
                      "finite ordered pressure range");
                const auto scale = scene_->pressureScale();
                check(scale.has_value(), "pressure color scale available");
                const auto color = scene_->pressureFaceColor(0);
                check(color.has_value(), "selected face painted");
                const auto lastFace = field->field.triangles.size() - 1;
                const auto lastColor = scene_->pressureFaceColor(lastFace);
                check(lastColor.has_value(), "last face painted");
                for (const std::size_t face : {std::size_t(0), lastFace}) {
                    const auto expected = vehicle::display::scientific::map(
                        field->field.triangles[face].pressurePa, *scale);
                    const auto painted = scene_->pressureFaceColor(face);
                    check(painted && painted->red == expected.color.red && painted->green == expected.color.green &&
                              painted->blue == expected.color.blue,
                          "per-face color matches the frozen Pa value");
                    samples.append(QJsonObject{{"kind", "face"},
                                               {"faceIndex", qint64(face)},
                                               {"pressurePa", field->field.triangles[face].pressurePa},
                                               {"legendFraction", vehicle::pressure::colorFraction(
                                                                      field->field.triangles[face].pressurePa,
                                                                      field->result)},
                                               {"rgb", QJsonArray{qRound(painted->red * 255),
                                                                  qRound(painted->green * 255),
                                                                  qRound(painted->blue * 255)}}});
                }
                scene_->setInspectionView(2);
                const auto provenance = QString::fromStdString(field->field.provenance);
                const auto sourceReference = QString::fromStdString(field->field.sourceReference);
                const bool fixtureDerived =
                    provenance == "assumed" || provenance == "estimated" ||
                    sourceReference.contains("synthetic", Qt::CaseInsensitive) ||
                    sourceReference.contains("fixture", Qt::CaseInsensitive);
                report["fixtureDerived"] = fixtureDerived;
                report["fixture"] = fixture || fixtureDerived;
                check(grab().save(QDir(directory).filePath("cfd-field-valid.png")), "valid field capture");
                samples.append(QJsonObject{{"kind", "surface"},
                                           {"fileName", field->fileName},
                                           {"sha256", field->sha256},
                                           {"bodyId", QString::fromStdString(field->field.bodyId)},
                                           {"geometryVersion", QString::fromStdString(field->field.geometryVersion)},
                                           {"provenance", QString::fromStdString(field->field.provenance)},
                                           {"faceCount", qint64(field->field.triangles.size())},
                                           {"faceIndex", 0},
                                           {"facePressurePa", field->field.triangles.front().pressurePa},
                                           {"minimumPa", field->result.minimumPa},
                                           {"maximumPa", field->result.maximumPa},
                                           {"legendFraction", vehicle::pressure::colorFraction(
                                                                  field->field.triangles.front().pressurePa, field->result)}});
                actions.append(QJsonObject{{"action", "import_frozen_surface"}, {"mask", "partial_surface"}, {"appliedForce", false}});
                if (!loadsPath.isEmpty()) {
                    QFile loads(loadsPath);
                    check(loads.open(QIODevice::ReadOnly), "frozen load history opens");
                    auto lines = QString::fromUtf8(loads.readAll()).split('\n', Qt::SkipEmptyParts);
                    lines.replaceInStrings(QStringLiteral("\r"), QString());
                    check(lines.size() >= 2, "load history has a header and rows");
                    const auto header = lines.front().split(',');
                    check(header.size() >= 2, "load history columns present");
                    QJsonArray rows;
                    for (int index = 1; index < lines.size(); ++index) {
                        const auto cells = lines[index].split(',');
                        check(cells.size() == header.size(), "load history row width matches header");
                        QJsonArray row;
                        for (const auto& cell : cells) {
                            bool ok = false;
                            const double value = cell.toDouble(&ok);
                            check(ok && std::isfinite(value), "load history numeric finite values");
                            row.append(value);
                        }
                        if (index == 1 || index == lines.size() - 1)
                            rows.append(row);
                    }
                    check(!rows.isEmpty(), "load history sampled");
                    samples.append(QJsonObject{{"kind", "loadHistory"}, {"path", loadsPath}, {"columns", QJsonArray::fromStringList(header)}, {"firstRow", rows.first()}, {"lastRow", rows.last()}});
                    actions.append(QJsonObject{{"action", "inspect_load_history"}, {"appliedForce", false}});
                } else {
                    report["loadHistory"] = "NOT-RUN";
                }
                const auto frozenSha = field->sha256;
                const auto summaryBeforeMask = scene_->pressureSummary();
                scene_->showPressure = false;
                scene_->update();
                check(scene_->pressureField() && scene_->pressureField()->sha256 == frozenSha,
                      "mask toggle keeps the frozen field");
                check(scene_->pressureSummary() == summaryBeforeMask,
                      "mask toggle cannot alter loads or provenance");
                report["maskSummaryUnchanged"] = true;
                scene_->showPressure = true;
                actions.append(QJsonObject{{"action", "toggle_pressure_mask"}, {"appliedForce", false}});
                scene_->bodyProfile = vehicle::display::BodyProfile::Coupe;
                check(!scene_->pressureScale() && !scene_->pressureFaceColor(0),
                      "geometry switch discards the old display generation");
                scene_->bodyProfile = vehicle::display::BodyProfile::Fastback;
                scene_->importPressure(fieldPath);
                check(scene_->pressureField() && scene_->pressureField()->sha256 == frozenSha,
                      "re-import after geometry switch restores the exact frozen surface");
                actions.append(QJsonObject{{"action", "switch_geometry_and_reimport"}, {"appliedForce", false}});
                if (!invalidPath.isEmpty()) {
                    const int samplesBeforeInvalid = samples.size();
                    scene_->importPressure(invalidPath);
                    check(!scene_->pressureField(), "invalid surface leaves no stale field");
                    check(!scene_->pressureSummary().contains(frozenSha),
                          "invalid import does not keep old surface values");
                    check(!scene_->pressureScale(), "invalid values are not drawn");
                    report["invalidFieldRejected"] = true;
                    report["samplesBeforeInvalid"] = samplesBeforeInvalid;
                    report["staleSurfaceShaAbsent"] = true;
                    samples = QJsonArray{};
                    actions.append(QJsonObject{{"action", "reject_invalid_surface"}, {"appliedForce", false}});
                    check(grab().save(QDir(directory).filePath("cfd-field-invalid.png")),
                          "invalid field capture");
                }
                report["checks"] = checks;
                report["samples"] = samples;
                report["actions"] = actions;
                report["passed"] = true;
                report["note"] = "Qt inspection of frozen pressure/load artifacts only; no solver, no force application, scientific unvalidated";
            } catch (const std::exception& error) {
                report["error"] = QString::fromUtf8(error.what());
                report["checks"] = checks;
                report["samples"] = samples;
                qCritical("CFD field QA failed: %s", error.what());
                exitCode = 6;
            }
            QSaveFile file(QDir(directory).filePath("cfd-field-qa.json"));
            const auto bytes = QJsonDocument(report).toJson();
            if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
                exitCode = 7;
            QApplication::exit(exitCode);
        });
    }
    void cfdMapQa(const QString& directory) {
        if (QFileInfo::exists(directory) || !QDir().mkpath(directory))
            throw std::runtime_error("CFD map QA requires a new output directory");
        const auto mapPath = qEnvironmentVariable("VEHICLE_CFD_QA_MAP");
        QTimer::singleShot(400, this, [this, directory, mapPath] {
            QJsonObject report{{"passed", false}, {"scientificStatus", "unvalidated"}, {"solverRun", false}, {"wrenchApplied", false}, {"completeMapReplay", "NOT-RUN"}, {"reason", "G-PORTS/DES-038 handoff missing: no complete mechanical consumer"}, {"nativeSolverLaunches", 0}};
            QJsonArray checks, actions;
            int exitCode = 0;
            try {
                const auto check = [&checks](bool ok, const QString& name) {
                    checks.append(QJsonObject{{"name", name}, {"passed", ok}});
                    if (!ok)
                        throw std::runtime_error(name.toStdString());
                };
                check(!mapPath.isEmpty(), "VEHICLE_CFD_QA_MAP frozen stage map path required");
                const std::filesystem::path source(mapPath.toUtf8().constData());
                const auto frozen = vehicle::app::freezeStageAeromap(source);
                check(frozen.format == "aeromap-component-cell-2", "stage map format frozen");
                check(frozen.sourceSha256.size() == 64 && frozen.evidenceSha256.size() == 64 &&
                          frozen.sha256 == frozen.sourceSha256,
                      "frozen source/evidence SHA256 identity");
                check(frozen.stageAxes.size() == 6, "six explicit axes frozen");
                check(frozen.hasQPoint, "Q reference point frozen");
                check(frozen.policy == (frozen.stageMapEligible ? "scientific" : "exploratory"),
                      "frozen policy is consistent with the map eligibility declaration");
                check(!frozen.stageMapEligible || frozen.policy == "scientific",
                      "eligible map must keep the scientific policy");
                report["fixture"] = !frozen.stageMapEligible;
                actions.append(QJsonObject{{"action", "freeze_stage_map"}, {"completeConsumer", false}});
                vehicle::app::Manifest record;
                record.manifestSchema = vehicle::identity::manifest2;
                record.entryPoint = "cli";
                record.model = "extended";
                record.modelVersion = vehicle::identity::mapped.version;
                record.csvSchema = vehicle::identity::mapped.csvSchema;
                record.integrator = vehicle::identity::mapped.integrator;
                record.stepS = 0.01;
                record.csvFile = "missing.csv";
                record.csvBytes = 0;
                record.csvSha256 = std::string(64, '0');
                record.executionStatus = "completed";
                record.scientificValidation = "unvalidated";
                record.replayable = false;
                record.aeromap = frozen;
                const auto recordPath = QDir(directory).filePath("stage-record.json");
                vehicle::app::writeManifest(record, std::filesystem::path(recordPath.toUtf8().constData()));
                actions.append(QJsonObject{{"action", "export_stage_record"}, {"path", recordPath}});
                QJsonArray axes;
                for (const auto& axis : frozen.stageAxes)
                    axes.append(QJsonObject{{"name", QString::fromStdString(axis.name)},
                                            {"active", axis.active},
                                            {"values", QJsonArray::fromVariantList(
                                                           [&axis] {
                                                               QVariantList values;
                                                               for (double value : axis.values)
                                                                   values.append(value);
                                                               return values;
                                                           }())}});
                report["map"] = QJsonObject{{"format", QString::fromStdString(frozen.format)},
                                            {"sourceSha256", QString::fromStdString(frozen.sourceSha256)},
                                            {"evidenceSha256", QString::fromStdString(frozen.evidenceSha256)},
                                            {"policy", QString::fromStdString(frozen.policy)},
                                            {"mapEligible", frozen.stageMapEligible},
                                            {"qPointBodyM", QJsonArray{frozen.qPointBodyM[0], frozen.qPointBodyM[1],
                                                                       frozen.qPointBodyM[2]}},
                                            {"axes", axes}};
                report["record"] = recordPath;
                check(grab().save(QDir(directory).filePath("cfd-map.png")), "map viewport capture");
                report["checks"] = checks;
                report["actions"] = actions;
                report["passed"] = true;
                report["note"] = "versioned map freeze/export only; complete mechanical replay (G-PORTS/DES-038) and real solver are NOT-RUN";
            } catch (const std::exception& error) {
                report["error"] = QString::fromUtf8(error.what());
                report["checks"] = checks;
                report["actions"] = actions;
                qCritical("CFD map QA failed: %s", error.what());
                exitCode = 6;
            }
            QSaveFile file(QDir(directory).filePath("cfd-map-qa.json"));
            const auto bytes = QJsonDocument(report).toJson();
            if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
                exitCode = 7;
            QApplication::exit(exitCode);
        });
    }
    void windowFitQa(const QString& directory) {
        if (QFileInfo::exists(directory) || !QDir().mkpath(directory))
            throw std::runtime_error("Window fit QA requires a NEW output directory");
        QTimer::singleShot(600, this, [this, directory] {
            const auto available = screen()->availableGeometry();
            const auto geometry = [](const QRect& rectangle) {
                return QJsonObject{{"x", rectangle.x()}, {"y", rectangle.y()}, {"width", rectangle.width()}, {"height", rectangle.height()}};
            };
            const auto initial = frameGeometry();
            const auto expected = QSize(1200, 760);
            const bool supported = availableClientSize().width() >= expected.width() && availableClientSize().height() >= expected.height();
            const bool initialFits = available.contains(initial);
            resize(900, 495);
            QTimer::singleShot(200, this, [this, directory, available, initial, expected, initialFits, supported, geometry] {
                const QRect viewport(scene_->mapTo(this, QPoint{}), scene_->size());
                const bool minimumEnforced = minimumSize() == expected && size() == QSize(900, 495).expandedTo(expected);
                const bool viewportAccessible = scene_->isVisible() && scene_->isValid() && rect().contains(viewport);
                const bool frameFits = available.contains(frameGeometry());
                const bool nativeSaved = screen()->grabWindow(winId()).save(QDir(directory).filePath("window-fit.native.png"));
                const bool passed = initialFits && frameFits && minimumEnforced && viewportAccessible && nativeSaved;
                const QJsonObject report{{"passed", passed}, {"scientificStatus", "unvalidated"}, {"scope", "available-screen geometry only; full logical-size matrix and native pixels are separate gates"}, {"available", geometry(available)}, {"initialFrame", geometry(initial)}, {"frame", geometry(frameGeometry())}, {"viewport", geometry(viewport)}, {"supportedClientArea", supported}, {"initialFits", initialFits}, {"frameFits", frameFits}, {"minimumEnforced", minimumEnforced}, {"viewportAccessible", viewportAccessible}, {"minimumWidth", minimumWidth()}, {"minimumHeight", minimumHeight()}, {"dpr", devicePixelRatioF()}, {"nativeCaptureSaved", nativeSaved}};
                QSaveFile file(QDir(directory).filePath("window-fit.json"));
                const auto bytes = QJsonDocument(report).toJson();
                if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit()) {
                    QApplication::exit(4);
                    return;
                }
                QApplication::exit(!supported ? 77 : passed ? 0
                                                            : 4);
            });
        });
    }
    void uiQa(const QString& directory) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create UI QA directory");
        QTimer::singleShot(400, this, [this, directory] {
            try {
                const auto settle = [] {
                    QEventLoop loop;
                    QTimer::singleShot(120, &loop, &QEventLoop::quit);
                    loop.exec();
                };
                useTunnel();
                useWind(-20);
                useDensity(3);
                scene_->showThermal = false;
                QJsonArray frames;
                bool passed = true;
                bool detailsAccessible = false, noticeVisible = false;
                scene_->setProperty("uiQaDiagnostics", true);
                const auto geometry = [this](const QWidget* widget) {
                    const auto origin = widget->mapTo(this, QPoint{});
                    return QJsonObject{{"x", origin.x()}, {"y", origin.y()}, {"width", widget->width()}, {"height", widget->height()}};
                };
                const auto capture = [this, &directory](const QString& name) {
                    if (!grab().save(QDir(directory).filePath(name)))
                        throw std::runtime_error("UI QA screenshot failed");
                };
                const auto contentChecks = [this](QStringList& failures) {
                    QJsonArray controls;
                    const auto widgets = sidePanel_->findChildren<QWidget*>();
                    for (auto* widget : widgets) {
                        if (!widget->isVisibleTo(sidePanel_))
                            continue;
                        const bool label = qobject_cast<QLabel*>(widget);
                        const bool button = qobject_cast<QPushButton*>(widget);
                        const bool check = qobject_cast<QCheckBox*>(widget);
                        const bool combo = qobject_cast<QComboBox*>(widget);
                        const bool spin = qobject_cast<QDoubleSpinBox*>(widget);
                        const bool input = qobject_cast<QLineEdit*>(widget) &&
                                           !qobject_cast<QAbstractSpinBox*>(widget->parentWidget());
                        if (!label && !button && !check && !combo && !spin && !input)
                            continue;
                        QString text = widget->accessibleName();
                        if (auto* item = qobject_cast<QLabel*>(widget))
                            text = item->text();
                        else if (auto* item = qobject_cast<QAbstractButton*>(widget))
                            text = item->text();
                        else if (auto* item = qobject_cast<QComboBox*>(widget))
                            text = item->currentText();
                        else if (auto* item = qobject_cast<QLineEdit*>(widget))
                            text = item->text().isEmpty() ? item->placeholderText() : item->text();
                        else if (auto* item = qobject_cast<QDoubleSpinBox*>(widget))
                            text = item->text();
                        const auto id = widget->objectName().isEmpty() ? text : widget->objectName();
                        const double pt = widget->font().pointSizeF();
                        if (pt != (widget->objectName() == "metricValue" ? 17 : 11))
                            failures << "font: " + id;
                        bool fits = widget->height() >= widget->fontMetrics().height();
                        if (auto* item = qobject_cast<QLabel*>(widget)) {
                            if (item->text().isEmpty())
                                fits = true;
                            else if (item->hasHeightForWidth())
                                fits = item->height() >= item->heightForWidth(item->width());
                        } else if (button || check)
                            fits = fits && widget->width() >= widget->minimumSizeHint().width();
                        else if (combo || spin)
                            fits = fits && widget->fontMetrics().horizontalAdvance(text) + (combo ? 32 : 28) <= widget->width();
                        if (!fits)
                            failures << "text-clipping: " + id;
                        if (widget->geometry().left() < 0 || widget->geometry().right() >= widget->parentWidget()->width())
                            failures << "horizontal-bounds: " + id;
                        controls.append(QJsonObject{{"id", id}, {"text", text}, {"fontFamily", widget->font().family()}, {"fontPt", pt}, {"fontHeight", widget->fontMetrics().height()}, {"lineSpacing", widget->fontMetrics().lineSpacing()}, {"width", widget->width()}, {"height", widget->height()}, {"enabled", widget->isEnabled()}, {"textFits", fits}});
                    }
                    for (int a = 0; a < widgets.size(); ++a) {
                        auto* first = widgets[a];
                        if (!first->isVisibleTo(sidePanel_) ||
                            !(qobject_cast<QAbstractButton*>(first) || qobject_cast<QLabel*>(first) ||
                              qobject_cast<QComboBox*>(first) || qobject_cast<QDoubleSpinBox*>(first)))
                            continue;
                        for (int b = a + 1; b < widgets.size(); ++b) {
                            auto* second = widgets[b];
                            if (second->parentWidget() == first->parentWidget() && second->isVisibleTo(sidePanel_) &&
                                (qobject_cast<QAbstractButton*>(second) || qobject_cast<QLabel*>(second) ||
                                 qobject_cast<QComboBox*>(second) || qobject_cast<QDoubleSpinBox*>(second)) &&
                                first->geometry().intersects(second->geometry()))
                                failures << "control-overlap: " + first->objectName() + " / " + second->objectName();
                        }
                    }
                    return controls;
                };
                resize(900, 495);
                settle();
                const bool minimumEnforced = minimumSize() == QSize(1200, 760) &&
                                             width() >= 1200 && height() >= 760;
                passed = passed && minimumEnforced;
                const QJsonObject minimumCheck{{"requestedWidth", 900}, {"requestedHeight", 495}, {"actualWidth", width()}, {"actualHeight", height()}, {"minimumWidth", minimumWidth()}, {"minimumHeight", minimumHeight()}, {"passed", minimumEnforced}};
                for (const QSize size : {QSize(1496, 999), QSize(1280, 800), QSize(1200, 760), QSize(1200, 800), QSize(1920, 1080)}) {
                    sidePanel_->setCurrentIndex(0);
                    panelToggle_->setChecked(true);
                    sidebarWidth_ = 360;
                    resize(size);
                    settle();
                    fitSidebar(true);
                    settle();
                    const QSize actual = this->size();
                    scene_->setInspectionView(0);
                    scene_->repaint();
                    const auto image = grab().toImage();
                    const QPoint origin = scene_->mapTo(this, QPoint{});
                    const QRect sceneRect(origin, scene_->size());
                    const QRect visible = scene_->visibleRegion().boundingRect();
                    const bool visibleViewport = scene_->isVisible() && scene_->isValid() &&
                                                 visible.width() == scene_->width() && visible.height() == scene_->height() &&
                                                 rect().contains(sceneRect) && scene_->height() >= size.height() * .4;
                    const bool horizontalHonored = actual.width() == size.width();
                    const bool verticalHonored = actual.height() == size.height();
                    const bool exactSize = horizontalHonored && verticalHonored;
                    const bool sizeCapped = !exactSize;
                    const bool sizeOk = exactSize;
                    const bool pixelsMatchDpr = image.size() == QSize(qRound(width() * devicePixelRatioF()), qRound(height() * devicePixelRatioF()));
                    const auto name = QStringLiteral("window-%1x%2.png").arg(size.width()).arg(size.height());
                    if (image.isNull() || !image.save(QDir(directory).filePath(name)))
                        throw std::runtime_error("UI QA screenshot failed");
                    QStringList failures;
                    const double sceneFraction = double(scene_->width()) / bodySplitter_->width();
                    if (!sizeOk)
                        failures << "requested-client-size-not-honored";
                    if (!visibleViewport)
                        failures << "viewport-not-fully-visible";
                    if (!pixelsMatchDpr)
                        failures << "capture-size-vs-DPR";
                    if (sidePanel_->width() != 360)
                        failures << "initial-sidebar-width";
                    if (sceneFraction < .6)
                        failures << "scene-width-below-60-percent";
                    const int actionHeight = findChild<QWidget*>("experimentActions")->height();
                    const int statusHeight = status_->height();
                    const auto topHud = QJsonArray::fromVariantList(scene_->property("hudLayout").toList());
                    if (topHud.isEmpty())
                        failures << "missing-hud-evidence";
                    for (const auto& band : topHud)
                        if (!band.toObject().value("fits").toBool())
                            failures << "hud-text-overflow";
                    QJsonArray workspaces;
                    for (int page = configPage; page <= evidencePage; ++page) {
                        sidePanel_->setCurrentIndex(page);
                        auto* area = qobject_cast<QScrollArea*>(sidePanel_->widget(page));
                        for (const bool bottom : {false, true}) {
                            area->verticalScrollBar()->setValue(bottom ? area->verticalScrollBar()->maximum() : 0);
                            settle();
                            const auto png = QStringLiteral("window-%1x%2-workspace-%3-%4.png")
                                                 .arg(size.width())
                                                 .arg(size.height())
                                                 .arg(page)
                                                 .arg(bottom ? "bottom" : "top");
                            capture(png);
                            QStringList contentFailures;
                            const auto controls = contentChecks(contentFailures);
                            const int horizontalRange = area->horizontalScrollBar()->maximum() - area->horizontalScrollBar()->minimum();
                            if (horizontalRange != 0)
                                contentFailures << "sidebar-horizontal-scroll";
                            if (findChild<QWidget*>("experimentActions")->height() != actionHeight || status_->height() != statusHeight)
                                contentFailures << "fixed-bars-changed-height";
                            for (auto* button : {startButton_, pauseButton_, stepButton_, resetButton_, saveButton_}) {
                                const QRect r(button->mapTo(this, QPoint{}), button->size());
                                if (!button->isVisible() || !rect().contains(r) || button->focusPolicy() == Qt::NoFocus ||
                                    button->font().pointSizeF() != 11 || button->height() < button->fontMetrics().height() + 18)
                                    contentFailures << "operation-unreachable: " + button->text();
                            }
                            workspaces.append(QJsonObject{{"page", page}, {"scroll", bottom ? "bottom" : "top"}, {"png", png}, {"horizontalRange", horizontalRange}, {"controls", controls}, {"failures", QJsonArray::fromStringList(contentFailures)}, {"passed", contentFailures.isEmpty()}});
                            failures.append(contentFailures);
                        }
                    }
                    sidePanel_->setCurrentIndex(configPage);
                    auto* area = qobject_cast<QScrollArea*>(sidePanel_->widget(configPage));
                    area->verticalScrollBar()->setValue(0);
                    panelToggle_->setChecked(false);
                    settle();
                    const bool collapsed = !sidePanel_->isVisible() && panelToggle_->isVisible() &&
                                           findChild<QLabel*>("validationSummary")->isVisible() && double(scene_->width()) / bodySplitter_->width() >= .6;
                    capture(QStringLiteral("window-%1x%2-collapsed.png").arg(size.width()).arg(size.height()));
                    panelToggle_->setChecked(true);
                    settle();
                    const int restoredDefault = sidePanel_->width();
                    QJsonArray drag;
                    for (int target : {320, 10000}) {
                        auto* handle = bodySplitter_->handle(1);
                        const QPointF local(handle->width() / 2., handle->height() / 2.);
                        const QPointF global = handle->mapToGlobal(local.toPoint());
                        QMouseEvent down(QEvent::MouseButtonPress, local, global, Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
                        QApplication::sendEvent(handle, &down);
                        const int delta = target - sidePanel_->width();
                        const QPointF nextGlobal = global + QPointF(delta, 0);
                        QMouseEvent move(QEvent::MouseMove, local + QPointF(delta, 0), nextGlobal, Qt::NoButton, Qt::LeftButton, Qt::NoModifier);
                        QApplication::sendEvent(handle, &move);
                        QMouseEvent up(QEvent::MouseButtonRelease, local, nextGlobal, Qt::LeftButton, Qt::NoButton, Qt::NoModifier);
                        QApplication::sendEvent(handle, &up);
                        settle();
                        const int adjusted = sidePanel_->width();
                        panelToggle_->setChecked(false);
                        panelToggle_->setChecked(true);
                        settle();
                        const double fraction = double(scene_->width()) / bodySplitter_->width();
                        const bool ok = adjusted == sidePanel_->width() && fraction >= .6 &&
                                        (target == 320 ? adjusted == 320 : adjusted == sidePanel_->maximumWidth());
                        drag.append(QJsonObject{{"target", target}, {"adjustedWidth", adjusted}, {"restoredWidth", sidePanel_->width()}, {"sceneWidthFraction", fraction}, {"passed", ok}});
                        if (!ok)
                            failures << "drag-or-restoration";
                    }
                    if (!collapsed || restoredDefault != 360)
                        failures << "collapse-default-restoration";
                    sidebarWidth_ = 360;
                    fitSidebar(true);
                    auto* displayDetails = findChild<QPushButton*>("displayDetails");
                    displayDetails->setChecked(true);
                    settle();
                    QStringList detailFailures;
                    contentChecks(detailFailures);
                    if (!sceneDetails_->isVisible() || !sceneDetails_->text().contains(QStringLiteral("色环/等值线非发光")) ||
                        !sceneDetails_->text().contains(QStringLiteral("不用于车辆参数、接触载荷或科研验收")))
                        detailFailures << "display-details-missing";
                    capture(QStringLiteral("window-%1x%2-display-details.png").arg(size.width()).arg(size.height()));
                    displayDetails->setChecked(false);
                    sidePanel_->setCurrentIndex(configPage);
                    area->verticalScrollBar()->setValue(0);
                    settle();
                    failures.append(detailFailures);
                    const bool monitorContains = screen()->availableGeometry().contains(frameGeometry());
                    frames.append(QJsonObject{{"png", name}, {"requestedWidth", size.width()}, {"requestedHeight", size.height()}, {"windowWidth", actual.width()}, {"windowHeight", actual.height()}, {"pixelWidth", image.width()}, {"pixelHeight", image.height()}, {"pixelsMatchDpr", pixelsMatchDpr}, {"sceneX", origin.x()}, {"sceneY", origin.y()}, {"sceneWidth", sceneRect.width()}, {"sceneHeight", sceneRect.height()}, {"dpr", devicePixelRatioF()}, {"openglValid", scene_->isValid()}, {"viewportVisible", visibleViewport}, {"exactSize", exactSize}, {"sizeCapped", sizeCapped}, {"sceneWidthFraction", sceneFraction}, {"sidebarInitialWidth", restoredDefault}, {"contentRect", geometry(bodySplitter_)}, {"sidebarRect", geometry(sidePanel_)}, {"sceneRect", geometry(scene_)}, {"splitterRect", geometry(bodySplitter_->handle(1))}, {"actionRect", geometry(findChild<QWidget*>("experimentActions"))}, {"statusRect", geometry(status_)}, {"workspaces", workspaces}, {"drag", drag}, {"collapsed", collapsed}, {"hud", topHud}, {"nativeMonitorOperation", monitorContains ? "available" : "NOT-RUN: window exceeds available monitor"}, {"screenWidth", screen()->geometry().width()}, {"screenHeight", screen()->geometry().height()}, {"availableWidth", screen()->availableGeometry().width()}, {"availableHeight", screen()->availableGeometry().height()}, {"failures", QJsonArray::fromStringList(failures)}, {"passed", failures.isEmpty()}});
                    passed = passed && failures.isEmpty();
                    if (size == QSize(1200, 760)) {
                        panelToggle_->setChecked(true);
                        settle();
                        const double frozenMass = session_->config().massKg;
                        const double editedMass = mass_->value();
                        mass_->setValue(editedMass + 1);
                        const bool controls = sidePanel_->isVisible() && bodyProfile_->isEnabled() &&
                                              mass_->value() == editedMass + 1 && session_->config().massKg == frozenMass;
                        mass_->setValue(editedMass);
                        sidePanel_->setCurrentIndex(evidencePage);
                        settle();
                        if (!grab().save(QDir(directory).filePath("window-1200x760-data-panel.png")))
                            throw std::runtime_error("Expanded panel screenshot failed");
                        passed = passed && controls && pressureReadout_->isVisible();
                        sidePanel_->setCurrentIndex(0);
                        panelToggle_->click();
                        if (auto* details = findChild<QPushButton*>(QStringLiteral("validationDetails"))) {
                            details->click();
                            settle();
                            detailsAccessible = sidePanel_->isVisible() && sidePanel_->count() == 4 && sidePanel_->currentIndex() == evidencePage &&
                                                warning_->text() == demoWarning_ && !frozen_->text().isEmpty() &&
                                                scene_->height() >= size.height() * .4;
                            const auto* detailsScroll = qobject_cast<QScrollArea*>(sidePanel_->widget(evidencePage));
                            const auto warningOrigin = warning_->mapTo(detailsScroll->viewport(), QPoint{});
                            detailsAccessible = detailsAccessible && warningOrigin.x() >= 0 &&
                                                warningOrigin.x() + warning_->width() <= detailsScroll->viewport()->width() &&
                                                frozen_->width() <= detailsScroll->viewport()->width();
                            if (!grab().save(QDir(directory).filePath("warning-details.png")))
                                throw std::runtime_error("Warning details screenshot failed");
                            panelToggle_->click();
                        }
                        const auto rejectedPath = QDir(directory).filePath("invalid-import.json");
                        QSaveFile rejected(rejectedPath);
                        if (!rejected.open(QIODevice::WriteOnly) || rejected.write("{invalid") != 8 || !rejected.commit())
                            throw std::runtime_error("Rejected import fixture write failed");
                        const auto beforeImport = session_->snapshot();
                        const bool rejectedImport = !loadDynamic(rejectedPath);
                        refresh();
                        settle();
                        noticeVisible = rejectedImport && !sidePanel_->isVisible() && notice_->isVisible() &&
                                        notice_->text().contains(QStringLiteral("导入失败 / 旧会话保持")) &&
                                        session_->snapshot().timeS == beforeImport.timeS && session_->snapshot().positionM == beforeImport.positionM &&
                                        rect().contains(QRect(notice_->mapTo(this, QPoint{}), notice_->size()));
                        if (!grab().save(QDir(directory).filePath("invalid-import-visible.png")))
                            throw std::runtime_error("Import notice screenshot failed");
                        notice_->clear();
                        refresh();
                    }
                }
                panelToggle_->setChecked(true);
                // A synthetic local patch exercises loaded-data preservation;
                // it is explicitly not vehicle validation or a pressure solve.
                QJsonObject pressureFixture{{"schema", "vehicle.pressure-surface.v1"}, {"bodyId", "original-fastback"}, {"geometryVersion", "modular-body-2"}, {"coverage", "partial_surface"}, {"frame", "body_display_datum_x_forward_y_left_z_up"}, {"lengthUnit", "m"}, {"pressureUnit", "Pa"}, {"pressureDefinition", "gauge"}, {"gaugeReferencePa", 101325}, {"normalConvention", "solid_outward_winding"}, {"provenance", "assumed"}, {"sourceReference", "synthetic native UI QA patch, not vehicle data"}, {"case", QJsonObject{{"flowXMps", -20}, {"flowYMps", 0}, {"recordedTimeS", 0}, {"roadGrade", 0}}}, {"applicability", "fixed_imported_case_only"}, {"momentReferencePointM", QJsonArray{0, 1, 0}}, {"triangles", QJsonArray{QJsonObject{{"a", QJsonArray{0, 0, 1}}, {"b", QJsonArray{1, 0, 1}}, {"c", QJsonArray{0, 1, 1}}, {"pressurePa", 100}}}}};
                QSaveFile pressureFile(QDir(directory).filePath("pressure-fixture.json"));
                const auto pressureBytes = QJsonDocument(pressureFixture).toJson();
                if (!pressureFile.open(QIODevice::WriteOnly) || pressureFile.write(pressureBytes) != pressureBytes.size() || !pressureFile.commit())
                    throw std::runtime_error("UI pressure fixture write failed");
                scene_->importPressure(pressureFile.fileName());
                settle();
                const auto faceColor = scene_->pressureFaceColor(0);
                capture("pressure-with-smoke.png");
                const bool pressureAvailable = faceColor.has_value();
                passed = pressureAvailable && passed;
                scene_->showAirflow = false;
                settle();
                capture("pressure-without-smoke.png");
                const bool pressureColorPreserved = scene_->pressureFaceColor(0) == faceColor;
                passed = pressureColorPreserved && passed;
                scene_->showAirflow = true;
                settle();
                auto* smokeOnly = findChild<QCheckBox*>(QStringLiteral("smokeOnly"));
                bool smokeOnlyPreservesState = false;
                if (smokeOnly) {
                    const auto accepted = session_->snapshot();
                    const auto camera = scene_->cameraState();
                    const auto pressure = scene_->pressureSummary();
                    const auto before = scene_->grab().toImage();
                    smokeOnly->click();
                    settle();
                    const auto isolated = scene_->grab().toImage();
                    if (!isolated.save(QDir(directory).filePath("smoke-only.png")))
                        throw std::runtime_error("Smoke-only screenshot failed");
                    smokeOnly->click();
                    settle();
                    const auto restored = scene_->grab().toImage();
                    smokeOnlyPreservesState = isolated != before && restored == before &&
                                              session_->snapshot().timeS == accepted.timeS &&
                                              session_->snapshot().positionM == accepted.positionM &&
                                              scene_->cameraState() == camera && scene_->pressureSummary() == pressure;
                }
                passed = passed && smokeOnlyPreservesState && detailsAccessible && noticeVisible;
                scene_->clearPressure();
                settle();
                bool cameraControls = true;
                const auto cameraInput = session_->snapshot();
                for (const QString& name : {QStringLiteral("cameraSide"), QStringLiteral("cameraTop"), QStringLiteral("cameraRear"), QStringLiteral("cameraNear"), QStringLiteral("cameraOverview"), QStringLiteral("cameraReset")}) {
                    auto* button = findChild<QPushButton*>(name);
                    cameraControls = cameraControls && button && button->isVisible();
                    if (button) {
                        button->click();
                        settle();
                        if (name == QStringLiteral("cameraOverview"))
                            cameraControls = cameraControls && scene_->cameraState() == VehicleScene::CameraState{-38, 18, 18};
                        if (!grab().save(QDir(directory).filePath(name + ".png")))
                            throw std::runtime_error("Camera control screenshot failed");
                    }
                }
                cameraControls = cameraControls && scene_->cameraState() == VehicleScene::CameraState{-38, 22, 8.4} &&
                                 session_->snapshot().timeS == cameraInput.timeS && session_->snapshot().positionM == cameraInput.positionM;
                passed = passed && cameraControls;
                activateWindow();
                scene_->setFocus(Qt::TabFocusReason);
                settle();
                const bool viewportAccessible = scene_->hasFocus() && !scene_->accessibleName().isEmpty() &&
                                                !scene_->accessibleDescription().isEmpty() &&
                                                grab().save(QDir(directory).filePath("viewport-focus.png"));
                passed = passed && viewportAccessible;
                auto* help = findChild<QPushButton*>(QStringLiteral("cameraHelp"));
                bool cameraHelpVerified = false;
                if (help) {
                    help->click();
                    settle();
                    capture("camera-help.png");
                    cameraHelpVerified = scene_->showCameraHelp;
                    passed = cameraHelpVerified && passed;
                    help->click();
                } else
                    passed = false;
                stepButton_->click();
                for (int attempt = 0; attempt < 40 && !session_->stable(); ++attempt)
                    settle();
                refresh();
                settle();
                const auto paused = session_->snapshot();
                capture("paused.png");
                const bool pausedStepVerified = paused.status == RunStatus::Paused && paused.timeS > 0;
                passed = pausedStepVerified && passed;
                settle();
                const bool pausedFrozenVerified = session_->snapshot().timeS == paused.timeS;
                passed = pausedFrozenVerified && passed;
                const auto identity = [this] {
                    const auto recording = session_->recording();
                    const auto& s = recording.frame.motion;
                    QJsonArray events;
                    for (const auto& e : recording.events)
                        events.append(QJsonObject{{"command", QString::fromStdString(e.command)}, {"timeS", e.simTimeS}, {"step", static_cast<double>(e.acceptedStep)}});
                    return QJsonObject{{"frozen", provenanceLedger()}, {"events", events}, {"records", static_cast<double>(recording.records.size())}, {"extendedRecords", static_cast<double>(recording.extendedRecords.size())}, {"snapshot", QJsonArray{s.timeS, s.positionM, s.speedMps, s.accelerationMps2, s.driveForceN, s.brakeForceN, s.aeroForceN, s.rollingForceN, s.normalForceN, s.gravityForceN, s.shaftSpeedRadS, s.shaftTorqueNm, s.wheelAngleRad, s.mechanicalPowerW, s.kineticEnergyJ, s.workJ, s.dissipatedEnergyJ, s.energyResidualJ, s.roadGrade, s.roadAngleRad, s.worldXPositionM, s.worldZPositionM, s.gravityAlongRoadForceN, s.potentialEnergyJ, s.domainReactionN, static_cast<int>(s.status)}}};
                };
                const auto beforeLayout = identity();
                const auto layoutInteractions = [this, &settle] {
                    for (const QSize size : {QSize(1496, 999), QSize(1280, 800), QSize(1200, 760)}) {
                        resize(size);
                        settle();
                        panelToggle_->setChecked(false);
                        panelToggle_->setChecked(true);
                        for (int page = configPage; page <= evidencePage; ++page) {
                            sidePanel_->setCurrentIndex(page);
                            auto* area = qobject_cast<QScrollArea*>(sidePanel_->widget(page));
                            area->verticalScrollBar()->setValue(area->verticalScrollBar()->maximum());
                            area->verticalScrollBar()->setValue(0);
                        }
                        auto* details = findChild<QPushButton*>("displayDetails");
                        details->setChecked(true);
                        details->setChecked(false);
                    }
                };
                layoutInteractions();
                const auto afterLayout = identity();
                const bool pausedLayoutPreserved = beforeLayout == afterLayout;
                passed = passed && pausedLayoutPreserved;
                startButton_->click();
                settle();
                const bool runningObserved = session_->snapshot().status == RunStatus::Running;
                layoutInteractions();
                pauseButton_->click();
                for (int attempt = 0; attempt < 40 && !session_->stable(); ++attempt)
                    settle();
                refresh();
                const auto afterRunning = identity();
                const auto beforeEvents = afterLayout.value("events").toArray();
                const auto afterEvents = afterRunning.value("events").toArray();
                const bool runningLayoutPreserved = runningObserved && session_->snapshot().status == RunStatus::Paused &&
                                                    afterRunning.value("frozen") == afterLayout.value("frozen") &&
                                                    afterEvents.size() == beforeEvents.size() + 2 &&
                                                    afterEvents[beforeEvents.size()].toObject().value("command") == "Start" &&
                                                    afterEvents[beforeEvents.size() + 1].toObject().value("command") == "Pause";
                passed = passed && runningLayoutPreserved;
                resetButton_->click();
                for (int attempt = 0; attempt < 40 && !session_->stable(); ++attempt)
                    settle();
                refresh();
                settle();
                const auto reset = session_->snapshot();
                capture("reset.png");
                const bool resetVerified = reset.status == RunStatus::Ready && reset.timeS == 0;
                passed = resetVerified && passed;
                namespace ui = vehicle::desktop::tokens;
                const auto luminance = [](QColor color) {
                    const auto linear = [](double c) { return c <= .04045 ? c / 12.92 : std::pow((c + .055) / 1.055, 2.4); };
                    return .2126 * linear(color.redF()) + .7152 * linear(color.greenF()) + .0722 * linear(color.blueF());
                };
                QJsonArray contrasts;
                bool contrastPassed = true;
                const auto colorPair = [&](const QString& name, QColor foreground, QColor background, const QString& source) {
                    const double fg = luminance(foreground), bg = luminance(background);
                    const double ratio = (std::max(fg, bg) + .05) / (std::min(fg, bg) + .05);
                    const bool ok = ratio >= 4.5;
                    contrastPassed = contrastPassed && ok;
                    contrasts.append(QJsonObject{{"name", name}, {"foreground", foreground.name()}, {"background", background.name()}, {"source", source}, {"fontPt", 11}, {"ratio", ratio}, {"required", 4.5}, {"passed", ok}});
                };
                colorPair("input", mass_->palette().color(QPalette::Active, QPalette::Text), mass_->palette().color(QPalette::Active, QPalette::Base), "actual-QPalette");
                colorPair("placeholder", parameterSearch_->palette().color(QPalette::PlaceholderText), parameterSearch_->palette().color(QPalette::Base), "actual-QPalette");
                colorPair("warning", warning_->palette().color(QPalette::WindowText), warning_->palette().color(QPalette::Window), "actual-QPalette");
                colorPair("primary", startButton_->palette().color(QPalette::Active, QPalette::ButtonText), startButton_->palette().color(QPalette::Active, QPalette::Button), "actual-QPalette");
                struct Pair {
                    const char* name;
                    vehicle::desktop::Rgb foreground, background;
                };
                for (const Pair pair : {
                         Pair{"body", ui::text, ui::background}, {"panel", ui::text, ui::panelBackground}, {"secondary", ui::secondaryText, ui::panelBackground}, {"muted", ui::mutedText, ui::panelBackground}, {"warning-badge", ui::warningText, ui::badgeBackground}, {"warning", ui::warningText, ui::warningBackground}, {"notice", ui::noticeText, ui::noticeBackground}, {"button", ui::text, ui::buttonBackground}, {"hover", ui::text, ui::buttonHover}, {"pressed", ui::text, ui::buttonPressed}, {"primary", ui::accentText, ui::accent}, {"primary-hover", ui::accentText, ui::accentHover}, {"disabled", ui::disabledText, ui::disabledBackground}, {"disabled-input", ui::disabledInputText, ui::disabledInputBackground}, {"tab", ui::tabText, ui::inputBackground}, {"selected-tab", ui::accent, ui::selectedTab}, {"hover-tab", ui::tabText, ui::tabHover}, {"tooltip", ui::text, ui::tooltipBackground}, {"hud", ui::hudText, ui::hudBackground}, {"hud-warning", ui::hudWarning, ui::hudBackground}, {"hud-secondary", ui::secondaryText, ui::hudBackground}, {"group-title", ui::groupTitle, ui::panelBackground}})
                    colorPair(QString::fromLatin1(pair.name), pair.foreground.color(), pair.background.color(), "resolved-QSS-or-opaque-painter-token");
                passed = passed && contrastPassed;
                sidePanel_->setCurrentIndex(configPage);
                qobject_cast<QScrollArea*>(sidePanel_->widget(configPage))->verticalScrollBar()->setValue(0);
                capture("state-default.png");
                const QPointF local(startButton_->rect().center());
                QEnterEvent enter(local, local, startButton_->mapToGlobal(local.toPoint()));
                QApplication::sendEvent(startButton_, &enter);
                settle();
                capture("state-hover.png");
                startButton_->setDown(true);
                capture("state-pressed.png");
                startButton_->setDown(false);
                QEvent leave(QEvent::Leave);
                QApplication::sendEvent(startButton_, &leave);
                startButton_->setFocus(Qt::TabFocusReason);
                settle();
                capture("state-focus-and-disabled.png");
                QSaveFile file(QDir(directory).filePath("ui-layout.json"));
                const auto bytes = QJsonDocument(QJsonObject{{"passed", passed}, {"frames", frames}, {"minimumConstraint", minimumCheck}, {"pressureAvailable", pressureAvailable}, {"pressureColorPreserved", pressureColorPreserved}, {"cameraHelpVerified", cameraHelpVerified}, {"pausedStepVerified", pausedStepVerified}, {"pausedFrozenVerified", pausedFrozenVerified}, {"resetVerified", resetVerified}, {"smokeOnlyPreservesState", smokeOnlyPreservesState}, {"detailsAccessible", detailsAccessible}, {"noticeVisible", noticeVisible}, {"cameraControls", cameraControls}, {"viewportAccessible", viewportAccessible}, {"pausedLayoutPreserved", pausedLayoutPreserved}, {"runningLayoutPreserved", runningLayoutPreserved}, {"beforeLayout", beforeLayout}, {"afterLayout", afterLayout}, {"afterRunning", afterRunning}, {"contrasts", contrasts}, {"contrastPassed", contrastPassed}, {"fontFamily", font().family()}, {"fontPt", font().pointSizeF()}, {"qtVersion", qVersion()}, {"validation", "unvalidated"}}).toJson();
                if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit())
                    throw std::runtime_error("UI QA JSON write failed");
                QApplication::exit(passed ? 0 : 4);
            } catch (const std::exception& error) {
                qCritical("UI QA failed: %s", error.what());
                QApplication::exit(4);
            }
        });
        QTimer::singleShot(180000, this, [] { QApplication::exit(5); });
    }
    // Application-scene frame budget (PRD 6.1 method). Renders the live scene
    // and records the CPU wall time of VehicleScene::paintGL per frame, then
    // writes frames.csv for tools/perf/analyze-frames.ps1. Presentation only;
    // does not advance a different model or change rendering behaviour.
    void inspectionQa(const QString& directory) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create inspection QA directory");
        QTimer::singleShot(500, this, [this, directory] {
            try {
                const auto settle = [](int ms = 140) {
                    QEventLoop loop;
                    QTimer::singleShot(ms, &loop, &QEventLoop::quit);
                    loop.exec();
                };
                const auto require = [](bool condition, const char* message) {
                    if (!condition)
                        throw std::runtime_error(message);
                };
                resize(1480, 960);
                settle(250);
                startButton_->click();
                settle(900);
                pauseButton_->click();
                settle(350);
                const auto baseline = session_->snapshot();
                require(baseline.status == RunStatus::Paused, "inspection QA requires a paused snapshot");
                const auto ledgerBeforeStudio = provenanceLedger();
                auto* studioEntry = findChild<QPushButton*>(QStringLiteral("openModelStudio"));
                require(studioEntry, "model studio entry missing");
                QJsonArray studioClosures;
                for (int reopen = 0; reopen < 2; ++reopen) {
                    studioEntry->click();
                    settle(250);
                    require(modelStudio_ && modelStudio_->isVisible(), "model studio entry did not open window");
                    require(modelStudio_->findChild<QWidget*>(QStringLiteral("studioViewport")), "model studio viewport missing");
                    require(modelStudio_->testAttribute(Qt::WA_DeleteOnClose), "model studio does not own its close lifecycle");
                    require(modelStudio_->close(), "model studio rejected close");
                    settle(150);
                    require(!modelStudio_ || !modelStudio_->isVisible(), "closed model studio stayed visible");
                    const bool pendingDelete = !modelStudio_.isNull();
                    // This QA callback has not returned to its outer event loop.
                    if (modelStudio_)
                        QApplication::sendPostedEvents(modelStudio_.data(), QEvent::DeferredDelete);
                    require(modelStudio_.isNull(), "closed model studio was not destroyed");
                    studioClosures.append(QJsonObject{{"pendingDeferredDelete", pendingDelete}, {"releasedAfterDispatch", true}});
                }
                require(provenanceLedger() == ledgerBeforeStudio, "model studio changed provenance ledger");
                QJsonArray captures;
                const auto capture = [&](const char* name) {
                    scene_->repaint();
                    settle(120);
                    const auto image = grab().toImage();
                    require(!image.isNull(), "inspection screenshot is empty");
                    const auto path = QDir(directory).filePath(QString::fromLatin1(name));
                    require(image.save(path), "inspection screenshot save failed");
                    captures.append(path);
                    return path;
                };
                capture("inspection-baseline.png");

                // Regression views for the authored wheel-center offset: sweep a
                // full turn in the paused display snapshot, without solver commands.
                const auto savedCamera = scene_->cameraState();
                const auto savedMotion = scene_->state;
                const auto savedExtended = scene_->extendedState;
                for (int phase = 0; phase < 4; ++phase) {
                    const double angle = phase * std::numbers::pi / 2;
                    scene_->state.wheelAngleRad = angle;
                    if (scene_->extendedState)
                        for (auto& axle : scene_->extendedState->axles)
                            axle.wheelAngleRad = angle;
                    auto camera = savedCamera;
                    camera.azimuthDeg = phase % 2 ? 145 : -90;
                    camera.elevationDeg = phase % 2 ? 22 : 0;
                    scene_->setCameraState(camera);
                    const auto name = QStringLiteral("wheel-phase-%1.png").arg(phase).toLatin1();
                    capture(name.constData());
                }
                scene_->state = savedMotion;
                scene_->extendedState = savedExtended;
                scene_->setCameraState(savedCamera);

                explodedToggle_->setChecked(true);
                explodeSlider_->setValue(75);
                settle();
                scene_->repaint();
                require(scene_->inspectionState().value("exploded").toBool(), "exploded view not active");
                require(explodeSlider_->isEnabled(), "explode slider did not enable");
                capture("inspection-exploded.png");
                explodedToggle_->setChecked(false);
                settle();

                sectionToggle_->setChecked(true);
                sectionAxisCombo_->setCurrentIndex(0);
                sectionOffset_->setValue(.8);
                sectionFlipToggle_->setChecked(true);
                settle();
                scene_->repaint();
                require(scene_->inspectionState().value("section").toBool(), "section plane not active");
                require(std::abs(scene_->inspectionState().value("sectionOffsetM").toDouble() - .8) < 1e-9,
                        "section offset did not reach the scene");
                require(scene_->inspectionState().value("sectionRetainPositive").toBool(),
                        "section side flip did not reach the scene");
                capture("inspection-section.png");
                sectionFlipToggle_->setChecked(false);
                sectionToggle_->setChecked(false);
                settle();

                explodedToggle_->setChecked(true);
                sectionToggle_->setChecked(true);
                settle();
                const auto conflict = scene_->inspectionState();
                require(!conflict.value("exploded").toBool() && conflict.value("section").toBool(),
                        "exploded and section modes overlapped");
                sectionToggle_->setChecked(false);
                explodedToggle_->setChecked(false);
                settle();

                partHotspotsToggle_->setChecked(true);
                auto hotspots = scene_->partHotspots();
                for (int attempt = 0; attempt < 8 && hotspots.size() < 5; ++attempt) {
                    scene_->grab();
                    settle(120);
                    hotspots = scene_->partHotspots();
                }
                require(hotspots.size() >= 5, "component hotspots not visible");
                const auto findHotspot = [&](const QJsonArray& list, const QString& id) -> QPointF {
                    for (const auto& value : list) {
                        const auto item = value.toObject();
                        if (item.value("id").toString() == id)
                            return QPointF(item.value("x").toDouble(), item.value("y").toDouble());
                    }
                    return {};
                };
                const auto clickAt = [&](QPointF point) {
                    const QPointF global = scene_->mapToGlobal(point.toPoint());
                    QMouseEvent press(QEvent::MouseButtonPress, point, global, Qt::LeftButton, Qt::LeftButton, {});
                    QApplication::sendEvent(scene_, &press);
                    settle(100);
                };
                const QPointF front = findHotspot(hotspots, QStringLiteral("front-axle"));
                require(!front.isNull(), "front axle hotspot missing");
                clickAt(front);
                const auto selected = scene_->inspectionState().value("selectedPart").toString();
                require(selected == QStringLiteral("front-axle"), "hotspot click did not select front axle");
                capture("inspection-hotspots.png");

                measureToggle_->setChecked(true);
                settle();
                require(scene_->inspectionState().value("measureStatus").toString().contains(QStringLiteral("点击")),
                        "measurement status did not refresh");
                hotspots = scene_->partHotspots();
                for (int attempt = 0; attempt < 8 && hotspots.size() < 5; ++attempt) {
                    scene_->grab();
                    settle(120);
                    hotspots = scene_->partHotspots();
                }
                const QPointF rear = findHotspot(hotspots, QStringLiteral("rear-axle"));
                require(!rear.isNull(), "rear axle hotspot missing");
                clickAt(front);
                clickAt(rear);
                const auto measured = scene_->inspectionState();
                const double distanceM = measured.value("measureDistanceM").toDouble(-1);
                require(std::abs(distanceM - 2.8) < .25, "two-point distance outside display tolerance");
                capture("inspection-measure.png");
                clearMeasureButton_->click();
                const QPointF surfaceA(scene_->width() * .50, scene_->height() * .52);
                const QPointF surfaceB(surfaceA.x() + 40, surfaceA.y());
                require(scene_->addMeasurementPointAt(surfaceA), "surface depth pick A failed");
                require(scene_->addMeasurementPointAt(surfaceB), "surface depth pick B failed");
                const double surfaceDistanceM = scene_->inspectionState().value("measureDistanceM").toDouble(-1);
                require(surfaceDistanceM > .05, "surface depth distance invalid");
                capture("inspection-surface-measure.png");
                measureToggle_->setChecked(false);
                clearMeasureButton_->click();
                partHotspotsToggle_->setChecked(false);
                settle();

                powerFlowToggle_->setChecked(true);
                settle();
                require(scene_->inspectionState().value("powerFlow").toBool(), "power flow not active");
                require(std::isfinite(scene_->inspectionState().value("powerFlowW").toDouble()),
                        "power flow value invalid");
                capture("inspection-power-flow.png");
                powerFlowToggle_->setChecked(false);
                settle();

                const auto cameraBefore = scene_->cameraState();
                turntableToggle_->setChecked(true);
                settle(450);
                const auto cameraAfter = scene_->cameraState();
                require(std::abs(cameraAfter.azimuthDeg - cameraBefore.azimuthDeg) > .2, "turntable did not move camera");
                turntableToggle_->setChecked(false);
                settle();

                const auto exported = QDir(directory).filePath("viewport-export.png");
                QString error;
                require(scene_->saveViewportImage(exported, &error), error.toUtf8().constData());
                require(QFileInfo::exists(exported), "viewport PNG missing");
                require(QFileInfo::exists(exported + QStringLiteral(".json")), "viewport metadata sidecar missing");

                hideHudToggle_->setChecked(true);
                settle();
                require(!scene_->inspectionState().value("hud").toBool(), "HUD toggle not active");
                capture("inspection-no-hud.png");
                hideHudToggle_->setChecked(false);
                settle();

                const auto finalState = session_->snapshot();
                require(finalState.timeS == baseline.timeS && finalState.positionM == baseline.positionM &&
                            finalState.speedMps == baseline.speedMps,
                        "display inspection changed the solver snapshot");
                QJsonObject report{{"passed", true},
                                   {"modelStudioOpenCloseReopen", true},
                                   {"modelStudioLedgerUnchanged", true},
                                   {"modelStudioClosures", studioClosures},
                                   {"baselineStatus", static_cast<int>(baseline.status)},
                                   {"baselineTimeS", baseline.timeS},
                                   {"finalTimeS", finalState.timeS},
                                   {"hotspotCount", hotspots.size()},
                                   {"selectedPart", selected},
                                   {"measuredDistanceM", distanceM},
                                   {"surfaceMeasuredDistanceM", surfaceDistanceM},
                                   {"turntableAzimuthDeltaDeg", cameraAfter.azimuthDeg - cameraBefore.azimuthDeg},
                                   {"viewportPng", exported},
                                   {"viewportMetadata", exported + QStringLiteral(".json")},
                                   {"captures", captures},
                                   {"inspection", scene_->inspectionState()},
                                   {"scientificStatus", "unvalidated"},
                                   {"displayOnly", true}};
                QSaveFile file(QDir(directory).filePath("inspection-qa.json"));
                const auto bytes = QJsonDocument(report).toJson(QJsonDocument::Indented);
                require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(),
                        "inspection QA report write failed");
                QApplication::exit(0);
            } catch (const std::exception& error) {
                QSaveFile failure(QDir(directory).filePath("inspection-failure.txt"));
                const QByteArray message = QByteArray(error.what());
                if (failure.open(QIODevice::WriteOnly))
                    failure.write(message);
                failure.commit();
                QSaveFile detail(QDir(directory).filePath("inspection-failure.json"));
                const auto state = QJsonDocument(scene_->inspectionState()).toJson(QJsonDocument::Indented);
                if (detail.open(QIODevice::WriteOnly))
                    detail.write(state);
                detail.commit();
                qCritical("Inspection QA failed: %s", error.what());
                QApplication::exit(4);
            }
        });
    }
    void latencyBench(const QString& directory, int samples) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create latency directory");
        if (samples <= 0)
            throw std::invalid_argument("--latency-samples must be positive");
        resize(1920, 1080);
        QTimer::singleShot(600, this, [this] { autostart(); });
        auto* issue = new QTimer(this);
        auto issued = std::make_shared<int>(0);
        connect(issue, &QTimer::timeout, this, [this, issue, issued, samples, directory] {
            if (!session_->error().empty() || session_->snapshot().status == RunStatus::Completed) {
                issue->stop();
                qCritical("Latency bench aborted: experiment failed or completed early");
                QApplication::exit(4);
                return;
            }
            if (*issued < samples) {
                // Alternate Pause/Start from the GUI thread; each is one sample.
                session_->command(*issued % 2 == 0 ? SimulationSession::Command::Pause
                                                   : SimulationSession::Command::Start);
                ++*issued;
                return;
            }
            const auto latencies = session_->latenciesMs();
            if (static_cast<int>(latencies.size()) < samples)
                return; // Wait for the worker to apply the last commands.
            issue->stop();
            try {
                QSaveFile csv(QDir(directory).filePath("latency.csv"));
                if (!csv.open(QIODevice::WriteOnly))
                    throw std::runtime_error("Latency CSV open failed");
                QString out = QStringLiteral("# operation feedback: ms from GUI command() enqueue to publish at next safe public-step boundary; alternating Pause/Start\nsample,command,latency_ms\n");
                for (int i = 0; i < samples; ++i)
                    out += QStringLiteral("%1,%2,%3\n").arg(i).arg(i % 2 == 0 ? QStringLiteral("pause") : QStringLiteral("start")).arg(latencies[static_cast<std::size_t>(i)], 0, 'f', 6);
                const QByteArray bytes = out.toUtf8();
                if (csv.write(bytes) != bytes.size() || !csv.commit())
                    throw std::runtime_error("Latency CSV write failed");
                QSaveFile metadata(QDir(directory).filePath("latency.json"));
                const auto data = QJsonDocument(QJsonObject{{"samples", samples}, {"window_width", width()}, {"window_height", height()}, {"scene_width", scene_->width()}, {"scene_height", scene_->height()}, {"dpr", devicePixelRatioF()}, {"density", scene_->airflowDensity}, {"window_exposed", windowHandle() && windowHandle()->isExposed()}, {"scope", "GUI enqueue to worker publication; excludes OS dispatch and next visible frame"}}).toJson();
                if (!metadata.open(QIODevice::WriteOnly) || metadata.write(data) != data.size() || !metadata.commit())
                    throw std::runtime_error("Latency metadata write failed");
                QApplication::exit(0);
            } catch (const std::exception& error) {
                qCritical("Latency bench failed: %s", error.what());
                QApplication::exit(4);
            }
        });
        QTimer::singleShot(1000, this, [this, issue] {
            session_->setLatencyRecording(true); // after the autostart command was applied
            issue->start(5);
        });
        QTimer::singleShot(300000, this, [] { QApplication::exit(5); });
    }
    void shot(const QString& directory) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create shot directory");
        auto frames = std::make_shared<int>(0);
        auto* timer = new QTimer(this);
        connect(timer, &QTimer::timeout, this, [this, directory, frames, timer] {
            const auto image = scene_->grab().toImage();
            if (image.isNull())
                throw std::runtime_error("Scene grab returned a null image");
            QSaveFile file(QDir(directory).filePath(QStringLiteral("scene-%1.png").arg(*frames)));
            if (!file.open(QIODevice::WriteOnly) || !image.save(&file, "PNG") || !file.commit())
                throw std::runtime_error("Scene shot write failed");
            if (++*frames >= 2) {
                timer->stop();
                QApplication::exit(0);
            }
        });
        QTimer::singleShot(800, this, [this] { autostart(); });
        timer->start(3500);
        timer->setInterval(1000);
        QTimer::singleShot(120000, this, [] { QApplication::exit(5); });
    }

    void bench(const QString& directory, int frames, int width, int height, bool fullViewport) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create bench directory");
        if (frames <= 0)
            throw std::invalid_argument("--bench-frames must be positive");
        resize(width, height);
        if (fullViewport) {
            panelToggle_->setChecked(false);
            sidePanel_->hide();
        }
        QElapsedTimer clock;
        clock.start();
        QTimer::singleShot(600, this, [this] { autostart(); });
        QTimer::singleShot(1000, this, [this, frames] {
            scene_->beginFrameTiming(static_cast<std::size_t>(frames));
        });
        auto* poll = new QTimer(this);
        auto drain = std::make_shared<QElapsedTimer>();
        connect(poll, &QTimer::timeout, this, [this, directory, frames, width, height, fullViewport, poll, clock, drain] {
            if (static_cast<int>(scene_->renderTimesMs.size()) < frames)
                return;
            scene_->stopFrameTiming();
            if (!drain->isValid())
                drain->start();
            scene_->pollGpuTiming();
            if (scene_->frameTimingInfo()["pending"].toInt() && drain->elapsed() < 2000)
                return; // Event-loop polling; never stall the render thread for a query.
            poll->stop();
            try {
                const auto times = scene_->renderTimesMs;
                const auto starts = scene_->renderStartMs;
                if (static_cast<int>(times.size()) != frames || starts.size() != times.size() || scene_->gpuTimesMs.size() != times.size() || scene_->frameContents.size() != times.size())
                    throw std::runtime_error("Bench sample count mismatch");
                QSaveFile csv(QDir(directory).filePath("frames.csv"));
                if (!csv.open(QIODevice::WriteOnly))
                    throw std::runtime_error("Bench CSV open failed");
                const double origin = starts.front();
                QString out = QStringLiteral("# application-scene frame budget: render_ms = CPU wall time of VehicleScene::paintGL; t_start_ms relative to first sample\n") + QStringLiteral("frame,scene_w,scene_h,t_start_ms,render_ms\n");
                for (int i = 0; i < frames; ++i) {
                    const auto index = static_cast<std::size_t>(i);
                    out += QStringLiteral("%1,%2,%3,%4,%5\n").arg(i).arg(scene_->width()).arg(scene_->height()).arg(starts[index] - origin, 0, 'f', 3).arg(times[index], 0, 'f', 6);
                }
                const QByteArray bytes = out.toUtf8();
                if (csv.write(bytes) != bytes.size() || !csv.commit())
                    throw std::runtime_error("Bench CSV write failed");
                QString gpuOut = QStringLiteral("frame,gpu_ms,status\n");
                for (int i = 0; i < frames; ++i) {
                    const auto value = scene_->gpuTimesMs[static_cast<std::size_t>(i)];
                    gpuOut += QStringLiteral("%1,%2,%3\n").arg(i).arg(value ? QString::number(*value, 'f', 6) : QString{}).arg(value ? QStringLiteral("measured") : QStringLiteral("缺失"));
                }
                QSaveFile gpuCsv(QDir(directory).filePath("gpu-frames.csv"));
                const auto gpuBytes = gpuOut.toUtf8();
                if (!gpuCsv.open(QIODevice::WriteOnly) || gpuCsv.write(gpuBytes) != gpuBytes.size() || !gpuCsv.commit())
                    throw std::runtime_error("GPU CSV write failed");
                QString contentOut = QStringLiteral("frame,gl_valid,wind_tunnel,enhanced_smoke,fallback,input_current,density,ribbons,samples,puffs,generations,source_time_s\n");
                for (int i = 0; i < frames; ++i) {
                    const auto& c = scene_->frameContents[static_cast<std::size_t>(i)];
                    contentOut += QStringLiteral("%1,%2,%3,%4,%5,%6,%7,%8,%9,%10,%11,%12\n")
                                      .arg(i)
                                      .arg(c.glValid)
                                      .arg(c.windTunnel)
                                      .arg(c.enhancedSmoke)
                                      .arg(c.fallback)
                                      .arg(c.inputCurrent)
                                      .arg(c.density)
                                      .arg(c.ribbons)
                                      .arg(c.samples)
                                      .arg(c.puffs)
                                      .arg(c.generations)
                                      .arg(c.sourceTimeS, 0, 'f', 9);
                }
                QSaveFile contentCsv(QDir(directory).filePath("frame-content.csv"));
                const auto contentBytes = contentOut.toUtf8();
                if (!contentCsv.open(QIODevice::WriteOnly) || contentCsv.write(contentBytes) != contentBytes.size() || !contentCsv.commit())
                    throw std::runtime_error("Frame content CSV write failed");
                QJsonObject report{{"frames", frames},
                                   {"scene_width", scene_->width()},
                                   {"scene_height", scene_->height()},
                                   {"window_width", this->width()},
                                   {"window_height", this->height()},
                                   {"requested_width", width},
                                   {"requested_height", height},
                                   {"elapsed_ms", static_cast<double>(clock.elapsed())},
                                   {"opengl_valid", scene_->isValid()},
                                   {"device_pixel_ratio", scene_->devicePixelRatioF()},
                                   {"scene_pixel_width", qRound(scene_->width() * scene_->devicePixelRatioF())},
                                   {"scene_pixel_height", qRound(scene_->height() * scene_->devicePixelRatioF())},
                                   {"window_exposed", windowHandle() && windowHandle()->isExposed()},
                                   {"density", scene_->airflowDensity},
                                   {"full_viewport", fullViewport},
                                   {"wind_tunnel", scene_->windTunnel},
                                   {"smoke_only", scene_->smokeOnly},
                                   {"show_thermal", scene_->showThermal},
                                   {"show_forces", scene_->showForces},
                                   {"gpu", scene_->frameTimingInfo()},
                                   {"validation", "unvalidated-current-session"}};
                QSaveFile file(QDir(directory).filePath("desktop-bench.json"));
                if (!file.open(QIODevice::WriteOnly) || file.write(QJsonDocument(report).toJson()) < 0 || !file.commit())
                    throw std::runtime_error("Bench report write failed");
                QApplication::exit(0);
            } catch (const std::exception& error) {
                qCritical("Desktop bench failed: %s", error.what());
                QApplication::exit(4);
            }
        });
        poll->start(50);
        QTimer::singleShot(300000, this, [this] { QApplication::exit(5); });
    }

  protected:
    void resizeEvent(QResizeEvent* event) override {
        QMainWindow::resizeEvent(event);
        if (!sidePanel_)
            return;
        fitSidebar(true);
    }

  private:
    QSize availableClientSize() const {
        const auto margins = windowHandle()->frameMargins();
        return screen()->availableGeometry().size() -
               QSize(margins.left() + margins.right(), margins.top() + margins.bottom());
    }
    void fitAvailableScreen() {
        const auto available = screen()->availableGeometry();
        const auto client = availableClientSize();
        // Keep the declared 1200x760 minimum. A monitor smaller than that
        // remains unsupported by the full matrix; do not weaken its gate.
        resize(size().boundedTo(client).expandedTo(minimumSize()));
        const auto frame = frameGeometry();
        move(std::clamp(frame.x(), available.left(), std::max(available.left(), available.right() - frame.width() + 1)),
             std::clamp(frame.y(), available.top(), std::max(available.top(), available.bottom() - frame.height() + 1)));
    }
#if VEHICLE_DESKTOP_NATIVE_QA
    static QString fileSha256(const QString& path) {
        QFile file(path);
        if (!file.open(QIODevice::ReadOnly))
            throw std::runtime_error("Cannot hash QA executable");
        QCryptographicHash hash(QCryptographicHash::Sha256);
        if (!hash.addData(&file))
            throw std::runtime_error("Cannot read QA executable");
        return QString::fromLatin1(hash.result().toHex());
    }
    static void cardQaWait(const std::function<bool()>& ready) {
        QElapsedTimer clock;
        clock.start();
        while (!ready()) {
            if (clock.elapsed() > 5000)
                throw std::runtime_error("Card QA stable-boundary timeout");
            QTest::qWait(5);
        }
    }
    QQuickItem* cardItem(const QString& name) const {
        const auto find = [&](const auto& self, QQuickItem* item) -> QQuickItem* {
            if (!item)
                return nullptr;
            if (item->objectName() == name)
                return item;
            for (auto* child : item->childItems())
                if (auto* found = self(self, child))
                    return found;
            return nullptr;
        };
        return find(find, cardQuick_->rootObject());
    }
    QQuickItem* revealCardItem(const QString& name) {
        // Finish the previous event's deferred focus reveal before measuring and
        // scrolling the next target; otherwise it can overwrite this scroll.
        QTest::qWait(60);
        auto* item = cardItem(name);
        auto* scroll = cardItem("cardScroll");
        if (!item || !scroll || !cardQuick_->isVisible() || !item->isVisible())
            throw std::runtime_error(("Missing visible QML item: " + name).toStdString());
        if (name == "panelClassic")
            return item;
        const auto p = item->mapToItem(scroll, QPointF(0, item->height() / 2));
        const auto y = scroll->property("contentY").toDouble() + p.y() - scroll->height() / 2;
        scroll->setProperty("contentY", std::clamp(y, 0., std::max(0., scroll->property("contentHeight").toDouble() - scroll->height())));
        QTest::qWait(60);
        // Telemetry may replace a Repeater delegate while the event loop runs.
        item = cardItem(name);
        if (!item || !item->isVisible())
            throw std::runtime_error(("QML target disappeared: " + name).toStdString());
        const auto center = item->mapToScene(QPointF(item->width() / 2, item->height() / 2));
        if (!cardQuick_->rect().contains(center.toPoint()) || !scroll->contains(scroll->mapFromScene(center)))
            throw std::runtime_error(("QML target clipped: " + name).toStdString());
        return item;
    }
    QJsonObject cardQaState() const {
        const auto frame = session_->frame();
        QJsonObject experiment{{"status", static_cast<int>(frame.motion.status)}, {"timeS", frame.motion.timeS}, {"speedMps", frame.motion.speedMps}, {"positionM", frame.motion.positionM}, { "dynamic",
                                                                                                                                                                                               session_->isDynamic() }};
        const auto digest = [](const void* data, qsizetype size) {
            return QString::fromLatin1(QCryptographicHash::hash(QByteArrayView(static_cast<const char*>(data), size), QCryptographicHash::Sha256).toHex());
        };
        if (session_->isDynamic()) {
            const auto& base = session_->dynamicConfig().chassis.base;
            experiment["massKg"] = base.massKg;
            experiment["windMps"] = base.windMps;
            experiment["throttle"] = base.throttle;
            experiment["brake"] = base.brake;
            experiment["configurationSha256"] = QString::fromStdString(session_->dynamicIdentity().canonicalSha256);
        } else {
            const auto& config = session_->config();
            experiment["massKg"] = config.massKg;
            experiment["windMps"] = config.windMps;
            experiment["throttle"] = config.throttle;
            experiment["brake"] = config.brake;
            experiment["roadGrade"] = config.roadGrade;
            experiment["configurationSha256"] = digest(&config, sizeof(config));
            if (session_->extendedConfig()) {
                const auto& extended = *session_->extendedConfig();
                experiment["extendedConfigObjectSha256"] = digest(&extended, sizeof(extended));
            }
        }
        experiment["configurationHashScope"] = session_->isDynamic() ? "frozen canonical identity" : "same-process Config object bytes";
        const auto camera = scene_->cameraState();
        return {{"experiment", experiment}, {"camera", QJsonObject { {"azimuthDeg", camera.azimuthDeg},
                                                                     {"elevationDeg", camera.elevationDeg},
                                                                     { "distanceM",
                                                                       camera.distanceM } }},
                {"inspection", scene_->inspectionState()},
                {"hotspots", scene_->partHotspots()},
                {"stable", session_->stable()},
                {"display", QJsonObject { {"tunnel", scene_->windTunnel},
                                          {"airflow", scene_->showAirflow},
                                          {"smokeOnly", scene_->smokeOnly},
                                          {"structure", scene_->showStructure},
                                          {"thermal", scene_->showThermal},
                                          { "density",
                                            scene_->airflowDensity } }},
                {"ui", QJsonObject::fromVariantMap(cardBridge_->ui())},
                { "parts",
                  scene_->partStateJson() }};
    }
    QJsonObject cardRendererInfo() const {
        const auto* renderer = cardQuick_->quickWindow()->rendererInterface();
        QJsonObject info{{"quickGraphicsApi", static_cast<int>(renderer->graphicsApi())},
                         {"quickSceneGraphInitialized", cardQuick_->quickWindow()->isSceneGraphInitialized()},
                         { "strict21OnlyHardwareTested",
                           false }};
        const auto formatInfo = [](const QSurfaceFormat& format) {
            return QJsonObject{{"major", format.majorVersion()}, {"minor", format.minorVersion()}, {"profile", static_cast<int>(format.profile())}, { "renderableType",
                                                                                                                                                      static_cast<int>(format.renderableType()) }};
        };
        if (auto* quickContext = static_cast<QOpenGLContext*>(renderer->getResource(cardQuick_->quickWindow(), QSGRendererInterface::OpenGLContextResource)))
            info["quickContextFormat"] = formatInfo(quickContext->format());
        if (scene_->context()) {
            info["sceneContextFormat"] = formatInfo(scene_->context()->format());
            scene_->makeCurrent();
            const auto read = [](GLenum key) {
                const auto* value = glGetString(key);
                return value ? QString::fromLatin1(reinterpret_cast<const char*>(value)) : QString{};
            };
            info["glVendor"] = read(GL_VENDOR);
            info["glRenderer"] = read(GL_RENDERER);
            info["glVersion"] = read(GL_VERSION);
            scene_->doneCurrent();
        }
        return info;
    }
    int nativeColorCount(const QImage& image, const QRect& bounds) const {
        if (image.isNull())
            return 0;
        const double scale = double(image.width()) / width();
        const auto area = QRect(qRound(bounds.x() * scale), qRound(bounds.y() * scale),
                                qRound(bounds.width() * scale), qRound(bounds.height() * scale))
                              .intersected(image.rect());
        QSet<QRgb> colors;
        for (int y = area.top(); y <= area.bottom(); y += 3)
            for (int x = area.left(); x <= area.right(); x += 3)
                colors.insert(image.pixel(x, y));
        return colors.size();
    }
#endif
    void cardFallback(const QString& message) {
        cardError_ = message;
        qWarning("%s", qPrintable(message));
        notice_->setText(QStringLiteral("概览加载失败；配置、视图、结果及证据仍可操作。") + message);
        notice_->show();
        showOverview(false);
    }
    void showOverview(bool cards) {
        if (!panelStack_)
            return;
        const bool usable = cardQuick_ && cardQuick_->status() == QQuickWidget::Ready && cardError_.isEmpty();
        const bool overview = cards && usable;
        // Keep the existing page objects alive: their drafts, scroll positions
        // and focused editors belong to the page, not to the navigation shell.
        panelStack_->setCurrentWidget(overview ? static_cast<QWidget*>(cardQuick_) : sidePanel_);
        const QSignalBlocker blocker(panelNavigation_);
        panelNavigation_->setCurrentIndex(overview ? 0 : sidePanel_->currentIndex() + 1);
        if (cards && !usable && !cardError_.isEmpty()) {
            notice_->setText(QStringLiteral("概览不可用；其他功能页仍可操作。") + cardError_);
            notice_->show();
        }
        panelToggle_->setChecked(true);
        if (isVisible()) {
            if (cards && usable) {
                cardQuick_->setFocus(Qt::OtherFocusReason);
                if (cardFocus_ && cardFocus_->isVisible() && cardFocus_->isEnabled())
                    cardFocus_->forceActiveFocus(Qt::OtherFocusReason);
            } else if (auto* focus = pageFocus_[sidePanel_->currentIndex()].data(); focus && focus->isVisible() && focus->isEnabled())
                focus->setFocus(Qt::OtherFocusReason);
            else
                sidePanel_->setFocus(Qt::OtherFocusReason);
        }
    }
    void fitSidebar(bool restore) {
        if (!sidePanelHost_ || !scene_ || !bodySplitter_ || !sidePanelHost_->isVisible())
            return;
        // Reserve the actual scene surface, including its enclosing frame and
        // margins, rather than counting the stage's outer width as viewport.
        const int chrome = bodySplitter_->widget(1)->width() - scene_->width();
        const int limit = std::clamp(static_cast<int>(std::floor(bodySplitter_->width() * .4)) -
                                         bodySplitter_->handleWidth() - std::max(0, chrome),
                                     320, 420);
        sidePanel_->setMaximumWidth(limit);
        sidePanelHost_->setMaximumWidth(limit);
        const int desired = std::clamp(restore ? sidebarWidth_ : sidePanelHost_->width(), 320, limit);
        bodySplitter_->setSizes({desired, std::max(1, bodySplitter_->width() - desired - bodySplitter_->handleWidth())});
    }
    bool dynamicExportAllowed() const {
        const auto f = session_->frame();
        return f.motion.status == RunStatus::Completed && f.dynamic &&
               f.dynamic->recordingComplete && session_->stable();
    }
    void clearDisplay() {
        plot_->samples.clear();
        plot_->temperatures.clear();
        plot_->engineAvailable = false;
        lastError_.clear();
        previousTime_ = 0;
        previousWall_ = wall_.elapsed();
        computeRatio_ = 0;
        dynamicResetPending_ = false;
    }
    void updateModelControls() {
        const bool extended = model_->currentIndex() == 0;
        road_->setEnabled(extended);
        for (auto* input : {payload_, ambient_, altitude_, pressure_, accessory_, tireInitial_, steer_, crosswind_})
            input->setEnabled(extended);
        engineInitial_->setEnabled(extended && powertrain_->currentIndex() == 1);
    }
    static QDoubleSpinBox* spin(double minimum, double maximum, double value, double step, const char* suffix) {
        auto* result = new QDoubleSpinBox;
        result->setRange(minimum, maximum);
        result->setValue(value);
        result->setSingleStep(step);
        result->setSuffix(suffix);
        result->setDecimals(2);
        return result;
    }
    template <class Function>
    void guarded(Function function) {
        try {
            function();
        } catch (const std::exception& error) {
            QMessageBox::critical(this, QStringLiteral("实验错误"), QString::fromUtf8(error.what()));
        }
    }
    void updateDraftStatus() {
        if (!session_)
            return;
        const int changed = draft_.changedCount();
        const bool dynamic = session_->isDynamic();
        draftStatus_->setText(dynamic   ? QStringLiteral("已导入动态配置。演示草稿不参与求解；换配置请重新导入。")
                              : changed ? QStringLiteral("草稿：%1 项已修改、尚未应用。当前读数仍属于已冻结配置；灰色参数受模型限制。").arg(changed)
                                        : QStringLiteral("草稿与最近已应用配置一致。运行时配置冻结；视图选项不参与求解。"));
        discardDraft_->setEnabled(!dynamic && changed && session_->stable() && session_->snapshot().status == RunStatus::Ready);
    }
    void advanceExperiment(SimulationSession::Command command) {
        if (!session_->stable())
            return;
        const auto state = session_->snapshot();
        if (state.status != RunStatus::Ready && state.status != RunStatus::Paused)
            return;
        if (!session_->isDynamic() && state.status == RunStatus::Ready)
            resetSession();
        session_->command(command);
        refresh();
    }
    void resetSession(bool returnDemo = false) {
        if (session_ && !session_->stable())
            throw std::runtime_error("Reset rejected: running/queued/in-flight commands");
        if (session_ && session_->isDynamic() && !returnDemo) {
            session_->command(SimulationSession::Command::Reset);
            dynamicResetPending_ = true;
            notice_->setText(QStringLiteral("重置已请求；等待 worker 确认新 Ready / generation 0，不重新读取源文件。"));
            return;
        }
        draft_.commitEdits();
        Config config;
        config.powertrain = powertrain_->currentIndex() == 0 ? vehicle::Powertrain::Electric : vehicle::Powertrain::Combustion;
        config.massKg = mass_->value();
        config.throttle = throttle_->value();
        config.brake = brake_->value();
        config.windMps = wind_->value();
        config.roadGrade = grade_->value() / 100.;
        config.initialSpeedMps = initial_->value();
        std::optional<vehicle::ExtendedConfig> extended;
        if (model_->currentIndex() == 0) {
            extended = vehicle::assumedExtendedDemo(config.powertrain);
            extended->base = config;
            extended->road = static_cast<vehicle::RoadCondition>(road_->currentIndex());
            extended->payloadKg = payload_->value();
            extended->ambientTemperatureK = ambient_->value() + 273.15;
            extended->roadTemperatureK = extended->ambientTemperatureK;
            extended->altitudeM = altitude_->value();
            extended->tirePressurePa = pressure_->value() * 1000;
            extended->steerAngleRad = steer_->value() * 0.017453292519943295;
            extended->crossWindMps = crosswind_->value();
            extended->accessoryPowerW = accessory_->value();
            extended->initialEngineTemperatureK = engineInitial_->value() + 273.15;
            extended->initialTireTemperatureK = tireInitial_->value() + 273.15;
        }
        auto next = std::make_unique<SimulationSession>(config, extended);
        session_ = std::move(next);
        draft_.capture();
        clearDisplay();
        notice_->clear();
        refresh();
    }
    QString provenanceLedger() const {
        if (session_->isDynamic()) {
            const auto& id = session_->dynamicIdentity();
            return QStringLiteral("动态配置来源政策：Exploratory；合成参数按原件声明 assumed / estimated，端口推导 estimated；unvalidated\n原件路径：%1\nraw SHA256：%2\ncanonical SHA256：%3\n完整冻结配置（逐组来源与单位）：\n%4")
                .arg(QString::fromStdString(id.path), QString::fromStdString(id.rawSha256),
                     QString::fromStdString(id.canonicalSha256), QString::fromStdString(id.canonical));
        }
        // Read the session's immutable config, not editable new-experiment widgets.
        QString text = QStringLiteral("科学验证状态：未验证（unvalidated）\n当前实验冻结配置；所有动力学参数来源 assumed（非基线文件）\n");
        const auto row = [&](const QString& name, double value, const QString& unit) {
            text += name + QStringLiteral(": ") +
                    (std::isfinite(value) ? QString::number(value, 'g', 12) + " " + unit + " · assumed"
                                          : QStringLiteral("缺失 · missing")) +
                    "\n";
        };
        const auto& c = session_->config();
        const auto& extended = session_->extendedConfig();
        row(QStringLiteral("基础质量 mass"), c.massKg, "kg");
        row(QStringLiteral("轮半径"), c.wheelRadiusM, "m");
        row(QStringLiteral("阻力面积 CdA"), c.dragAreaM2, "m²");
        row(QStringLiteral("滚阻系数"), c.rollingCoefficient, "1");
        row(QStringLiteral("附着系数"), c.frictionCoefficient, "1");
        row(extended ? QStringLiteral("基础空气密度（兼容字段，扩展模型由环境计算替代）")
                     : QStringLiteral("空气密度"),
            c.airDensityKgM3, "kg/m³");
        row(QStringLiteral("初速"), c.initialSpeedMps, "m/s");
        row(QStringLiteral("时长"), c.durationS, "s");
        row(QStringLiteral("公共步长"), c.stepS, "s");
        row(QStringLiteral("油门"), c.throttle, "1");
        row(QStringLiteral("制动"), c.brake, "1");
        row(QStringLiteral("顺风 +t（道路切向空气速度）"), c.windMps, "m/s");
        row(QStringLiteral("恒坡 rise/run"), c.roadGrade, "1");
        if (extended) {
            const auto& e = *extended;
            row(QStringLiteral("载荷"), e.payloadKg, "kg");
            row(QStringLiteral("总质量"), c.massKg + e.payloadKg, "kg");
            row(QStringLiteral("环境温度"), e.ambientTemperatureK, "K");
            row(QStringLiteral("路温"), e.roadTemperatureK, "K");
            row(QStringLiteral("海拔"), e.altitudeM, "m");
            row(QStringLiteral("胎压"), e.tirePressurePa, "Pa");
            row(QStringLiteral("附件功率"), e.accessoryPowerW, "W");
            row(QStringLiteral("附加阻力面积"), e.roofDragAreaM2, "m²");
            row(QStringLiteral("引擎初温（仅燃油模型使用）"), e.initialEngineTemperatureK, "K");
            row(QStringLiteral("轮胎初温"), e.initialTireTemperatureK, "K");
            row(QStringLiteral("轮胎热容量（每轴）"), e.tireHeatCapacityJPerK, "J/K");
            row(QStringLiteral("引擎热容量（仅燃油模型使用）"), e.engineHeatCapacityJPerK, "J/K");
            row(QStringLiteral("轮转动惯量（每轴）"), e.wheelInertiaKgM2, "kg·m²");
            row(QStringLiteral("轮胎纵向刚度（每轴）"), e.tireStiffnessN, "N");
            row(QStringLiteral("轴距"), e.wheelbaseM, "m");
            row(QStringLiteral("质心高度"), e.cgHeightM, "m");
            row(QStringLiteral("前静载比例"), e.frontStaticLoadFraction, "1");
            row(QStringLiteral("前轮距"), e.frontTrackM, "m");
            row(QStringLiteral("后轮距"), e.rearTrackM, "m");
            row(QStringLiteral("前侧倾刚度比例"), e.frontRollStiffnessFraction, "1");
            row(QStringLiteral("前驱扭矩比例"), e.frontDriveTorqueFraction, "1");
            row(QStringLiteral("前轮转角 +左"), e.steerAngleRad, "rad");
            row(QStringLiteral("侧风 +Y"), e.crossWindMps, "m/s");
            row(QStringLiteral("侧风阻力面积"), e.crossWindDragAreaM2, "m²");
            row(QStringLiteral("横摆惯量"), e.lateralAssumed.yawInertiaKgM2, "kg·m²");
            row(QStringLiteral("前侧偏刚度"), e.lateralAssumed.frontCorneringStiffnessNPerRad, "N/rad");
            row(QStringLiteral("后侧偏刚度"), e.lateralAssumed.rearCorneringStiffnessNPerRad, "N/rad");
        }
        // These envelopes are internal assumed model constants, not adjustable
        // Config fields or manufacturer limits. No separate ICE power cap exists.
        text += QStringLiteral("\n内置包络常量（非 Config 字段）：\n");
        if (c.powertrain == vehicle::Powertrain::Electric) {
            row(QStringLiteral("EV 扭矩包络上限"), 260, "N·m");
            row(QStringLiteral("EV 功率包络上限"), 90000, "W");
        } else {
            row(QStringLiteral("ICE 扭矩表最大值（调制前）"), extended ? 390 : 220, "N·m");
            text += QStringLiteral("ICE 独立功率上限：缺失 · missing（无此参数，功率由扭矩与转速计算）\n");
        }
        text += QStringLiteral("\n基线参数文件：未接入动力学（REQ-002 待 O-004）\n");
        QDir baseline(QDir(QCoreApplication::applicationDirPath()).filePath("../data/baseline"));
        auto files = baseline.entryList({"*.params"}, QDir::Files, QDir::Name);
        if (files.isEmpty()) {
            text += QStringLiteral("安装目录基线参数：缺失；尝试源码目录回退\n");
            baseline.setPath(QString::fromUtf8(VEHICLE_BASELINE_DIR));
            files = baseline.entryList({"*.params"}, QDir::Files, QDir::Name);
        }
        if (files.isEmpty())
            text += QStringLiteral("基线参数文件：缺失 · missing\n");
        for (const auto& name : files) {
            text += "\n" + baseline.filePath(name) + "\n";
            try {
                QFile file(baseline.filePath(name));
                if (!file.open(QIODevice::ReadOnly))
                    throw std::runtime_error(file.errorString().toStdString());
                const auto bytes = file.readAll();
                if (file.error() != QFileDevice::NoError)
                    throw std::runtime_error(file.errorString().toStdString());
                const auto params = vehicle::params::parseBaselineParams(
                    std::string_view(bytes.constData(), static_cast<std::size_t>(bytes.size())));
                for (const auto& [label, count] : params.provenanceSummary())
                    text += QString::fromStdString(label) + ": " + QString::number(static_cast<qulonglong>(count)) + "\n";
                for (const auto& entry : params.entries)
                    text += QString::fromStdString(entry.name) + ": " +
                            (entry.value ? QString::fromStdString(*entry.value) + " " + QString::fromStdString(entry.unit)
                                         : QStringLiteral("缺失")) +
                            " · " + (entry.value ? QString::fromStdString(entry.provenance) : QStringLiteral("missing")) + "\n";
            } catch (const std::exception& error) {
                text += QStringLiteral("读取/解析失败（不是成功状态）：") + QString::fromUtf8(error.what()) + "\n";
            }
        }
        return text;
    }
    void exportCsv(const QString& path) {
        if (session_->isDynamic()) {
            try {
                session_->exportDynamic(std::filesystem::path(path.toStdWString()));
                notice_->setText(QStringLiteral("文件封存成功：CSV + desktop manifest 3；完整记录，unvalidated。"));
            } catch (const std::exception& e) {
                notice_->setText(QStringLiteral("文件封存失败（计算/内存记录完成不等于文件成功）：") + QString::fromUtf8(e.what()));
                throw;
            }
            return;
        }
        const auto recording = session_->recording();
        const auto count = session_->extendedConfig() ? recording.extendedRecords.size() : recording.records.size();
        if (!count)
            throw std::runtime_error("No accepted initialization record to export");
        // Stage and atomically commit the CSV so failed exports never replace an existing result.
        QSaveFile file(path);
        if (!file.open(QIODevice::WriteOnly))
            throw std::runtime_error(file.errorString().toStdString());
        QTemporaryFile temporary(QDir(QFileInfo(path).absolutePath()).filePath("vehicle-record-XXXXXX.csv"));
        if (!temporary.open())
            throw std::runtime_error(temporary.errorString().toStdString());
        temporary.close();
        {
            const std::filesystem::path output(temporary.fileName().toStdWString());
            if (session_->extendedConfig()) {
                vehicle::storage::ExtendedCsvWriter writer(output, *session_->extendedConfig());
                for (const auto& record : recording.extendedRecords)
                    writer.write(record);
                writer.close();
            } else {
                vehicle::storage::CsvWriter writer(output, session_->config());
                for (const auto& record : recording.records)
                    writer.write(record);
                writer.close();
            }
        }
        QFile source(temporary.fileName());
        if (!source.open(QIODevice::ReadOnly))
            throw std::runtime_error(source.errorString().toStdString());
        while (!source.atEnd()) {
            const QByteArray chunk = source.read(65536);
            if (source.error() != QFileDevice::NoError || file.write(chunk) != chunk.size())
                throw std::runtime_error("CSV copy failed");
        }
        source.close();
        if (!file.commit())
            throw std::runtime_error(file.errorString().toStdString());
        if (!temporary.remove())
            throw std::runtime_error("Exported CSV; temporary-file cleanup failed");
        // Preserve original duration and every SI config bit. Commands are
        // audit-only; accepted-step count defines the stable replay boundary.
        vehicle::app::RunRequest request;
        request.config = session_->config();
        if (const auto extended = session_->extendedConfig()) {
            request.extendedModel = true;
            request.extended = *extended;
        }
        request.stopAfterSteps = static_cast<std::uint64_t>(count - 1);
        auto manifest = vehicle::app::describe(request, "desktop");
        manifest.options = vehicle::app::frozenOptions(request);
        manifest.events = recording.events;
        switch (recording.frame.motion.status) {
        case RunStatus::Completed:
            manifest.executionStatus = "completed";
            break;
        case RunStatus::Failed:
            manifest.executionStatus = "failed";
            break;
        default:
            manifest.executionStatus = "partial (exported before completion)";
        }
        manifest.replayable = true;
        manifest.replayNote = "frozen SI config and accepted-step prefix; command events are audit only";
        const std::filesystem::path csv(path.toStdWString());
        vehicle::app::attachCsv(manifest, csv);
        vehicle::app::writeManifest(manifest, vehicle::app::manifestPathFor(csv));
        status_->setText(manifest.executionStatus == "completed"
                             ? QStringLiteral("CSV 与 manifest.json 已导出（实验已完成，包含全部已接受步）；科学验证状态仍为 unvalidated。")
                             : QStringLiteral("CSV 与 manifest.json 已导出（已接受步前缀，实验未完成）；科学验证状态仍为 unvalidated。"));
    }
    void refresh() {
        const auto view = session_->tryPresentation();
        if (!view) {
            const auto available = vehicle::desktop::actionAvailability(scene_->state.status, false, session_->isDynamic(), false);
            startButton_->setEnabled(false);
            stepButton_->setEnabled(false);
            resetButton_->setEnabled(false);
            saveButton_->setEnabled(false);
            compareButton_->setEnabled(false);
            discardDraft_->setEnabled(false);
            bodyGroup_->setEnabled(false);
            pauseButton_->setEnabled(available.pause && !pauseRequested_);
            status_->setText(QStringLiteral("等待 worker 确认；显示最后接受快照。"));
            if (cardBridge_) {
                auto lastPresented = cardBridge_->ui();
                lastPresented["statusText"] = status_->text();
                lastPresented["parametersEnabled"] = false;
                cardBridge_->pushTelemetry(std::move(lastPresented));
            }
            return;
        }
        const auto& frame = view->frame;
        const auto state = frame.motion;
        updateDraftStatus();
        capabilities_->setText(QStringLiteral("能力边界 · 不等于科学验证\n") +
                               (session_->isDynamic() ? QStringLiteral("已接线：导入动态后驱 / 固定挡；参数来源见原件。\n")
                                : frame.extended      ? QStringLiteral("已接线：纵向滑移 / 热反馈 / 线性横摆（assumed）。\n")
                                                      : QStringLiteral("已接线：旧版直线纵向模型（assumed）。\n")) +
                               QStringLiteral("未支持：悬架运动、俯仰 / 侧倾求解。显示姿态不是相应动力学结果。\n"
                                              "仅显示：车壳、结构、烟流、功率流。风洞非 CFD。\n"
                                              "局部压力：只读静态输入，不参与求解，不代表整车下压力。\n"
                                              "缺失：同身份实车验证、已验证整车气动 / Cp。\n"
                                              "可导出 ≠ 已科学验证；图中抽样 ≠ 全部记录。"));
        compareButton_->setEnabled(!session_->isDynamic());
        comparisonContext_->setText(session_->isDynamic()
                                        ? QStringLiteral("当前动态导入不支持双车窗口或 manifest 1/2 报告；可另选已导出的 legacy / extended 记录生成报告。")
                                        : QStringLiteral("A/B 从已应用配置建立独立实验：基础质量 %1 kg，油门 %2。只手动改变假设 CdA。%3")
                                              .arg(session_->config().massKg, 0, 'f', 0)
                                              .arg(session_->config().throttle, 0, 'f', 2)
                                              .arg(draft_.changedCount() ? QStringLiteral("当前有未应用草稿；不会带入比较。") : QStringLiteral("外壳切换不推导 CdA。")));
        const auto& error = view->error;
        const auto now = wall_.elapsed();
        if (now > previousWall_ && state.status == RunStatus::Running)
            computeRatio_ = 0.9 * computeRatio_ + 0.1 * (state.timeS - previousTime_) * 1000 / (now - previousWall_);
        previousTime_ = state.timeS;
        previousWall_ = now;
        scene_->state = state;
        scene_->electric = !session_->isDynamic() && session_->config().powertrain == vehicle::Powertrain::Electric;
        scene_->windMps = session_->isDynamic() ? session_->dynamicConfig().chassis.base.windMps : session_->config().windMps;
        scene_->extendedState = frame.extended;
        if (scene_->showDisplayDetails)
            sceneDetails_->setText(scene_->displayDetailsText());
        pressureReadout_->setText(scene_->pressureSummary());
        const auto frozenExtended = session_->extendedConfig();
        scene_->crossWindMps = session_->isDynamic() ? session_->dynamicConfig().chassis.crossWindMps : frozenExtended ? frozenExtended->crossWindMps
                                                                                                                       : 0;
        scene_->mappedFlow = frozenExtended && frozenExtended->mappedAero.has_value();
        grade_->setEnabled(!session_->isDynamic() && state.status == RunStatus::Ready);
        warning_->setText(session_->isDynamic()
                              ? (session_->dynamicConfig().fuelModel.directRate
                                     ? QStringLiteral("通用探索后驱 / 固定挡 / 直接燃油率；源图 estimated，整车与控制 assumed，完整身份和来源见账本。不是品牌整车验证；unvalidated、固定质量、化学能不闭合；发动机热 / boost 不支持。")
                                     : QStringLiteral("显式合成动态后驱 / 固定挡；参数来源按原件逐组声明 assumed / estimated，端口为数值推导。unvalidated、固定质量、化学能不闭合；发动机热 / boost 不支持。中性车身非厂家 CAD，气流不是 CFD；不使用演示 AWD / 8 挡动力。"))
                              : demoWarning_);
        notice_->setVisible(!notice_->text().isEmpty());
        scene_->update();
        plot_->append(state, frame.extended, !scene_->electric && frame.extended && frame.extended->engineThermalAndBoostSupported);
        const auto available = vehicle::desktop::actionAvailability(state.status, view->stable, session_->isDynamic(),
                                                                    frame.dynamic && frame.dynamic->recordingComplete);
        if (state.status != RunStatus::Running)
            pauseRequested_ = false;
        startButton_->setEnabled(available.advance);
        pauseButton_->setEnabled(available.pause && !pauseRequested_);
        stepButton_->setEnabled(available.advance);
        resetButton_->setEnabled(available.reset);
        startButton_->setText(state.status == RunStatus::Paused      ? QStringLiteral("继续冻结实验")
                              : state.status == RunStatus::Running   ? QStringLiteral("运行中")
                              : state.status == RunStatus::Completed ? QStringLiteral("计算已完成")
                              : state.status == RunStatus::Failed    ? QStringLiteral("实验失败")
                              : session_->isDynamic()                ? QStringLiteral("运行导入配置")
                                                                     : QStringLiteral("应用并运行"));
        pauseButton_->setText(pauseRequested_ ? QStringLiteral("等待暂停确认…") : QStringLiteral("暂停"));
        resetButton_->setText(session_->isDynamic()              ? QStringLiteral("重置导入实验")
                              : state.status == RunStatus::Ready ? QStringLiteral("应用草稿")
                                                                 : QStringLiteral("新实验 / 重置"));
        startButton_->setToolTip(QStringLiteral("Ready：应用当前草稿后运行；Paused：继续原冻结实验。完成/失败后先重置；命令在途时不可重复提交。"));
        resetButton_->setToolTip(QStringLiteral("清除当前未导出的实验记录并回到 Ready。运行中请先暂停；动态导入保留原配置身份。"));
        bodyGroup_->setEnabled(available.edit);
        bodyGroup_->setVisible(!session_->isDynamic());
        const bool dynamicMechanical = frame.extended &&
                                       !frame.extended->gearIndexApplicable &&
                                       !std::holds_alternative<vehicle::FuelNotSelected>(frame.extended->fuel);
        structureLegend_->setText(QStringLiteral("X 前 / Y 左 / Z 上 · 轮胎力参考点：前后轴聚合接触，空间坐标未解析；显示锚点仅示意。\n温度颜色与气流粒子不代表红热发光、烟雾或 CFD 场。拖动旋转 / 滚轮缩放 / 结构透视查看") +
                                  (dynamicMechanical ? QStringLiteral("座舱、假设机械源 / 固定后驱示意；无发动机热 / boost。")
                                                     : QStringLiteral("座舱、直六与传动示意。")));
        frozen_->setText(session_->isDynamic()
                             ? QStringLiteral("动态配置已冻结：恒坡未支持，平路配置。控件不是求解输入；重置保留原配置与 raw/canonical 身份。换配置必须再次导入。")
                             : QStringLiteral("冻结恒坡 %1% / 风速 +t %2 m/s。坡度只在 Ready 编辑；暂停后先重置回 Ready，再改配置并应用/运行。风洞和流线密度仅改变显示。")
                                   .arg(state.roadGrade * 100, 0, 'f', 1)
                                   .arg(scene_->windMps, 0, 'f', 1));
        stepButton_->setText(session_->isDynamic()
                                 ? QStringLiteral("单次公共步 %1 s").arg(session_->dynamicConfig().chassis.base.stepS, 0, 'g', 12)
                                 : QStringLiteral("单步 1 ms"));
        saveButton_->setEnabled(available.save);
        saveButton_->setToolTip(session_->isDynamic() ? QStringLiteral("动态仅 Completed + 完整记录 + 稳定边界；其它状态拒绝封存")
                                                      : QStringLiteral("稳定的 Ready / Paused / Completed 可导出已接受步。运行中先暂停；失败记录不可冒充成功。"));
        fuelPanel_->setVisible(session_->isDynamic());
        speed_->setText(QStringLiteral("%1 km/h").arg(state.speedMps * 3.6, 0, 'f', 1));
        time_->setText(QStringLiteral("%1 s").arg(state.timeS, 0, 'f', 3));
        distance_->setText(QStringLiteral("%1 m").arg(state.positionM, 0, 'f', 1));
        forces_->setText(QStringLiteral("驱动沿 t %1 N  |  气动沿 t %2 N  |  制动沿 t %3 N  |  滚阻沿 t %4 N\n重力世界 Z %5 N  |  支承沿 n %6 N  |  加速度沿 t %7 m/s²")
                             .arg(state.driveForceN, 0, 'f', 0)
                             .arg(state.aeroForceN, 0, 'f', 0)
                             .arg(state.brakeForceN, 0, 'f', 0)
                             .arg(state.rollingForceN, 0, 'f', 0)
                             .arg(state.gravityForceN, 0, 'f', 0)
                             .arg(state.normalForceN, 0, 'f', 0)
                             .arg(state.accelerationMps2, 0, 'f', 2));
        detail_->setText((QStringLiteral("固定物理步长：1 ms\n实验长度：60 s\n模型：") +
                          QString::fromLatin1(state.roadGrade != 0 ? vehicle::identity::legacyGrade.version : vehicle::identity::legacy.version) +
                          QStringLiteral("\n轴端转速：%1 rad/s\n轴端扭矩：%2 N·m\n机械功率：%3 kW\n动能：%4 kJ\n能量残差：%5 J\n\n约束：平路 / 前向 1 自由度\n静态支承 / 无轮胎滑移\n燃油示例固定挡，无换挡\n油耗 / SOC / 回收：不可用\n配置改变需重置为新实验"))
                             .arg(state.shaftSpeedRadS, 0, 'f', 1)
                             .arg(state.shaftTorqueNm, 0, 'f', 1)
                             .arg(state.mechanicalPowerW / 1000, 0, 'f', 1)
                             .arg(state.kineticEnergyJ / 1000, 0, 'f', 1)
                             .arg(state.energyResidualJ, 0, 'g', 4));
        if (frame.extended) {
            const auto& e = *frame.extended;
            const QString radius = std::abs(e.pathRadiusM) > 1e-6 ? QStringLiteral("%1 m").arg(e.pathRadiusM, 0, 'f', 1) : QStringLiteral("直线");
            forces_->setText(QStringLiteral("轮胎接触 +t：前 %1 / 后 %2 N  |  气动 +t %3 N  |  加速度沿 t %4 m/s²\n滑移率：前 %5 / 后 %6  |  滑移耗散：%7 W  |  相对风：%8 m/s\n横摆率 %9 rad/s  |  横向加速度 %10 m/s²  |  转弯半径 %11  |  航向 %12°")
                                 .arg(e.axles[0].longitudinalForceN, 0, 'f', 0)
                                 .arg(e.axles[1].longitudinalForceN, 0, 'f', 0)
                                 .arg(state.aeroForceN, 0, 'f', 0)
                                 .arg(state.accelerationMps2, 0, 'f', 2)
                                 .arg(e.axles[0].slipRatio, 0, 'f', 3)
                                 .arg(e.axles[1].slipRatio, 0, 'f', 3)
                                 .arg(e.axles[0].slipPowerW + e.axles[1].slipPowerW, 0, 'f', 0)
                                 .arg(e.relativeAirSpeedMps, 0, 'f', 1)
                                 .arg(e.yawRateRadS, 0, 'f', 3)
                                 .arg(e.lateralAccelerationMps2, 0, 'f', 2)
                                 .arg(radius)
                                 .arg(std::remainder(e.headingRad, 2 * 3.141592653589793) * 57.29577951308232, 0, 'f', 1));
            const QString engine = !e.engineThermalAndBoostSupported ? QStringLiteral("发动机热 / boost：不支持（固定地图温度不是热解）；挡位索引：不适用")
                                   : scene_->electric                ? QStringLiteral("引擎温度 / 挡位 / 增压：不可用（EV）")
                                                                     : QStringLiteral("引擎 %1 °C  |  挡位 %2 %3\n增压响应 %4 %  |  热扭矩因子 %5\n假设引擎热源 %6 W（非油耗）")
                                                            .arg(e.engineTemperatureK - 273.15, 0, 'f', 1)
                                                            .arg(e.gear)
                                                            .arg(e.shiftPhase == vehicle::ShiftPhase::TorqueCut ? QStringLiteral("换挡断扭") : QStringLiteral("接合"))
                                                            .arg(e.boostFraction * 100, 0, 'f', 0)
                                                            .arg(e.engineTorqueFactor, 0, 'f', 2)
                                                            .arg(e.engineHeatInputW, 0, 'f', 0);
            const QString drivetrain = !e.gearIndexApplicable ? QStringLiteral("后驱 / 冻结固定挡标签；不是演示 1 挡")
                                       : scene_->electric     ? QStringLiteral("后驱 / 单速（EV）")
                                                              : QStringLiteral("假设四驱 / 8挡 / 固定前%1%后%2%\n非真实中央差速器或任何厂家控制器")
                                                                .arg(e.frontDriveTorqueFraction * 100, 0, 'f', 0)
                                                                .arg((1 - e.frontDriveTorqueFraction) * 100, 0, 'f', 0);
            const auto& modelIdentity = frozenExtended && frozenExtended->mappedAero ? vehicle::identity::mapped
                                        : state.roadGrade != 0                       ? vehicle::identity::extendedGrade
                                                                                     : vehicle::identity::extended;
            detail_->setText((QStringLiteral("扩展模型 ") + QString::fromLatin1(modelIdentity.version) +
                              QStringLiteral(" / 1 ms\n%1\n前胎 %2 °C / 后胎 %3 °C\n前 μ %4 / 后 μ %5\n空气密度 %6 kg/m³\n轮端驱动功率 %7 kW\n机械预算残差 %8 J\n热预算残差 %9 J\n\n准静态纵/侧向载荷转移（仅诊断轮荷）/ %10\n线性二自由度横摆（假设）；无悬架、侧倾、联合滑移\n换挡与增压为现象学简化\n油耗 / SOC / 再生 / CFD：无"))
                                 .arg(engine)
                                 .arg(e.axles[0].tireTemperatureK - 273.15, 0, 'f', 1)
                                 .arg(e.axles[1].tireTemperatureK - 273.15, 0, 'f', 1)
                                 .arg(e.axles[0].effectiveFriction, 0, 'f', 2)
                                 .arg(e.axles[1].effectiveFriction, 0, 'f', 2)
                                 .arg(e.airDensityKgM3, 0, 'f', 3)
                                 .arg(e.sourcePowerW / 1000, 0, 'f', 1)
                                 .arg(e.mechanicalEnergyResidualJ, 0, 'g', 3)
                                 .arg(e.thermalEnergyResidualJ, 0, 'g', 3)
                                 .arg(drivetrain));
        }
        const QString names[] = {QStringLiteral("就绪"), QStringLiteral("运行"), QStringLiteral("暂停"), QStringLiteral("计算完成"), QStringLiteral("失败")};
        status_->setText(QStringLiteral("状态：%1  |  %2 / 未校准  |  计算速度：%3× 实时  |  配置冻结；重置为新实验")
                             .arg(names[static_cast<int>(state.status)])
                             .arg(frame.extended ? QStringLiteral("纵向滑移与热状态") : QStringLiteral("旧版直线"))
                             .arg(computeRatio_, 0, 'f', 2));
        if (frame.dynamic) {
            const auto& d = *frame.dynamic;
            const auto& c = session_->dynamicConfig();
            const auto* a = std::get_if<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(&d.snapshot.fuel);
            QString fuel = QStringLiteral("Unavailable：未选择或不可用；燃油数字不提供");
            if (a && *a) {
                const auto& v = **a;
                const auto* f = std::get_if<vehicle::fuel::AvailableFuel>(&v.endpoint.fuel);
                if (f)
                    fuel = QStringLiteral("available / %1  |  fuelRate %2 kg/s  |  consumed %3 kg  |  remaining %4 kg  |  initial %5 kg\nactual shaft Ps %6 W  |  rear Pr %7 W  |  generation %8  |  lastRecorded %9  |  samples %10")
                               .arg(f->branch == vehicle::fuel::Branch::Bsfc ? "bsfc" : f->branch == vehicle::fuel::Branch::DirectRate ? "direct_rate"
                                                                                                                                       : "explicit_dfco")
                               .arg(f->fuelRateKgS, 0, 'g', 12)
                               .arg(v.consumedFuelKg, 0, 'g', 12)
                               .arg(v.remainingFuelKg, 0, 'g', 12)
                               .arg(v.initialFuelKg, 0, 'g', 12)
                               .arg(v.endpoint.mechanical.shaftPowerW, 0, 'g', 12)
                               .arg(v.endpoint.mechanical.rearPowerW, 0, 'g', 12)
                               .arg(v.generation)
                               .arg(d.lastRecorded ? QString::number(std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(d.lastRecorded->fuel)->generation) : "not_started")
                               .arg(d.recordedSamples);
            } else if (const auto* u = std::get_if<vehicle::fuel::UnavailableFuel>(&d.snapshot.fuel))
                fuel = QStringLiteral("Unavailable / reason=%1；燃油数字不提供").arg(static_cast<int>(u->reason));
            fuelPanel_->setText((state.status == RunStatus::Failed ? QStringLiteral("失败 / 最后接受状态：") : QString{}) + fuel +
                                QStringLiteral("\nfixed label %1  |  configId %2  |  source policy Exploratory / per-source assumed / estimated；见账本；ports estimated\nconfigHash raw %3\ncanonical %4\nunvalidated  |  fixed mass %5 kg  |  no chemical energy closure  |  engine thermal / boost unsupported  |  gear index not applicable")
                                    .arg(QString::fromStdString(c.transmission.gear.label), QString::fromStdString(c.configurationId),
                                         QString::fromStdString(session_->dynamicIdentity().rawSha256),
                                         QString::fromStdString(session_->dynamicIdentity().canonicalSha256))
                                    .arg(c.chassis.base.massKg, 0, 'g', 12));
            detail_->setText(QStringLiteral("真实动态后驱 / 公共步 %1 s / 时长 %2 s\n发动机热 / boost：不支持\n挡位索引：不适用（仅固定标签）\n前胎 %3 K / 后胎 %4 K\n胎温与轮速来自接受快照\n气流仅解析示意，非 CFD\n固定质量 / 化学能不闭合 / unvalidated")
                                 .arg(c.chassis.base.stepS, 0, 'g', 12)
                                 .arg(c.chassis.base.durationS, 0, 'g', 12)
                                 .arg(d.snapshot.axles[0].tireTemperatureK, 0, 'g', 12)
                                 .arg(d.snapshot.axles[1].tireTemperatureK, 0, 'g', 12));
            status_->setText(QStringLiteral("动态状态：%1 | 内存记录 %2 | 文件封存状态另见通知；unvalidated")
                                 .arg(names[static_cast<int>(state.status)])
                                 .arg(d.recordingFailed ? "Failed / lastAccepted != lastRecorded" : d.recordingComplete ? "完整"
                                                                                                                        : "尚未完整；保存禁用"));
            if (dynamicResetPending_ && view->stable) {
                // Frame, diagnostic and stable boundary were copied together.
                const auto& confirmed = frame;
                const auto& reset = *confirmed.dynamic;
                const auto* resetFuel = std::get_if<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(&reset.snapshot.fuel);
                const bool resetDone = confirmed.motion.status == RunStatus::Ready && confirmed.motion.timeS == 0 &&
                                       resetFuel && *resetFuel && (*resetFuel)->generation == 0 && reset.recordedSamples == 1 &&
                                       !reset.recordingFailed && reset.diagnostic.empty();
                dynamicResetPending_ = false;
                if (resetDone) {
                    clearDisplay();
                    notice_->setText(QStringLiteral("重置完成：worker 已确认新 Ready / generation 0；使用原冻结配置，不重新读取源文件。"));
                } else
                    notice_->setText(QStringLiteral("重置失败 / 未确认新时间线：") + QString::fromStdString(reset.diagnostic));
            }
        }
        status_->setToolTip(status_->text());
        if (!cardError_.isEmpty() && !notice_->text().contains(cardError_))
            notice_->setText(notice_->text() + QStringLiteral("\n概览不可用；其他功能页可继续操作。\n") + cardError_);
        if (cardBridge_) {
            static const QStringList kinds{"ready", "running", "paused", "completed", "failed"};
            auto snapshot = scene_->partStateJson().toVariantMap();
            snapshot["statusText"] = status_->text();
            snapshot["stateKind"] = kinds.at(static_cast<int>(state.status));
            snapshot["speedKmh"] = state.speedMps * 3.6;
            snapshot["timeS"] = state.timeS;
            snapshot["distanceM"] = state.positionM;
            snapshot["parametersEnabled"] = available.edit;
            snapshot["draftPending"] = !session_->isDynamic() && draft_.changedCount() != 0;
            snapshot["draftText"] = draftStatus_->text();
            snapshot["diagnostic"] = QStringList{snapshot.value("diagnostic").toString(), notice_->text(),
                                                 QString::fromStdString(error)}
                                         .join('\n')
                                         .trimmed();
            cardBridge_->pushTelemetry(std::move(snapshot));
        }
        notice_->setVisible(!notice_->text().isEmpty());
        if (state.roadGrade != 0) {
            QString gradeDetail = detail_->text();
            gradeDetail.replace(QStringLiteral("约束：平路"), QStringLiteral("约束：恒坡"));
            gradeDetail.replace(QStringLiteral("准静态纵/侧向载荷转移（仅诊断轮荷）"), QStringLiteral("准静态恒坡纵向载荷转移（假设）"));
            gradeDetail.replace(QStringLiteral("线性二自由度横摆（假设）；无悬架、侧倾、联合滑移"), QStringLiteral("非零恒坡：直线降阶；拒绝转向/侧风/AeroMap；无悬架/侧倾/联合滑移"));
            detail_->setText(gradeDetail);
            forces_->setText(forces_->text() + QStringLiteral("\n坡度 %1% / θ %2 rad | 重力沿 t %3 N / 世界 Z %4 N | 支承 n %5 N | 前向域反力 %6 N\n世界 CG X %7 m / Z %8 m | 势能 ΔU %9 J；沿坡距离 s（非世界 X）。不模拟倒溜/真实驻车制动。")
                                                   .arg(state.roadGrade * 100, 0, 'f', 1)
                                                   .arg(state.roadAngleRad, 0, 'f', 4)
                                                   .arg(state.gravityAlongRoadForceN, 0, 'f', 1)
                                                   .arg(state.gravityForceN, 0, 'f', 1)
                                                   .arg(state.normalForceN, 0, 'f', 1)
                                                   .arg(state.domainReactionN, 0, 'f', 1)
                                                   .arg(state.worldXPositionM, 0, 'f', 3)
                                                   .arg(state.worldZPositionM, 0, 'f', 3)
                                                   .arg(state.potentialEnergyJ, 0, 'f', 1));
        }
        if (!error.empty() && error != lastError_) {
            lastError_ = error;
            if (dynamicFailureSmokeActive_)
                qWarning("Expected dynamic failure smoke diagnostic: %s", error.c_str());
            else if (dynamicSmokeActive_) {
                qCritical("Dynamic Qt solver/recording stopped: %s", error.c_str());
                QApplication::exit(4);
            } else
                QMessageBox::critical(this, QStringLiteral("求解停止"), QString::fromStdString(error));
        }
    }
    QPointer<QWidget> modelStudio_;
    QPointer<vehicle::desktop::PrototypeDesktopWindow> prototypeDesktop_;
    QTabWidget* sidePanel_ = nullptr;
    QWidget* sidePanelHost_ = nullptr;
    QStackedLayout* panelStack_ = nullptr;
    QTabBar* panelNavigation_ = nullptr;
    QPushButton* overviewButton_ = nullptr;
    QObject* cardLifetime_ = nullptr;
    vehicle::desktop::CardPanelBridge* cardBridge_ = nullptr;
    QQuickWidget* cardQuick_ = nullptr;
    QTimer* refreshTimer_ = nullptr;
    QString cardError_;
    QPointer<QWidget> pageFocus_[4];
    QPointer<QQuickItem> cardFocus_;
    QPointer<CfdJobPanel> cfdJobPanel_;
    QPointer<QDialog> cfdJobDialog_;
    QLineEdit* parameterSearch_ = nullptr;
    vehicle::desktop::DraftValues draft_;
    QLabel* draftStatus_ = nullptr;
    QPushButton* discardDraft_ = nullptr;
    QLabel *capabilities_ = nullptr, *comparisonContext_ = nullptr;
    QPushButton* compareButton_ = nullptr;
    QPushButton* panelToggle_ = nullptr;
    QSplitter* bodySplitter_ = nullptr;
    int sidebarWidth_ = 360;
    std::unique_ptr<SimulationSession> session_;
    QComboBox *powertrain_, *scenario_, *model_, *road_;
#if VEHICLE_INTERNAL_ORIGINAL_BODY
    QComboBox* bodyStyle_;
#endif
    QComboBox* sceneMode_;
    QPointer<QDialog> tunnelDialog_;
    QComboBox* bodyProfile_;
    QLabel* pressureReadout_;
    QLabel *sceneDetails_ = nullptr, *thermalScale_ = nullptr;
    QComboBox* flowDensity_;
    QCheckBox *explodedToggle_, *sectionToggle_, *partHotspotsToggle_, *measureToggle_;
    QCheckBox *powerFlowToggle_, *turntableToggle_, *orientationToggle_, *hideHudToggle_;
    QCheckBox* structureToggle_;
    QSlider* explodeSlider_;
    QComboBox* sectionAxisCombo_;
    QDoubleSpinBox* sectionOffset_;
    QCheckBox* sectionFlipToggle_;
    QPushButton *clearMeasureButton_, *saveViewportButton_;
    QDoubleSpinBox *mass_, *throttle_, *brake_, *wind_, *initial_, *grade_;
    QDoubleSpinBox *payload_, *ambient_, *altitude_, *pressure_, *accessory_, *engineInitial_, *tireInitial_, *steer_, *crosswind_;
    QGroupBox* bodyGroup_;
    QLabel *speed_, *time_, *distance_, *detail_, *forces_, *status_, *fuelPanel_, *frozen_, *notice_, *warning_, *structureLegend_;
    QString demoWarning_;
    QPushButton *startButton_, *pauseButton_, *stepButton_, *resetButton_, *saveButton_;
    VehicleScene* scene_ = nullptr;
    SpeedPlot* plot_;
    std::string lastError_;
    Snapshot smokePaused_;
    QImage pausedFrame_;
    bool pauseFrozen_ = false;
    bool dynamicSmokeActive_ = false;
    bool dynamicFailureSmokeActive_ = false;
    bool dynamicResetPending_ = false;
    bool pauseRequested_ = false;
    QElapsedTimer wall_;
    double previousTime_ = 0, computeRatio_ = 0;
    qint64 previousWall_ = 0;
};

#if VEHICLE_DESKTOP_NATIVE_QA
int runPrototypeDesktopQa(QWidget& mainWindow, const QString& directory,
                          const QString& definitionPath);
#endif

int main(int argc, char** argv) {
    QQuickWindow::setGraphicsApi(QSGRendererInterface::OpenGL);
    QSurfaceFormat format;
    format.setRenderableType(QSurfaceFormat::OpenGL);
    format.setVersion(2, 1);
    format.setProfile(QSurfaceFormat::CompatibilityProfile);
    format.setDepthBufferSize(24);
    QSurfaceFormat::setDefaultFormat(format);
    QApplication app(argc, argv);
#if defined(Q_OS_MACOS)
    // A terminal-launched Qt process stays inaccessible to System Events until
    // it adopts the regular activation policy. Regular is 0.
    id nsApp = ((id(*)(Class, SEL))objc_msgSend)(
        objc_getClass("NSApplication"), sel_registerName("sharedApplication"));
    SEL policy = sel_registerName("setActivationPolicy:");
    if (((BOOL(*)(id, SEL, SEL))objc_msgSend)(
            nsApp, sel_registerName("respondsToSelector:"), policy))
        ((void (*)(id, SEL, long))objc_msgSend)(nsApp, policy, 0);
#endif
    app.setStyle("Fusion");
    auto palette = app.palette();
    palette.setColor(QPalette::Highlight, vehicle::desktop::tokens::accent.color());
    palette.setColor(QPalette::HighlightedText, vehicle::desktop::tokens::accentText.color());
    app.setPalette(palette);
    const auto uiFont = vehicle::desktop::loadApplicationFont();
    if (!uiFont) {
        qCritical("%s", qPrintable(uiFont.error));
        QMessageBox::critical(nullptr, QStringLiteral("界面字体加载失败"), uiFont.error);
        return 1;
    }
    app.setFont(uiFont.font);
    app.setStyleSheet(vehicle::desktop::theme());
    const int studioQa = app.arguments().indexOf("--model-studio-qa-dir");
    if (studioQa >= 0) {
        if (!VEHICLE_DESKTOP_NATIVE_QA || studioQa + 1 >= app.arguments().size())
            return 3;
        return runModelStudioQa(app.arguments().at(studioQa + 1));
    }
    if (app.arguments().contains("--model-studio")) {
        createModelStudio()->show();
        return app.exec();
    }
    vehicle::desktop::CardQaOptions cardQa;
    try {
        cardQa = vehicle::desktop::cardQaOptions(app.arguments(), VEHICLE_DESKTOP_NATIVE_QA);
    } catch (const std::exception& error) {
        qCritical("Card QA: %s", error.what());
        return 4;
    }
    if (app.arguments().contains("--tunnel-qa-dir") || app.arguments().contains("--tunnel-qa-case"))
        return VehicleScene::tunnelQa(app.arguments());
    try {
        const auto arguments = app.arguments();
        const bool classicQa = arguments.contains("--workbench-qa-dir") || arguments.contains("--ui-qa-dir") ||
                               arguments.contains("--inspection-qa-dir") || arguments.contains("--cfd-job-qa-dir") ||
                               arguments.contains("--cfd-field-qa-dir") || arguments.contains("--cfd-map-qa-dir") ||
                               arguments.contains("--smoke-dir") || arguments.contains("--paired-smoke-dir") ||
                               arguments.contains("--bench-dir") || arguments.contains("--latency-dir") || arguments.contains("--shot");
        MainWindow window(classicQa, arguments.contains("--card-ui-fail-source"));
        window.show();
#if VEHICLE_DESKTOP_NATIVE_QA
        const int prototypeQa = arguments.indexOf(QStringLiteral("--prototype-qa-dir"));
        if (prototypeQa >= 0) {
            if (prototypeQa + 2 >= arguments.size())
                throw std::invalid_argument(
                    "--prototype-qa-dir requires a NEW directory and a definition");
            return runPrototypeDesktopQa(window, arguments.at(prototypeQa + 1),
                                         arguments.at(prototypeQa + 2));
        }
        const int windowFit = arguments.indexOf("--window-fit-qa-dir");
        if (windowFit >= 0) {
            if (windowFit + 1 >= arguments.size())
                throw std::invalid_argument("--window-fit-qa-dir requires a NEW output directory");
            window.windowFitQa(arguments[windowFit + 1]);
            return app.exec();
        }
        if (cardQa.active()) {
            try {
                window.cardUiQa(cardQa.directory, cardQa.explode, cardQa.failSource,
                                cardQa.dynamicConfig.isEmpty() ? QStringLiteral(VEHICLE_CARD_QA_DYNAMIC_CONFIG) : cardQa.dynamicConfig);
            } catch (const std::exception& error) {
                qCritical("Card QA: %s", error.what());
                return 4;
            }
            return app.exec();
        }
#endif
        const int workbenchQa = arguments.indexOf("--workbench-qa-dir");
        if (workbenchQa >= 0) {
            if (workbenchQa + 1 >= arguments.size())
                throw std::invalid_argument("--workbench-qa-dir requires a NEW output directory");
            window.workbenchQa(arguments[workbenchQa + 1]);
            return app.exec();
        }
        const int uiQa = arguments.indexOf("--ui-qa-dir");
        if (uiQa >= 0) {
            if (uiQa + 1 >= arguments.size())
                throw std::invalid_argument("--ui-qa-dir requires a directory");
            window.uiQa(arguments[uiQa + 1]);
            return app.exec();
        }
        const int inspectionQaArg = arguments.indexOf("--inspection-qa-dir");
        if (inspectionQaArg >= 0) {
            if (inspectionQaArg + 1 >= arguments.size())
                throw std::invalid_argument("--inspection-qa-dir requires a directory");
            window.inspectionQa(arguments[inspectionQaArg + 1]);
            return app.exec();
        }
        const int cfdJobQaArg = arguments.indexOf("--cfd-job-qa-dir");
        if (cfdJobQaArg >= 0) {
            if (cfdJobQaArg + 1 >= arguments.size())
                throw std::invalid_argument("--cfd-job-qa-dir requires a NEW output directory");
            window.cfdJobQa(arguments[cfdJobQaArg + 1]);
            return app.exec();
        }
        const int cfdFieldQaArg = arguments.indexOf("--cfd-field-qa-dir");
        if (cfdFieldQaArg >= 0) {
            if (cfdFieldQaArg + 1 >= arguments.size())
                throw std::invalid_argument("--cfd-field-qa-dir requires a NEW output directory");
            window.cfdFieldQa(arguments[cfdFieldQaArg + 1]);
            return app.exec();
        }
        const int cfdMapQaArg = arguments.indexOf("--cfd-map-qa-dir");
        if (cfdMapQaArg >= 0) {
            if (cfdMapQaArg + 1 >= arguments.size())
                throw std::invalid_argument("--cfd-map-qa-dir requires a NEW output directory");
            window.cfdMapQa(arguments[cfdMapQaArg + 1]);
            return app.exec();
        }
        const int pairedSmoke = arguments.indexOf("--paired-smoke-dir");
        if (pairedSmoke >= 0) {
            if (pairedSmoke + 1 >= arguments.size())
                throw std::invalid_argument("--paired-smoke-dir requires a new output directory");
            window.pairedSmoke(arguments[pairedSmoke + 1]);
        }
        if (arguments.contains("--legacy"))
            window.useLegacy();
        if (arguments.contains("--electric"))
            window.useElectric();
        if (arguments.contains("--hot-demo"))
            window.hotInitialCondition();
        if (arguments.contains("--tunnel"))
            window.useTunnel();
        const int windArg = arguments.indexOf("--wind");
        if (windArg >= 0 && windArg + 1 < arguments.size())
            window.useWind(QString(arguments[windArg + 1]).toDouble());
        const int viewArg = arguments.indexOf("--view");
        if (viewArg >= 0 && viewArg + 1 < arguments.size())
            window.useView(QString(arguments[viewArg + 1]).toInt());
        const int densityArg = arguments.indexOf("--density");
        if (densityArg >= 0 && densityArg + 1 < arguments.size())
            window.useDensity(QString(arguments[densityArg + 1]).toInt());
        const int scenario = arguments.indexOf("--scenario");
        if (scenario >= 0 && scenario + 1 < arguments.size())
            window.useScenario(QString(arguments[scenario + 1]).toInt());
        const int smoke = arguments.indexOf("--smoke-dir");
        const int failureSmoke = arguments.indexOf("--dynamic-failure-smoke-config");
        if (failureSmoke >= 0) {
            if (failureSmoke + 1 >= arguments.size() || smoke < 0 || smoke + 1 >= arguments.size()) {
                qCritical("--dynamic-failure-smoke-config requires a path and --smoke-dir");
                return 4;
            }
            window.dynamicFailureSmoke(arguments[failureSmoke + 1], arguments[smoke + 1]);
            return app.exec();
        }
        const int dynamicSmoke = arguments.indexOf("--dynamic-smoke-config");
        if (dynamicSmoke >= 0) {
            if (dynamicSmoke + 1 >= arguments.size() || smoke < 0 || smoke + 1 >= arguments.size()) {
                qCritical("--dynamic-smoke-config requires a path and --smoke-dir");
                return 4;
            }
            window.dynamicSmoke(arguments[dynamicSmoke + 1], arguments[smoke + 1]);
            return app.exec();
        }
        const int latency = arguments.indexOf("--latency-dir");
        if (latency >= 0) {
            if (latency + 1 >= arguments.size()) {
                qCritical("--latency-dir requires a directory");
                return 4;
            }
            int samples = 1000;
            const int count = arguments.indexOf("--latency-samples");
            if (count >= 0 && count + 1 < arguments.size())
                samples = QString(arguments[count + 1]).toInt();
            window.latencyBench(arguments[latency + 1], samples);
            return app.exec();
        }
        const int bench = arguments.indexOf("--bench-dir");
        if (bench >= 0) {
            // Argument errors go to stderr and exit: a modal dialog would block automation.
            if (bench + 1 >= arguments.size()) {
                qCritical("--bench-dir requires a directory");
                return 4;
            }
            int frames = 600, width = 1920, height = 1080;
            const int benchFrames = arguments.indexOf("--bench-frames");
            if (benchFrames >= 0 && benchFrames + 1 < arguments.size())
                frames = QString(arguments[benchFrames + 1]).toInt();
            const int benchSize = arguments.indexOf("--bench-size");
            if (benchSize >= 0 && benchSize + 1 < arguments.size()) {
                const auto parts = QString(arguments[benchSize + 1]).split(QLatin1Char('x'));
                if (parts.size() == 2) {
                    width = parts[0].toInt();
                    height = parts[1].toInt();
                }
            }
            if (frames <= 0 || width <= 0 || height <= 0) {
                qCritical("--bench-frames and --bench-size must be positive");
                return 4;
            }
            window.bench(arguments[bench + 1], frames, width, height, arguments.contains("--bench-full-viewport"));
        }
        const int shot = arguments.indexOf("--shot");
        if (shot >= 0) {
            if (shot + 1 >= arguments.size()) {
                qCritical("--shot requires a directory");
                return 4;
            }
            window.shot(arguments[shot + 1]);
            return app.exec();
        }
        if (smoke >= 0) {
            if (smoke + 1 >= arguments.size())
                throw std::invalid_argument("--smoke-dir requires a directory");
            window.smoke(arguments[smoke + 1]);
        } else if (arguments.contains("--autostart"))
            window.autostart();
        return app.exec();
    } catch (const std::exception& error) {
        if (cardQa.active() || cardQa.failSource)
            qCritical("Card QA startup failed: %s", error.what());
        else
            QMessageBox::critical(nullptr, QStringLiteral("启动失败"), QString::fromUtf8(error.what()));
        return 4;
    }
}
