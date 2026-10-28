#include "vehicle_scene.hpp"
#include <QApplication>
#include <QDir>
#include <QFile>
#include <QImage>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QTimer>
#include <QVBoxLayout>
#include <functional>

// Explicit local artifact capture; only our Qt widget, no desktop/account pixels.
int main(int argc, char** argv) {
    QApplication app(argc, argv);
    if (argc != 2 || QDir(QString::fromLocal8Bit(argv[1])).exists())
        return 2;
    QDir directory;
    if (!directory.mkpath(QString::fromLocal8Bit(argv[1])))
        return 3;
    directory = QDir(QString::fromLocal8Bit(argv[1]));
    QWidget host;
    auto* layout = new QVBoxLayout(&host);
    auto* title = new QLabel("Original authored display master | assumed | source of sealed-candidate-1 | CFD not_run", &host);
    title->setStyleSheet("background:#152630;color:#e0edf4;padding:12px;font-size:16px;");
    auto* scene = new VehicleScene(&host);
    scene->showAirflow = false;
    scene->showThermal = false;
    scene->showPressure = false;
    scene->showHud = false;
    scene->neutralBody = true;
    scene->sculptedBody = false; // Inspect the neutral exporter master, not the studio asset.
    scene->windTunnel = false;
    layout->addWidget(title);
    layout->addWidget(scene, 1);
    host.resize(1400, 950);
    host.setWindowTitle("Body engineering source preview");
    host.show();
    QJsonArray frames;
    int index = 0;
    const char* names[] = {"coupe", "fastback", "track"};
    const int views[] = {0, 1, 3};
    std::function<void()> capture;
    capture = [&] {
        const int profile = index / 3, view = index % 3;
        scene->bodyProfile = static_cast<vehicle::display::BodyProfile>(profile);
        scene->setInspectionView(views[view]);
        scene->update();
        QTimer::singleShot(250, &host, [&, profile, view] {
            const QString name = QString("%1-view%2.png").arg(names[profile]).arg(views[view]);
            const auto image = host.grab().toImage();
            if (!scene->isValid() || scene->frameCount == 0 || image.isNull() || !image.save(directory.filePath(name))) {
                app.exit(4);
                return;
            }
            frames.append(QJsonObject{{"profile", names[profile]}, {"view", views[view]}, {"png", name}, {"width", image.width()}, {"height", image.height()}, {"airflow", false}, {"thermal", false}});
            if (++index < 9)
                capture();
            else {
                QFile file(directory.filePath("preview-receipt.json"));
                if (!file.open(QIODevice::WriteOnly)) {
                    app.exit(5);
                    return;
                }
                const auto bytes = QJsonDocument(QJsonObject{{"qtVersion", qVersion()}, {"frames", frames}, {"scope", "display master, not solver boundary or CFD"}}).toJson();
                app.exit(file.write(bytes) == bytes.size() ? 0 : 6);
            }
        });
    };
    QTimer::singleShot(600, &host, capture);
    QTimer::singleShot(20000, &host, [&] { app.exit(7); });
    return app.exec();
}
