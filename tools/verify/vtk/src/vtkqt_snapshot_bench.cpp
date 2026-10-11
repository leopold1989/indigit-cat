// VTK snapshot-display benchmark for the M0 decision gate.
// Measures three things required by docs/ARCHITECTURE.md section 12:
//   1) frame budget  : per-frame render time over N frames -> P50/P95 (target P95 <= 16.7 ms)
//   2) thread safety : a producer thread (1 kHz) publishes snapshots into a
//                      mutex-guarded latest-slot; only the GUI thread touches VTK.
//   3) deployment    : built as a self-contained app; a companion script runs
//                      windeployqt plus VTK DLL copy into a clean folder and
//                      launches it there with a cleared PATH.
// Not part of the application; a standalone check (no project code changes).
#include <QApplication>
#include <QHBoxLayout>
#include <QTimer>
#include <QWidget>
#include <QPixmap>

#include <vtkActor.h>
#include <vtkCylinderSource.h>
#include <vtkNew.h>
#include <vtkPolyDataMapper.h>
#include <vtkProperty.h>
#include <vtkRenderWindow.h>
#include <vtkRenderer.h>
#include <vtkSmartPointer.h>
#include <QVTKRenderWidget.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

struct Snapshot {
    double timeS = 0.0;
    double speedMps = 0.0;
    double yawRad = 0.0;
};

// Latest-slot handoff: producer never blocks the GUI thread; the GUI thread
// only ever reads a copy while holding the lock very briefly.
class LatestSlot {
  public:
    void publish(const Snapshot& s) {
        std::lock_guard<std::mutex> lock(mutex_);
        latest_ = s;
        ++published_;
    }
    Snapshot read() const {
        std::lock_guard<std::mutex> lock(mutex_);
        return latest_;
    }
    unsigned long long published() const {
        std::lock_guard<std::mutex> lock(mutex_);
        return published_;
    }

  private:
    mutable std::mutex mutex_;
    Snapshot latest_;
    unsigned long long published_ = 0;
};

}  // namespace

int main(int argc, char** argv) {
    QApplication app(argc, argv);

    int frames = 600;
    double producerHz = 1000.0;
    std::string csvPath = "vtk_snapshot_bench.csv";
    std::string pngPath = "vtk_snapshot_bench.png";
    int width = 640;
    int height = 400;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--frames" && i + 1 < argc) frames = std::atoi(argv[++i]);
        else if (a == "--producer-hz" && i + 1 < argc) producerHz = std::atof(argv[++i]);
        else if (a == "--csv" && i + 1 < argc) csvPath = argv[++i];
        else if (a == "--png" && i + 1 < argc) pngPath = argv[++i];
        else if (a == "--width" && i + 1 < argc) width = std::atoi(argv[++i]);
        else if (a == "--height" && i + 1 < argc) height = std::atoi(argv[++i]);
    }

    QWidget window;
    window.setWindowTitle("vehicle-project VTK snapshot benchmark");
    window.resize(width, height);
    auto* layout = new QHBoxLayout(&window);
    auto* vtkWidget = new QVTKRenderWidget(&window);
    layout->addWidget(vtkWidget);

    vtkNew<vtkCylinderSource> cylinder;
    cylinder->SetResolution(24);
    vtkNew<vtkPolyDataMapper> mapper;
    mapper->SetInputConnection(cylinder->GetOutputPort());
    vtkNew<vtkActor> actor;
    actor->SetMapper(mapper);
    actor->GetProperty()->SetColor(0.25, 0.65, 0.85);
    vtkNew<vtkRenderer> renderer;
    renderer->AddActor(actor);
    renderer->SetBackground(0.12, 0.14, 0.18);

    auto rw = vtkSmartPointer<vtkRenderWindow>::New();
    vtkWidget->setRenderWindow(rw);
    rw->AddRenderer(renderer);
    window.show();

    LatestSlot slot;
    std::atomic<bool> stop{false};
    std::thread producer([&] {
        using clock = std::chrono::steady_clock;
        const auto period = std::chrono::nanoseconds(static_cast<long long>(1e9 / producerHz));
        auto next = clock::now();
        double t = 0.0;
        while (!stop.load()) {
            t += 1.0 / producerHz;
            Snapshot s;
            s.timeS = t;
            s.speedMps = 10.0 * std::sin(t * 0.5) + 12.0;   // plausible vehicle speed
            s.yawRad = 0.2 * std::sin(t * 0.1);              // plausible heading
            slot.publish(s);
            next += period;
            std::this_thread::sleep_until(next);
        }
    });

    std::vector<double> frameMs;
    frameMs.reserve(frames);
    std::ofstream csv(csvPath);
    csv << "# vtk snapshot bench; units=SI; producer_hz=" << producerHz << "\n";
    csv << "frame,sim_time_s,speed_mps,yaw_rad,frame_ms\n";

    auto* timer = new QTimer(&window);
    int frame = 0;
    timer->setInterval(0);
    QObject::connect(timer, &QTimer::timeout, [&] {
        const auto t0 = std::chrono::steady_clock::now();
        const Snapshot s = slot.read();
        actor->SetPosition(0.0, s.speedMps * 0.02, 0.0);   // visible motion per snapshot
        actor->SetOrientation(0.0, 0.0, s.yawRad * 57.2958);
        rw->Render();
        const auto t1 = std::chrono::steady_clock::now();
        const double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        frameMs.push_back(ms);
        csv << frame << ',' << std::fixed << std::setprecision(4) << s.timeS << ','
            << s.speedMps << ',' << s.yawRad << ',' << ms << '\n';
        if (++frame >= frames) {
            timer->stop();
            app.quit();
        }
    });
    timer->start();

    app.exec();

    stop.store(true);
    producer.join();

    QPixmap shot = window.grab();
    shot.save(QString::fromStdString(pngPath));

    std::sort(frameMs.begin(), frameMs.end());
    auto pct = [&](double p) {
        if (frameMs.empty()) return 0.0;
        const std::size_t idx = std::min(frameMs.size() - 1,
                                         static_cast<std::size_t>(p / 100.0 * frameMs.size()));
        return frameMs[idx];
    };
    double mean = 0.0;
    for (double v : frameMs) mean += v;
    mean = frameMs.empty() ? 0.0 : mean / frameMs.size();

    std::printf("vtk snapshot benchmark complete\n");
    std::printf("  frames          : %zu\n", frameMs.size());
    std::printf("  producer        : %.0f Hz (published %llu)\n", producerHz, slot.published());
    std::printf("  frame ms mean   : %.3f\n", mean);
    std::printf("  frame ms P50    : %.3f\n", pct(50));
    std::printf("  frame ms P95    : %.3f\n", pct(95));
    std::printf("  frame ms max    : %.3f\n", frameMs.empty() ? 0.0 : frameMs.back());
    std::printf("  csv             : %s\n", csvPath.c_str());
    std::printf("  png             : %s\n", pngPath.c_str());
    return 0;
}
