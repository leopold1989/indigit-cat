#include "vehicle_scene.hpp"

#include <QApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QMouseEvent>
#include <QOpenGLContext>
#include <QOpenGLFunctions>
#include <QOpenGLShaderProgram>
#include <QPushButton>
#include <QSaveFile>
#include <QSurfaceFormat>
#include <QTest>
#include <QTimer>
#include <QVBoxLayout>
#include <cmath>
#include <cstring>
#include <iostream>
#include <limits>
#include <set>
#include <stdexcept>

namespace {
void require(bool value, const char* message) {
    if (!value)
        throw std::runtime_error(message);
}
void writeJson(const QString& path, QJsonObject object) {
    QSaveFile file(path);
    const auto bytes = QJsonDocument(object).toJson();
    require(file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit(), "JSON artifact write failed");
}
QJsonObject row(const VehicleScene& scene, const QString& id, const QString& instance = {}) {
    for (const auto& value : scene.partStateJson()["parts"].toArray()) {
        const auto p = value.toObject();
        if (p["canonicalPart"].toString() == id && p["instance"].toString() == instance)
            return p;
    }
    throw std::runtime_error("missing renderer part");
}
QPoint hotspot(VehicleScene& scene, const QString& id) {
    scene.repaint();
    require(!scene.grabFramebuffer().isNull(), "fresh OpenGL projection frame unavailable");
    for (const auto& value : scene.partHotspots()) {
        const auto p = value.toObject();
        if (p["id"].toString() == id)
            return QPoint(qRound(p["x"].toDouble()), qRound(p["y"].toDouble()));
    }
    throw std::runtime_error("required visible legacy hotspot missing");
}
double distance(QJsonArray a, QJsonArray b) {
    return std::hypot(a[0].toDouble() - b[0].toDouble(), a[1].toDouble() - b[1].toDouble(), a[2].toDouble() - b[2].toDouble());
}
QByteArray snapshotBytes(const vehicle::Snapshot& s) {
    // Same object before/after: includes every field and its unchanged padding.
    return QByteArray(reinterpret_cast<const char*>(&s), sizeof(s));
}
} // namespace

// Standalone native entry; task11 registers it in the central build. An output
// directory is mandatory: no passing run without state, events and real PNGs.
int main(int argc, char** argv) {
    QSurfaceFormat format;
    format.setVersion(2, 1);
    format.setProfile(QSurfaceFormat::CompatibilityProfile);
    format.setDepthBufferSize(24);
    QSurfaceFormat::setDefaultFormat(format);
    QApplication app(argc, argv);
    if (argc < 2) {
        std::cerr << "fresh evidence directory required\n";
        return 2;
    }
    const QDir output(QString::fromLocal8Bit(argv[1]));
    if (!QDir().mkpath(output.absolutePath()))
        return 2;
    QFile marker(output.filePath(".owner"));
    if (!marker.open(QIODevice::WriteOnly | QIODevice::NewOnly)) {
        std::cerr << "stale evidence rejected\n";
        return 2;
    }
    marker.write("scene.display_part_scene\n");
    marker.close();
    QJsonArray frames, events;
    try {
        QWidget host;
        host.setWindowTitle("Task6 real Scene QA");
        host.resize(1200, 760);
        auto* layout = new QVBoxLayout(&host);
        VehicleScene scene;
        layout->addWidget(&scene);
        vehicle::Experiment experiment(vehicle::Config{});
        scene.state = experiment.snapshot();
        const auto configBytes = [&] { return QByteArray(reinterpret_cast<const char*>(&experiment.config()), sizeof(experiment.config())); };
        const QByteArray experimentConfigBefore = configBytes();
        const QByteArray experimentSnapshotBefore = snapshotBytes(experiment.snapshot());
        scene.showThermal = false;
        scene.showAirflow = false;
        scene.showPartHotspots = true;
        scene.setProperty("displayPartDiagnostics", true);
        host.show();
        host.activateWindow();
        scene.setFocus();
        require(QTest::qWaitForWindowExposed(&host), "native host not exposed");
        QTest::qWait(100);
        scene.repaint();
        const auto frozen = snapshotBytes(scene.state);
        const auto frozenHash = QCryptographicHash::hash(frozen, QCryptographicHash::Sha256).toHex();
        const auto command = [&](const QString& action, const QString& id = {}, QVariantMap values = {}) {
            const bool accepted = scene.displayPartCommand(action, id, values);
            events.append(QJsonObject{{"action", action}, {"id", id}, {"payload", QJsonObject::fromVariantMap(values)}, {"accepted", accepted}});
            require(accepted, qPrintable(scene.partStateJson()["diagnostic"].toString()));
        };
        const auto capture = [&](const QString& name) {
            scene.repaint();
            const QImage image = scene.grab().toImage();
            require(!image.isNull() && image.width() >= 580 && image.height() >= 420 && image.save(output.filePath(name + ".png")), "real viewport screenshot failed");
            scene.makeCurrent();
            const auto version = QString::fromLatin1(reinterpret_cast<const char*>(scene.context()->functions()->glGetString(GL_VERSION)));
            const auto renderer = QString::fromLatin1(reinterpret_cast<const char*>(scene.context()->functions()->glGetString(GL_RENDERER)));
            const auto error = scene.context()->functions()->glGetError();
            scene.doneCurrent();
            require(error == GL_NO_ERROR && !renderer.isEmpty(), "OpenGL render failed");
            frames.append(QJsonObject{{"name", name}, {"png", name + ".png"}, {"glVersion", version}, {"renderer", renderer}, {"glError", static_cast<int>(error)}, {"width", image.width()}, {"height", image.height()}, {"visible", scene.isVisible()}, {"state", scene.partStateJson()}, {"hotspots", scene.partHotspots()}});
        };
        QTest::mouseClick(&scene, Qt::LeftButton, {}, hotspot(scene, "front-axle"));
        require(scene.partStateJson()["selectedPart"] == "wheels" && scene.partStateJson()["selectedInstance"] == "FL" && scene.inspectionState()["selectedPart"] == "front-axle", "initial legacy hotspot did not roundtrip canonical instance");
        scene.advanceDisplayParts(.1);
        scene.explodedView = false;      // Existing classic measurement-toggle path.
        scene.advanceDisplayParts(.033); // Timer must not overwrite this edit.
        require(!scene.explodedView && scene.partStateJson()["selectedPart"].toString().isEmpty() && scene.cameraState() == VehicleScene::CameraState{-38, 22, 8.4}, "timer overwrote legacy collapse/camera restoration");
        const QPoint savedFront = hotspot(scene, "front-axle");
        QTest::mouseClick(&scene, Qt::LeftButton, {}, savedFront);
        QTest::qWait(300);
        scene.measureMode = true;
        scene.explodedView = false;
        scene.clearMeasurements();
        QTest::qWait(140);
        QTest::mouseClick(&scene, Qt::LeftButton, {}, savedFront);
        QTest::mouseClick(&scene, Qt::LeftButton, {}, hotspot(scene, "rear-axle"));
        require(std::abs(scene.inspectionState()["measureDistanceM"].toDouble() - 2.8) < 1e-12, "asynchronous classic collapse lost cached measurement positions");
        scene.measureMode = false;
        scene.clearMeasurements();
        command("reset");
        scene.setCameraState(scene.cameraState());
        require(scene.partHotspots().isEmpty(), "camera change exposed stale projected hotspots");
        scene.repaint();
        QFile pressure(output.filePath("assumed-pressure.json"));
        require(pressure.open(QIODevice::WriteOnly), "pressure fixture cannot be created");
        pressure.write(R"({"schema":"vehicle.pressure-surface.v1","bodyId":"original-fastback","geometryVersion":"modular-body-2","coverage":"partial_surface","frame":"body_display_datum_x_forward_y_left_z_up","lengthUnit":"m","pressureUnit":"Pa","pressureDefinition":"gauge","gaugeReferencePa":101325,"normalConvention":"solid_outward_winding","provenance":"assumed","sourceReference":"task6 synthetic software fixture, not vehicle data","case":{"flowXMps":-20,"flowYMps":0,"recordedTimeS":0,"roadGrade":0},"applicability":"fixed_imported_case_only","momentReferencePointM":[0,1,0],"triangles":[{"a":[0,0,1],"b":[1,0,1],"c":[0,1,1],"pressurePa":100}]})");
        pressure.close();
        scene.importPressure(pressure.fileName());
        require(scene.pressureField() && scene.pressureScale(), "assembly pressure import missing");
        const auto pressureHash = scene.pressureField()->sha256;
        capture("assembled");
        const auto metadata = scene.partStateJson()["parts"].toArray();
        require(metadata.size() == 12, "flat contract must contain eight canonical rows and four wheel rows");
        std::set<QString> canonical, children;
        for (const auto& value : metadata) {
            const auto p = value.toObject();
            require(p["separable"].toBool() && p["mergedInto"].toString().isEmpty() && p["renderVertexCount"].toInteger() > 0, "claimed separable boundary has no real vertices");
            require(p["pivot"].toArray().size() == 3 && p["offsetM"].toArray().size() == 3 && p["matrix"].toArray().size() == 16, "incomplete transform metadata");
            if (p["instance"].toString().isEmpty())
                canonical.insert(p["canonicalPart"].toString());
            else
                children.insert(p["instance"].toString());
        }
        require(canonical == std::set<QString>{"body", "cabin", "wheels", "engine", "drivetrain", "suspension", "aeroTrim", "interior"} && children == std::set<QString>{"FL", "FR", "RL", "RR"}, "canonical identity drift");
        const QJsonArray offsets[]{QJsonArray{0., 0., .55}, QJsonArray{-.3, 0., 1.05}, QJsonArray{0., .42, 0.}, QJsonArray{0., 0., .7}, QJsonArray{-.5, 0., .25}, QJsonArray{0., 0., -.35}, QJsonArray{0., 0., .3}, QJsonArray{.2, 0., .55}};
        const int axes[]{2, 2, 1, 0, 1, 0, 2, 2};
        for (int i = 0; i < 8; ++i) {
            const auto p = metadata[i].toObject();
            require(p["defaultOffsetM"].toArray() == offsets[i] && p["spinAxis"].toInt() == axes[i], "frozen default vector/axis changed");
            if (i != 2) {
                const auto bounds = p["sourceBoundsM"].toArray(), pivot = p["pivot"].toArray();
                for (int j = 0; j < 3; ++j)
                    require(std::abs(pivot[j].toDouble() - (bounds[0].toArray()[j].toDouble() + bounds[1].toArray()[j].toDouble()) * .5) < 1e-9, "pivot not derived from emitted renderer boundary");
            }
        }

        // Actual mouse measurements before animation. The numerical distance is
        // checked independently against fixed authored axle spacing, not M.
        scene.measureMode = true;
        QTest::mouseClick(&scene, Qt::LeftButton, {}, hotspot(scene, "front-axle"));
        QTest::mouseClick(&scene, Qt::LeftButton, {}, hotspot(scene, "rear-axle"));
        const double measured = scene.inspectionState()["measureDistanceM"].toDouble();
        require(std::abs(measured - 2.8) < 1e-12, "source axle distance changed");
        const auto sourceAnchors = scene.inspectionState()["measureAnchors"].toArray();
        scene.measureMode = false;
        command("progress", {}, {{"value", 1.}});
        capture("expanded-measurement");
        require(row(scene, "wheels")["displayBoundsCornersM"].toArray().size() == 32 && row(scene, "wheels")["transformKind"] == "perInstance", "wheel group bounds ignored independently transformed children");
        auto anchors = scene.inspectionState()["measureAnchors"].toArray();
        require(scene.inspectionState()["measureDistanceM"].toDouble() == measured, "exploded gap replaced source distance");
        require(distance(anchors[0].toObject()["display"].toArray(), sourceAnchors[0].toObject()["display"].toArray()) > .4, "measurement display anchor did not follow wheel");
        require(!scene.partStateJson()["pressureAvailable"].toBool() && !scene.partStateJson()["fieldOverlayDiagnostic"].toString().isEmpty(), "unbound field silently available while exploded");
        require(scene.pressureField() && scene.pressureField()->sha256 == pressureHash, "display erased or changed imported pressure source");
        const auto depths = scene.partStateJson()["transparentDepths"].toArray();
        require(!depths.empty(), "no actual transparent faces sorted");
        for (int i = 1; i < depths.size(); ++i)
            require(depths[i - 1].toDouble() >= depths[i].toDouble(), "transformed glass not back-to-front");
        // Pick the visible near-side wheel's ACTUAL mesh away from hotspots.
        scene.clearMeasurements();
        scene.showPartHotspots = false;
        scene.measureMode = true;
        const auto screenWheel = row(scene, "wheels", "FR")["screenPivot"].toArray();
        const QPoint wheelPoint(qRound(screenWheel[0].toDouble()), qRound(screenWheel[1].toDouble()));
        QTest::mouseClick(&scene, Qt::LeftButton, {}, wheelPoint);
        QTest::mouseClick(&scene, Qt::LeftButton, {}, wheelPoint + QPoint(12, 0));
        auto surface = scene.inspectionState();
        const auto surfaceAnchors = surface["measureAnchors"].toArray();
        require(surfaceAnchors.size() == 2 && surfaceAnchors[0].toObject()["canonicalPart"] == "wheels" && surfaceAnchors[0].toObject()["instance"] == "FR", "transformed mesh pick lacks wheel source affiliation");
        const double surfaceDistance = surface["measureDistanceM"].toDouble();
        require(surfaceDistance > 0 && surfaceDistance < .5, "surface ray did not preserve source geometry scale");
        command("vector", "wheels", {{"instance", "FR"}, {"x", .2}, {"y", -.5}, {"z", .1}});
        require(scene.inspectionState()["measureDistanceM"].toDouble() == surfaceDistance && scene.inspectionState()["measurePoints"] == surface["measurePoints"], "transformed surface measurement changed source points/value");
        capture("surface-picking");
        scene.measureMode = false;
        scene.showPartHotspots = true;

        // Invalid and missing values must preserve every part/camera field.
        const auto reject = [&](QString action, QString id, QVariantMap values) {
            const auto before = scene.partStateJson();
            require(!scene.displayPartCommand(action, id, values), "malformed input accepted");
            const auto after = scene.partStateJson();
            require(before["parts"] == after["parts"] && before["camera"] == after["camera"] && before["selectedPart"] == after["selectedPart"] && !after["diagnostic"].toString().isEmpty(), "rejection changed business state or lacked diagnostic");
            events.append(QJsonObject{{"rejectedAction", action}, {"id", id}, {"diagnostic", after["diagnostic"]}});
        };
        reject("vector", "body", {{"x", 0.}, {"y", 0.}});
        reject("vector", "body", {{"x", 0.}, {"y", 0.}, {"z", 0.}});
        reject("vector", "body", {{"x", 1.50001}, {"y", 0.}, {"z", 0.}});
        reject("vector", "body", {{"x", std::numeric_limits<double>::infinity()}, {"y", 0.}, {"z", 0.}});
        reject("progress", {}, {{"value", std::numeric_limits<double>::quiet_NaN()}});
        reject("progress", {}, {{"value", "0.5"}});
        reject("axis", "body", {{"axis", "zero"}});
        reject("spin", "body", {{"enabled", 1}});
        reject("select", "front-axle", {});
        reject("select", "wheels", {{"instance", "XX"}});
        reject("reset", "body", {});
        reject("pause", {}, {{"unknown", true}});

        command("beginVector", "body");
        command("vector", "body", {{"x", -1.5}, {"y", 0.}, {"z", 0.}});
        command("cancelVector", "body");
        require(row(scene, "body")["offsetM"] == row(scene, "body")["defaultOffsetM"], "cancel failed to restore exact previous vector");
        command("vector", "body", {{"x", .05}, {"y", 0.}, {"z", 0.}});
        command("defaultVector", "body");
        command("beginVector", "body");
        command("vector", "body", {{"x", .2}, {"y", .1}, {"z", .3}});
        command("beginVector", "body");
        command("vector", "body", {{"x", .4}, {"y", .1}, {"z", .3}});
        command("cancelVector", "body");
        require(row(scene, "body")["offsetM"].toArray() == QJsonArray{.2, .1, .3}, "restarted edit cancelled to stale earlier session");
        command("defaultVector", "body");
        command("playCollapse");
        scene.advanceDisplayParts(.2);
        const double interrupted = row(scene, "body")["progress"].toDouble();
        command("playExpand");
        require(row(scene, "body")["progress"].toDouble() == interrupted, "reverse jumped");
        command("progress", {}, {{"value", .35}});
        const auto manual = row(scene, "body").value("progress");
        scene.advanceDisplayParts(.2);
        require(!scene.partStateJson()["timelinePlaying"].toBool() && row(scene, "body")["progress"] == manual, "manual slider resumed implicitly");
        command("continue");
        for (int i = 0; i < 7; ++i)
            scene.advanceDisplayParts(.25);
        require(row(scene, "interior")["progress"].toDouble() == 1, "continue did not finish timeline");
        for (int i = 0; i < 20; ++i) {
            command(i % 2 ? "playExpand" : "playCollapse");
            scene.advanceDisplayParts(.03);
            command("pause");
            scene.advanceDisplayParts(.03);
        }
        command("reset");
        const auto entering = scene.cameraState();
        int feedbackNotifications = 0;
        scene.cameraChanged = [&](auto) { ++feedbackNotifications; };
        QTest::mouseClick(&scene, Qt::LeftButton, {}, hotspot(scene, "front-axle"));
        require(scene.inspectionState()["selectedPart"] == "front-axle" && scene.partStateJson()["selectedPart"] == "wheels" && scene.partStateJson()["selectedInstance"] == "FL", "legacy/canonical identity mixed");
        scene.advanceDisplayParts(.2);
        require(scene.partStateJson()["focusElapsedS"].toDouble() < .4 && scene.cameraState().distanceM < entering.distanceM, "400ms transition did not interpolate");
        scene.advanceDisplayParts(.2);
        command("pause");
        const auto target = scene.partStateJson()["camera"].toObject()["target"].toArray();
        command("vector", "wheels", {{"instance", "FL"}, {"x", .3}, {"y", .5}, {"z", .4}});
        scene.advanceDisplayParts(0);
        require(distance(target, scene.partStateJson()["camera"].toObject()["target"].toArray()) > .1, "camera did not follow animated selected pivot");
        scene.setCameraState({1e100, -1e100, 1e100}, true);
        require(std::abs(scene.cameraState().azimuthDeg) <= 180 && scene.cameraState().elevationDeg == -85 && scene.cameraState().distanceM < 5.9, "focused limits not applied");
        require(feedbackNotifications == 0, "focused camera leaked linked-view feedback");
        scene.setCameraState({-38, 22, 2.}, true);
        capture("focused-wheel");
        QTest::mouseClick(&scene, Qt::LeftButton, {}, QPoint(scene.width() - 15, scene.height() - 15));
        events.append(QJsonObject{{"mouse", "blank-background"}, {"state", scene.partStateJson()}});
        require(scene.partStateJson()["selectedPart"].toString().isEmpty() && scene.cameraState() == entering, "blank click did not restore entering overview");
        require(row(scene, "wheels", "FL")["progress"].toDouble() > 0, "clear collapsed parts");

        // Real press/move/release and Escape, independent of card payloads.
        command("select", "body");
        command("pause");
        scene.advanceDisplayParts(.25);
        scene.advanceDisplayParts(.15);
        const auto vectorBefore = row(scene, "body").value("offsetM");
        const QPoint start(scene.width() / 2, scene.height() / 2), end = start + QPoint(35, -20);
        QTest::mousePress(&scene, Qt::LeftButton, Qt::ShiftModifier, start);
        QMouseEvent move(QEvent::MouseMove, end, scene.mapToGlobal(end), Qt::NoButton, Qt::LeftButton, Qt::ShiftModifier);
        QApplication::sendEvent(&scene, &move);
        require(row(scene, "body")["offsetM"] != vectorBefore, "screen-plane drag did not edit vector");
        QTest::keyClick(&scene, Qt::Key_Escape);
        QTest::mouseRelease(&scene, Qt::LeftButton, Qt::ShiftModifier, end);
        require(row(scene, "body")["offsetM"] == vectorBefore, "Escape did not cancel drag");
        QTest::keyClick(&scene, Qt::Key_X);
        QTest::mousePress(&scene, Qt::LeftButton, Qt::ShiftModifier, start);
        QApplication::sendEvent(&scene, &move);
        QTest::mouseRelease(&scene, Qt::LeftButton, Qt::ShiftModifier, end);
        const auto snapped = row(scene, "body")["offsetM"].toArray();
        require(std::abs(snapped[0].toDouble() * 10 - std::round(snapped[0].toDouble() * 10)) < 1e-12 && snapped[1] == vectorBefore.toArray()[1] && snapped[2] == vectorBefore.toArray()[2], "axis drag lacked 0.1m snap or changed other axes");
        capture("vector-axis-drag");
        command("reset");
        command("spin", "wheels", {{"instance", "FL"}, {"enabled", true}});
        command("axis", "wheels", {{"instance", "FL"}, {"axis", "X"}});
        command("spinRate", "wheels", {{"instance", "FL"}, {"rateDegPerSec", 180.}});
        scene.advanceDisplayParts(.25);
        const auto spin = row(scene, "wheels", "FL");
        const double previousRolling = scene.state.wheelAngleRad;
        scene.state.wheelAngleRad = 2.;
        require(row(scene, "wheels", "FL")["matrix"] == spin["matrix"], "wheel rolling stacked on explicit analysis spin");
        command("spin", "wheels", {{"instance", "FL"}, {"enabled", false}});
        require(row(scene, "wheels", "FL")["matrix"] != spin["matrix"], "snapshot rolling did not resume");
        scene.state.wheelAngleRad = previousRolling;
        command("reset");
        command("playExpand");
        const auto timerSourceTime = scene.state.timeS;
        QTest::qWait(110);
        require(row(scene, "body")["progress"].toDouble() > 0 && scene.state.timeS == timerSourceTime, "GUI monotonic timer did not animate independently of physics");
        command("pause");
        scene.advanceDisplayParts(0);
        const double clockBefore = scene.partStateJson()["displayTimeS"].toDouble();
        for (int i = 0; i < 10; ++i)
            scene.repaint();
        require(scene.partStateJson()["displayTimeS"].toDouble() == clockBefore, "paintGL advanced animation clock");
        scene.advanceDisplayParts(1000);
        require(std::abs(scene.partStateJson()["displayTimeS"].toDouble() - clockBefore - .25) < 1e-12, "large GUI delta not capped at .25 seconds");
        const auto finiteBefore = scene.partStateJson();
        scene.advanceDisplayParts(std::numeric_limits<double>::quiet_NaN());
        require(scene.partStateJson()["parts"] == finiteBefore["parts"] && !scene.partStateJson()["diagnostic"].toString().isEmpty(), "nonfinite display clock altered state or failed silently");
        command("reset");
        capture("reset");
        require(snapshotBytes(scene.state) == frozen, "Scene display modified Snapshot bytes");
        scene.extendedState = vehicle::ExtendedExperiment(vehicle::assumedExtendedDemo()).snapshot();
        const QByteArray extendedBefore(reinterpret_cast<const char*>(&*scene.extendedState), sizeof(*scene.extendedState));
        scene.electric = false;
        scene.showStructure = true;
        scene.makeCurrent();
        {
            QOpenGLShaderProgram foreignProgram;
            require(foreignProgram.addShaderFromSourceCode(QOpenGLShader::Vertex, "#version 120\nvoid main(){gl_Position=vec4(0,0,0,1);}") &&
                        foreignProgram.addShaderFromSourceCode(QOpenGLShader::Fragment, "#version 120\nvoid main(){gl_FragColor=vec4(1);}") && foreignProgram.link() && foreignProgram.bind(),
                    "foreign GL program fixture failed");
            command("reset"); // First ICE boundary capture with a foreign program current.
            scene.makeCurrent();
            GLint restoredProgram = 0;
            scene.context()->functions()->glGetIntegerv(GL_CURRENT_PROGRAM, &restoredProgram);
            require(static_cast<GLuint>(restoredProgram) == foreignProgram.programId(), "boundary capture leaked GL program state");
            require(row(scene, "engine")["pivot"].toArray()[0].toDouble() > .5, "foreign shader corrupted source boundary capture");
            foreignProgram.release();
        }
        scene.doneCurrent();
        command("reset");
        command("progress", {}, {{"value", 1.}});
        capture("ice-awd-boundaries");
        require(row(scene, "engine")["pivot"].toArray()[0].toDouble() > .5, "ICE boundary reused EV power unit metadata");
        scene.extendedState->gearIndexApplicable = false;
        const QByteArray rwdBefore(reinterpret_cast<const char*>(&*scene.extendedState), sizeof(*scene.extendedState));
        command("reset");
        command("progress", {}, {{"value", 1.}});
        capture("ice-rwd-boundaries");
        require(QByteArray(reinterpret_cast<const char*>(&*scene.extendedState), sizeof(*scene.extendedState)) == rwdBefore, "display changed extended source snapshot");
        scene.extendedState->gearIndexApplicable = true;
        require(QByteArray(reinterpret_cast<const char*>(&*scene.extendedState), sizeof(*scene.extendedState)) == extendedBefore, "display changed AWD source snapshot");
        const double originalSteer = scene.extendedState->steerAngleRad, originalWheel = scene.extendedState->axles[0].wheelAngleRad;
        scene.extendedState->steerAngleRad = .4;
        scene.extendedState->axles[0].wheelAngleRad = .8;
        command("reset");
        const auto steered = row(scene, "wheels", "FL")["matrix"].toArray();
        require(std::abs(steered[0].toDouble() - std::cos(.4) * std::cos(.8)) < 1e-12 &&
                    std::abs(steered[1].toDouble() - std::sin(.4) * std::cos(.8)) < 1e-12 &&
                    std::abs(steered[2].toDouble() + std::sin(.8)) < 1e-12,
                "front wheel changed original steering-times-rolling order");
        capture("steered-wheel");
        scene.extendedState->steerAngleRad = originalSteer;
        scene.extendedState->axles[0].wheelAngleRad = originalWheel;
        for (auto profile : {vehicle::display::BodyProfile::Coupe, vehicle::display::BodyProfile::Track}) {
            scene.bodyProfile = profile;
            command("reset");
            command("progress", {}, {{"value", 1.}});
            capture(profile == vehicle::display::BodyProfile::Coupe ? "coupe-boundaries" : "track-boundaries");
        }
        scene.extendedState.reset();
        scene.electric = true;
        scene.showStructure = false;
        scene.bodyProfile = vehicle::display::BodyProfile::Fastback;
        command("reset");
        host.resize(1920, 1080);
        QTest::qWait(80);
        capture("assembled-1920");
        host.resize(1200, 760);
        QTest::qWait(80);
        require(configBytes() == experimentConfigBefore && snapshotBytes(experiment.snapshot()) == experimentSnapshotBefore, "display reset/actions changed owning experiment identity");
        const auto digest = [](const QByteArray& bytes) { return QString::fromLatin1(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex()); };
        writeJson(output.filePath("snapshot-hashes.json"), {{"before", QString::fromLatin1(frozenHash)}, {"after", digest(snapshotBytes(scene.state))}, {"allSnapshotBytesUnchanged", true}, {"experimentConfigBefore", digest(experimentConfigBefore)}, {"experimentConfigAfter", digest(configBytes())}, {"experimentSnapshotBefore", digest(experimentSnapshotBefore)}, {"experimentSnapshotAfter", digest(snapshotBytes(experiment.snapshot()))}});
        writeJson(output.filePath("explode.json"), {{"passed", true}, {"frames", frames}, {"events", events}, {"metadata", metadata}, {"sourceDistanceM", measured}, {"scientificStatus", "unvalidated"}});
        if (argc == 3 && QByteArray(argv[2]) == "--interactive") {
            auto* expand = new QPushButton("Expand / collapse", &host);
            layout->addWidget(expand);
            QObject::connect(expand, &QPushButton::clicked, &scene, [&] { scene.displayPartCommand(scene.partStateJson()["explodeProgress"].toDouble() > .5 ? "playCollapse" : "playExpand", {}, {}); });
            auto* reset = new QPushButton("Display reset", &host);
            layout->addWidget(reset);
            QObject::connect(reset, &QPushButton::clicked, &scene, [&] { scene.displayPartCommand("reset", {}, {}); });
            QTimer recorder(&host);
            recorder.setInterval(500);
            QByteArray lastSignature;
            int osFrame = 0;
            QObject::connect(&recorder, &QTimer::timeout, &scene, [&] {
                const auto state = scene.partStateJson();
                writeJson(output.filePath("live-state.json"), state);
                const auto signature = QJsonDocument(QJsonObject{{"selectedPart", state["selectedPart"]}, {"selectedInstance", state["selectedInstance"]}, {"playing", state["timelinePlaying"]}, {"progress", state["explodeProgress"]}, {"camera", state["camera"]}}).toJson(QJsonDocument::Compact);
                if (signature != lastSignature) {
                    lastSignature = signature;
                    const auto name = QStringLiteral("os-event-%1").arg(++osFrame);
                    capture(name);
                    writeJson(output.filePath(name + ".json"), scene.partStateJson());
                }
            });
            recorder.start();
            QTimer::singleShot(180000, &host, &QWidget::close);
            return app.exec();
        }
        std::cout << "real Scene events, rendering and artifacts passed\n";
        return 0;
    } catch (const std::exception& error) {
        writeJson(output.filePath("failure.json"), {{"passed", false}, {"error", error.what()}, {"frames", frames}, {"events", events}});
        std::cerr << error.what() << '\n';
        return 1;
    }
}
