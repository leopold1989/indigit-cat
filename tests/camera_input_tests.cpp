#include "vehicle_scene.hpp"

#include <QApplication>
#include <QDoubleSpinBox>
#include <QHBoxLayout>
#include <QKeyEvent>
#include <cmath>
#include <limits>
#include <stdexcept>

// Native QApplication entry, using the existing adapter-test target; no QtTest.
int cameraInputTests(QApplication& app) {
    const auto check = [](bool ok) { if (!ok) throw std::runtime_error("camera input regression"); };
    QWidget host;
    VehicleScene a(&host), b(&host);
    QDoubleSpinBox input(&host);
    auto* layout = new QHBoxLayout(&host);
    layout->addWidget(&a);
    layout->addWidget(&b);
    layout->addWidget(&input);
    const VehicleScene::CameraState presets[] = {{-38, 22, 8.4}, {-142, 23, 8.4}, {-78, 52, 8.8}, {90, 7, 8.2}, {0, 6, 7.6}, {-180, 9, 8.0}};
    int notificationsA = 0, notificationsB = 0;
    a.cameraChanged = [&](auto state) { ++notificationsA; b.setCameraState(state); };
    b.cameraChanged = [&](auto state) { ++notificationsB; a.setCameraState(state); };
    for (int i = 0; i < 6; ++i) {
        const int before = notificationsA;
        a.setInspectionView(i);
        check(a.cameraState() == presets[i] && b.cameraState() == presets[i]);
        check(notificationsA == before + 1 && notificationsB == 0);
    }
    const auto original = a.cameraState();
    const int beforeInvalid = notificationsA;
    for (double value : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(),
                         -std::numeric_limits<double>::infinity()}) {
        for (int field = 0; field < 3; ++field) {
            auto bad = original;
            if (field == 0)
                bad.azimuthDeg = value;
            if (field == 1)
                bad.elevationDeg = value;
            if (field == 2)
                bad.distanceM = value;
            bool rejected = false;
            try {
                a.setCameraState(bad, true);
            } catch (const std::invalid_argument&) {
                rejected = true;
            }
            check(rejected && a.cameraState() == original && b.cameraState() == original);
            check(notificationsA == beforeInvalid && notificationsB == 0);
        }
    }
    a.setInspectionView(100);
    check(a.cameraState() == original && notificationsA == beforeInvalid);
    const double largest = std::numeric_limits<double>::max();
    a.setCameraState({largest, -largest, largest});
    check(a.cameraState() == VehicleScene::CameraState{180, 6, 24});
    a.setCameraState({-largest, largest, -largest});
    check(a.cameraState() == VehicleScene::CameraState{-180, 68, 5.9});
    host.show();
    host.activateWindow();
    a.setFocus(Qt::OtherFocusReason);
    app.processEvents();
    check(a.hasFocus());
    const auto key = [](QWidget& target, int code, Qt::KeyboardModifiers modifiers = Qt::NoModifier) {
        QKeyEvent event(QEvent::KeyPress, code, modifiers);
        QCoreApplication::sendEvent(&target, &event);
    };
    const auto time = a.state.timeS, position = a.state.positionM, speed = a.state.speedMps;
    for (int i = 0; i < 6; ++i) {
        key(a, Qt::Key_1 + i);
        check(a.cameraState() == presets[i] && b.cameraState() == presets[i]);
    }
    key(a, Qt::Key_R);
    check(a.cameraState() == presets[0]);
    key(a, Qt::Key_Left);
    check(a.cameraState().azimuthDeg == presets[0].azimuthDeg - 5);
    key(a, Qt::Key_Up);
    check(a.cameraState().elevationDeg == presets[0].elevationDeg + 5);
    key(a, Qt::Key_Plus);
    check(a.cameraState().distanceM < presets[0].distanceM);
    for (int i = 0; i < 200; ++i) {
        key(a, Qt::Key_Right);
        key(a, Qt::Key_Down);
        key(a, Qt::Key_Minus);
    }
    check(a.cameraState() == VehicleScene::CameraState{175, 9, 24});
    for (int i = 0; i < 200; ++i) {
        key(a, Qt::Key_Left);
        key(a, Qt::Key_Up);
        key(a, Qt::Key_Plus);
    }
    check(a.cameraState() == VehicleScene::CameraState{-175, 68, 5.9});
    key(a, Qt::Key_Home);
    const auto reset = a.cameraState();
    key(a, Qt::Key_R);
    check(reset == presets[0] && a.cameraState() == reset && b.cameraState() == reset);
    const auto beforeShortcut = a.cameraState();
    key(a, Qt::Key_Right, Qt::ControlModifier);
    check(a.cameraState() == beforeShortcut);
    input.setValue(10);
    input.setFocus(Qt::OtherFocusReason);
    app.processEvents();
    check(input.hasFocus() && !a.hasFocus());
    key(input, Qt::Key_Up);
    check(input.value() == 11 && a.cameraState() == beforeShortcut);
    key(a, Qt::Key_Left); // even a directly delivered key cannot bypass focus
    check(a.cameraState() == beforeShortcut);
    host.activateWindow();
    a.setFocus(Qt::OtherFocusReason);
    app.processEvents();
    check(a.hasFocus());
    int inspectionNotifications = 0;
    a.inspectionStateChanged = [&] { ++inspectionNotifications; };
    key(a, Qt::Key_E);
    check(a.explodedView && inspectionNotifications > 0);
    key(a, Qt::Key_E);
    check(!a.explodedView);
    key(a, Qt::Key_C);
    check(a.sectionEnabled && a.showStructure);
    key(a, Qt::Key_E);
    check(a.explodedView && !a.sectionEnabled);
    key(a, Qt::Key_E);
    check(!a.explodedView);
    key(a, Qt::Key_C);
    check(a.sectionEnabled);
    key(a, Qt::Key_C);
    check(!a.sectionEnabled);
    a.showStructure = false;
    key(a, Qt::Key_H);
    check(a.showPartHotspots);
    key(a, Qt::Key_H);
    check(!a.showPartHotspots);
    key(a, Qt::Key_M);
    check(a.measureMode && a.showPartHotspots && a.cursor().shape() == Qt::CrossCursor);
    key(a, Qt::Key_M);
    check(!a.measureMode && a.cursor().shape() == Qt::ArrowCursor);
    key(a, Qt::Key_P);
    check(a.showPowerFlow);
    key(a, Qt::Key_P);
    check(!a.showPowerFlow);
    key(a, Qt::Key_F2);
    check(!a.showHud);
    key(a, Qt::Key_F2);
    check(a.showHud);
    key(a, Qt::Key_T);
    check(a.turntable());
    key(a, Qt::Key_T);
    check(!a.turntable());
    // Explicit camera actions take ownership from the presentation timer and
    // propagate to the linked view without changing the simulation snapshot.
    a.setTurntable(true);
    auto nearCamera = a.cameraState();
    nearCamera.distanceM = 5.9;
    a.setCameraState(nearCamera, true);
    check(!a.turntable() && a.cameraState() == nearCamera && b.cameraState() == nearCamera);
    // Part focus owns only its local camera; overview and linked-view contracts
    // above remain exact. The manual display clock completes the 400ms focus.
    check(a.displayPartCommand("select", "wheels", {{"instance", "FL"}}));
    a.advanceDisplayParts(.2);
    check(a.partStateJson().value("focusElapsedS").toDouble() < .4);
    a.advanceDisplayParts(.2);
    const int beforeFocusInput = notificationsA;
    a.setCameraState({725, -100, 1000}, true);
    check(a.cameraState().azimuthDeg == 5 && a.cameraState().elevationDeg == -85);
    check(a.cameraState().distanceM >= 1.2 && a.cameraState().distanceM < 5.9);
    check(notificationsA == beforeFocusInput && notificationsB == 0);
    const auto focused = a.cameraState();
    bool invalidFocusRejected = false;
    try {
        a.setCameraState({0, std::numeric_limits<double>::quiet_NaN(), 2});
    } catch (const std::invalid_argument&) {
        invalidFocusRejected = true;
    }
    check(invalidFocusRejected && a.cameraState() == focused);
    check(a.displayPartCommand("clear", "", {}));
    check(a.cameraState() == nearCamera);
    key(a, Qt::Key_Home);
    check(a.cameraState() == presets[0] && b.cameraState() == presets[0]);
    a.inspectionStateChanged = {};
    check(a.state.timeS == time && a.state.positionM == position && a.state.speedMps == speed);
    check(notificationsB == 0); // notify=false peer updates never feed back
    a.cameraChanged = {};
    b.cameraChanged = {};
    return 0;
}
