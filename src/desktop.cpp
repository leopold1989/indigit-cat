#include "vehicle/csv_writer.hpp"

#include <QApplication>
#include <QComboBox>
#include <QDateTime>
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
#include <QSurfaceFormat>
#include <QTemporaryFile>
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
#include <vector>

using vehicle::Config;
using vehicle::RunStatus;
using vehicle::Snapshot;
using namespace std::chrono_literals;

class SimulationSession {
public:
    enum class Command { Start, Pause, Step };
    explicit SimulationSession(Config config) : config_(config), latest_(vehicle::Experiment(config).snapshot()) {
        records_.push_back(latest_);
        worker_ = std::jthread([this](std::stop_token stop) { run(stop); });
    }
    ~SimulationSession() {
        worker_.request_stop();
        wake_.notify_all();
        worker_.join();
    }
    void command(Command command) {
        std::lock_guard lock(mutex_);
        if (commands_.size() >= 32) throw std::runtime_error("Command queue full");
        commands_.push_back(command);
        wake_.notify_all();
    }
    Snapshot snapshot() const { std::lock_guard lock(mutex_); return latest_; }
    std::string error() const { std::lock_guard lock(mutex_); return error_; }
    const Config& config() const { return config_; }
    std::vector<Snapshot> records() const { std::lock_guard lock(mutex_); return records_; }
private:
    void publish(const Snapshot& snapshot, bool record) {
        std::lock_guard lock(mutex_);
        latest_ = snapshot;
        if (record) {
            if (records_.size() >= 60002) throw std::runtime_error("Scientific recording capacity exceeded");
            records_.push_back(snapshot);
        }
    }
    void run(std::stop_token stop) {
        vehicle::Experiment experiment(config_);
        try {
            while (!stop.stop_requested()) {
                std::deque<Command> commands;
                {
                    std::unique_lock lock(mutex_);
                    if (experiment.snapshot().status != RunStatus::Running && commands_.empty())
                        wake_.wait(lock, [&] { return stop.stop_requested() || !commands_.empty(); });
                    commands.swap(commands_);
                }
                if (stop.stop_requested()) break;
                for (const auto command : commands) {
                    if (experiment.snapshot().status == RunStatus::Completed) continue;
                    if (command == Command::Start) experiment.start();
                    else if (command == Command::Pause) {
                        if (experiment.snapshot().status == RunStatus::Running) experiment.pause();
                    } else if (experiment.snapshot().status != RunStatus::Running) {
                        experiment.step();
                        publish(experiment.snapshot(), true);
                    }
                    publish(experiment.snapshot(), false);
                }
                if (experiment.snapshot().status == RunStatus::Running) {
                    const auto deadline = std::chrono::steady_clock::now() + 10ms;
                    for (int i = 0; i < 10 && experiment.snapshot().status == RunStatus::Running; ++i) {
                        experiment.step();
                        publish(experiment.snapshot(), true);
                    }
                    std::unique_lock lock(mutex_);
                    wake_.wait_until(lock, deadline, [&] { return stop.stop_requested() || !commands_.empty(); });
                }
            }
        } catch (const std::exception& error) {
            std::lock_guard lock(mutex_);
            latest_ = experiment.snapshot();
            latest_.status = RunStatus::Failed;
            error_ = error.what();
        }
    }
    const Config config_;
    mutable std::mutex mutex_;
    std::condition_variable wake_;
    Snapshot latest_;
    std::vector<Snapshot> records_;
    std::deque<Command> commands_;
    std::string error_;
    std::jthread worker_;
};

class VehicleScene : public QOpenGLWidget {
public:
    Snapshot state;
    bool electric = true;
    unsigned frameCount = 0;
    explicit VehicleScene(QWidget* parent = nullptr) : QOpenGLWidget(parent) {
        setMinimumSize(580, 380);
    }
protected:
    void initializeGL() override {
        glClearColor(0.035f, 0.055f, 0.09f, 1.0f);
        glEnable(GL_DEPTH_TEST);
    }
    static void box(double x, double y, double z, double sx, double sy, double sz,
                    float r, float g, float b) {
        const double v[8][3] = {
            {x-sx,y-sy,z-sz},{x+sx,y-sy,z-sz},{x+sx,y+sy,z-sz},{x-sx,y+sy,z-sz},
            {x-sx,y-sy,z+sz},{x+sx,y-sy,z+sz},{x+sx,y+sy,z+sz},{x-sx,y+sy,z+sz}};
        const int faces[6][4] = {{0,3,2,1},{0,1,5,4},{1,2,6,5},{2,3,7,6},{3,0,4,7},{4,5,6,7}};
        glBegin(GL_QUADS);
        for (int f = 0; f < 6; ++f) {
            const float shade = 0.55f + 0.08f * f;
            glColor3f(r*shade, g*shade, b*shade);
            for (int i : faces[f]) glVertex3dv(v[i]);
        }
        glEnd();
    }
    void wheel(double x, double y) const {
        glPushMatrix();
        glTranslated(x, y, 0.34);
        glRotated(state.wheelAngleRad * 180 / std::numbers::pi, 0, 1, 0);
        glColor3f(0.06f, 0.075f, 0.09f);
        glBegin(GL_QUAD_STRIP);
        for (int i = 0; i <= 32; ++i) {
            const double a = i * 2 * std::numbers::pi / 32;
            glVertex3d(0.33*std::cos(a), -0.13, 0.33*std::sin(a));
            glVertex3d(0.33*std::cos(a), 0.13, 0.33*std::sin(a));
        }
        glEnd();
        for (double side : {-0.14, 0.14}) {
            glColor3f(0.42f, 0.49f, 0.56f);
            glBegin(GL_TRIANGLE_FAN);
            glVertex3d(0, side, 0);
            for (int i = 0; i <= 32; ++i) {
                const double a = i * 2 * std::numbers::pi / 32;
                glVertex3d(0.23*std::cos(a), side, 0.23*std::sin(a));
            }
            glEnd();
            glColor3f(0.09f, 0.12f, 0.16f);
            glBegin(GL_LINES);
            for (int i = 0; i < 5; ++i) {
                const double a = i * 2 * std::numbers::pi / 5;
                glVertex3d(0, side*1.01, 0);
                glVertex3d(0.22*std::cos(a), side*1.01, 0.22*std::sin(a));
            }
            glEnd();
        }
        glPopMatrix();
    }
    static void arrow(double force, bool vertical, float r, float g, float b) {
        const double length = std::clamp(force / 5000.0, -4.0, 4.0);
        if (std::abs(length) < 0.015) return;
        const double sign = std::copysign(1.0, length);
        glColor3f(r,g,b);
        glLineWidth(3);
        glBegin(GL_LINES);
        if (vertical) {
            glVertex3d(0,0,1); glVertex3d(0,0,1+length);
            glVertex3d(0,0,1+length); glVertex3d(-0.18,0,1+length-sign*0.25);
            glVertex3d(0,0,1+length); glVertex3d(0.18,0,1+length-sign*0.25);
        } else {
            glVertex3d(0,0,1); glVertex3d(length,0,1);
            glVertex3d(length,0,1); glVertex3d(length-sign*0.25,0.18,1);
            glVertex3d(length,0,1); glVertex3d(length-sign*0.25,-0.18,1);
        }
        glEnd();
        glLineWidth(1);
    }
    void paintGL() override {
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        glMatrixMode(GL_PROJECTION);
        glLoadIdentity();
        const double aspect = static_cast<double>(width()) / std::max(1, height());
        glFrustum(-0.08*aspect, 0.08*aspect, -0.08, 0.08, 0.15, 250);
        glMatrixMode(GL_MODELVIEW);
        glLoadIdentity();
        glTranslated(0,-0.5,-distance_);
        glRotated(-62,1,0,0);
        glRotated(yaw_,0,0,1);
        const double offset = std::fmod(state.positionM, 5.0);
        box(0,0,-0.08,100,3,0.06,0.12f,0.16f,0.22f);
        glBegin(GL_LINES);
        glColor3f(0.1f,0.2f,0.26f);
        for (int i=-20; i<=20; ++i) {
            glVertex3d(i*5-offset,-40,0); glVertex3d(i*5-offset,40,0);
            glVertex3d(-100,i*5,0); glVertex3d(100,i*5,0);
        }
        glColor3f(0.55f,0.65f,0.74f);
        for (int i=-20; i<=20; ++i) {
            glVertex3d(i*5-offset,-0.03,0.01); glVertex3d(i*5+2-offset,-0.03,0.01);
        }
        glEnd();
        const float r = electric ? 0.12f : 0.95f;
        const float g = electric ? 0.65f : 0.45f;
        const float b = electric ? 0.95f : 0.18f;
        box(0,0,0.68,2.1,0.88,0.3,r,g,b);
        box(-0.25,0,1.15,1.12,0.74,0.25,0.12f,0.21f,0.3f);
        box(1.65,-0.66,0.79,0.46,0.14,0.08,0.94f,0.92f,0.62f);
        box(1.65,0.66,0.79,0.46,0.14,0.08,0.94f,0.92f,0.62f);
        for (double x : {-1.35,1.35}) for (double y : {-0.92,0.92}) wheel(x,y);
        glDisable(GL_DEPTH_TEST);
        arrow(state.driveForceN,false,0.25f,0.93f,0.66f);
        arrow(state.aeroForceN,false,0.38f,0.7f,1.0f);
        arrow(state.brakeForceN,false,1.0f,0.43f,0.3f);
        arrow(state.gravityForceN,true,1.0f,0.74f,0.26f);
        arrow(state.normalForceN,true,0.72f,0.55f,1.0f);
        glEnable(GL_DEPTH_TEST);
        QPainter painter(this);
        painter.setPen(QColor("#bccedd"));
        painter.drawText(18,28,QStringLiteral("世界坐标  X 前 / Y 左 / Z 上  ·  跟随相机"));
        painter.setPen(QColor("#f6bd5f"));
        painter.drawText(18,51,QStringLiteral("示意几何 / 1D 降阶 / 未校准 · 不是厂家模型"));
        painter.setPen(QColor("#8ba5ba"));
        painter.drawText(18,height()-18,QStringLiteral("拖动旋转 · 滚轮缩放   |   力箭头 1 m = 5000 N，超过 20 kN 截断"));
        ++frameCount;
    }
    void mousePressEvent(QMouseEvent* event) override { lastMouse_ = event->position(); }
    void mouseMoveEvent(QMouseEvent* event) override {
        if (event->buttons() & Qt::LeftButton) {
            yaw_ += (event->position().x()-lastMouse_.x())*0.4;
            lastMouse_ = event->position();
            update();
        }
    }
    void wheelEvent(QWheelEvent* event) override {
        distance_ = std::clamp(distance_ - event->angleDelta().y()*0.012,7.0,35.0);
        update();
    }
private:
    double yaw_ = -38;
    double distance_ = 8.5;
    QPointF lastMouse_;
};

class SpeedPlot : public QWidget {
public:
    std::deque<QPointF> samples;
    explicit SpeedPlot(QWidget* parent = nullptr) : QWidget(parent) { setMinimumHeight(150); }
    void append(const Snapshot& state) {
        if (!samples.empty() && state.timeS == samples.back().x()) return;
        samples.emplace_back(state.timeS,state.speedMps*3.6);
        while (samples.size() > 600) samples.pop_front();
        update();
    }
protected:
    void paintEvent(QPaintEvent*) override {
        QPainter painter(this);
        painter.setRenderHint(QPainter::Antialiasing);
        painter.fillRect(rect(),QColor("#101e2b"));
        const QRectF area(52,30,width()-72,height()-62);
        double maximum = 40;
        for (const auto& sample : samples) maximum = std::max(maximum,sample.y()*1.1);
        painter.setPen(QColor("#283d50"));
        for (int i=0;i<=4;++i) {
            const double y=area.bottom()-area.height()*i/4;
            painter.drawLine(QPointF(area.left(),y),QPointF(area.right(),y));
            painter.setPen(QColor("#8199ae"));
            painter.drawText(QRectF(0,y-9,44,18),Qt::AlignRight,QString::number(maximum*i/4,'f',0));
            painter.setPen(QColor("#283d50"));
        }
        painter.setPen(QColor("#a8bfd1"));
        painter.drawText(12,20,QStringLiteral("车速 km/h  ·  显示采样，CSV 保存每个接受步"));
        if (!samples.empty()) {
            const double left=std::max(0.0,samples.back().x()-20);
            QPolygonF line;
            for (const auto& sample : samples)
                if (sample.x() >= left)
                    line << QPointF(area.left()+(sample.x()-left)/20*area.width(),
                                    area.bottom()-sample.y()/maximum*area.height());
            painter.setPen(QPen(QColor("#48d5c5"),2));
            painter.drawPolyline(line);
            painter.setPen(QColor("#8199ae"));
            painter.drawText(52,height()-8,QStringLiteral("%1 – %2 s").arg(left,0,'f',1).arg(left+20,0,'f',1));
        }
    }
};

class MainWindow : public QMainWindow {
public:
    MainWindow() {
        setWindowTitle(QStringLiteral("数字汽车 · M0 交互原型"));
        resize(1320,860);
        auto* root=new QWidget;
        setCentralWidget(root);
        auto* layout=new QVBoxLayout(root);
        auto* title=new QLabel(QStringLiteral("数字汽车  /  VEHICLE DYNAMICS LAB"));
        title->setStyleSheet("font-size:24px;font-weight:700;color:#e3effa;padding:8px;");
        layout->addWidget(title);
        auto* warning=new QLabel(QStringLiteral("探索演示 · 所有参数 assumed / 未校准。BMW 330i、Tesla Model 3 尚未冻结年款与参数；高精度多体、CFD、油耗和电池模型未实现。"));
        warning->setWordWrap(true);
        warning->setStyleSheet("background:#3b3020;color:#f6cd85;padding:12px;border-radius:6px;");
        layout->addWidget(warning);
        auto* body=new QHBoxLayout;
        layout->addLayout(body,1);
        auto* left=new QVBoxLayout;
        body->addLayout(left,1);
        auto* group=new QGroupBox(QStringLiteral("新实验配置 · SI 单位"));
        auto* form=new QFormLayout(group);
        powertrain_=new QComboBox;
        powertrain_->addItems({QStringLiteral("电动 · 假设恒扭矩/恒功率"),QStringLiteral("燃油 · 假设扭矩曲线/固定挡")});
        scenario_=new QComboBox;
        scenario_->addItems({QStringLiteral("直线加速"),QStringLiteral("滑行"),QStringLiteral("制动")});
        mass_=spin(300,5000,1600,50," kg");
        throttle_=spin(0,1,0.65,0.05,"");
        brake_=spin(0,1,0,0.05,"");
        wind_=spin(-30,30,0,1," m/s");
        initial_=spin(0,60,0,1," m/s");
        form->addRow(QStringLiteral("动力类型"),powertrain_);
        form->addRow(QStringLiteral("场景预设"),scenario_);
        form->addRow(QStringLiteral("质量"),mass_);
        form->addRow(QStringLiteral("油门 [0,1]"),throttle_);
        form->addRow(QStringLiteral("制动 [0,1]"),brake_);
        form->addRow(QStringLiteral("顺风 +X"),wind_);
        form->addRow(QStringLiteral("初速"),initial_);
        bodyGroup_=group;
        left->addWidget(group);
        auto* start=new QPushButton(QStringLiteral("运行 / 继续"));
        auto* pause=new QPushButton(QStringLiteral("暂停"));
        auto* step=new QPushButton(QStringLiteral("单步 1 ms"));
        auto* reset=new QPushButton(QStringLiteral("应用配置 / 重置"));
        auto* save=new QPushButton(QStringLiteral("导出完整步记录 CSV"));
        for (auto* button : {start,pause,step,reset,save}) left->addWidget(button);
        detail_=new QLabel;
        detail_->setWordWrap(true);
        detail_->setStyleSheet("color:#9bb3c7;padding:8px;");
        left->addWidget(detail_);
        left->addStretch();
        auto* right=new QVBoxLayout;
        body->addLayout(right,3);
        auto* cards=new QHBoxLayout;
        speed_=new QLabel; time_=new QLabel; distance_=new QLabel;
        for (auto* card : {speed_,time_,distance_}) {
            card->setStyleSheet("background:#15283a;color:#67decb;font-size:23px;font-weight:600;padding:14px;border-radius:6px;");
            cards->addWidget(card);
        }
        right->addLayout(cards);
        scene_=new VehicleScene;
        right->addWidget(scene_,1);
        forces_=new QLabel;
        forces_->setWordWrap(true);
        forces_->setStyleSheet("background:#15283a;color:#bbcede;padding:10px;");
        right->addWidget(forces_);
        auto* legend=new QLabel(QStringLiteral("世界 X 前 / Y 左 / Z 上 · 作用参考点：质心\n箭头：绿 驱动 / 蓝 气动 / 红 制动 / 黄 重力 / 紫 支承；1 m = 5000 N，超过 20 kN 截断\n拖动旋转相机，滚轮缩放 · 车身/车轮为示意几何，非工程 CAD"));
        legend->setWordWrap(true);
        legend->setStyleSheet("color:#8ba5ba;font-size:11px;");
        right->addWidget(legend);
        plot_=new SpeedPlot;
        right->addWidget(plot_);
        status_=new QLabel;
        layout->addWidget(status_);
        connect(start,&QPushButton::clicked,this,[this] {
            guarded([this] {
                if (session_->snapshot().status==RunStatus::Ready) resetSession();
                session_->command(SimulationSession::Command::Start);
            });
        });
        connect(pause,&QPushButton::clicked,this,[this] { guarded([this] { session_->command(SimulationSession::Command::Pause); }); });
        connect(step,&QPushButton::clicked,this,[this] { guarded([this] { session_->command(SimulationSession::Command::Step); }); });
        connect(reset,&QPushButton::clicked,this,[this] { guarded([this] { resetSession(); }); });
        connect(save,&QPushButton::clicked,this,[this] {
            if (session_->snapshot().status == RunStatus::Running) {
                QMessageBox::warning(this,QStringLiteral("先暂停"),QStringLiteral("请暂停后导出，保证记录边界一致。"));
                return;
            }
            const QString path=QFileDialog::getSaveFileName(this,QStringLiteral("导出未校准实验记录"),"experiment.csv","CSV (*.csv)");
            if (!path.isEmpty()) guarded([&] { exportCsv(path); });
        });
        connect(scenario_,&QComboBox::currentIndexChanged,this,[this](int index) {
            throttle_->setValue(index==0 ? 0.65 : 0);
            brake_->setValue(index==2 ? 0.7 : 0);
            initial_->setValue(index==0 ? 0 : 27.7777777778);
        });
        wall_.start();
        resetSession();
        auto* timer=new QTimer(this);
        connect(timer,&QTimer::timeout,this,[this] { refresh(); });
        timer->start(33);
    }
    void autostart() { session_->command(SimulationSession::Command::Start); }
    void smoke(const QString& directory) {
        if (!QDir().mkpath(directory)) throw std::runtime_error("Cannot create smoke directory");
        QTimer::singleShot(600,this,[this] { autostart(); });
        QTimer::singleShot(2200,this,[this] { session_->command(SimulationSession::Command::Pause); });
        QTimer::singleShot(2500,this,[this] {
            smokePaused_=session_->snapshot();
            session_->command(SimulationSession::Command::Step);
        });
        QTimer::singleShot(2900,this,[this,directory] {
            try {
                const auto state=session_->snapshot();
                const bool advanced=std::abs(state.timeS-smokePaused_.timeS-0.001)<1e-9;
                const bool okay=scene_->isValid() && scene_->frameCount>0 && state.timeS>0
                    && state.status==RunStatus::Paused && advanced && session_->error().empty();
                exportCsv(QDir(directory).filePath("desktop.csv"));
                if (!grab().save(QDir(directory).filePath("desktop.png")))
                    throw std::runtime_error("Screenshot save failed");
                QJsonObject report{{"passed",okay},{"opengl_valid",scene_->isValid()},
                    {"frames",static_cast<int>(scene_->frameCount)},{"time_s",state.timeS},
                    {"speed_m_s",state.speedMps},{"single_step_verified",advanced},
                    {"validation","unvalidated"},{"error",QString::fromStdString(session_->error())}};
                QSaveFile file(QDir(directory).filePath("desktop-smoke.json"));
                if (!file.open(QIODevice::WriteOnly) || file.write(QJsonDocument(report).toJson())<0 || !file.commit())
                    throw std::runtime_error("Smoke report write failed");
                QApplication::exit(okay ? 0 : 4);
            } catch (const std::exception& error) {
                qCritical("Desktop smoke failed: %s",error.what());
                QApplication::exit(4);
            }
        });
    }
private:
    static QDoubleSpinBox* spin(double minimum,double maximum,double value,double step,const char* suffix) {
        auto* result=new QDoubleSpinBox;
        result->setRange(minimum,maximum); result->setValue(value);
        result->setSingleStep(step); result->setSuffix(suffix); result->setDecimals(2);
        return result;
    }
    template<class Function> void guarded(Function function) {
        try { function(); }
        catch (const std::exception& error) {
            QMessageBox::critical(this,QStringLiteral("实验错误"),QString::fromUtf8(error.what()));
        }
    }
    void resetSession() {
        Config config;
        config.powertrain=powertrain_->currentIndex()==0 ? vehicle::Powertrain::Electric : vehicle::Powertrain::Combustion;
        config.massKg=mass_->value(); config.throttle=throttle_->value(); config.brake=brake_->value();
        config.windMps=wind_->value(); config.initialSpeedMps=initial_->value();
        session_=std::make_unique<SimulationSession>(config);
        plot_->samples.clear();
        lastError_.clear();
        previousTime_=0;
        previousWall_=wall_.elapsed();
        computeRatio_=0;
        refresh();
    }
    void exportCsv(const QString& path) {
        const auto records=session_->records();
        // Stage and atomically commit the CSV so failed exports never replace an existing result.
        QSaveFile file(path);
        if (!file.open(QIODevice::WriteOnly)) throw std::runtime_error(file.errorString().toStdString());
        QTemporaryFile temporary(QFileInfo(path).absolutePath()+"\\vehicle-record-XXXXXX.csv");
        if (!temporary.open()) throw std::runtime_error(temporary.errorString().toStdString());
        temporary.close();
        {
            vehicle::storage::CsvWriter writer(std::filesystem::path(temporary.fileName().toStdWString()),session_->config());
            for (const auto& record : records) writer.write(record);
            writer.close();
        }
        QFile source(temporary.fileName());
        if (!source.open(QIODevice::ReadOnly)) throw std::runtime_error(source.errorString().toStdString());
        while (!source.atEnd()) {
            const QByteArray chunk=source.read(65536);
            if (source.error()!=QFileDevice::NoError || file.write(chunk)!=chunk.size())
                throw std::runtime_error("CSV copy failed");
        }
        source.close();
        if (!file.commit()) throw std::runtime_error(file.errorString().toStdString());
        if (!temporary.remove()) throw std::runtime_error("Exported CSV; temporary-file cleanup failed");
        status_->setText(QStringLiteral("CSV 已导出 %1 个样本；科学验证状态仍为 unvalidated。").arg(records.size()));
    }
    void refresh() {
        const auto state=session_->snapshot();
        const auto error=session_->error();
        const auto now=wall_.elapsed();
        if (now>previousWall_ && state.status==RunStatus::Running)
            computeRatio_=0.9*computeRatio_+0.1*(state.timeS-previousTime_)*1000/(now-previousWall_);
        previousTime_=state.timeS;
        previousWall_=now;
        scene_->state=state;
        scene_->electric=session_->config().powertrain==vehicle::Powertrain::Electric;
        scene_->update(); plot_->append(state);
        bodyGroup_->setEnabled(state.status==RunStatus::Ready);
        speed_->setText(QStringLiteral("%1 km/h").arg(state.speedMps*3.6,0,'f',1));
        time_->setText(QStringLiteral("%1 s").arg(state.timeS,0,'f',3));
        distance_->setText(QStringLiteral("%1 m").arg(state.positionM,0,'f',1));
        forces_->setText(QStringLiteral("驱动 %1 N  |  气动 %2 N  |  制动 %3 N  |  滚阻 %4 N\n重力 Z %5 N  |  支承 Z %6 N  |  加速度 X %7 m/s²")
            .arg(state.driveForceN,0,'f',0).arg(state.aeroForceN,0,'f',0).arg(state.brakeForceN,0,'f',0)
            .arg(state.rollingForceN,0,'f',0).arg(state.gravityForceN,0,'f',0)
            .arg(state.normalForceN,0,'f',0).arg(state.accelerationMps2,0,'f',2));
        detail_->setText(QStringLiteral("固定物理步长：1 ms\n实验长度：60 s\n模型：assumed-1d-v0.1\n轴端转速：%1 rad/s\n轴端扭矩：%2 N·m\n机械功率：%3 kW\n动能：%4 kJ\n能量残差：%5 J\n\n约束：平路 / 前向 1 自由度\n静态支承 / 无轮胎滑移\n燃油示例固定挡，无换挡\n油耗 / SOC / 回收：不可用\n配置改变需重置为新实验")
            .arg(state.shaftSpeedRadS,0,'f',1).arg(state.shaftTorqueNm,0,'f',1)
            .arg(state.mechanicalPowerW/1000,0,'f',1).arg(state.kineticEnergyJ/1000,0,'f',1)
            .arg(state.energyResidualJ,0,'g',4));
        const QString names[]={QStringLiteral("就绪"),QStringLiteral("运行"),QStringLiteral("暂停"),QStringLiteral("计算完成"),QStringLiteral("失败")};
        status_->setText(QStringLiteral("状态：%1  |  直线降阶 / 未校准  |  计算速度：%2× 实时  |  配置冻结；重置为新实验")
            .arg(names[static_cast<int>(state.status)]).arg(computeRatio_,0,'f',2));
        if (!error.empty() && error!=lastError_) {
            lastError_=error;
            QMessageBox::critical(this,QStringLiteral("求解停止"),QString::fromStdString(error));
        }
    }
    std::unique_ptr<SimulationSession> session_;
    QComboBox *powertrain_,*scenario_;
    QDoubleSpinBox *mass_,*throttle_,*brake_,*wind_,*initial_;
    QGroupBox* bodyGroup_;
    QLabel *speed_,*time_,*distance_,*detail_,*forces_,*status_;
    VehicleScene* scene_;
    SpeedPlot* plot_;
    std::string lastError_;
    Snapshot smokePaused_;
    QElapsedTimer wall_;
    double previousTime_=0,computeRatio_=0;
    qint64 previousWall_=0;
};

int main(int argc,char** argv) {
    QSurfaceFormat format;
    format.setVersion(2,1);
    format.setProfile(QSurfaceFormat::CompatibilityProfile);
    format.setDepthBufferSize(24);
    QSurfaceFormat::setDefaultFormat(format);
    QApplication app(argc,argv);
    app.setFont(QFont(QStringLiteral("Microsoft YaHei UI"),10));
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
        const auto arguments=app.arguments();
        const int smoke=arguments.indexOf("--smoke-dir");
        if (smoke>=0) {
            if (smoke+1>=arguments.size()) throw std::invalid_argument("--smoke-dir requires a directory");
            window.smoke(arguments[smoke+1]);
        } else if (arguments.contains("--autostart")) window.autostart();
        return app.exec();
    } catch (const std::exception& error) {
        QMessageBox::critical(nullptr,QStringLiteral("启动失败"),QString::fromUtf8(error.what()));
        return 4;
    }
}
