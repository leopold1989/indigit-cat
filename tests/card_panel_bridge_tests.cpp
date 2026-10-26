#include "card_panel_bridge.hpp"
#include "desktop_workbench.hpp"

#include <QCheckBox>
#include <QFile>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <QLabel>
#include <QSignalSpy>
#include <QSlider>
#include <QTest>
#include <QThread>
#include <limits>
#include <memory>
#include <thread>
#include <stdexcept>
#include <tuple>

using vehicle::RunStatus;
using vehicle::desktop::CardPanelBridge;

namespace {
// Real control paths, using the existing availability/draft helpers. This
// fixture tests forwarding and readback, not a replacement simulation engine.
struct Workbench {
    QWidget host;
    QWidget parameters{&host}, classic{&host};
    QPushButton start{"Apply and run", &host}, pause{"Pause", &host}, step{"Public step 0.02 s", &host}, reset{"Apply draft", &host};
    QDoubleSpinBox wind{&parameters}, crosswind{&parameters}, mass{&parameters}, throttle{&parameters}, brake{&parameters}, grade{&parameters};
    QComboBox density{&host}, tunnel{&host};
    QCheckBox airflow{&host}, smoke{&host}, structure{&host}, thermal{&host};
    QLabel result{&host};
    QSlider progress{Qt::Horizontal, &host};
    vehicle::desktop::DraftValues draft;
    double appliedMass = 1600;
    CardPanelBridge::Bindings bindings;
    std::unique_ptr<CardPanelBridge> bridge;

    Workbench() {
        wind.setRange(-30, 30);
        crosswind.setRange(-40, 40);
        mass.setRange(300, 5000);
        mass.setValue(1600);
        mass.setSingleStep(50);
        throttle.setRange(0, 1);
        throttle.setSingleStep(.05);
        brake.setRange(0, 1);
        grade.setRange(-30, 30);
        grade.setSuffix(" %");
        density.addItems({"Sparse", "Medium", "Dense"});
        tunnel.addItems({"Road", "Tunnel"});
        progress.setRange(0, 1000);
        classic.hide();
        draft.watch(&mass);
        draft.capture();
        QObject::connect(&start, &QPushButton::clicked, &host, [this] {
            if (parameters.isEnabled()) {
                appliedMass = mass.value();
                draft.capture();
            }
            result.setText("start");
        });
        QObject::connect(&pause, &QPushButton::clicked, &host, [this] { result.setText("pause"); });
        QObject::connect(&step, &QPushButton::clicked, &host, [this] { result.setText("step"); });
        QObject::connect(&reset, &QPushButton::clicked, &host, [this] {
            appliedMass = mass.value();
            draft.capture();
            result.setText("reset");
        });
        QObject::connect(&smoke, &QCheckBox::toggled, &host, [this](bool enabled) {
            if (enabled) {
                tunnel.setCurrentIndex(1);
                airflow.setChecked(true);
            }
        });
        QObject::connect(&tunnel, &QComboBox::currentIndexChanged, &host, [this](int index) {
            if (index == 0)
                smoke.setChecked(false);
        });
        QObject::connect(&airflow, &QCheckBox::toggled, &host, [this](bool enabled) {
            if (!enabled)
                smoke.setChecked(false);
        });
        bindings.host = &host;
        bindings.start = &start;
        bindings.pause = &pause;
        bindings.step = &step;
        bindings.reset = &reset;
        bindings.wind = &wind;
        bindings.crosswind = &crosswind;
        bindings.mass = &mass;
        bindings.throttle = &throttle;
        bindings.brake = &brake;
        bindings.grade = &grade;
        bindings.density = &density;
        bindings.tunnel = &tunnel;
        bindings.airflow = &airflow;
        bindings.smokeOnly = &smoke;
        bindings.structure = &structure;
        bindings.thermal = &thermal;
        bindings.partCommand = [this](const QString& action, const QString&, const QVariantMap& values) {
            if (action != "progress")
                return false; // The downstream host can reject an unavailable scene action.
            progress.setValue(qRound(values.value("value").toDouble() * 1000));
            return true;
        };
        bindings.showClassic = [this] { classic.show(); };
        bridge = std::make_unique<CardPanelBridge>(bindings);
        state(RunStatus::Ready, true, false);
    }

    void state(RunStatus status, bool stable, bool dynamic, bool pauseRequested = false) {
        const auto available = vehicle::desktop::actionAvailability(status, stable, dynamic, false);
        start.setEnabled(available.advance);
        pause.setEnabled(available.pause && !pauseRequested);
        step.setEnabled(available.advance);
        reset.setEnabled(available.reset);
        parameters.setEnabled(available.edit);
        if (pauseRequested)
            pause.setText("Waiting for worker acknowledgement");
        const QStringList kinds{"ready", "running", "paused", "completed", "failed"};
        bridge->pushTelemetry({{"stateKind", kinds.at(static_cast<int>(status))}, {"parametersEnabled", available.edit}, {"draftPending", draft.changedCount() != 0}, {"draftText", "Host draft status"}, {"diagnostic", status == RunStatus::Failed ? "Worker failure: last accepted state" : ""}});
    }
};
} // namespace

class CardPanelBridgeTests : public QObject {
    Q_OBJECT
  private slots:
    void frozenMetaObjectApiDrivesRealControls() {
        Workbench w;
        bool accepted = false;
        QVERIFY(QMetaObject::invokeMethod(w.bridge.get(), "number", Q_RETURN_ARG(bool, accepted), Q_ARG(QString, "mass"), Q_ARG(double, 2150.)));
        QVERIFY(accepted);
        QCOMPARE(w.mass.value(), 2150.);
        QVERIFY(QMetaObject::invokeMethod(w.bridge.get(), "command", Q_RETURN_ARG(bool, accepted), Q_ARG(QString, "apply")));
        QVERIFY(accepted);
        QCOMPARE(w.appliedMass, 2150.);
        QVERIFY(QMetaObject::invokeMethod(w.bridge.get(), "flag", Q_RETURN_ARG(bool, accepted), Q_ARG(QString, "smokeOnly"), Q_ARG(bool, true)));
        QVERIFY(accepted);
        QVERIFY(w.smoke.isChecked() && w.airflow.isChecked());
        const QVariantMap values{{"value", .5}};
        QVERIFY(QMetaObject::invokeMethod(w.bridge.get(), "partCommand", Q_RETURN_ARG(bool, accepted), Q_ARG(QString, "progress"), Q_ARG(QString, ""), Q_ARG(QVariantMap, values)));
        QVERIFY(accepted);
        QCOMPARE(w.progress.value(), 500);
        QVERIFY(QMetaObject::invokeMethod(w.bridge.get(), "showClassic"));
        QVERIFY(!w.classic.isHidden());
        QCOMPARE(w.bridge->property("ui").toMap(), w.bridge->ui());
        QCOMPARE(w.bridge->property("speedHistory").toList(), w.bridge->speedHistory());
    }

    void actionsFollowWidgets_data() {
        QTest::addColumn<int>("status");
        QTest::addColumn<bool>("stable");
        QTest::addColumn<bool>("dynamic");
        QTest::addColumn<QString>("action");
        for (int status = 0; status < 5; ++status)
            for (bool stable : {false, true})
                for (bool dynamic : {false, true})
                    for (const QString& action : {"start", "pause", "step", "reset", "apply"}) {
                        if (status == static_cast<int>(RunStatus::Running) && stable)
                            continue; // Real session stable() excludes Running.
                        const auto row = QString("%1-%2-%3-%4").arg(status).arg(stable).arg(dynamic).arg(action).toLatin1();
                        QTest::newRow(row.constData()) << status << stable << dynamic << action;
                    }
    }

    void actionsFollowWidgets() {
        QFETCH(int, status);
        QFETCH(bool, stable);
        QFETCH(bool, dynamic);
        QFETCH(QString, action);
        Workbench w;
        w.state(static_cast<RunStatus>(status), stable, dynamic);
        auto* button = action == "start" ? &w.start : action == "pause" ? &w.pause
                                                  : action == "step"    ? &w.step
                                                                        : &w.reset;
        const bool accepted = button->isEnabled() && (action != "apply" || (status == 0 && !dynamic && stable));
        QCOMPARE(w.bridge->command(action), accepted);
        QCOMPARE(w.result.text(), accepted ? action == "apply" ? QString("reset") : action : QString{});
        const QString key = action == "apply" ? "reset" : action;
        QCOMPARE(w.bridge->ui().value(key + "Enabled").toBool(), button->isEnabled());
        QCOMPARE(w.bridge->ui().value(key + "Text").toString(), button->text());
        if (!accepted)
            QVERIFY(!w.bridge->ui().value("diagnostic").toString().isEmpty());
    }

    void readyDraftAndPausedFrozenControls() {
        Workbench w;
        QVERIFY(w.bridge->number("mass", 1800));
        QCOMPARE(w.mass.value(), 1800.);
        QCOMPARE(w.appliedMass, 1600.);
        QCOMPARE(w.draft.changedCount(), 1);
        w.state(RunStatus::Ready, true, false);
        QVERIFY(w.bridge->ui().value("draftPending").toBool());
        QVERIFY(w.bridge->command("apply"));
        QCOMPARE(w.appliedMass, 1800.);
        QCOMPARE(w.draft.changedCount(), 0);
        w.state(RunStatus::Paused, true, false);
        QVERIFY(!w.bridge->number("mass", 1900));
        QVERIFY(w.bridge->command("start"));
        QCOMPARE(w.appliedMass, 1800.);
        QCOMPARE(w.mass.value(), 1800.);
        w.state(RunStatus::Running, false, false, true);
        QVERIFY(!w.bridge->command("pause"));
        QCOMPARE(w.bridge->ui().value("pauseText").toString(), w.pause.text());
        w.state(RunStatus::Ready, false, true); // dynamic reset pending
        QVERIFY(!w.bridge->command("reset"));
        QVERIFY(!w.bridge->number("grade", 10));
    }

    void numbersUseLiveDomainsAndUnits_data() {
        QTest::addColumn<QString>("action");
        QTest::addColumn<QString>("key");
        QTest::addColumn<double>("value");
        QTest::newRow("wind") << QString("wind") << QString("windMps") << -12.;
        QTest::newRow("crosswind") << QString("crosswind") << QString("crossWindMps") << 21.;
        QTest::newRow("mass") << QString("mass") << QString("massKg") << 2200.;
        QTest::newRow("throttle") << QString("throttle") << QString("throttle") << .75;
        QTest::newRow("brake") << QString("brake") << QString("brake") << .25;
        QTest::newRow("grade-percent") << QString("grade") << QString("gradePercent") << 12.;
    }

    void numbersUseLiveDomainsAndUnits() {
        QFETCH(QString, action);
        QFETCH(QString, key);
        QFETCH(double, value);
        Workbench w;
        QVERIFY(w.bridge->number(action, value));
        QCOMPARE(w.bridge->ui().value(key).toDouble(), value);
        const auto range = w.bridge->ui().value("numberRanges").toMap().value(action).toMap();
        QVERIFY(range.value("minimum").toDouble() <= value);
        QVERIFY(range.value("maximum").toDouble() >= value);
        w.grade.setRange(-15, 15);
        w.grade.setSingleStep(.5);
        QVERIFY(!w.bridge->number("grade", 16));
        QCOMPARE(w.bridge->ui().value("numberRanges").toMap().value("grade").toMap(),
                 (QVariantMap{{"minimum", -15.}, {"maximum", 15.}, {"step", .5}}));
    }

    void malformedInputNeverClampsOrMutates() {
        Workbench w;
        const double nan = std::numeric_limits<double>::quiet_NaN();
        const double inf = std::numeric_limits<double>::infinity();
        for (double value : {nan, inf, -inf, -31., 31.}) {
            QVERIFY(!w.bridge->number("wind", value));
            QCOMPARE(w.wind.value(), 0.);
        }
        QVERIFY(!w.bridge->number("unknown", 1));
        QVERIFY(!w.bridge->command("unknown"));
        QVERIFY(!w.bridge->flag("unknown", true));
        for (double value : {0., 4., 1.5, nan, inf}) {
            QVERIFY(!w.bridge->number("density", value));
            QCOMPARE(w.density.currentIndex(), 0);
        }
        for (int value : {1, 2, 3}) {
            QVERIFY(w.bridge->number("density", value));
            QCOMPARE(w.density.currentIndex(), value - 1);
            QCOMPARE(w.bridge->ui().value("density").toInt(), value);
        }
        w.wind.setEnabled(false);
        w.density.setEnabled(false);
        w.structure.setEnabled(false);
        QVERIFY(!w.bridge->number("wind", 1));
        QVERIFY(!w.bridge->number("density", 1));
        QVERIFY(!w.bridge->flag("structure", true));
        QVERIFY(!w.structure.isChecked());
        QVERIFY(!w.bridge->ui().value("numberEnabled").toMap().value("wind").toBool());
        QVERIFY(!w.bridge->ui().value("numberEnabled").toMap().value("density").toBool());
        QVERIFY(!w.bridge->ui().value("flagEnabled").toMap().value("structure").toBool());
        QCOMPARE(w.density.currentIndex(), 2);
        QCOMPARE(w.result.text(), QString{});
    }

    void displayFlagsKeepExistingCoupling() {
        Workbench w;
        QVERIFY(w.bridge->flag("smokeOnly", true));
        QVERIFY(w.smoke.isChecked());
        QVERIFY(w.airflow.isChecked());
        QCOMPARE(w.tunnel.currentIndex(), 1);
        QVERIFY(w.bridge->ui().value("windTunnel").toBool());
        QVERIFY(w.bridge->flag("tunnel", false));
        QCOMPARE(w.tunnel.currentIndex(), 0);
        QVERIFY(!w.smoke.isChecked());
        QVERIFY(w.bridge->flag("smokeOnly", true));
        QVERIFY(w.bridge->flag("airflow", false));
        QVERIFY(!w.smoke.isChecked());
        QVERIFY(w.bridge->flag("structure", true));
        QVERIFY(w.bridge->flag("thermal", true));
        QVERIFY(w.structure.isChecked() && w.thermal.isChecked());
        w.bindings.setTunnel = [&w](bool enabled) {
            w.tunnel.setCurrentIndex(enabled ? 1 : 0);
            if (enabled)
                w.airflow.setChecked(true);
        };
        CardPanelBridge coupled(w.bindings);
        QVERIFY(coupled.flag("tunnel", true));
        QVERIFY(w.airflow.isChecked());
        QCOMPARE(coupled.ui().value("windTunnel").toBool(), true);
    }

    void partPayloadAndHostRejections() {
        Workbench w;
        QVERIFY(w.bridge->partCommand("progress", "", {{"value", .375}}));
        QCOMPARE(w.progress.value(), 375);
        // A permissive downstream makes every invalid input observable if the
        // bridge accidentally forwards it, rather than masking validation bugs.
        auto permissiveBindings = w.bindings;
        permissiveBindings.partCommand = [&w](const QString& action, const QString&, const QVariantMap&) {
            w.result.setText(action);
            w.progress.setValue(999);
            return true;
        };
        CardPanelBridge boundary(permissiveBindings);
        const QList<std::tuple<QString, QString, QVariantMap>> invalid{
            {"unknown", "", {}}, {"select", "front-axle", {}}, {"select", "", {}}, {"progress", "body", {{"value", .1}}}, {"progress", "", {{"value", 1.1}}}, {"progress", "", {{"value", "0.5"}}}, {"progress", "", {{"value", std::numeric_limits<double>::infinity()}}}, {"vector", "engine", {{"x", 0.}, {"y", 0.}, {"z", 0.}}}, {"vector", "engine", {{"x", 2.}, {"y", 0.}, {"z", 0.}}}, {"vector", "engine", {{"x", .2}, {"y", 0.}, {"z", std::numeric_limits<double>::quiet_NaN()}}}, {"vector", "engine", {{"x", .2}, {"y", 0.}}}, {"axis", "engine", {{"axis", "bad"}}}, {"spin", "engine", {{"enabled", 1}}}, {"spinRate", "engine", {{"rateDegPerSec", 181.}}}, {"select", "engine", {{"instance", "FL"}}}, {"select", "wheels", {{"instance", "bad"}}}, {"reset", "", {{"unexpected", true}}}};
        for (const auto& [action, id, values] : invalid) {
            QVERIFY(!boundary.partCommand(action, id, values));
            QCOMPARE(w.progress.value(), 375);
            QVERIFY(w.result.text().isEmpty());
            QVERIFY(!boundary.ui().value("diagnostic").toString().isEmpty());
        }
        QVERIFY(!w.bridge->partCommand("select", "engine", {})); // valid input, actual host rejection
        QVERIFY(w.bridge->ui().value("diagnostic").toString().contains("host"));
        QCOMPARE(w.result.text(), QString{}); // display commands never click experimental reset
        w.bridge->showClassic();
        QVERIFY(!w.classic.isHidden());
    }

    void validPartPayloadsReachHostUnchanged() {
        Workbench w;
        auto bindings = w.bindings;
        bindings.partCommand = [&w](const QString& action, const QString& id, const QVariantMap& values) {
            w.result.setText(action + "/" + id + "/" + QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(values)).toJson(QJsonDocument::Compact)));
            return true;
        };
        CardPanelBridge bridge(bindings);
        const QList<std::tuple<QString, QString, QVariantMap>> valid{
            {"select", "wheels", {{"instance", "FR"}}}, {"select", "aeroTrim", {}}, {"beginVector", "body", {}}, {"vector", "body", {{"x", .2}, {"y", -.3}, {"z", .55}}}, {"cancelVector", "body", {}}, {"defaultVector", "body", {}}, {"spin", "engine", {{"enabled", true}}}, {"axis", "engine", {{"axis", "Z"}}}, {"spinRate", "engine", {{"rateDegPerSec", 180.}}}, {"clear", "", {}}, {"playExpand", "", {}}, {"pause", "", {}}, {"continue", "", {}}, {"playCollapse", "", {}}, {"progress", "", {{"value", 0.}}}, {"progress", "", {{"value", 1.}}}, {"reset", "", {}}};
        for (const auto& [action, id, values] : valid) {
            QVERIFY(bridge.partCommand(action, id, values));
            QCOMPARE(w.result.text(), action + "/" + id + "/" + QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(values)).toJson(QJsonDocument::Compact)));
        }
    }

    void unchangedRefreshDoesNotNotifyAndFailureDiagnosticSurvives() {
        Workbench w;
        w.state(RunStatus::Failed, true, false);
        QVERIFY(!w.bridge->command("start"));
        QVERIFY(w.bridge->ui().value("diagnostic").toString().contains("Worker failure"));
        QVERIFY(w.bridge->ui().value("diagnostic").toString().contains("Command unavailable"));
        QSignalSpy stateSignals(w.bridge.get(), &CardPanelBridge::stateChanged);
        QVERIFY(!w.bridge->command("start"));
        QCOMPARE(stateSignals.count(), 0);
        QVERIFY(w.bridge->flag("thermal", false));
        QCOMPARE(w.bridge->ui().value("diagnostic").toString(), QString("Worker failure: last accepted state"));
        stateSignals.clear();
        QVERIFY(w.bridge->flag("thermal", false));
        QCOMPARE(stateSignals.count(), 0);
        w.state(RunStatus::Ready, true, false);
        stateSignals.clear();
        QVERIFY(w.bridge->number("mass", 1600));
        QCOMPARE(stateSignals.count(), 0);
    }

    void telemetryReplacementAndBoundedTrend() {
        Workbench w;
        QSignalSpy stateSignals(w.bridge.get(), &CardPanelBridge::stateChanged);
        QVariantMap snapshot{{"stateKind", "paused"}, {"parametersEnabled", false}, {"speedKmh", 36.}, {"timeS", 1.}, {"distanceM", 10.}, {"massKg", 9999.}, {"startEnabled", false}, {"parts", QVariantList{QVariantMap{{"id", "body"}}}}, {"selectedPart", "body"}, {"timelinePlaying", false}, {"explodeProgress", .3}, {"statusText", "Accepted snapshot"}};
        w.bridge->pushTelemetry(snapshot);
        QCOMPARE(w.bridge->ui().value("massKg").toDouble(), w.mass.value());
        QCOMPARE(w.bridge->ui().value("startEnabled").toBool(), w.start.isEnabled());
        QCOMPARE(w.bridge->ui().value("selectedPart").toString(), QString("body"));
        QCOMPARE(w.bridge->speedHistory(), QVariantList{36.});
        stateSignals.clear();
        w.bridge->pushTelemetry(snapshot);
        QCOMPARE(stateSignals.count(), 0);
        for (int i = 2; i <= 130; ++i) {
            snapshot["timeS"] = double(i);
            snapshot["speedKmh"] = double(i);
            w.bridge->pushTelemetry(snapshot);
        }
        QCOMPARE(w.bridge->speedHistory().size(), 120);
        QCOMPARE(w.bridge->speedHistory().first().toDouble(), 11.);
        QCOMPARE(w.bridge->speedHistory().last().toDouble(), 130.);
        const auto history = w.bridge->speedHistory();
        snapshot["speedKmh"] = std::numeric_limits<double>::quiet_NaN();
        w.bridge->pushTelemetry(snapshot);
        QCOMPARE(w.bridge->speedHistory(), history);
        QCOMPARE(w.bridge->ui().value("speedKmh").toDouble(), 130.);
        w.bridge->pushTelemetry({{"timeS", 0.}, {"speedKmh", 0.}});
        QCOMPARE(w.bridge->speedHistory(), QVariantList{0.});
        QVERIFY(!w.bridge->ui().contains("parts")); // replacement, not stale merged telemetry
        QVERIFY(!w.bridge->ui().contains("distanceM"));
        w.bridge->pushTelemetry({{"statusText", "No accepted speed yet"}});
        QVERIFY(!w.bridge->ui().contains("speedKmh"));
    }

    void destroyedHostAndControlsInvalidateBindings() {
        Workbench w;
        auto host = std::make_unique<QWidget>();
        auto* button = new QPushButton("Start", host.get());
        auto* editor = new QDoubleSpinBox(host.get());
        editor->setRange(-30, 30);
        CardPanelBridge::Bindings bindings;
        bindings.host = host.get();
        bindings.start = button;
        bindings.wind = editor;
        bindings.showClassic = [&w] { w.classic.show(); };
        bindings.partCommand = [&w](const QString&, const QString&, const QVariantMap&) { w.progress.setValue(999); return true; };
        bindings.setTunnel = [&w](bool) { w.tunnel.setCurrentIndex(1); };
        CardPanelBridge bridge(bindings);
        bridge.pushTelemetry({{"parametersEnabled", true}, {"stateKind", "ready"}});
        delete editor;
        QVERIFY(!bridge.number("wind", 1));
        host.reset();
        QVERIFY(!bridge.ui().value("startEnabled").toBool());
        QVERIFY(!bridge.command("start"));
        QVERIFY(!bridge.flag("tunnel", true));
        QVERIFY(!bridge.partCommand("progress", "", {{"value", .2}}));
        bridge.showClassic();
        QVERIFY(w.classic.isHidden());
        QCOMPARE(w.progress.value(), 0);
        QCOMPARE(w.tunnel.currentIndex(), 0);
    }

    void reentrantHostDestructionDoesNotAccessDeletedBridge() {
        auto* host = new QWidget;
        auto* button = new QPushButton(host);
        CardPanelBridge::Bindings bindings;
        bindings.host = host;
        bindings.start = button;
        auto* bridge = new CardPanelBridge(bindings, host);
        QPointer<CardPanelBridge> alive(bridge);
        QObject::connect(button, &QPushButton::clicked, host, [host] { delete host; });
        QVERIFY(bridge->command("start"));
        QVERIFY(alive.isNull());
    }

    void workerThreadCannotMutateWidgets() {
        Workbench w;
        bool accepted = true;
        QTest::ignoreMessage(QtWarningMsg, "CardPanelBridge requires the GUI thread");
        std::thread worker([&] { accepted = w.bridge->number("wind", 10); });
        worker.join();
        QVERIFY(!accepted);
        QCOMPARE(w.wind.value(), 0.);
    }

    void workerThreadCannotConstructBridge() {
        Workbench w;
        QString failure;
        QTest::ignoreMessage(QtWarningMsg, "CardPanelBridge requires the GUI thread");
        std::thread worker([&] {
            try {
                CardPanelBridge bridge(w.bindings);
            } catch (const std::logic_error& error) {
                failure = QString::fromUtf8(error.what());
            }
        });
        worker.join();
        QVERIFY(failure.contains("constructed on the GUI thread"));
        QCOMPARE(w.wind.value(), 0.);
        QVERIFY(w.result.text().isEmpty());
    }

    void foreignThreadHostCannotBeBound() {
        QThread worker;
        QObject host;
        host.moveToThread(&worker);
        CardPanelBridge::Bindings bindings;
        bindings.host = &host;
        QVERIFY_EXCEPTION_THROWN(CardPanelBridge{bindings}, std::logic_error);
        // Return ownership on the host thread before destroying the fixture.
        worker.start();
        QVERIFY(QMetaObject::invokeMethod(&host, [&] { host.moveToThread(qApp->thread()); }, Qt::BlockingQueuedConnection));
        worker.quit();
        QVERIFY(worker.wait(3000));
    }

    void sceneSelectionAndRateAreReplacedWithoutCommands() {
        Workbench w;
        auto bindings = w.bindings;
        int calls = 0;
        bindings.partCommand = [&](const QString&, const QString&, const QVariantMap&) { ++calls; return true; };
        CardPanelBridge bridge(bindings);
        for (const QString& instance : {"", "FL", "FR", "RL", "RR"}) {
            const QVariantList parts{QVariantMap{{"canonicalPart", "wheels"}, {"instance", instance}, {"spinRateDegPerSec", 37.}}};
            bridge.pushTelemetry({{"parts", parts}, {"selectedPart", "wheels"}, {"selectedInstance", instance}});
            QCOMPARE(bridge.ui().value("parts").toList(), parts);
            QCOMPARE(bridge.ui().value("selectedInstance").toString(), instance);
            QCOMPARE(calls, 0);
        }
        bridge.pushTelemetry({{"parts", QVariantList{}}, {"selectedPart", ""}, {"selectedInstance", ""}});
        QVERIFY(bridge.ui().value("parts").toList().isEmpty());
        QCOMPARE(calls, 0);
    }

    void repeatedInterruptionsKeepHostAuthoritative() {
        Workbench w;
        for (int i = 0; i < 20; ++i) {
            w.state(RunStatus::Running, false, false);
            QVERIFY(w.bridge->command("pause"));
            w.state(RunStatus::Running, false, false, true);
            QVERIFY(!w.bridge->command("pause"));
            QVERIFY(!w.bridge->command("reset"));
            w.state(RunStatus::Paused, true, false);
            QVERIFY(w.bridge->command("start"));
            QVERIFY(!w.bridge->number("mass", 2000));
        }
        QCOMPARE(w.mass.value(), 1600.);
        QCOMPARE(w.appliedMass, 1600.);
    }

    void realWidgetReadbackArtifact() {
        const auto path = qEnvironmentVariable("CARD_BRIDGE_READBACK");
        if (path.isEmpty())
            QSKIP("Set CARD_BRIDGE_READBACK to an output file path to run the real-widget readback artifact scenario.");
        Workbench w;
        const auto before = w.bridge->ui();
        QVERIFY(w.bridge->number("mass", 2050));
        QVERIFY(w.bridge->number("grade", 12));
        QVERIFY(w.bridge->flag("smokeOnly", true));
        QVERIFY(w.bridge->command("apply"));
        w.bridge->pushTelemetry({{"stateKind", "ready"}, {"parametersEnabled", true}, {"speedKmh", 42.}, {"timeS", 2.}, {"distanceM", 15.}});
        QVERIFY(w.bridge->partCommand("progress", "", {{"value", .375}}));
        const auto after = w.bridge->ui();
        QCOMPARE(w.appliedMass, 2050.);
        QCOMPARE(w.grade.value(), 12.);
        QCOMPARE(w.progress.value(), 375);
        QJsonObject artifact{{"scenario", "Real Widgets: edit draft, apply reset button, coupled smoke, accepted refresh, display slider"},
                             {"qtVersion", qVersion()},
                             {"before", QJsonObject::fromVariantMap(before)},
                             {"after", QJsonObject::fromVariantMap(after)},
                             {"appliedMassKg", w.appliedMass},
                             {"buttonResult", w.result.text()},
                             {"gradePercent", w.grade.value()},
                             {"tunnelIndex", w.tunnel.currentIndex()},
                             {"airflowChecked", w.airflow.isChecked()},
                             {"smokeChecked", w.smoke.isChecked()},
                             {"displaySliderValue", w.progress.value()},
                             {"history", QJsonArray::fromVariantList(w.bridge->speedHistory())}};
        QFile file(path);
        QVERIFY2(file.open(QIODevice::WriteOnly | QIODevice::Truncate), qPrintable(file.errorString()));
        const auto bytes = QJsonDocument(artifact).toJson();
        QCOMPARE(file.write(bytes), bytes.size());
    }
};

QTEST_MAIN(CardPanelBridgeTests)
#include "card_panel_bridge_tests.moc"
