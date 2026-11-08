#include "vehicle_scene.hpp"
#include "vehicle/studio_display.hpp"

#include <QApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QMouseEvent>
#include <QMatrix4x4>
#include <QOpenGLContext>
#include <QOpenGLFunctions>
#include <QOpenGLShaderProgram>
#include <QPushButton>
#include <QSaveFile>
#include <QSurfaceFormat>
#include <QTest>
#include <QTimer>
#include <QVBoxLayout>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <limits>
#include <map>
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

// Independent projection oracle for event/geometry tests. No framebuffer readback.
QPointF sourceScreen(const VehicleScene& scene, const QJsonArray& point) {
    constexpr double radians = 3.14159265358979323846 / 180.;
    const auto camera = scene.cameraState();
    const auto targetJson = scene.partStateJson()["camera"].toObject()["target"].toArray();
    const double grade = scene.extendedState ? scene.extendedState->motion.roadAngleRad : scene.state.roadAngleRad;
    const auto world = [grade](const QJsonArray& p) {
        return QVector3D(std::cos(grade) * p[0].toDouble() - std::sin(grade) * p[2].toDouble(), p[1].toDouble(),
                         std::sin(grade) * p[0].toDouble() + std::cos(grade) * p[2].toDouble());
    };
    const bool focused = scene.partStateJson()["focused"].toBool();
    const QVector3D target = focused ? world(targetJson) : QVector3D(0, 0, .72);
    const double heading = scene.extendedState ? scene.extendedState->headingRad : 0.;
    const double az = camera.azimuthDeg * radians - heading, el = camera.elevationDeg * radians;
    const QVector3D eye = target + camera.distanceM * QVector3D(std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), std::sin(el));
    QMatrix4x4 view, projection;
    view.lookAt(eye, target, {0, 0, 1});
    const double halfHeight = .15 * std::tan((focused ? 55. : 36.) * radians / 2);
    const double halfWidth = halfHeight * scene.width() / scene.height();
    const double shiftY = (scene.height() < 460 ? .10 : -.25) * halfHeight;
    projection.frustum(-halfWidth + .06 * halfWidth, halfWidth + .06 * halfWidth, -halfHeight + shiftY, halfHeight + shiftY, .15, 450.);
    const auto clip = projection * view * QVector4D(world(point), 1);
    return {(clip.x() / clip.w() + 1) * scene.width() / 2, (1 - clip.y() / clip.w()) * scene.height() / 2};
}

void task16MatchedCapture(VehicleScene& scene, const QDir& output, const QString& inputPath) {
    QFile inputFile(inputPath);
    require(inputFile.open(QIODevice::ReadOnly), "Task16 frozen input could not be opened");
    const QByteArray inputBytes = inputFile.readAll();
    QJsonParseError parseError;
    const auto inputDocument = QJsonDocument::fromJson(inputBytes, &parseError);
    require(parseError.error == QJsonParseError::NoError && inputDocument.isObject(), "Task16 frozen input is not a JSON object");
    const auto input = inputDocument.object(), source = input["source"].toObject(), display = input["display"].toObject();
    const auto motion = input["motion"].toObject(), section = input["section"].toObject();
    require(input["schema"] == "task16-qt-matched-state-1" && source["model"] == "legacy" &&
                source["powertrain"] == "combustion" && !source["runId"].toString().isEmpty() &&
                source["generation"].toInt() > 0 && source["step"].toInt() >= 0,
            "Task16 source identity or display powertrain is invalid");
    require(section["axis"].toInt(-1) == 0 && section["offsetM"].toDouble() == .8 &&
                section["retainPositive"].toBool(),
            "Task16 section differs from the frozen comparison");
    require(input["motionNegativeZeroFields"].isArray(), "Task16 signed-zero fields are missing");
    std::set<std::string> negativeZeroFields, appliedNegativeZeroFields;
    for (const auto& entry : input["motionNegativeZeroFields"].toArray()) {
        require(entry.isString() && !entry.toString().isEmpty(), "Task16 signed-zero field name is invalid");
        const auto key = entry.toString();
        const auto value = motion[key];
        require(value.isDouble() && value.toDouble() == 0. && negativeZeroFields.insert(key.toStdString()).second,
                "Task16 signed-zero field is duplicate, missing or nonzero");
    }
    const auto number = [&](const char* name) {
        const auto value = motion[QLatin1String(name)];
        if (!value.isDouble() || !std::isfinite(value.toDouble()))
            throw std::runtime_error(std::string("Task16 motion field missing or nonfinite: ") + name);
        return negativeZeroFields.contains(name) ? -0. : value.toDouble();
    };
    static_assert(sizeof(double) == 8 && std::numeric_limits<double>::is_iec559);
    QJsonObject observedMotion;
    QJsonArray motionFieldOrder;
    QByteArray motionBinary64;
    const auto observeMotion = [&](const char* name, double value) {
        observedMotion[QLatin1String(name)] = value;
        motionFieldOrder.append(QLatin1String(name));
        const auto bits = std::bit_cast<std::uint64_t>(value);
        for (int i = 0; i < 8; ++i)
            motionBinary64.append(static_cast<char>((bits >> (8 * i)) & 0xffU));
        if (value == 0. && std::signbit(value))
            appliedNegativeZeroFields.insert(name);
    };
#define TASK16_MOTION(field)                  \
    scene.state.field = number(#field);       \
    observeMotion(#field, scene.state.field)
    TASK16_MOTION(timeS);
    TASK16_MOTION(positionM);
    TASK16_MOTION(speedMps);
    TASK16_MOTION(accelerationMps2);
    TASK16_MOTION(driveForceN);
    TASK16_MOTION(brakeForceN);
    TASK16_MOTION(aeroForceN);
    TASK16_MOTION(rollingForceN);
    TASK16_MOTION(normalForceN);
    TASK16_MOTION(gravityForceN);
    TASK16_MOTION(shaftSpeedRadS);
    TASK16_MOTION(shaftTorqueNm);
    TASK16_MOTION(wheelAngleRad);
    TASK16_MOTION(mechanicalPowerW);
    TASK16_MOTION(kineticEnergyJ);
    TASK16_MOTION(workJ);
    TASK16_MOTION(dissipatedEnergyJ);
    TASK16_MOTION(energyResidualJ);
    TASK16_MOTION(roadGrade);
    TASK16_MOTION(roadAngleRad);
    TASK16_MOTION(worldXPositionM);
    TASK16_MOTION(worldZPositionM);
    TASK16_MOTION(gravityAlongRoadForceN);
    TASK16_MOTION(potentialEnergyJ);
    TASK16_MOTION(domainReactionN);
#undef TASK16_MOTION
    require(appliedNegativeZeroFields == negativeZeroFields, "Task16 signed-zero field is not part of the native snapshot");
    QJsonArray appliedNegativeZeros;
    for (const auto& name : appliedNegativeZeroFields)
        appliedNegativeZeros.append(QString::fromStdString(name));
    scene.state.status = vehicle::RunStatus::Completed;
    const auto before = snapshotBytes(scene.state);
    const auto digest = [](const QByteArray& bytes) {
        return QString::fromLatin1(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex());
    };
    const vehicle::studio::StudioDisplayRequest request;
    const auto packet = vehicle::studio::makeStudioDisplay(request);
    const auto payload = vehicle::studio::studioDisplayPayload(packet, request);
    const QString manifestHash = digest(QByteArray(payload.manifest.data(), static_cast<qsizetype>(payload.manifest.size())));
    const QString binaryHash = digest(QByteArray(payload.binary.data(), static_cast<qsizetype>(payload.binary.size())));
    const QString sourceHash = QString::fromLatin1(vehicle::studio::studioDisplaySourceFingerprint());
    if (manifestHash != display["manifestSha256"].toString() || binaryHash != display["binarySha256"].toString() ||
        sourceHash != display["sourceInputSha256"].toString()) {
        writeJson(output.filePath("packet-mismatch.json"),
                  {{"actualManifestSha256", manifestHash}, {"expectedManifestSha256", display["manifestSha256"]},
                   {"actualBinarySha256", binaryHash}, {"expectedBinarySha256", display["binarySha256"]},
                   {"actualSourceInputSha256", sourceHash}, {"expectedSourceInputSha256", display["sourceInputSha256"]}});
        throw std::runtime_error("Qt-linked display packet differs from the admitted Three packet; see packet-mismatch.json");
    }
    std::map<std::string, qint64> counts;
    for (const auto& batch : packet)
        ++counts[batch.canonicalPart];
    QJsonObject packetCounts;
    for (const auto& [id, count] : counts)
        packetCounts[QString::fromStdString(id)] = count;

    scene.extendedState.reset();
    scene.electric = false;
    scene.sculptedBody = true;
    scene.neutralBody = true;
    scene.showAirflow = false;
    scene.showThermal = false;
    scene.showStructure = true;
    scene.showHud = false;
    scene.showOrientation = false;
    scene.showPartHotspots = true;
    require(scene.displayPartCommand("reset", {}, {}), "Qt display parts could not be reset");
    for (auto* timer : scene.findChildren<QTimer*>())
        timer->stop();
    scene.setCameraState({-38, 22, 8.4});
    scene.measureMode = true;
    require(scene.addMeasurementPointAt(hotspot(scene, "front-axle")) &&
                scene.addMeasurementPointAt(hotspot(scene, "rear-axle")),
            "Qt source hotspot measurement failed");
    const auto measurement = scene.inspectionState();
    require(measurement["measureAnchors"].toArray().size() == 2 &&
                std::abs(measurement["measureDistanceM"].toDouble() - 2.8) < 1e-12,
            "Qt source hotspot distance changed");
    scene.measureMode = false;
    scene.showPartHotspots = false;
    scene.sectionEnabled = false;
    scene.repaint();
    const auto rearScreen = row(scene, "wheels", "RR")["screenPivot"].toArray();
    require(rearScreen.size() == 2, "Qt rear-wheel projection unavailable");
    QString captureError;
    require(scene.saveViewportImage(output.filePath("qt-unsectioned.png"), &captureError),
            qPrintable(QStringLiteral("Qt unsectioned viewport capture failed: ") + captureError));
    scene.sectionEnabled = true;
    scene.sectionAxis = 0;
    scene.sectionOffsetM = .8;
    scene.sectionRetainPositive = true;
    scene.repaint();
    require(scene.saveViewportImage(output.filePath("qt-section.png"), &captureError),
            qPrintable(QStringLiteral("Qt viewport capture failed: ") + captureError));
    const auto partState = scene.partStateJson(), actualSection = scene.inspectionState();
    require(actualSection["section"].toBool() && actualSection["sectionAxis"].toInt(-1) == 0 &&
                actualSection["sectionOffsetM"].toDouble() == .8 && actualSection["sectionRetainPositive"].toBool() &&
                snapshotBytes(scene.state) == before,
            "Qt screenshot state changed or no longer matches the frozen input");
    QFile png(output.filePath("qt-section.png"));
    require(png.open(QIODevice::ReadOnly), "Qt viewport PNG could not be read");
    const auto pngBytes = png.readAll();
    QFile baselinePng(output.filePath("qt-unsectioned.png"));
    require(baselinePng.open(QIODevice::ReadOnly), "Qt unsectioned PNG could not be read");
    const auto baselineBytes = baselinePng.readAll();
    const QImage baselineImage = QImage::fromData(baselineBytes), sectionImage = QImage::fromData(pngBytes);
    require(!baselineImage.isNull() && baselineImage.size() == sectionImage.size(), "Qt comparison image dimensions changed");
    const double scaleX = static_cast<double>(baselineImage.width()) / scene.width();
    const double scaleY = static_cast<double>(baselineImage.height()) / scene.height();
    const QPoint center(qRound(rearScreen[0].toDouble() * scaleX), qRound(rearScreen[1].toDouble() * scaleY));
    const QRect region(center.x() - 28, center.y() - 28, 57, 57);
    require(baselineImage.rect().contains(region), "Qt rear-wheel pixel region is outside the viewport");
    int changedPixels = 0;
    for (int y = region.top(); y <= region.bottom(); ++y)
        for (int x = region.left(); x <= region.right(); ++x) {
            const QColor a = baselineImage.pixelColor(x, y), b = sectionImage.pixelColor(x, y);
            if (std::abs(a.red() - b.red()) >= 16 || std::abs(a.green() - b.green()) >= 16 ||
                std::abs(a.blue() - b.blue()) >= 16)
                ++changedPixels;
        }
    require(changedPixels >= 100, "Qt section did not change the projected rear-wheel pixel region");
    scene.makeCurrent();
    const auto glVersion = QString::fromLatin1(reinterpret_cast<const char*>(scene.context()->functions()->glGetString(GL_VERSION)));
    const auto renderer = QString::fromLatin1(reinterpret_cast<const char*>(scene.context()->functions()->glGetString(GL_RENDERER)));
    const auto glError = scene.context()->functions()->glGetError();
    scene.doneCurrent();
    require(!pngBytes.isEmpty() && !glVersion.isEmpty() && !renderer.isEmpty() && glError == GL_NO_ERROR,
            "Qt viewport or OpenGL readback failed");
    writeJson(output.filePath("task16-matched.json"),
              {{"schema", "task16-qt-matched-capture-1"},
               {"scope", "real Qt VehicleScene at one frozen sample and section; view and pixel parity are not claimed"},
               {"source", source},
               {"motion", observedMotion},
               {"motionFieldOrder", motionFieldOrder},
               {"motionBinary64LittleEndianSha256", digest(motionBinary64)},
               {"motionNegativeZeroFields", appliedNegativeZeros},
               {"snapshotStatus", scene.state.status == vehicle::RunStatus::Completed ? "completed" : "unexpected"},
               {"inputSha256", digest(inputBytes)},
               {"packet", QJsonObject{{"manifestSha256", manifestHash}, {"binarySha256", binaryHash},
                                      {"sourceInputSha256", sourceHash}, {"batchCount", static_cast<qint64>(packet.size())},
                                      {"canonicalBatchCounts", packetCounts}}},
               {"actualDisplay", QJsonObject{{"sculptedBody", scene.sculptedBody}, {"electric", scene.electric},
                                             {"neutralBody", scene.neutralBody}, {"showStructure", scene.showStructure},
                                             {"section", actualSection}}},
               {"partState", partState},
               {"sourceMeasurement", measurement},
               {"renderSectionExperiment", QJsonObject{{"unsectionedPngSha256", digest(baselineBytes)},
                                                        {"region", QJsonArray{region.x(), region.y(), region.width(), region.height()}},
                                                        {"changedPixels", changedPixels}, {"rgbThreshold", 16},
                                                        {"scope", "same Qt viewport; projected rear wheel only, not a cross-renderer pixel comparison"}}},
               {"camera", QJsonObject{{"azimuthDeg", scene.cameraState().azimuthDeg},
                                      {"elevationDeg", scene.cameraState().elevationDeg},
                                      {"distanceM", scene.cameraState().distanceM},
                                      {"verticalFovDeg", 36.}, {"lensShiftXHalfWidth", .06},
                                      {"lensShiftYHalfHeight", scene.height() < 460 ? .10 : -.25}}},
               {"viewport", QJsonObject{{"width", scene.width()}, {"height", scene.height()},
                                        {"devicePixelRatio", scene.devicePixelRatioF()}, {"glVersion", glVersion},
                                        {"glRenderer", renderer}, {"glError", static_cast<int>(glError)},
                                        {"pngSha256", digest(pngBytes)}}},
               {"snapshotBytesUnchanged", true},
               {"scientificStatus", "unvalidated"}});
}

void targetedRegression(VehicleScene& scene, const QString& which, QJsonArray& events, const QDir& output) {
    const auto command = [&](const QString& action, const QString& id = {}, const QVariantMap& values = QVariantMap{}) {
        require(scene.displayPartCommand(action, id, values), qPrintable(scene.partStateJson()["diagnostic"].toString()));
    };
    const auto freshFrame = [&] {
        // Deterministic event geometry: the manual clock owns animation here.
        for (auto* timer : scene.findChildren<QTimer*>())
            timer->stop();
        const unsigned before = scene.frameCount;
        scene.update();
        for (int i = 0; i < 50 && scene.frameCount == before; ++i)
            QTest::qWait(10);
        require(scene.frameCount > before, "actual scene projection frame not delivered");
    };
    const auto frozen = snapshotBytes(scene.state);
    if (which == "vector" || which == "vector-grade") {
        for (double grade : (which == "vector-grade" ? std::vector<double>{.2} : std::vector<double>{0., .2})) {
            for (double azimuth : {-38., 128., 134.22}) {
                command("reset");
                scene.state.roadAngleRad = grade;
                scene.state.roadGrade = std::tan(grade);
                command("select", "body");
                command("pause");
                scene.advanceDisplayParts(.25);
                scene.advanceDisplayParts(.15);
                command("progress", {}, {{"value", 1.}});
                scene.setCameraState({azimuth, 22, 5.9});
                freshFrame();
                const auto before = row(scene, "body");
                const auto pivot = before["displayPivot"].toArray();
                const QPointF start = sourceScreen(scene, pivot), delta(35, -20), end = start + delta;
                const auto actual = before["screenPivot"].toArray();
                std::cout << "projection oracle=" << start.x() << ',' << start.y() << " actual=" << actual[0].toDouble() << ',' << actual[1].toDouble() << '\n';
                require(QLineF(start, {actual[0].toDouble(), actual[1].toDouble()}).length() < .01, "independent projection disagrees with actual renderer");
                QTest::mousePress(&scene, Qt::LeftButton, Qt::ShiftModifier, start.toPoint());
                QMouseEvent move(QEvent::MouseMove, end.toPoint(), scene.mapToGlobal(end.toPoint()), Qt::NoButton, Qt::LeftButton, Qt::ShiftModifier);
                QApplication::sendEvent(&scene, &move);
                freshFrame();
                const auto after = row(scene, "body");
                const QPointF moved = sourceScreen(scene, after["displayPivot"].toArray()) - sourceScreen(scene, pivot);
                const QPointF requested = QPointF(end.toPoint() - start.toPoint());
                events.append(QJsonObject{{"case", "VECTOR-DRAG-BASIS"}, {"azimuthDeg", azimuth}, {"gradeRad", grade}, {"dpr", scene.devicePixelRatioF()}, {"requested", QJsonArray{requested.x(), requested.y()}}, {"observed", QJsonArray{moved.x(), moved.y()}}});
                std::cout << "vector grade=" << grade << " dpr=" << scene.devicePixelRatioF() << " requested=" << requested.x() << ',' << requested.y() << " observed=" << moved.x() << ',' << moved.y() << '\n';
                require(QLineF(moved, requested).length() < .05, "VECTOR-DRAG-BASIS: projected pivot must track the logical-pixel drag");
                QTest::keyClick(&scene, Qt::Key_Escape);
                QTest::mouseRelease(&scene, Qt::LeftButton, Qt::ShiftModifier, end.toPoint());
                require(row(scene, "body")["offsetM"] == before["offsetM"], "drag cancel did not restore edit entry");
                for (int axis = 0; axis < 3; ++axis) {
                    QTest::keyClick(&scene, Qt::Key_X + (axis == 1 ? Qt::Key_Y - Qt::Key_X : axis == 2 ? Qt::Key_Z - Qt::Key_X
                                                                                                       : 0));
                    QTest::mousePress(&scene, Qt::LeftButton, Qt::ShiftModifier, start.toPoint());
                    QApplication::sendEvent(&scene, &move);
                    QTest::mouseRelease(&scene, Qt::LeftButton, Qt::ShiftModifier, end.toPoint());
                    const auto value = row(scene, "body")["offsetM"].toArray();
                    require(std::abs(value[axis].toDouble() * 10 - std::round(value[axis].toDouble() * 10)) < 1e-12, "axis vector must snap to 0.1 m");
                    for (int other = 0; other < 3; ++other)
                        if (other != axis)
                            require(value[other] == before["offsetM"].toArray()[other], "axis constraint changed a different body axis");
                    command("defaultVector", "body");
                }
            }
        }
        scene.state.roadAngleRad = 0;
        scene.state.roadGrade = 0;
    } else if (which == "caliper") {
        command("reset");
        command("progress", {}, {{"value", 1.}});
        command("vector", "wheels", {{"x", 0.}, {"y", .42}, {"z", .9}});
        scene.showPartHotspots = false;
        scene.showStructure = true;
        scene.setCameraState({90, 15, 5.9});
        freshFrame();
        const auto suspension = row(scene, "suspension");
        const auto bounds = suspension["sourceBoundsM"].toArray();
        // Ten authored cylinder segments reach sin(2*pi/10*2), not an
        // ideal circle's unsampled .170 m tangent.
        const double outerY = .86 + .160 + .010 * std::sin(4 * 3.14159265358979323846 / 10);
        events.append(QJsonObject{{"case", "SUSPENSION-CALIPER-BOUNDARY"}, {"bounds", bounds}, {"requiredOuterYM", outerY}});
        std::cout << "suspension maxY=" << bounds[1].toArray()[1].toDouble() << " required=" << outerY << '\n';
        require(bounds[1].toArray()[1].toDouble() >= outerY - 1e-5 && bounds[0].toArray()[1].toDouble() <= -outerY + 1e-5, "SUSPENSION-CALIPER-BOUNDARY: drawn calipers outside pick/outline bounds");
        const auto matrix = suspension["matrix"].toArray();
        const QJsonArray source{-1.53, 1.019, .51};
        QJsonArray displayed;
        for (int i = 0; i < 3; ++i)
            displayed.append(matrix[i].toDouble() * source[0].toDouble() + matrix[4 + i].toDouble() * source[1].toDouble() + matrix[8 + i].toDouble() * source[2].toDouble() + matrix[12 + i].toDouble());
        scene.measureMode = true;
        scene.clearMeasurements();
        require(scene.addMeasurementPointAt(sourceScreen(scene, displayed)), "drawn caliper triangle could not be picked");
        const auto anchor = scene.inspectionState()["measureAnchors"].toArray()[0].toObject();
        events.append(anchor);
        require(anchor["canonicalPart"] == "suspension", "caliper pick has wrong canonical ownership");
        scene.measureMode = false;
    } else if (which == "hud") {
        scene.setProperty("uiQaDiagnostics", true);
        command("progress", {}, {{"value", 1.}});
        freshFrame();
        QTest::qWait(40);
        const auto children = scene.findChildren<QWidget*>(QString{}, Qt::FindDirectChildrenOnly);
        require(children.size() == 1, "expected the real scene's HUD child");
        auto* hud = children.front();
        require(hud->property("inspectionModes").toString().contains("100%"), "expanded HUD text did not paint");
        command("reset");
        for (auto* timer : scene.findChildren<QTimer*>())
            timer->stop();
        QTest::qWait(60);
        require(scene.partStateJson()["explodeProgress"].toDouble() == 0 && !hud->property("inspectionModes").toString().contains("100%"), "reset left stale 100% HUD text after progress became zero");
        events.append(QJsonObject{{"case", "RESET-HUD-STAYS100"}, {"paintedModes", hud->property("inspectionModes").toString()}, {"state", scene.partStateJson()}});
    } else if (which == "contracts") {
        command("reset");
        const auto metadata = scene.partStateJson()["parts"].toArray();
        require(metadata.size() == 12, "eight canonical rows and four wheel instances required");
        int groups = 0;
        for (const auto& value : metadata) {
            const auto p = value.toObject();
            if (p["instance"].toString().isEmpty() && p["separable"].toBool()) {
                ++groups;
                require(p["renderVertexCount"].toInteger() > 0 && p["sourceBoundsM"].toArray().size() == 2, "separable group lacks actual captured drawing");
            }
        }
        require(groups >= 6, "fewer than six actual separable drawing groups");
        scene.measureMode = true;
        freshFrame();
        const auto hotspotPoint = [&](const QString& id) {
            for (const auto& value : scene.partHotspots()) {
                const auto p = value.toObject();
                if (p["id"] == id)
                    return QPointF(p["x"].toDouble(), p["y"].toDouble());
            }
            throw std::runtime_error("legacy measurement hotspot missing");
        };
        require(scene.addMeasurementPointAt(hotspotPoint("front-axle")) && scene.addMeasurementPointAt(hotspotPoint("rear-axle")), "source axle measurement failed");
        const auto measured = scene.inspectionState()["measureDistanceM"].toDouble();
        require(std::abs(measured - 2.8) < 1e-12, "original source axle distance changed");
        scene.measureMode = false;
        command("progress", {}, {{"value", 1.}});
        require(scene.inspectionState()["measureDistanceM"].toDouble() == measured && !scene.partStateJson()["pressureAvailable"].toBool(), "display replaced source distance or enabled exploded pressure");
        command("reset");
        command("spin", "wheels", {{"instance", "FL"}, {"enabled", true}});
        command("spinRate", "wheels", {{"instance", "FL"}, {"rateDegPerSec", 90.}});
        scene.advanceDisplayParts(.25);
        const auto matrix = row(scene, "wheels", "FL")["matrix"].toArray();
        const double rolling = scene.state.wheelAngleRad;
        scene.state.wheelAngleRad = 2.;
        require(row(scene, "wheels", "FL")["matrix"].toArray() == matrix, "snapshot rolling stacked with analysis spin");
        scene.state.wheelAngleRad = rolling;
        command("reset");
        command("playExpand");
        const double sourceTime = scene.state.timeS;
        QTest::qWait(110);
        require(row(scene, "body")["progress"].toDouble() > 0 && scene.state.timeS == sourceTime, "33ms monotonic display timer failed or advanced physics");
        command("pause");
        const double clock = scene.partStateJson()["displayTimeS"].toDouble();
        freshFrame();
        require(scene.partStateJson()["displayTimeS"].toDouble() == clock, "painting advanced the display clock");
        const auto valid = scene.partStateJson()["parts"].toArray();
        require(!scene.displayPartCommand("vector", "body", {{"x", 0.}, {"y", 0.}, {"z", 0.}}) && scene.partStateJson()["parts"].toArray() == valid, "invalid vector accepted or mutated state");
        events.append(QJsonObject{{"case", "frozen-contracts"}, {"groups", groups}, {"sourceDistanceM", measured}});
    } else if (which == "json") {
        command("reset");
        command("select", "wheels", {{"instance", "FR"}});
        command("spinRate", "wheels", {{"instance", "FR"}, {"rateDegPerSec", 73.}});
        require(scene.partStateJson()["selectedInstance"] == "FR" && row(scene, "wheels", "FR")["spinRateDegPerSec"].toDouble(-1) == 73., "actual selected instance/spin rate JSON readback missing");
    } else if (which == "sculpted-pick") {
        using vehicle::studio::DisplayPrimitive;
        using vehicle::studio::Vec;
        struct Triangle {
            std::array<Vec, 3> source, displayed;
            std::string owner, instance;
        };
        command("reset");
        scene.extendedState.reset();
        scene.electric = false;
        scene.sculptedBody = true;
        scene.neutralBody = true;
        scene.showStructure = false;
        scene.showPartHotspots = false;
        scene.measureMode = true;
        scene.sectionEnabled = false;
        scene.setCameraState({-38, 22, 8.4});
        freshFrame();
        constexpr double radians = 3.14159265358979323846 / 180.;
        const Vec eye{8.4 * std::cos(22 * radians) * std::cos(-38 * radians),
                      8.4 * std::cos(22 * radians) * std::sin(-38 * radians),
                      .72 + 8.4 * std::sin(22 * radians)};
        const auto verify = [&](const char* label, bool expanded, bool moving, bool analysisSpin) {
            vehicle::studio::StudioDisplayRequest request;
            request.electric = scene.electric;
            request.awd = scene.extendedState && scene.extendedState->gearIndexApplicable;
            request.neutralTrack = scene.neutralBody;
            request.showStructure = scene.showStructure || expanded || analysisSpin;
            const auto packet = vehicle::studio::makeStudioDisplay(request);
            std::vector<Triangle> triangles;
            const auto rotate = [](Vec point, Vec pivot, int axis, double angle) {
                point = point - pivot;
                const double c = std::cos(angle), s = std::sin(angle);
                if (axis == 1)
                    return pivot + Vec{c * point.x + s * point.z, point.y, -s * point.x + c * point.z};
                return pivot + Vec{c * point.x - s * point.y, s * point.x + c * point.y, point.z};
            };
            const auto posed = [&](Vec point, const auto& batch) {
                if (!batch.instance.empty()) {
                    const bool front = batch.instance.front() == 'F', left = batch.instance.back() == 'L';
                    const Vec pivot{front ? vehicle::studio::wheelX : -vehicle::studio::wheelX,
                                    left ? vehicle::studio::wheelY : -vehicle::studio::wheelY,
                                    vehicle::studio::wheelRadius};
                    const bool spinning = analysisSpin && batch.instance == "FR";
                    if (moving && !spinning)
                        point = rotate(point, pivot, 1, front ? .37 : -.72);
                    if (moving && front)
                        point = rotate(point, pivot, 2, .23);
                    if (spinning) {
                        const Vec controllerPivot{vehicle::studio::wheelX, scene.neutralBody ? -vehicle::studio::wheelY : -1., vehicle::studio::wheelRadius};
                        point = rotate(point, controllerPivot, 1, 22.5 * radians);
                    }
                }
                if (!expanded)
                    return point;
                if (batch.owner == "body")
                    return point + Vec{0, 0, .55};
                if (batch.owner == "interior")
                    return point + Vec{.20, 0, .55};
                if (batch.owner == "wheels")
                    return point + Vec{0, batch.instance.back() == 'L' ? .42 : -.42, 0};
                if (batch.owner == "engine")
                    return point + Vec{0, 0, .70};
                if (batch.owner == "drivetrain")
                    return point + Vec{-.50, 0, .25};
                if (batch.owner == "suspension")
                    return point + Vec{0, 0, -.35};
                throw std::runtime_error("unexpected sculpted display owner");
            };
            for (const auto& batch : packet) {
                if (!batch.visible || batch.primitive == DisplayPrimitive::Lines ||
                    batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
                    continue;
                const auto indices = vehicle::studio::studioDisplayIndices(batch);
                for (std::size_t i = 0; i < indices.size(); i += 3) {
                    Triangle triangle{{}, {}, batch.owner, batch.instance};
                    for (std::size_t j = 0; j < 3; ++j) {
                        triangle.source[j] = vehicle::studio::displayPoint(batch.matrix, batch.vertices[indices[i + j]].position);
                        triangle.displayed[j] = posed(triangle.source[j], batch);
                    }
                    triangles.push_back(triangle);
                }
            }
            int compared = 0, wheelHits = 0, frontHits = 0, rearHits = 0, analysisHits = 0;
            double maxError = 0;
            std::vector<std::pair<QPointF, Vec>> measured;
            for (double x : {-1.8, -1.4, -1.2, -.6, 0., .6, 1.2, 1.4, 1.8}) {
                for (double z : {.3, .5, .8, 1.1}) {
                    const Vec aim{x, expanded ? -1.35 : -1., z};
                    const QPointF screen = sourceScreen(scene, {aim.x, aim.y, aim.z});
                    bool hotspot = false;
                    for (const auto& value : scene.partHotspots()) {
                        const auto h = value.toObject();
                        hotspot = hotspot || QLineF(screen, {h["x"].toDouble(), h["y"].toDouble()}).length() < 20.;
                    }
                    if (hotspot || screen.x() < 0 || screen.y() < 0 || screen.x() >= scene.width() || screen.y() >= scene.height())
                        continue;
                    const Vec ray = vehicle::studio::unit(aim - eye);
                    double nearest = std::numeric_limits<double>::infinity(), nearestU = 0, nearestV = 0;
                    const Triangle* found = nullptr;
                    for (const auto& triangle : triangles) {
                        const Vec a = triangle.displayed[0], e1 = triangle.displayed[1] - a, e2 = triangle.displayed[2] - a;
                        const Vec p = vehicle::studio::cross(ray, e2);
                        const double determinant = vehicle::studio::dot(e1, p);
                        if (std::abs(determinant) < 1e-10)
                            continue;
                        const double inverse = 1. / determinant;
                        const Vec delta = eye - a;
                        const double u = vehicle::studio::dot(delta, p) * inverse;
                        const Vec q = vehicle::studio::cross(delta, e1);
                        const double v = vehicle::studio::dot(ray, q) * inverse;
                        const double t = vehicle::studio::dot(e2, q) * inverse;
                        if (u < 0. || v < 0. || u + v > 1. || t <= 0. || t >= nearest)
                            continue;
                        const Vec hit = eye + ray * t;
                        const double coordinate = scene.sectionAxis == 0 ? hit.x : scene.sectionAxis == 1 ? hit.y : hit.z;
                        if (scene.sectionEnabled && !expanded && !analysisSpin &&
                            (scene.sectionRetainPositive ? coordinate < scene.sectionOffsetM : coordinate > scene.sectionOffsetM))
                            continue;
                        nearest = t;
                        nearestU = u;
                        nearestV = v;
                        found = &triangle;
                    }
                    if (!found)
                        continue;
                    const Vec expected = found->source[0] + (found->source[1] - found->source[0]) * nearestU +
                                         (found->source[2] - found->source[0]) * nearestV;
                    scene.clearMeasurements();
                    require(scene.addMeasurementPointAt(screen), "sculpted display triangle was not picked");
                    const auto anchor = scene.inspectionState()["measureAnchors"].toArray()[0].toObject();
                    const auto actual = anchor["source"].toArray();
                    const double error = std::hypot(actual[0].toDouble() - expected.x, actual[1].toDouble() - expected.y, actual[2].toDouble() - expected.z);
                    maxError = std::max(maxError, error);
                    if (found->owner == "wheels") {
                        ++wheelHits;
                        if (found->instance.front() == 'F')
                            ++frontHits;
                        else
                            ++rearHits;
                        if (analysisSpin && found->instance == "FR")
                            ++analysisHits;
                    }
                    std::cout << label << " ray x=" << x << " z=" << z << " expected=" << expected.x << ',' << expected.y << ',' << expected.z
                              << " owner=" << found->owner << ':' << found->instance << " actual="
                              << actual[0].toDouble() << ',' << actual[1].toDouble() << ',' << actual[2].toDouble()
                              << " owner=" << anchor["canonicalPart"].toString().toStdString() << ':'
                              << anchor["instance"].toString().toStdString() << " errorM=" << error << '\n';
                    require(error < .002 && anchor["canonicalPart"].toString().toStdString() == found->owner &&
                                anchor["instance"].toString().toStdString() == found->instance,
                            "sculpted surface pick disagrees with visible native packet triangles");
                    if (measured.size() < 2)
                        measured.emplace_back(screen, expected);
                    ++compared;
                }
            }
            require(compared >= 4, "insufficient sculpted surface rays compared");
            if (moving)
                require(frontHits > 0 && rearHits > 0, "moving front and rear wheel surfaces must both be exercised");
            if (analysisSpin)
                require(analysisHits > 0, "analysis-spinning FR wheel was not exercised");
            scene.clearMeasurements();
            require(scene.addMeasurementPointAt(measured[0].first) && scene.addMeasurementPointAt(measured[1].first),
                    "two sculpted surface measurements could not be committed");
            const Vec difference = measured[0].second - measured[1].second;
            const double expectedDistance = std::sqrt(vehicle::studio::dot(difference, difference));
            const double measuredDistance = scene.inspectionState()["measureDistanceM"].toDouble();
            require(std::abs(measuredDistance - expectedDistance) < .001, "surface measurement does not use original source points");
            events.append(QJsonObject{{"case", label}, {"rays", compared}, {"wheelHits", wheelHits}, {"frontHits", frontHits},
                                      {"rearHits", rearHits}, {"analysisHits", analysisHits}, {"maxErrorM", maxError},
                                      {"sourceDistanceM", measuredDistance}, {"expectedSourceDistanceM", expectedDistance},
                                      {"triangles", static_cast<qint64>(triangles.size())}});
        };
        verify("assembled", false, false, false);
        for (int axis = 0; axis < 3; ++axis)
            for (bool positive : {false, true}) {
                scene.sectionEnabled = true;
                scene.sectionAxis = axis;
                scene.sectionOffsetM = axis == 2 ? .6 : 0.;
                scene.sectionRetainPositive = positive;
                freshFrame();
                const auto label = QStringLiteral("section-%1-%2").arg(axis).arg(positive ? "positive" : "negative");
                verify(qPrintable(label), false, false, false);
            }
        scene.sectionEnabled = false;
        scene.extendedState.emplace();
        scene.extendedState->motion = scene.state;
        scene.extendedState->axles[0].wheelAngleRad = .37;
        scene.extendedState->axles[1].wheelAngleRad = -.72;
        scene.extendedState->steerAngleRad = .23;
        freshFrame();
        verify("synthetic-moving-awd", false, true, false);
        command("progress", {}, {{"value", 1.}});
        freshFrame();
        verify("synthetic-moving-expanded", true, true, false);
        command("reset");
        command("spinRate", "wheels", {{"instance", "FR"}, {"rateDegPerSec", 90.}});
        command("spin", "wheels", {{"instance", "FR"}, {"enabled", true}});
        scene.advanceDisplayParts(.25);
        require(std::abs(row(scene, "wheels", "FR")["spinAngleRad"].toDouble() - 22.5 * radians) < 1e-10,
                "analysis spin setup did not reach the frozen angle");
        freshFrame();
        verify("synthetic-analysis-spin", false, true, true);
        command("reset");
        scene.electric = true;
        scene.neutralBody = false;
        freshFrame();
        verify("synthetic-ev-internal-track", false, true, false);
        scene.explodedView = true;
        freshFrame();
        scene.explodedView = false;
        freshFrame();
        verify("synthetic-legacy-controller-off", false, true, false);
        scene.clearMeasurements();
        const auto rightWheelScreen = sourceScreen(scene, {1.4, -1., .5});
        require(scene.addMeasurementPointAt(rightWheelScreen), "legacy assembled right wheel was not picked");
        const auto beforeExplosion = scene.inspectionState()["measureAnchors"].toArray()[0].toObject();
        require(beforeExplosion["instance"].toString() == "FR", "legacy measurement did not select the right front wheel");
        scene.explodeFraction = 1.;
        scene.explodedView = true;
        freshFrame();
        const auto afterExplosion = scene.inspectionState()["measureAnchors"].toArray()[0].toObject();
        const auto beforePoint = beforeExplosion["display"].toArray(), afterPoint = afterExplosion["display"].toArray();
        require(afterExplosion["source"] == beforeExplosion["source"] &&
                    std::abs(afterPoint[0].toDouble() - beforePoint[0].toDouble() - .10) < 1e-10 &&
                    std::abs(afterPoint[1].toDouble() - beforePoint[1].toDouble() + .42) < 1e-10 &&
                    std::abs(afterPoint[2].toDouble() - beforePoint[2].toDouble()) < 1e-10,
                "legacy right wheel measurement does not follow its displayed explosion offset");
        scene.clearMeasurements();
        require(!scene.addMeasurementPointAt(rightWheelScreen) &&
                    scene.inspectionState()["measureAnchors"].toArray().isEmpty(),
                "legacy exploded view must refuse non-hotspot surface measurement");
        events.append(QJsonObject{{"case", "synthetic-legacy-expanded-anchor"}, {"sourceUnchanged", true},
                                  {"rightWheelDeltaM", QJsonArray{.10, -.42, 0.}}, {"surfacePickRejected", true}});
        scene.explodedView = false;
        freshFrame();
        scene.clearMeasurements();
        require(!scene.addMeasurementPointAt({-100., -100.}) && scene.inspectionState()["measureAnchors"].toArray().isEmpty(),
                "a ray missing the displayed vehicle produced a measurement");
        scene.showPartHotspots = true;
        freshFrame();
        const auto visibleWheel = sourceScreen(scene, {1.4, -1., .5});
        require(!scene.partHotspots().isEmpty() && scene.addMeasurementPointAt(visibleWheel),
                "visible vehicle inspection setup failed");
        const auto savedAnchor = scene.inspectionState()["measureAnchors"].toArray()[0].toObject();
        const auto retainedAnchor = [&] {
            const auto anchors = scene.inspectionState()["measureAnchors"].toArray();
            if (anchors.size() != 1)
                return false;
            const auto anchor = anchors[0].toObject();
            return anchor["source"] == savedAnchor["source"] && anchor["canonicalPart"] == savedAnchor["canonicalPart"] &&
                   anchor["instance"] == savedAnchor["instance"];
        };
        scene.windTunnel = true;
        scene.smokeOnly = true;
        freshFrame();
        require(scene.partHotspots().isEmpty(), "smoke-only mode exposed hidden vehicle hotspots");
        require(!scene.addMeasurementPointAt(visibleWheel), "smoke-only mode measured hidden vehicle geometry");
        require(retainedAnchor(), "smoke-only mode changed the retained source measurement");
        const auto cameraBeforeSmokeDrag = scene.cameraState();
        const QPoint dragStart(scene.width() / 2, scene.height() / 2), dragEnd = dragStart + QPoint(24, 12);
        QTest::mousePress(&scene, Qt::LeftButton, Qt::NoModifier, dragStart);
        QMouseEvent smokeDrag(QEvent::MouseMove, dragEnd, scene.mapToGlobal(dragEnd), Qt::NoButton, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(&scene, &smokeDrag);
        QTest::mouseRelease(&scene, Qt::LeftButton, Qt::NoModifier, dragEnd);
        require(scene.cameraState().azimuthDeg != cameraBeforeSmokeDrag.azimuthDeg && retainedAnchor(),
                "smoke-only camera drag changed measurements or could not orbit");
        scene.windTunnel = false;
        freshFrame();
        require(!scene.partHotspots().isEmpty() && retainedAnchor(),
                "leaving smoke-only mode did not restore retained vehicle inspection");
        const auto compareMarkerPixels = [&](const QString& name, bool expectMarker) {
            const auto anchor = scene.inspectionState()["measureAnchors"].toArray()[0].toObject();
            const auto screen = sourceScreen(scene, anchor["display"].toArray());
            const QImage withAnchor = scene.grab().toImage();
            require(!withAnchor.isNull() && withAnchor.save(output.filePath(name + "-with.png")), "could not capture retained marker");
            scene.clearMeasurements();
            freshFrame();
            const QImage withoutAnchor = scene.grab().toImage();
            require(!withoutAnchor.isNull() && withoutAnchor.save(output.filePath(name + "-without.png")), "could not capture cleared marker");
            require(withAnchor.size() == withoutAnchor.size() && withAnchor.devicePixelRatio() == withoutAnchor.devicePixelRatio(),
                    "marker captures differ in viewport size or device pixel ratio");
            const double dpr = withAnchor.devicePixelRatio();
            const QPoint center(qRound(screen.x() * dpr), qRound(screen.y() * dpr));
            const int radius = qCeil(12 * dpr);
            const QRect region(center.x() - radius, center.y() - radius, radius * 2 + 1, radius * 2 + 1);
            require(withAnchor.rect().contains(region), "projected marker capture lies outside the viewport");
            int changed = 0;
            for (int y = region.top(); y <= region.bottom(); ++y)
                for (int x = region.left(); x <= region.right(); ++x)
                    changed += withAnchor.pixel(x, y) != withoutAnchor.pixel(x, y);
            require(expectMarker ? changed > 0 : changed == 0,
                    expectMarker ? "visible marker did not change its projected pixels"
                                 : "hidden marker changed smoke-only pixels");
            events.append(QJsonObject{{"case", name}, {"changedPixels", changed},
                                      {"region", QJsonArray{region.x(), region.y(), region.width(), region.height()}},
                                      {"dpr", dpr}});
        };
        compareMarkerPixels("visible-marker", true);
        const auto restoredWheel = sourceScreen(scene, {1.4, -1., .5});
        require(scene.addMeasurementPointAt(restoredWheel), "could not restore marker for smoke-only pixel check");
        scene.windTunnel = true;
        freshFrame();
        compareMarkerPixels("smoke-only-marker", false);
        events.append(QJsonObject{{"case", "smoke-only-hidden-inspection"}, {"hotspotsHidden", true},
                                  {"surfacePickRejected", true}, {"cameraOrbit", true}, {"measurementsRetained", true}});
        scene.windTunnel = false;
        scene.smokeOnly = false;
        scene.showPartHotspots = false;
        scene.clearMeasurements();
        scene.extendedState.reset();
        scene.electric = false;
        scene.neutralBody = true;
        scene.sectionEnabled = false;
        scene.sculptedBody = false;
        scene.measureMode = false;
    } else
        throw std::runtime_error("unknown Q1 targeted case");
    command("reset");
    require(snapshotBytes(scene.state) == frozen, "targeted display actions modified source Snapshot");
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
        if (argc == 3 && QByteArray(argv[2]).startsWith("--task16-state=")) {
            task16MatchedCapture(scene, output, QString::fromLocal8Bit(argv[2] + std::strlen("--task16-state=")));
            return 0;
        }
        if (argc == 3 && QByteArray(argv[2]).startsWith("--q1-targeted=")) {
            const auto name = QString::fromLatin1(argv[2]).mid(14);
            targetedRegression(scene, name, events, output);
            const auto scope = name == "sculpted-pick"
                                   ? "event/geometry regression and bounded captured marker pixels in the Qt test host; no full product GUI or GPU conformance claim"
                                   : "event/geometry regression only; no product GUI or framebuffer claim";
            writeJson(output.filePath("targeted.json"), {{"passed", true}, {"events", events}, {"scope", scope}});
            return 0;
        }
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
        // Focus changes invalidate the projection; deliver its native frame
        // before sending input that depends on the rendered camera.
        const bool projectionBeforeFrame = row(scene, "body").contains("screenPivot");
        const unsigned frameBeforeDrag = scene.frameCount;
        scene.update();
        for (int i = 0; i < 50 && scene.frameCount == frameBeforeDrag; ++i)
            QTest::qWait(10);
        events.append(QJsonObject{{"case", "vector-drag-projection"}, {"validBeforeFrame", projectionBeforeFrame}, {"validAfterFrame", row(scene, "body").contains("screenPivot")}, {"frameBefore", static_cast<int>(frameBeforeDrag)}, {"frameAfter", static_cast<int>(scene.frameCount)}, {"selectedPart", scene.partStateJson()["selectedPart"]}, {"focusElapsedS", scene.partStateJson()["focusElapsedS"]}});
        require(scene.frameCount > frameBeforeDrag && row(scene, "body").contains("screenPivot"), "vector drag requires a delivered current projection frame");
        const auto vectorBefore = row(scene, "body").value("offsetM");
        const QPoint start(scene.width() / 2, scene.height() / 2), end = start + QPoint(35, -20);
        QTest::mousePress(&scene, Qt::LeftButton, Qt::ShiftModifier, start);
        QMouseEvent move(QEvent::MouseMove, end, scene.mapToGlobal(end), Qt::NoButton, Qt::LeftButton, Qt::ShiftModifier);
        QApplication::sendEvent(&scene, &move);
        events.append(QJsonObject{{"mouse", "screen-plane-vector-drag"}, {"before", vectorBefore}, {"after", row(scene, "body")["offsetM"]}, {"progress", row(scene, "body")["progress"]}, {"diagnostic", scene.partStateJson()["diagnostic"]}, {"inspection", scene.inspectionState()}});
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
