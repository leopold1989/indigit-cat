#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle_scene.hpp"
#include "baseline_params.hpp"

#include <QApplication>
#include <QComboBox>
#include <QCheckBox>
#include <QDateTime>
#include <QDialog>
#include <QDir>
#include <QDoubleSpinBox>
#include <QElapsedTimer>
#include <QFile>
#include <QFileDialog>
#include <QFormLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QMainWindow>
#include <QMessageBox>
#include <QMouseEvent>
#include <QOpenGLWidget>
#include <QPainter>
#include <QPushButton>
#include <QSaveFile>
#include <QScrollArea>
#include <QSurfaceFormat>
#include <QTemporaryFile>
#include <QTextEdit>
#include <QFileInfo>
#include <QTimer>
#include <QVBoxLayout>
#include <QWheelEvent>
#include <GL/gl.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <deque>
#include <memory>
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
                         Step };
    struct Frame {
        Snapshot motion;
        std::optional<vehicle::ExtendedSnapshot> extended;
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
    ~SimulationSession() {
        worker_.request_stop();
        wake_.notify_all();
        worker_.join();
    }
    void command(Command command) {
        std::lock_guard lock(mutex_);
        if (commands_.size() >= 32)
            throw std::runtime_error("Command queue full");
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
    std::string error() const {
        std::lock_guard lock(mutex_);
        return error_;
    }
    const Config& config() const { return config_; }
    const std::optional<vehicle::ExtendedConfig>& extendedConfig() const { return extendedConfig_; }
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
            if (extendedConfig_)
                runBackend(vehicle::ExtendedExperiment(*extendedConfig_), stop);
            else
                runBackend(vehicle::Experiment(config_), stop);
        } catch (const std::exception& error) {
            std::lock_guard lock(mutex_);
            latest_.motion.status = RunStatus::Failed;
            if (latest_.extended)
                latest_.extended->motion.status = RunStatus::Failed;
            error_ = error.what();
        }
    }
    const Config config_;
    const std::optional<vehicle::ExtendedConfig> extendedConfig_;
    mutable std::mutex mutex_;
    std::condition_variable wake_;
    Frame latest_;
    std::vector<Snapshot> records_;
    std::vector<vehicle::ExtendedSnapshot> extendedRecords_;
    std::vector<vehicle::app::AuditEvent> events_;
    std::size_t commandsInFlight_ = 0;
    std::deque<std::pair<Command, std::chrono::steady_clock::time_point>> commands_;
    bool recordLatency_ = false;
    std::vector<double> latenciesMs_;
    std::string error_;
    std::jthread worker_;
};

class SpeedPlot : public QWidget {
  public:
    std::deque<QPointF> samples;
    std::deque<std::array<double, 4>> temperatures;
    bool engineAvailable = false;
    explicit SpeedPlot(QWidget* parent = nullptr)
        : QWidget(parent) { setMinimumHeight(150); }
    void append(const Snapshot& state, const std::optional<vehicle::ExtendedSnapshot>& extended = {}, bool ice = false) {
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
        painter.fillRect(rect(), QColor("#101e2b"));
        const QRectF area(52, 30, width() - 104, height() - 62);
        double maximum = 40;
        for (const auto& sample : samples)
            maximum = std::max(maximum, sample.y() * 1.1);
        painter.setPen(QColor("#283d50"));
        for (int i = 0; i <= 4; ++i) {
            const double y = area.bottom() - area.height() * i / 4;
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y));
            painter.setPen(QColor("#8199ae"));
            painter.drawText(QRectF(0, y - 9, 44, 18), Qt::AlignRight, QString::number(maximum * i / 4, 'f', 0));
            painter.setPen(QColor("#283d50"));
        }
        painter.setPen(QColor("#a8bfd1"));
        painter.drawText(12, 20, temperatures.empty() ? QStringLiteral("车速 km/h · CSV 保存每个接受步") : QStringLiteral("车速 km/h（青 / 左轴）  ·  胎温 °C（前蓝 / 后橙）  ·  引擎 °C（红，ICE / 右轴）"));
        if (!samples.empty()) {
            const double left = std::max(0.0, samples.back().x() - 20);
            QPolygonF line;
            for (const auto& sample : samples)
                if (sample.x() >= left)
                    line << QPointF(area.left() + (sample.x() - left) / 20 * area.width(),
                                    area.bottom() - sample.y() / maximum * area.height());
            painter.setPen(QPen(QColor("#48d5c5"), 2));
            painter.drawPolyline(line);
            if (!temperatures.empty()) {
                const QColor colors[] = {QColor("#63abff"), QColor("#ffbe65"), QColor("#ff718b")};
                const double tempMinimum = -40, tempMaximum = 180;
                for (int channel = 1; channel <= (engineAvailable ? 3 : 2); ++channel) {
                    QPolygonF thermal;
                    for (const auto& sample : temperatures)
                        if (sample[0] >= left)
                            thermal << QPointF(area.left() + (sample[0] - left) / 20 * area.width(),
                                               area.bottom() - (sample[channel] - tempMinimum) / (tempMaximum - tempMinimum) * area.height());
                    painter.setPen(QPen(colors[channel - 1], 1.5));
                    painter.drawPolyline(thermal);
                }
                painter.setPen(QColor("#c2a69f"));
                for (int i = 0; i <= 4; ++i)
                    painter.drawText(QRectF(area.right() + 5, area.bottom() - area.height() * i / 4 - 9, 42, 18),
                                     Qt::AlignLeft, QString::number(tempMinimum + (tempMaximum - tempMinimum) * i / 4, 'f', 0));
            }
            painter.setPen(QColor("#8199ae"));
            painter.drawText(52, height() - 8, QStringLiteral("%1 – %2 s").arg(left, 0, 'f', 1).arg(left + 20, 0, 'f', 1));
        }
    }
};

class MainWindow : public QMainWindow {
  public:
    MainWindow() {
        setWindowTitle(QStringLiteral("数字汽车 · 多因素研究原型"));
        resize(1480, 960);
        auto* root = new QWidget;
        setCentralWidget(root);
        auto* layout = new QVBoxLayout(root);
        auto* title = new QLabel(QStringLiteral("数字汽车  /  VEHICLE DYNAMICS LAB"));
        title->setStyleSheet("font-size:24px;font-weight:700;color:#e3effa;padding:8px;");
        layout->addWidget(title);
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        auto* warning = new QLabel(QStringLiteral("默认中性演示车身 / 非厂家 CAD；内部原创外形仅限非商业。燃油扩展为假设四驱8挡固定扭矩分配（非任何厂家控制器标定）。全部物理参数 assumed、未校准。气流不是 CFD；热源非燃油模型。基线参数未接入动力学。"));
#else
        auto* warning = new QLabel(QStringLiteral("仅中性演示车身 / 非厂家 CAD。燃油扩展为假设四驱8挡固定扭矩分配（非任何厂家控制器标定）。全部物理参数 assumed、未校准。气流不是 CFD；热源非燃油模型。基线参数未接入动力学。"));
#endif
        warning->setWordWrap(true);
        warning->setStyleSheet("background:#3b3020;color:#f6cd85;padding:12px;border-radius:6px;");
        layout->addWidget(warning);
        auto* validation = new QLabel(QStringLiteral("科学验证状态：未验证（unvalidated）"));
        validation->setStyleSheet("color:#f6cd85;font-weight:700;padding:4px;");
        layout->addWidget(validation);
        auto* body = new QHBoxLayout;
        layout->addLayout(body, 1);
        auto* leftPanel = new QWidget;
        auto* left = new QVBoxLayout(leftPanel);
        auto* scroll = new QScrollArea;
        scroll->setWidgetResizable(true);
        scroll->setWidget(leftPanel);
        scroll->setMinimumWidth(335);
        body->addWidget(scroll, 1);
        auto* group = new QGroupBox(QStringLiteral("新实验配置 · SI 单位"));
        auto* form = new QFormLayout(group);
        powertrain_ = new QComboBox;
        powertrain_->addItems({QStringLiteral("电动 · 假设恒扭矩/恒功率"), QStringLiteral("燃油 · 假设直六/增压响应")});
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
        form->addRow(QStringLiteral("顺风 +X"), wind_);
        form->addRow(QStringLiteral("初速"), initial_);
        form->addRow(QStringLiteral("方向盘转角（前轮，左正）"), steer_);
        form->addRow(QStringLiteral("侧风 +Y"), crosswind_);
        form->addRow(QStringLiteral("路面附着"), road_);
        form->addRow(QStringLiteral("载荷"), payload_);
        form->addRow(QStringLiteral("环境 / 路温"), ambient_);
        form->addRow(QStringLiteral("海拔"), altitude_);
        form->addRow(QStringLiteral("胎压（固定）"), pressure_);
        form->addRow(QStringLiteral("附件轴功率"), accessory_);
        form->addRow(QStringLiteral("引擎初温"), engineInitial_);
        form->addRow(QStringLiteral("轮胎初温"), tireInitial_);
        bodyGroup_ = group;
        left->addWidget(group);
        auto* start = new QPushButton(QStringLiteral("运行 / 继续"));
        auto* pause = new QPushButton(QStringLiteral("暂停"));
        auto* step = new QPushButton(QStringLiteral("单步 1 ms"));
        auto* reset = new QPushButton(QStringLiteral("应用配置 / 重置"));
        auto* save = new QPushButton(QStringLiteral("导出已接受步 CSV"));
        for (auto* button : {start, pause, step, reset, save})
            left->addWidget(button);
        auto* ledger = new QPushButton(QStringLiteral("数据来源账本"));
        left->addWidget(ledger);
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
        auto* views = new QHBoxLayout;
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        auto* bodyLabel = new QLabel(QStringLiteral("车身："));
        bodyStyle_ = new QComboBox;
        bodyStyle_->addItems({QStringLiteral("中性演示（默认）"), QStringLiteral("内部原创外形（非商业）")});
        views->addWidget(bodyLabel);
        views->addWidget(bodyStyle_);
#else
        views->addWidget(new QLabel(QStringLiteral("车身：中性演示")));
#endif
        auto* air = new QCheckBox(QStringLiteral("气流"));
        auto* thermal = new QCheckBox(QStringLiteral("热图"));
        auto* structure = new QCheckBox(QStringLiteral("结构透视"));
        air->setChecked(true);
        thermal->setChecked(true);
        for (auto* checkbox : {air, thermal, structure})
            views->addWidget(checkbox);
        detail_ = new QLabel;
        detail_->setWordWrap(true);
        detail_->setStyleSheet("color:#9bb3c7;padding:8px;");
        left->addWidget(detail_);
        left->addStretch();
        auto* right = new QVBoxLayout;
        body->addLayout(right, 3);
        auto* cards = new QHBoxLayout;
        speed_ = new QLabel;
        time_ = new QLabel;
        distance_ = new QLabel;
        for (auto* card : {speed_, time_, distance_}) {
            card->setStyleSheet("background:#15283a;color:#67decb;font-size:23px;font-weight:600;padding:14px;border-radius:6px;");
            cards->addWidget(card);
        }
        right->addLayout(cards);
        right->addLayout(views);
        scene_ = new VehicleScene;
#if VEHICLE_INTERNAL_ORIGINAL_BODY
        connect(bodyStyle_, &QComboBox::currentIndexChanged, this, [this](int index) {
            scene_->neutralBody = index == 0;
            scene_->update();
        });
#endif
        right->addWidget(scene_, 1);
        forces_ = new QLabel;
        forces_->setWordWrap(true);
        forces_->setStyleSheet("background:#15283a;color:#bbcede;padding:10px;");
        right->addWidget(forces_);
        auto* legend = new QLabel(QStringLiteral("X 前 / Y 左 / Z 上 · 轮胎力参考点：前后轴聚合接触，空间坐标未解析；显示锚点仅示意。\n温度颜色与气流粒子不代表红热发光、烟雾或 CFD 场。拖动旋转 / 滚轮缩放 / 结构透视查看座舱、直六与传动示意。"));
        legend->setWordWrap(true);
        legend->setStyleSheet("color:#8ba5ba;font-size:11px;");
        right->addWidget(legend);
        plot_ = new SpeedPlot;
        right->addWidget(plot_);
        status_ = new QLabel;
        layout->addWidget(status_);
        connect(start, &QPushButton::clicked, this, [this] {
            guarded([this] {
                if (session_->snapshot().status == RunStatus::Ready)
                    resetSession();
                session_->command(SimulationSession::Command::Start);
            });
        });
        connect(pause, &QPushButton::clicked, this, [this] { guarded([this] { session_->command(SimulationSession::Command::Pause); }); });
        connect(step, &QPushButton::clicked, this, [this] { guarded([this] { session_->command(SimulationSession::Command::Step); }); });
        connect(reset, &QPushButton::clicked, this, [this] { guarded([this] { resetSession(); }); });
        connect(save, &QPushButton::clicked, this, [this] {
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
        updateModelControls();
        wall_.start();
        resetSession();
        auto* timer = new QTimer(this);
        connect(timer, &QTimer::timeout, this, [this] { refresh(); });
        timer->start(33);
    }
    void autostart() { session_->command(SimulationSession::Command::Start); }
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
    // Application-scene frame budget (PRD 6.1 method). Renders the live scene
    // and records the CPU wall time of VehicleScene::paintGL per frame, then
    // writes frames.csv for tools/perf/analyze-frames.ps1. Presentation only;
    // does not advance a different model or change rendering behaviour.
    void latencyBench(const QString& directory, int samples) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create latency directory");
        if (samples <= 0)
            throw std::invalid_argument("--latency-samples must be positive");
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

    void bench(const QString& directory, int frames, int width, int height) {
        if (!QDir().mkpath(directory))
            throw std::runtime_error("Cannot create bench directory");
        if (frames <= 0)
            throw std::invalid_argument("--bench-frames must be positive");
        resize(width, height);
        QElapsedTimer clock;
        clock.start();
        QTimer::singleShot(600, this, [this] { autostart(); });
        QTimer::singleShot(1000, this, [this] {
            scene_->renderTimesMs.clear();
            scene_->renderStartMs.clear();
            scene_->recordFrameTiming = true;
        });
        auto* poll = new QTimer(this);
        connect(poll, &QTimer::timeout, this, [this, directory, frames, width, height, poll, clock] {
            if (static_cast<int>(scene_->renderTimesMs.size()) < frames)
                return;
            scene_->recordFrameTiming = false;
            poll->stop();
            try {
                const auto times = scene_->renderTimesMs;
                const auto starts = scene_->renderStartMs;
                if (static_cast<int>(times.size()) < frames || starts.size() != times.size())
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
                QJsonObject report{{"frames", frames},
                                   {"scene_width", scene_->width()},
                                   {"scene_height", scene_->height()},
                                   {"window_width", this->width()},
                                   {"window_height", this->height()},
                                   {"requested_width", width},
                                   {"requested_height", height},
                                   {"elapsed_ms", static_cast<double>(clock.elapsed())},
                                   {"opengl_valid", scene_->isValid()},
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

  private:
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
    void resetSession() {
        Config config;
        config.powertrain = powertrain_->currentIndex() == 0 ? vehicle::Powertrain::Electric : vehicle::Powertrain::Combustion;
        config.massKg = mass_->value();
        config.throttle = throttle_->value();
        config.brake = brake_->value();
        config.windMps = wind_->value();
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
        plot_->samples.clear();
        plot_->temperatures.clear();
        lastError_.clear();
        previousTime_ = 0;
        previousWall_ = wall_.elapsed();
        computeRatio_ = 0;
        refresh();
    }
    QString provenanceLedger() const {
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
        row(QStringLiteral("顺风 +X"), c.windMps, "m/s");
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
        const auto frame = session_->frame();
        const auto state = frame.motion;
        const auto error = session_->error();
        const auto now = wall_.elapsed();
        if (now > previousWall_ && state.status == RunStatus::Running)
            computeRatio_ = 0.9 * computeRatio_ + 0.1 * (state.timeS - previousTime_) * 1000 / (now - previousWall_);
        previousTime_ = state.timeS;
        previousWall_ = now;
        scene_->state = state;
        scene_->electric = session_->config().powertrain == vehicle::Powertrain::Electric;
        scene_->windMps = session_->config().windMps;
        scene_->extendedState = frame.extended;
        scene_->update();
        plot_->append(state, frame.extended, !scene_->electric);
        bodyGroup_->setEnabled(state.status == RunStatus::Ready);
        speed_->setText(QStringLiteral("%1 km/h").arg(state.speedMps * 3.6, 0, 'f', 1));
        time_->setText(QStringLiteral("%1 s").arg(state.timeS, 0, 'f', 3));
        distance_->setText(QStringLiteral("%1 m").arg(state.positionM, 0, 'f', 1));
        forces_->setText(QStringLiteral("驱动 %1 N  |  气动 %2 N  |  制动 %3 N  |  滚阻 %4 N\n重力 Z %5 N  |  支承 Z %6 N  |  加速度 X %7 m/s²")
                             .arg(state.driveForceN, 0, 'f', 0)
                             .arg(state.aeroForceN, 0, 'f', 0)
                             .arg(state.brakeForceN, 0, 'f', 0)
                             .arg(state.rollingForceN, 0, 'f', 0)
                             .arg(state.gravityForceN, 0, 'f', 0)
                             .arg(state.normalForceN, 0, 'f', 0)
                             .arg(state.accelerationMps2, 0, 'f', 2));
        detail_->setText(QStringLiteral("固定物理步长：1 ms\n实验长度：60 s\n模型：assumed-1d-v0.1\n轴端转速：%1 rad/s\n轴端扭矩：%2 N·m\n机械功率：%3 kW\n动能：%4 kJ\n能量残差：%5 J\n\n约束：平路 / 前向 1 自由度\n静态支承 / 无轮胎滑移\n燃油示例固定挡，无换挡\n油耗 / SOC / 回收：不可用\n配置改变需重置为新实验")
                             .arg(state.shaftSpeedRadS, 0, 'f', 1)
                             .arg(state.shaftTorqueNm, 0, 'f', 1)
                             .arg(state.mechanicalPowerW / 1000, 0, 'f', 1)
                             .arg(state.kineticEnergyJ / 1000, 0, 'f', 1)
                             .arg(state.energyResidualJ, 0, 'g', 4));
        if (frame.extended) {
            const auto& e = *frame.extended;
            const QString radius = std::abs(e.pathRadiusM) > 1e-6 ? QStringLiteral("%1 m").arg(e.pathRadiusM, 0, 'f', 1) : QStringLiteral("直线");
            forces_->setText(QStringLiteral("轮胎接触 X：前 %1 / 后 %2 N  |  气动 X %3 N  |  加速度 %4 m/s²\n滑移率：前 %5 / 后 %6  |  滑移耗散：%7 W  |  相对风：%8 m/s\n横摆率 %9 rad/s  |  横向加速度 %10 m/s²  |  转弯半径 %11  |  航向 %12°")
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
            const QString engine = scene_->electric ? QStringLiteral("引擎温度 / 挡位 / 增压：不可用（EV）")
                                                    : QStringLiteral("引擎 %1 °C  |  挡位 %2 %3\n增压响应 %4 %  |  热扭矩因子 %5\n假设引擎热源 %6 W（非油耗）")
                                                          .arg(e.engineTemperatureK - 273.15, 0, 'f', 1)
                                                          .arg(e.gear)
                                                          .arg(e.shiftPhase == vehicle::ShiftPhase::TorqueCut ? QStringLiteral("换挡断扭") : QStringLiteral("接合"))
                                                          .arg(e.boostFraction * 100, 0, 'f', 0)
                                                          .arg(e.engineTorqueFactor, 0, 'f', 2)
                                                          .arg(e.engineHeatInputW, 0, 'f', 0);
            const QString drivetrain = scene_->electric ? QStringLiteral("后驱 / 单速（EV）")
                                                        : QStringLiteral("假设四驱 / 8挡 / 固定前%1%后%2%\n非真实中央差速器或任何厂家控制器")
                                                              .arg(e.frontDriveTorqueFraction * 100, 0, 'f', 0)
                                                              .arg((1 - e.frontDriveTorqueFraction) * 100, 0, 'f', 0);
            detail_->setText(QStringLiteral("扩展模型 assumed-v0.4 / 1 ms\n%1\n前胎 %2 °C / 后胎 %3 °C\n前 μ %4 / 后 μ %5\n空气密度 %6 kg/m³\n轮端驱动功率 %7 kW\n机械预算残差 %8 J\n热预算残差 %9 J\n\n准静态纵/侧向载荷转移（仅诊断轮荷）/ %10\n线性二自由度横摆（假设）；无悬架、侧倾、联合滑移\n换挡与增压为现象学简化\n油耗 / SOC / 再生 / CFD：无")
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
        if (!error.empty() && error != lastError_) {
            lastError_ = error;
            QMessageBox::critical(this, QStringLiteral("求解停止"), QString::fromStdString(error));
        }
    }
    std::unique_ptr<SimulationSession> session_;
    QComboBox *powertrain_, *scenario_, *model_, *road_;
#if VEHICLE_INTERNAL_ORIGINAL_BODY
    QComboBox* bodyStyle_;
#endif
    QDoubleSpinBox *mass_, *throttle_, *brake_, *wind_, *initial_;
    QDoubleSpinBox *payload_, *ambient_, *altitude_, *pressure_, *accessory_, *engineInitial_, *tireInitial_, *steer_, *crosswind_;
    QGroupBox* bodyGroup_;
    QLabel *speed_, *time_, *distance_, *detail_, *forces_, *status_;
    VehicleScene* scene_;
    SpeedPlot* plot_;
    std::string lastError_;
    Snapshot smokePaused_;
    QImage pausedFrame_;
    bool pauseFrozen_ = false;
    QElapsedTimer wall_;
    double previousTime_ = 0, computeRatio_ = 0;
    qint64 previousWall_ = 0;
};

int main(int argc, char** argv) {
    QSurfaceFormat format;
    format.setVersion(2, 1);
    format.setProfile(QSurfaceFormat::CompatibilityProfile);
    format.setDepthBufferSize(24);
    QSurfaceFormat::setDefaultFormat(format);
    QApplication app(argc, argv);
    app.setFont(QFont(QStringLiteral("Microsoft YaHei UI"), 10));
    app.setStyleSheet(
        "QWidget{background:#0b1622;color:#c9dbea;}"
        "QGroupBox{border:1px solid #294055;border-radius:6px;margin-top:12px;padding:14px 8px 8px;}"
        "QGroupBox::title{subcontrol-origin:margin;left:10px;color:#71d7ca;}"
        "QPushButton{background:#1c3b50;border:1px solid #335c73;border-radius:5px;padding:10px;}"
        "QPushButton:hover{background:#28516a;}"
        "QComboBox,QDoubleSpinBox{background:#162a3b;border:1px solid #355065;padding:5px;}"
        "QWidget:disabled{color:#657a8a;}");
    try {
        MainWindow window;
        window.show();
        const auto arguments = app.arguments();
        if (arguments.contains("--legacy"))
            window.useLegacy();
        if (arguments.contains("--electric"))
            window.useElectric();
        if (arguments.contains("--hot-demo"))
            window.hotInitialCondition();
        const int scenario = arguments.indexOf("--scenario");
        if (scenario >= 0 && scenario + 1 < arguments.size())
            window.useScenario(QString(arguments[scenario + 1]).toInt());
        const int smoke = arguments.indexOf("--smoke-dir");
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
            window.bench(arguments[bench + 1], frames, width, height);
        } else if (smoke >= 0) {
            if (smoke + 1 >= arguments.size())
                throw std::invalid_argument("--smoke-dir requires a directory");
            window.smoke(arguments[smoke + 1]);
        } else if (arguments.contains("--autostart"))
            window.autostart();
        return app.exec();
    } catch (const std::exception& error) {
        QMessageBox::critical(nullptr, QStringLiteral("启动失败"), QString::fromUtf8(error.what()));
        return 4;
    }
}
