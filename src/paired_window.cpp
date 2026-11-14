#include "paired_window.hpp"
#include "vehicle_scene.hpp"
#include "desktop_theme.hpp"
#include <QApplication>
#include <QCheckBox>
#include <QCloseEvent>
#include <QComboBox>
#include <QDoubleSpinBox>
#include <QFileDialog>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QImage>
#include <QEventLoop>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QSaveFile>
#include <QLabel>
#include <QLineEdit>
#include <QMessageBox>
#include <QPainter>
#include <QPainterPath>
#include <QPushButton>
#include <QScrollArea>
#include <QSplitter>
#include <QTabWidget>
#include <QTimer>
#include <QVBoxLayout>
#include <algorithm>
#include <array>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>

namespace {
using namespace vehicle;
using namespace vehicle::app;
using Clock = std::chrono::steady_clock;
enum class Command { Start,
                     Pause,
                     Step,
                     Reset,
                     Export };
// Thread adapter only: a single worker owns and advances the application.
class PairSession {
  public:
    struct View {
        std::shared_ptr<const PairFrame> frame;
        std::vector<std::shared_ptr<const PairFrame>> display;
        bool stable = false;
        bool workerStopped = false;
        std::uint64_t acknowledged = 0;
        std::string notice;
    };
    explicit PairSession(PairRequest request)
        : pair_(std::make_unique<PairedExperiment>(std::move(request))) {
        publish();
        worker_ = std::jthread([this](std::stop_token stop) { run(stop); });
    }
    ~PairSession() { stop(); }
    void stop() {
        if (worker_.joinable()) {
            worker_.request_stop();
            wake_.notify_all();
            worker_.join();
        }
    }
    std::uint64_t command(Command c, std::filesystem::path path = {}) {
        std::lock_guard lock(mutex_);
        if (stopped_)
            throw std::runtime_error("Comparison worker stopped");
        const bool stable = commands_.empty() && !inFlight_ && latest_->status != RunStatus::Running;
        if ((c == Command::Step || c == Command::Reset || c == Command::Export) && !stable)
            throw std::runtime_error("请先暂停并等待共同接受步确认，再单步、重置或导出。");
        if (latest_->status == RunStatus::Failed && c != Command::Reset)
            throw std::runtime_error("配对计算失败：请重置；完整前缀已保留。");
        if (commands_.size() >= 32)
            throw std::runtime_error("Comparison command queue full");
        const auto id = ++issued_;
        commands_.push_back({c, std::move(path), id});
        wake_.notify_all();
        return id;
    }
    View view() const {
        std::lock_guard lock(mutex_);
        return {latest_, {display_.begin(), display_.end()}, commands_.empty() && !inFlight_ && latest_->status != RunStatus::Running, stopped_, acknowledged_, notice_};
    }

  private:
    struct Task {
        Command command;
        std::filesystem::path path;
        std::uint64_t id;
    };
    void publish() {
        auto f = std::make_shared<PairFrame>(pair_->frame());
        std::lock_guard lock(mutex_);
        if (!latest_ || latest_->generation != f->generation) {
            display_.clear();
            displayStride_ = 1;
        }
        if (display_.empty() || display_.back()->acceptedStep != f->acceptedStep) {
            // Presentation decimation only: preserve the initial point and
            // current endpoint. The scientific journal remains untouched.
            if (display_.size() >= 2000) {
                std::deque<std::shared_ptr<const PairFrame>> reduced;
                for (std::size_t i = 0; i < display_.size(); i += 2)
                    reduced.push_back(display_[i]);
                display_.swap(reduced);
                displayStride_ *= 2;
            }
            if (display_.empty() || f->acceptedStep % displayStride_ == 0)
                display_.push_back(f);
        }
        latest_ = std::move(f);
    }
    void run(std::stop_token stop) {
        try {
            while (!stop.stop_requested()) {
                std::optional<Task> task;
                {
                    std::unique_lock lock(mutex_);
                    if (commands_.empty() && latest_->status != RunStatus::Running)
                        wake_.wait(lock, [&] { return stop.stop_requested() || !commands_.empty(); });
                    if (stop.stop_requested())
                        break;
                    if (!commands_.empty()) {
                        task = std::move(commands_.front());
                        commands_.pop_front();
                    }
                    inFlight_ = true;
                }
                if (task) {
                    try {
                        switch (task->command) {
                        case Command::Start:
                            pair_->start();
                            break;
                        case Command::Pause:
                            pair_->pause();
                            break;
                        case Command::Step:
                            pair_->step();
                            break;
                        case Command::Reset:
                            pair_->reset();
                            break;
                        case Command::Export:
                            exportPairBundle(*pair_, task->path, "desktop");
                            break;
                        }
                        std::lock_guard lock(mutex_);
                        notice_ = task->command == Command::Export ? "记录包已完成；未执行重算，科学验证未完成。" : "";
                    } catch (const std::exception& e) {
                        std::lock_guard lock(mutex_);
                        notice_ = e.what();
                    }
                } else
                    pair_->advance();
                publish();
                {
                    std::unique_lock lock(mutex_);
                    inFlight_ = false;
                    if (task)
                        acknowledged_ = task->id;
                    // Wake at every public step. Wall-clock pacing only; the
                    // frozen solver grid and paired simulation time never vary.
                    if (latest_->status == RunStatus::Running && commands_.empty())
                        wake_.wait_for(lock, std::chrono::duration<double>(pair_->requestA().config.stepS), [&] { return stop.stop_requested() || !commands_.empty(); });
                }
            }
        } catch (const std::exception& e) {
            std::lock_guard lock(mutex_);
            notice_ = std::string("Comparison worker stopped: ") + e.what();
            auto failed = std::make_shared<PairFrame>(*latest_);
            failed->status = RunStatus::Failed;
            failed->diagnostic = notice_;
            latest_ = std::move(failed);
        }
        std::lock_guard lock(mutex_);
        stopped_ = true;
        inFlight_ = false;
        commands_.clear();
    }
    std::unique_ptr<PairedExperiment> pair_;
    mutable std::mutex mutex_;
    std::condition_variable wake_;
    std::deque<Task> commands_;
    std::shared_ptr<const PairFrame> latest_;
    std::deque<std::shared_ptr<const PairFrame>> display_;
    std::uint64_t displayStride_ = 1, issued_ = 0, acknowledged_ = 0;
    bool inFlight_ = false, stopped_ = false;
    std::string notice_;
    std::jthread worker_;
};
QString statusName(RunStatus s) {
    switch (s) {
    case RunStatus::Ready:
        return QStringLiteral("准备就绪");
    case RunStatus::Running:
        return QStringLiteral("同步运行");
    case RunStatus::Paused:
        return QStringLiteral("已暂停");
    case RunStatus::Completed:
        return QStringLiteral("积分完成");
    case RunStatus::Failed:
        return QStringLiteral("配对失败");
    }
    return {};
}
class PairPlot : public QWidget {
  public:
    std::vector<std::shared_ptr<const PairFrame>> samples;
    explicit PairPlot(QWidget* parent = nullptr)
        : QWidget(parent) { setMinimumSize(340, 200); }
    QRectF plotArea() const { return {64, 44, static_cast<qreal>(std::max(1, width() - 90)), static_cast<qreal>(std::max(1, height() - 84))}; }
    static QPen seriesPen(bool a) {
        namespace ui = vehicle::desktop::tokens;
        return QPen((a ? ui::chartA : ui::chartB).color(), ui::chartLineWidth, a ? Qt::SolidLine : Qt::DashLine);
    }
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        namespace ui = vehicle::desktop::tokens;
        p.fillRect(rect(), ui::panelBackground.color());
        const QRectF plot = plotArea();
        double time = 0, low = 0, high = 0;
        for (const auto& f : samples) {
            time = std::max(time, f->a.timeS);
            low = std::min({low, f->a.speedMps * 3.6, f->b.speedMps * 3.6});
            high = std::max({high, f->a.speedMps * 3.6, f->b.speedMps * 3.6});
        }
        if (time <= 0)
            time = 1;
        if (high == low)
            high = low + 1;
        else
            high += (high - low) * .08;
        p.setPen(ui::chartGrid.color());
        for (int i = 0; i <= 4; ++i) {
            const double y = plot.bottom() - plot.height() * i / 4.;
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y));
            p.setPen(ui::mutedText.color());
            p.drawText(QRectF(0, y - 10, 56, 20), Qt::AlignRight | Qt::AlignVCenter, QString::number(low + (high - low) * i / 4., 'f', 1));
            p.setPen(ui::chartGrid.color());
        }
        p.setPen(ui::mutedText.color());
        for (int i = 0; i <= 4; ++i) {
            const double x = plot.left() + plot.width() * i / 4.;
            p.drawText(QRectF(x - 30, plot.bottom() + 4, 60, 20), Qt::AlignCenter, QString::number(time * i / 4., 'g', 3));
        }
        p.setPen(ui::secondaryText.color());
        p.drawText(10, 20, QStringLiteral("Speed km/h"));
        p.drawText(width() - 98, height() - 4, QStringLiteral("Time s"));
        for (bool a : {true, false}) {
            const int x = a ? 136 : 240;
            p.setPen(seriesPen(a));
            p.drawLine(x, 16, x + 30, 16);
            p.setPen(ui::secondaryText.color());
            p.drawText(x + 36, 21, a ? QStringLiteral("A solid") : QStringLiteral("B dashed"));
        }
        if (samples.empty()) {
            p.setPen(ui::mutedText.color());
            p.drawText(plot, Qt::AlignCenter, QStringLiteral("No paired records / missing"));
            return;
        }
        p.save();
        p.setClipRect(plot.adjusted(-5, -5, 5, 5));
        for (bool a : {true, false}) {
            p.setPen(seriesPen(a));
            QPainterPath curve;
            bool first = true;
            std::vector<QPointF> points;
            for (const auto& f : samples) {
                const auto& s = a ? f->a : f->b;
                const QPointF at(plot.left() + s.timeS / time * plot.width(), plot.bottom() - (s.speedMps * 3.6 - low) / (high - low) * plot.height());
                if (first) {
                    curve.moveTo(at);
                    first = false;
                } else
                    curve.lineTo(at);
                points.push_back(at);
            }
            p.setBrush(Qt::NoBrush);
            p.drawPath(curve);
            // Filled circles A / hollow squares B preserve coincident samples.
            p.setPen(QPen(seriesPen(a).color(), 1.4));
            p.setBrush(a ? QBrush(seriesPen(a).color()) : QBrush(Qt::NoBrush));
            for (const auto& at : points)
                if (a)
                    p.drawEllipse(at, 2.6, 2.6);
                else
                    p.drawRect(QRectF(at.x() - 4, at.y() - 4, 8, 8));
        }
        p.restore();
        if (samples.size() == 1) {
            p.setPen(ui::mutedText.color());
            p.drawText(plot.adjusted(8, 5, -8, -5), Qt::AlignTop | Qt::AlignRight, QStringLiteral("Single recorded sample"));
        }
    }
};
void checkPairPlotRendering() {
    PairPlot plot;
    plot.resize(720, 220);
    const auto colorsInPlot = [&] {
        QImage image(plot.size(), QImage::Format_ARGB32);
        image.fill(Qt::transparent);
        plot.render(&image);
        std::array<int, 2> counts{};
        const auto area = plot.plotArea().toAlignedRect().intersected(image.rect());
        for (int y = area.top(); y <= area.bottom(); ++y)
            for (int x = area.left(); x <= area.right(); ++x)
                for (int i = 0; i < 2; ++i)
                    if (image.pixelColor(x, y) == PairPlot::seriesPen(i == 0).color())
                        ++counts[i];
        return counts;
    };
    const auto require = [](bool ok) { if (!ok) throw std::runtime_error("paired plot native regression"); };
    require(colorsInPlot() == std::array<int, 2>{0, 0}); // no placeholder data
    auto point = std::make_shared<PairFrame>();
    point->a.timeS = point->b.timeS = 0;
    point->a.speedMps = point->b.speedMps = 0;
    plot.samples = {point};
    auto counts = colorsInPlot();
    require(counts[0] > 0 && counts[1] > 0); // coincident single samples remain identifiable
    for (int i = 1; i <= 3; ++i) {
        auto next = std::make_shared<PairFrame>(*point);
        next->a.timeS = next->b.timeS = i;
        plot.samples.push_back(next);
    }
    counts = colorsInPlot();
    require(counts[0] > 0 && counts[1] > 0); // zero constant records remain visible
    require(PairPlot::seriesPen(true).style() == Qt::SolidLine && PairPlot::seriesPen(false).style() == Qt::DashLine);
    // Coincident curved series must not fill the area between the curve and
    // its closing chord: that area is not an A/B difference.
    plot.samples.clear();
    for (int i = 0; i < 3; ++i) {
        auto sample = std::make_shared<PairFrame>();
        sample->a.timeS = sample->b.timeS = i;
        sample->a.speedMps = sample->b.speedMps = i * i;
        plot.samples.push_back(sample);
    }
    QImage curved(plot.size(), QImage::Format_ARGB32);
    curved.fill(Qt::transparent);
    plot.render(&curved);
    const QRectF area = plot.plotArea();
    const QPoint between(qRound(area.left() + area.width() * .5),
                         qRound(area.bottom() - area.height() * (1.5 / (4. * 1.08))));
    require(curved.pixelColor(between) != PairPlot::seriesPen(true).color());
}
} // namespace

struct PairedWindow::Impl {
    PairedWindow* window;
    RunRequest source;
    PairRequest frozen;
    std::unique_ptr<PairSession> session;
    VehicleScene *a = nullptr, *b = nullptr;
    QDoubleSpinBox *cdaA = nullptr, *cdaB = nullptr, *duration = nullptr;
    QComboBox *bodyA = nullptr, *bodyB = nullptr;
    QCheckBox* cameraSync = nullptr;
    QLabel* cameraStatus = nullptr;
    QLabel *shared = nullptr, *status = nullptr, *metricA = nullptr, *metricB = nullptr, *areaA = nullptr, *areaB = nullptr, *delta = nullptr, *notice = nullptr;
    QPushButton *start = nullptr, *pause = nullptr, *step = nullptr, *reset = nullptr, *save = nullptr;
    PairPlot* plot = nullptr;
    QTimer* timer = nullptr;
    bool closing = false;
    bool dirtyCdaA = false, dirtyCdaB = false, dirtyDuration = false;
    QString uiNotice;
    std::uint64_t uiNoticeAcknowledged = 0;
    static double drag(const RunRequest& r) { return r.extendedModel ? r.extended.base.dragAreaM2 : r.config.dragAreaM2; }
    PairRequest controls() const {
        auto r = frozen;
        if (dirtyCdaA)
            r.dragAreaAM2 = cdaA->value();
        if (dirtyCdaB)
            r.dragAreaBM2 = cdaB->value();
        r.bodyA = bodyA->currentData().toString().toStdString();
        r.bodyB = bodyB->currentData().toString().toStdString();
        if (dirtyDuration) {
            r.common.config.durationS = duration->value();
            if (r.common.extendedModel)
                r.common.extended.base.durationS = duration->value();
        }
        return r;
    }
    void prepareReady() {
        const auto v = session->view();
        if (!v.stable || v.frame->status != RunStatus::Ready || v.frame->acceptedStep != 0)
            return;
        auto next = controls();
        if (next.dragAreaAM2 != frozen.dragAreaAM2 || next.dragAreaBM2 != frozen.dragAreaBM2 ||
            next.bodyA != frozen.bodyA || next.bodyB != frozen.bodyB || next.common.config.durationS != frozen.common.config.durationS) {
            auto replacement = std::make_unique<PairSession>(next);
            session = std::move(replacement);
            frozen = std::move(next);
            dirtyCdaA = dirtyCdaB = dirtyDuration = false;
            uiNotice.clear();
            uiNoticeAcknowledged = 0;
        }
    }
    template <class F>
    void guard(F action) {
        try {
            action();
        } catch (const std::exception& e) {
            uiNotice = QString::fromUtf8(e.what());
            uiNoticeAcknowledged = session->view().acknowledged;
            notice->setText(uiNotice);
        }
    }
    Impl(PairedWindow* w, RunRequest r)
        : window(w), source(std::move(r)) {
        if (source.extendedModel)
            source.config = source.extended.base;
        frozen.common = source;
        frozen.common.stopAfterSteps.reset();
        frozen.common.frozenOptions.clear();
        frozen.common.config.durationS = std::min(source.config.durationS, 20.);
        if (source.extendedModel)
            frozen.common.extended.base = frozen.common.config;
        frozen.dragAreaAM2 = frozen.dragAreaBM2 = drag(source);
        frozen.sourceNote = "frozen-single-session";
        session = std::make_unique<PairSession>(frozen);
        window->setWindowTitle(QStringLiteral("INDIGIT · 双车对比 / 并排实验台"));
        window->resize(1420, 980);
        window->setMinimumSize(700, 520);
        window->setStyleSheet(vehicle::desktop::theme());
        auto* outer = new QVBoxLayout(window);
        outer->setContentsMargins(12, 8, 12, 8);
        // Keep the existing 760x640 comparison viewport share with 11 pt text.
        outer->setSpacing(3);
        auto* content = new QWidget;
        auto* layout = new QVBoxLayout(content);
        layout->setContentsMargins(4, 0, 4, 0);
        layout->setSpacing(3);
        auto* title = new QLabel(QStringLiteral("双车对比  /  并排实验台"));
        title->setObjectName("pairTitle");
        auto* heading = new QHBoxLayout;
        heading->addWidget(title);
        heading->addStretch();
        auto* badge = new QLabel(QStringLiteral("假设 / 未校准 · 科学验证未完成"));
        badge->setToolTip(QStringLiteral("假设参数 · 未校准 · 两次独立实验 · 科学验证未完成"));
        badge->setObjectName("validationBadge");
        heading->addWidget(badge);
        outer->addLayout(heading);
        auto* tabs = new QTabWidget;
        tabs->setObjectName("pairedTabs");
        tabs->addTab(content, QStringLiteral("A / B 视口"));
        auto* settingsScroll = new QScrollArea;
        settingsScroll->setWidgetResizable(true);
        settingsScroll->setFrameShape(QFrame::NoFrame);
        auto* settings = new QWidget;
        auto* settingsLayout = new QVBoxLayout(settings);
        settingsScroll->setWidget(settings);
        tabs->addTab(settingsScroll, QStringLiteral("配置 / 数据 / 曲线"));
        outer->addWidget(tabs, 1);
        auto* conditions = new QGroupBox(QStringLiteral("共享动力与车辆条件 · 冻结配置副本"));
        auto* conditionsLayout = new QVBoxLayout(conditions);
        shared = new QLabel;
        shared->setWordWrap(true);
        conditionsLayout->addWidget(shared);
        auto* actions = new QHBoxLayout;
        start = new QPushButton(QStringLiteral("同步开始 / 继续"));
        start->setObjectName("primaryAction");
        pause = new QPushButton(QStringLiteral("暂停"));
        step = new QPushButton(QStringLiteral("单步"));
        reset = new QPushButton(QStringLiteral("重置"));
        save = new QPushButton(QStringLiteral("导出对比包…"));
        for (auto* button : {start, pause, step, reset, save})
            actions->addWidget(button);
        outer->addLayout(actions);
        auto* timeRow = new QHBoxLayout;
        timeRow->addWidget(new QLabel(QStringLiteral("共同对比时长")));
        duration = new QDoubleSpinBox;
        duration->setObjectName("pairDuration");
        duration->setRange(.000001, 3600);
        duration->setDecimals(6);
        duration->setSuffix(QStringLiteral(" s"));
        duration->setValue(frozen.common.config.durationS);
        timeRow->addWidget(duration);
        cameraSync = new QCheckBox(QStringLiteral("同步相机 · 旋转 / 缩放 / 视角"));
        cameraSync->setChecked(true);
        cameraSync->setToolTip(QStringLiteral("开启时 A 与 B 共享相机；关闭后可分别观察。相机不改变两个实验的公共时间。"));
        timeRow->addStretch();
        conditionsLayout->addLayout(timeRow);
        settingsLayout->addWidget(conditions);
        auto* cameraRow = new QHBoxLayout;
        cameraRow->addWidget(cameraSync);
        cameraStatus = new QLabel;
        cameraStatus->setObjectName("pairCameraStatus");
        cameraRow->addWidget(cameraStatus);
        cameraRow->addStretch();
        layout->addLayout(cameraRow);
        auto* viewportRow = new QSplitter(Qt::Horizontal);
        viewportRow->setChildrenCollapsible(false);
        layout->addWidget(viewportRow, 1);
        const auto card = [&](bool side) {
            auto* group = new QGroupBox(side ? QStringLiteral("A · 原创显示外壳") : QStringLiteral("B · 原创显示外壳"));
            group->setProperty("comparisonSide", side ? "A" : "B");
            auto* v = new QVBoxLayout(group);
            v->setContentsMargins(4, 6, 4, 4);
            v->setSpacing(2);
            auto* settingsGroup = new QGroupBox(side ? QStringLiteral("A · 假设阻力与显示外壳") : QStringLiteral("B · 假设阻力与显示外壳"));
            auto* configuration = new QVBoxLayout(settingsGroup);
            settingsLayout->addWidget(settingsGroup);
            auto* row = new QHBoxLayout;
            auto* body = new QComboBox;
            body->addItem("Coupe", "coupe");
            body->addItem("Fastback", "fastback");
            body->addItem("Track", "track");
            body->setCurrentIndex(side ? 0 : 1);
            body->setObjectName(side ? "pairBodyA" : "pairBodyB");
            row->addWidget(body);
            auto* cda = new QDoubleSpinBox;
            cda->setRange(0, 20);
            cda->setDecimals(8);
            cda->setValue(drag(source));
            cda->setSuffix(QStringLiteral(" m²"));
            cda->setObjectName(side ? "pairCdaA" : "pairCdaB");
            row->addWidget(new QLabel("CdA"));
            row->addWidget(cda);
            configuration->addLayout(row);
            auto* provenance = new QLabel;
            provenance->setWordWrap(true);
            configuration->addWidget(provenance);
            auto* metric = new QLabel;
            metric->setObjectName("pairMetric");
            metric->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
            v->addWidget(metric);
            auto* scene = new VehicleScene;
            scene->setMinimumSize(280, 160);
            scene->bodyProfile = side ? vehicle::display::BodyProfile::Coupe : vehicle::display::BodyProfile::Fastback;
            v->addWidget(scene, 1);
            auto* views = new QHBoxLayout;
            for (const auto& item : std::initializer_list<std::pair<QString, int>>{{QStringLiteral("前视"), 0}, {QStringLiteral("后视"), 1}, {QStringLiteral("高视"), 2}}) {
                auto* button = new QPushButton(item.first);
                button->setProperty("cameraControl", true);
                QObject::connect(button, &QPushButton::clicked, window, [scene, index = item.second] { scene->setInspectionView(index); });
                views->addWidget(button);
            }
            v->addLayout(views);
            viewportRow->addWidget(group);
            QObject::connect(body, &QComboBox::currentIndexChanged, window, [scene](int index) {scene->bodyProfile=static_cast<vehicle::display::BodyProfile>(index);scene->update(); });
            QObject::connect(body, &QComboBox::currentTextChanged, window, [group, side](const QString& name) { group->setTitle((side ? QStringLiteral("A · ") : QStringLiteral("B · ")) + name); });
            group->setTitle((side ? QStringLiteral("A · ") : QStringLiteral("B · ")) + body->currentText());
            if (side) {
                a = scene;
                bodyA = body;
                cdaA = cda;
                metricA = metric;
                areaA = provenance;
            } else {
                b = scene;
                bodyB = body;
                cdaB = cda;
                metricB = metric;
                areaB = provenance;
            }
        };
        card(true);
        card(false);
        QObject::connect(cdaA, &QDoubleSpinBox::valueChanged, window, [this] { dirtyCdaA = true; });
        QObject::connect(cdaB, &QDoubleSpinBox::valueChanged, window, [this] { dirtyCdaB = true; });
        QObject::connect(duration, &QDoubleSpinBox::valueChanged, window, [this] { dirtyDuration = true; });
        a->cameraChanged = [this](auto camera) {if(cameraSync->isChecked())b->setCameraState(camera); };
        b->cameraChanged = [this](auto camera) {if(cameraSync->isChecked())a->setCameraState(camera); };
        QObject::connect(cameraSync, &QCheckBox::toggled, window, [this](bool on) {if(on)b->setCameraState(a->cameraState()); });
        delta = new QLabel;
        delta->setObjectName("pairMetric");
        delta->setWordWrap(true);
        layout->addWidget(delta);
        plot = new PairPlot;
        settingsLayout->addWidget(plot, 1);
        status = new QLabel;
        status->setWordWrap(true);
        outer->addWidget(status);
        auto* disclaimer = new QLabel(QStringLiteral("外壳只作显示，不推导阻力。气流为示意，非 CFD；不计算尾流、碰撞或车车作用。"));
        disclaimer->setWordWrap(true);
        outer->addWidget(disclaimer);
        notice = new QLabel;
        notice->setObjectName("notice");
        notice->setWordWrap(true);
        outer->addWidget(notice);
        QObject::connect(start, &QPushButton::clicked, window, [this] { guard([&] {prepareReady();session->command(Command::Start); }); });
        QObject::connect(step, &QPushButton::clicked, window, [this] { guard([&] {prepareReady();session->command(Command::Step); }); });
        QObject::connect(pause, &QPushButton::clicked, window, [this] { guard([&] { session->command(Command::Pause); }); });
        QObject::connect(reset, &QPushButton::clicked, window, [this] { guard([&] { session->command(Command::Reset); }); });
        QObject::connect(save, &QPushButton::clicked, window, [this] {
            const auto path = QFileDialog::getSaveFileName(window, QStringLiteral("选择全新的对比目录名称（不能选已有目录）"), "comparison");
            if (path.isEmpty())
                return;
            guard([&] {prepareReady();session->command(Command::Export,std::filesystem::path(path.toStdWString())); });
        });
        timer = new QTimer(window);
        QObject::connect(timer, &QTimer::timeout, window, [this] { refresh(); });
        timer->start(33);
        refresh();
    }
    void refresh() {
        cameraStatus->setText(cameraSync->isChecked() ? QStringLiteral("相机同步：开启") : QStringLiteral("相机同步：关闭 · 独立观察"));
        const auto v = session->view();
        const auto& f = *v.frame;
        const bool editable = v.stable && f.status == RunStatus::Ready && f.acceptedStep == 0;
        for (auto* box : {cdaA, cdaB, duration})
            box->setEnabled(editable);
        bodyA->setEnabled(editable);
        bodyB->setEnabled(editable);
        const auto& c = frozen.common.config;
        const double roof = frozen.common.extendedModel ? frozen.common.extended.roofDragAreaM2 : 0;
        const auto proposed = editable ? controls() : frozen;
        const auto area = [&](double cda) { return QStringLiteral("基础 CdA %1 m² · 共同附件 %2 m² · 总面积 %3 m²\nassumed / 未校准 · 真实外壳数据缺失").arg(cda, 0, 'g', 17).arg(roof, 0, 'g', 17).arg(cda + roof, 0, 'g', 17); };
        areaA->setText(area(proposed.dragAreaAM2));
        areaB->setText(area(proposed.dragAreaBM2));
        shared->setText(QStringLiteral("车辆与动力条件来自当前冻结配置 · %1 / %2 · 质量 %3 kg · 载荷 %4 kg · 步长 %5 s\n油门 %6 / 制动 %7 · 纵风 %8 m/s · 坡度 %9 · 共同对比时长 %10 s；其余动力、传动、轮胎、控制、初态与环境条件相同。")
                            .arg(frozen.common.extendedModel ? "extended" : "legacy", c.powertrain == Powertrain::Electric ? QStringLiteral("电动") : QStringLiteral("燃油"))
                            .arg(c.massKg)
                            .arg(frozen.common.extendedModel ? frozen.common.extended.payloadKg : 0)
                            .arg(c.stepS, 0, 'g', 10)
                            .arg(c.throttle)
                            .arg(c.brake)
                            .arg(c.windMps)
                            .arg(c.roadGrade)
                            .arg(editable && dirtyDuration ? duration->value() : c.durationS));
        const auto publish = [&](VehicleScene* scene, const Snapshot& s, const std::optional<ExtendedSnapshot>& e) {scene->state=s;scene->extendedState=e;scene->electric=c.powertrain==Powertrain::Electric;scene->windMps=c.windMps;scene->crossWindMps=0;scene->mappedFlow=false;scene->update(); };
        publish(a, f.a, f.extendedA);
        publish(b, f.b, f.extendedB);
        metricA->setText(QStringLiteral("A  %1 km/h  ·  %2 m").arg(f.a.speedMps * 3.6, 0, 'f', 2).arg(f.a.positionM, 0, 'f', 2));
        metricB->setText(QStringLiteral("B  %1 km/h  ·  %2 m").arg(f.b.speedMps * 3.6, 0, 'f', 2).arg(f.b.positionM, 0, 'f', 2));
        delta->setText(QStringLiteral("A − B   速度差 %1 km/h   ·   距离差 %2 m").arg(f.deltaSpeedMps * 3.6, 0, 'f', 3).arg(f.deltaDistanceM, 0, 'f', 3));
        plot->samples = v.display;
        if (plot->samples.empty() || plot->samples.back()->acceptedStep != f.acceptedStep)
            plot->samples.push_back(v.frame);
        plot->update();
        status->setText(QStringLiteral("%1 · 共同时间 %2 s · 接受步 %3 · 代 %4%5").arg(statusName(f.status)).arg(f.a.timeS, 0, 'f', 6).arg(static_cast<qulonglong>(f.acceptedStep)).arg(static_cast<qulonglong>(f.generation)).arg(v.stable ? QStringLiteral(" · 已确认稳定边界") : QStringLiteral(" · 等待公共安全边界")));
        if (!f.diagnostic.empty())
            notice->setText(QString::fromStdString(f.diagnostic));
        else if (!v.notice.empty())
            notice->setText(QString::fromStdString(v.notice));
        else if (!uiNotice.isEmpty() && v.acknowledged <= uiNoticeAcknowledged)
            notice->setText(uiNotice);
        else {
            uiNotice.clear();
            notice->clear();
        }
        notice->setVisible(!notice->text().isEmpty());
        start->setEnabled(v.stable && (f.status == RunStatus::Ready || f.status == RunStatus::Paused));
        pause->setEnabled(f.status == RunStatus::Running);
        step->setEnabled(v.stable && (f.status == RunStatus::Ready || f.status == RunStatus::Paused));
        reset->setEnabled(v.stable);
        save->setEnabled(v.stable && f.status != RunStatus::Failed);
    }
    void stop() {
        if (closing)
            return;
        closing = true;
        timer->stop();
        a->cameraChanged = {};
        b->cameraChanged = {};
        session->stop();
    }
};
PairedWindow::PairedWindow(vehicle::app::RunRequest source, QWidget* parent)
    : QWidget(parent, Qt::Window), impl_(std::make_unique<Impl>(this, std::move(source))) {}
PairedWindow::~PairedWindow() {
    impl_->stop();
}
void PairedWindow::closeEvent(QCloseEvent* e) {
    impl_->stop();
    QWidget::closeEvent(e);
}
void PairedWindow::smoke(const QString& directory) {
    auto* poll = new QTimer(this);
    auto phase = std::make_shared<int>(-2);
    auto issued = std::make_shared<std::uint64_t>(0);
    auto clock = std::make_shared<Clock::time_point>(Clock::now());
    auto pausedImage = std::make_shared<QImage>();
    QObject::connect(poll, &QTimer::timeout, this, [this, poll, phase, issued, clock, directory, pausedImage] {
        try {
            auto& p = *impl_;
            const auto v = p.session->view();
            if (Clock::now() - *clock > std::chrono::seconds(30))
                throw std::runtime_error("paired native smoke timeout");
            const auto check = [](bool b, const char* message) {if(!b)throw std::runtime_error(message); };
            if (*phase == -2) {
                checkPairPlotRendering();
                *issued = p.session->command(Command::Export, std::filesystem::temp_directory_path());
                *phase = -1;
            } else if (*phase == -1 && v.stable && v.acknowledged >= *issued) {
                check(!v.notice.empty(), "existing-directory export failure not reported");
                p.refresh();
                check(!p.notice->text().isEmpty(), "export failure feedback missing");
                *issued = p.session->command(Command::Reset);
                *phase = -3;
            } else if (*phase == -3 && v.stable && v.acknowledged >= *issued) {
                p.refresh();
                check(v.frame->status == RunStatus::Ready && p.notice->text().isEmpty(), "reset retained stale failure feedback");
                *phase = 0;
            } else if (*phase == 0) {
                resize(760, 640);
                p.a->setInspectionView(1);
                check(p.a->cameraState() == p.b->cameraState(), "camera preset did not synchronize");
                p.a->setCameraState({-70, 30, 9}, true);
                check(p.a->cameraState() == p.b->cameraState(), "camera orbit did not synchronize");
                p.cameraSync->setChecked(false);
                p.refresh();
                const auto independentB = p.b->cameraState();
                p.a->setInspectionView(3);
                check(p.b->cameraState() == independentB && p.cameraStatus->text().contains(QStringLiteral("关闭")), "independent camera/status failed");
                p.cameraSync->setChecked(true);
                p.refresh();
                check(p.a->cameraState() == p.b->cameraState() && p.cameraStatus->text().contains(QStringLiteral("开启")), "camera resync/status failed");
                *issued = p.session->command(Command::Start);
                ++*phase;
            } else if (*phase == 1 && v.frame->acceptedStep >= 5) {
                *issued = p.session->command(Command::Pause);
                ++*phase;
            } else if (v.stable && v.acknowledged >= *issued) {
                if (*phase == 2) {
                    check(v.frame->status == RunStatus::Paused && v.frame->a.timeS == v.frame->b.timeS, "paired pause boundary");
                    p.refresh();
                    *pausedImage = grab().toImage();
                    *issued = v.frame->acceptedStep;
                    *phase = 3;
                    QTimer::singleShot(50, this, [this, issued, phase] {try{if(impl_->session->view().frame->acceptedStep!=*issued)throw std::runtime_error("pause advanced");*issued=impl_->session->command(Command::Step);*phase=4;}catch(const std::exception& e){qCritical("paired smoke: %s",e.what());QApplication::exit(4);} });
                } else if (*phase == 4) {
                    check(v.frame->a.timeS == v.frame->b.timeS && p.plot->samples.size() >= 2, "paired step/render samples");
                    *issued = p.session->command(Command::Reset);
                    ++*phase;
                } else if (*phase == 5) {
                    check(v.frame->acceptedStep == 0 && v.frame->generation == 2, "confirmed reset missing");
                    *issued = p.session->command(Command::Export, std::filesystem::path(directory.toStdWString()));
                    ++*phase;
                } else if (*phase == 6) {
                    if (!std::filesystem::exists(std::filesystem::path(directory.toStdWString()) / "comparison.json"))
                        return;
                    check(p.a->isValid() && p.b->isValid() && p.a->frameCount > 0 && p.b->frameCount > 0, "two native GL scenes missing");
                    check(grab().save(directory + "/paired-native.png"), "native screenshot save failed");
                    poll->stop();
                    QJsonArray layouts;
                    for (const QSize size : {QSize(760, 640), QSize(1200, 800), QSize(1920, 1080)}) {
                        resize(size);
                        move(0, 0);
                        QEventLoop settle;
                        QTimer::singleShot(120, &settle, &QEventLoop::quit);
                        settle.exec();
                        QSize actual = this->size();
                        bool verticalCapped = false;
                        if (actual.width() == size.width() && actual.height() != size.height()) {
                            resize(size.width(), 4096);
                            move(0, 0);
                            QEventLoop capSettle;
                            QTimer::singleShot(120, &capSettle, &QEventLoop::quit);
                            capSettle.exec();
                            const QSize maximum = this->size();
                            resize(size);
                            move(0, 0);
                            QEventLoop restoreSettle;
                            QTimer::singleShot(120, &restoreSettle, &QEventLoop::quit);
                            restoreSettle.exec();
                            verticalCapped = maximum.width() == size.width() && maximum.height() < 4096 &&
                                             maximum.height() == this->height();
                            actual = this->size();
                        }
                        for (auto* scene : {p.a, p.b}) {
                            const QRect bounds(scene->mapTo(this, QPoint{}), scene->size());
                            qInfo("paired layout window=%dx%d scene=%d,%d %dx%d visible=%dx%d contained=%d",
                                  width(), height(), bounds.x(), bounds.y(), scene->width(), scene->height(),
                                  scene->visibleRegion().boundingRect().width(), scene->visibleRegion().boundingRect().height(),
                                  rect().contains(bounds));
                            check(rect().contains(bounds) && scene->visibleRegion().boundingRect().size() == scene->size() &&
                                      scene->height() >= height() * .4,
                                  "paired viewport clipped or squeezed outside the first screen");
                            layouts.append(QJsonObject{{"windowWidth", width()}, {"windowHeight", height()}, {"requestedHeight", size.height()}, {"side", scene == p.a ? "A" : "B"}, {"sceneX", bounds.x()}, {"sceneY", bounds.y()}, {"sceneWidth", scene->width()}, {"sceneHeight", scene->height()}, {"dpr", devicePixelRatioF()}, {"visible", true}});
                        }
                        check(actual.width() == size.width() && (actual.height() == size.height() || verticalCapped),
                              "paired requested window size changed");
                        check(grab().save(directory + QStringLiteral("/paired-%1x%2.png").arg(size.width()).arg(size.height())), "paired layout screenshot failed");
                    }
                    check(pausedImage->save(directory + "/paired-paused.png"), "paired pause screenshot failed");
                    auto* tabs = findChild<QTabWidget*>(QStringLiteral("pairedTabs"));
                    check(tabs, "paired configuration tab missing");
                    tabs->setCurrentIndex(1);
                    check(grab().save(directory + "/paired-settings.png"), "paired settings screenshot failed");
                    QSaveFile evidence(directory + "/paired-layout.json");
                    const auto bytes = QJsonDocument(QJsonObject{{"passed", true}, {"cameraSyncVerified", true}, {"layouts", layouts}, {"validation", "unvalidated"}}).toJson();
                    check(evidence.open(QIODevice::WriteOnly) && evidence.write(bytes) == bytes.size() && evidence.commit(), "paired layout JSON failed");
                    p.stop();
                    check(p.session->view().workerStopped, "comparison worker not joined");
                    QApplication::exit(0);
                }
            }
        } catch (const std::exception& e) {
            qCritical("paired native smoke: %s", e.what());
            poll->stop();
            QApplication::exit(4);
        }
    });
    poll->start(25);
}
