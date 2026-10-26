#include "card_panel_bridge.hpp"
#include "vehicle/display_parts.hpp"
#include <QApplication>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickWidget>
#include <QQuickWindow>
#include <QTest>
#include <QTimer>
#include <QVBoxLayout>
#include <memory>
#include <limits>

using vehicle::desktop::CardPanelBridge;
namespace {
QString text(std::string_view s) { return QString::fromUtf8(s.data(), qsizetype(s.size())); }
QVariantList vector(vehicle::display::PartVector v) { return {v[0], v[1], v[2]}; }
QQuickItem* find(QQuickItem* root, const QString& name) {
    if (!root || root->objectName() == name) return root;
    for (auto* child : root->childItems()) if (auto* found = find(child, name)) return found;
    return nullptr;
}
struct Fixture {
    QWidget host;
    QQuickWidget view{&host};
    vehicle::display::DisplayParts model;
    CardPanelBridge::Bindings bindings;
    std::unique_ptr<CardPanelBridge> bridge;
    QStringList warnings;
    QStringList actions;
    Fixture() {
        for (const auto id : vehicle::display::DisplayParts::canonicalIds)
            model.configure(id, model.part(id)->pivot, true);
        model.configure("interior", model.part("interior")->pivot, false, "cabin");
        bindings.host = &host;
        bindings.partCommand = [this](const QString& action, const QString& id, const QVariantMap& v) {
            actions << action + "/" + id + "/" + v.value("instance").toString();
            const auto part = id.toStdString(), instance = v.value("instance").toString().toStdString();
            bool ok = true;
            if (action == "select") ok = model.select(part, instance);
            else if (action == "clear") model.clear();
            else if (action == "playExpand") model.playExpand();
            else if (action == "playCollapse") model.playCollapse();
            else if (action == "pause") model.pause();
            else if (action == "continue") model.continuePlayback();
            else if (action == "reset") model.reset();
            else if (action == "progress") ok = model.setProgress(v.value("value").toDouble());
            else if (action == "beginVector") ok = model.beginVector(part, instance);
            else if (action == "vector") ok = model.setVector(part, {v.value("x").toDouble(),v.value("y").toDouble(),v.value("z").toDouble()}, instance);
            else if (action == "cancelVector") ok = model.cancelVector(part, instance);
            else if (action == "defaultVector") ok = model.defaultVector(part, instance);
            else if (action == "spin") ok = model.setSpin(part, v.value("enabled").toBool(), instance);
            else if (action == "axis") ok = model.setAxis(part, QString("XYZ").indexOf(v.value("axis").toString()), instance);
            else if (action == "spinRate") ok = model.setSpinRate(part, v.value("rateDegPerSec").toDouble(), instance);
            else ok = false;
            publish();
            return ok;
        };
        bridge = std::make_unique<CardPanelBridge>(bindings);
        publish();
        view.setResizeMode(QQuickWidget::SizeRootObjectToView);
        view.rootContext()->setContextProperty("cardBridge", bridge.get());
        QObject::connect(view.engine(), &QQmlEngine::warnings, &host, [this](const QList<QQmlError>& list) {
            for (const auto& error : list) warnings << error.toString();
        });
        const auto directory = qEnvironmentVariable("Q3_QML_DIR", QStringLiteral(Q3_REPO "/qml"));
        view.setSource(QUrl::fromLocalFile(directory + "/CardPanel.qml"));
        auto* layout = new QVBoxLayout(&host);
        layout->setContentsMargins(0,0,0,0);
        layout->addWidget(&view);
        host.setWindowTitle("Q3 native Qt component harness - not MainWindow");
        host.resize(380,720);
        host.show();
        if (view.rootObject()) {
            view.rootObject()->setProperty("motionEnabled", false);
            for (const auto& name : {"runCard","setupCard","tunnelCard","telemetryCard"})
                item(name)->setProperty("expanded", false);
        }
        QTest::qWait(50);
    }
    ~Fixture() { view.setSource(QUrl()); }
    QQuickItem* item(const QString& name) { return find(view.rootObject(), name); }
    QVariantMap snapshot() {
        QVariantList parts;
        for (const auto& p : model.entries())
            parts << QVariantMap{{"canonicalPart",text(p.canonicalPart)},{"instance",text(p.instance)},{"displayName",text(p.displayName)},
                                {"separable",p.separable},{"mergedInto",text(p.mergedInto)},{"offsetM",vector(p.offsetM)},
                                {"pivot",vector(p.pivot)},{"spinEnabled",p.spinEnabled},{"spinAxis",p.spinAxis},
                                {"spinAngleRad",p.spinAngleRad},{"spinRateDegPerSec",p.spinRateDegPerSec}};
        return {{"parts",parts},{"selectedPart",text(model.selectedPart())},{"selectedInstance",text(model.selectedInstance())},
                {"timelinePlaying",model.timelinePlaying()},{"explodeProgress",model.explodeProgress()},{"diagnostic",text(model.diagnostic())}};
    }
    void publish() { bridge->pushTelemetry(snapshot()); }
    bool click(const QString& name) {
        auto* target = item(name);
        if (!target || !target->isEnabled() || !target->isVisible()) return false;
        auto* scroll = item("cardScroll");
        auto point = target->mapToItem(view.rootObject(), QPointF(target->width()/2,target->height()/2));
        const double offset = point.y() - view.height()/2.;
        scroll->setProperty("contentY", std::clamp(scroll->property("contentY").toDouble()+offset, 0., std::max(0.,scroll->property("contentHeight").toDouble()-scroll->height())));
        QTest::qWait(10);
        point = target->mapToItem(view.rootObject(), QPointF(target->width()/2,target->height()/2));
        QTest::mouseClick(&view,Qt::LeftButton,Qt::NoModifier,point.toPoint());
        QTest::qWait(30);
        return true;
    }
};
}
class ComponentTests : public QObject {
    Q_OBJECT
private slots:
    void rateApplyWithoutSliderUsesModelReadback() {
        Fixture f;
        QCOMPARE(f.view.status(),QQuickWidget::Ready);
        QVERIFY(f.click("partSelect_engine"));
        QVERIFY(f.click("partSpinRateApply"));
        QCOMPARE(f.model.part("engine")->spinRateDegPerSec,15.);
        QVERIFY(f.model.setSpinRate("engine",47.)); f.publish();
        const auto commands = f.actions.size();
        f.publish();
        QCOMPARE(f.actions.size(),commands); // Readback cannot emit a user command.
        QVERIFY(f.click("partSpinRateApply"));
        QCOMPARE(f.model.part("engine")->spinRateDegPerSec,47.);
        QVERIFY2(f.warnings.isEmpty(),qPrintable(f.warnings.join('\n')));
    }
    void externalSelectionReplacesOldWheelTarget() {
        Fixture f;
        QVERIFY(f.click("partSelect_wheels_FL"));
        for (const auto instance : {"FR","RL","RR",""}) {
            QVERIFY(f.model.select("wheels",instance)); f.publish();
            QVERIFY(f.click("partSpin"));
            QCOMPARE(f.actions.last(),QString("spin/wheels/")+instance);
            QVERIFY(f.model.part("wheels",instance)->spinEnabled);
        }
        QVERIFY(f.model.select("engine")); f.publish();
        QVERIFY(f.click("partAxisZ"));
        QCOMPARE(f.model.part("engine")->spinAxis,2);
        QVERIFY2(f.warnings.isEmpty(),qPrintable(f.warnings.join('\n')));
    }
    void visibleTimelineAndManualProgress() {
        Fixture f;
        QVERIFY(f.click("partExpand")); QVERIFY(f.model.timelinePlaying());
        QVERIFY(f.model.advance(.25)); f.publish();
        QVERIFY(f.click("partPause")); QVERIFY(!f.model.timelinePlaying());
        QVERIFY(f.click("partContinue")); QVERIFY(f.model.timelinePlaying());
        QVERIFY(f.click("partCollapse"));
        QVERIFY(f.click("partProgressEditor"));
        QTest::keyClick(&f.view,Qt::Key_A,Qt::ControlModifier);
        QTest::keyClicks(&f.view,"37"); QTest::keyClick(&f.view,Qt::Key_Return);
        QCOMPARE(f.model.explodeProgress(),.37);
        QVERIFY(!f.model.timelinePlaying());
        QVERIFY(f.click("partReset")); QCOMPARE(f.model.explodeProgress(),0.);
        QVERIFY(f.model.selectedPart().empty());
    }
    void visibleVectorApplyCancelDefaultAndMerged() {
        Fixture f;
        QVERIFY(f.click("partSelect_engine"));
        QVERIFY(f.click("partVectorBegin"));
        for (const auto axis : {"X","Y","Z"}) {
            QVERIFY(f.click(QString("partVector")+axis+"Editor"));
            QTest::keyClick(&f.view,Qt::Key_A,Qt::ControlModifier);
            QTest::keyClicks(&f.view,"0.2"); QTest::keyClick(&f.view,Qt::Key_Return);
            qInfo() << axis << f.item(QString("partVector")+axis+"Editor")->property("text") << f.item(QString("partVector")+axis+"Editor")->hasActiveFocus() << f.item(QString("partVector")+axis)->property("inputError");
            QCOMPARE(f.item("partCard")->property((QString("vector")+axis).toLatin1().constData()).toDouble(),.2);
        }
        QVERIFY(f.click("partVectorCancel"));
        QCOMPARE(f.model.part("engine")->offsetM,f.model.part("engine")->defaultOffsetM);
        QVERIFY(f.click("partVectorBegin"));
        for (const auto axis : {"X","Y","Z"}) {
            QVERIFY(f.click(QString("partVector")+axis+"Editor"));
            QTest::keyClick(&f.view,Qt::Key_A,Qt::ControlModifier);
            QTest::keyClicks(&f.view,"0.2"); QTest::keyClick(&f.view,Qt::Key_Return);
        }
        QVERIFY(f.click("partVectorApply"));
        for (const auto value : f.model.part("engine")->offsetM) QCOMPARE(value,.2);
        QVERIFY(f.click("partVectorDefault"));
        QCOMPARE(f.model.part("engine")->offsetM,f.model.part("engine")->defaultOffsetM);
        QVERIFY(f.click("partSelect_interior"));
        QVERIFY(!f.item("partVectorBegin")->isEnabled());
        QVERIFY(f.item("partSelect_interior")->property("text").toString().contains(QString::fromUtf8("并入")));
        QVERIFY(f.click("partClear")); QVERIFY(f.model.selectedPart().empty());
        QVERIFY(!f.item("partSpin")->isEnabled());
        QVERIFY2(f.warnings.isEmpty(),qPrintable(f.warnings.join('\n')));
    }
    void hostRefreshDoesNotReplacePendingRateEdit() {
        Fixture f;
        QVERIFY(f.click("partSelect_engine"));
        QVERIFY(f.click("partSpinRateEditor"));
        QTest::keyClick(&f.view,Qt::Key_A,Qt::ControlModifier); QTest::keyClicks(&f.view,"63");
        QTest::keyClick(&f.view,Qt::Key_Return);
        f.publish();
        QVERIFY(f.click("partSpinRateApply"));
        QCOMPARE(f.model.part("engine")->spinRateDegPerSec,63.);
    }
    void missingPartOrRateCannotSendZero() {
        Fixture f;
        QVERIFY(f.click("partSelect_engine"));
        for (const QVariant& rate : {QVariant{},QVariant(-1.),QVariant(181.),QVariant("15"),QVariant(std::numeric_limits<double>::infinity())}) {
            auto state = f.snapshot();
            auto parts = state["parts"].toList();
            auto engine = parts[3].toMap();
            engine["spinRateDegPerSec"] = rate;
            parts[3] = engine; state["parts"] = parts;
            f.bridge->pushTelemetry(state);
            const auto before = f.actions.size();
            QVERIFY(!f.item("partSpinRateApply")->isEnabled());
            QVERIFY(!f.click("partSpinRateApply"));
            QCOMPARE(f.actions.size(),before);
            QCOMPARE(f.model.part("engine")->spinRateDegPerSec,15.);
        }
        f.bridge->pushTelemetry({{"parts",QVariantList{}},{"selectedPart","engine"},{"selectedInstance",""}});
        QVERIFY(!f.item("partVectorBegin")->isEnabled());
        QVERIFY(!f.item("partSpinRateApply")->isEnabled());
        QVERIFY(!f.item("partExpand")->isEnabled());
        auto missingInstance = f.snapshot();
        missingInstance["selectedPart"] = "wheels";
        missingInstance.remove("selectedInstance");
        f.bridge->pushTelemetry(missingInstance);
        QVERIFY(!f.item("partSpinRateApply")->isEnabled());
        f.publish();
        QVERIFY(f.item("partSpinRateApply")->isEnabled());
        QVERIFY2(f.warnings.isEmpty(),qPrintable(f.warnings.join('\n')));
    }
    void tabBacktabAndEditorKeysStayInQuick() {
        Fixture f;
        QVERIFY(f.click("partSelect_engine"));
        QVERIFY(f.click("partSpinRateEditor"));
        auto* editor = f.item("partSpinRateEditor");
        QVERIFY(editor->hasActiveFocus());
        const auto before = f.actions.size();
        QTest::keyClick(&f.view,Qt::Key_Home);
        QTest::keyClick(&f.view,Qt::Key_R);
        QCOMPARE(f.actions.size(),before);
        QCOMPARE(f.model.selectedPart(),std::string_view("engine"));
        QTest::keyClick(&f.view,Qt::Key_Tab);
        QVERIFY(!editor->hasActiveFocus());
        QVERIFY(f.view.quickWindow()->activeFocusItem());
        QTest::keyClick(&f.view,Qt::Key_Backtab,Qt::ShiftModifier);
        QVERIFY(editor->hasActiveFocus());
        QVERIFY2(f.warnings.isEmpty(),qPrintable(f.warnings.join('\n')));
    }
    void longDiagnosticWrapsAndRawGeometryLabelRemainsReadable() {
        Fixture f;
        f.item("runCard")->setProperty("expanded",true);
        const auto diagnostic = QString::fromUtf8("诊断：输入缺失，请检查部件读回。") + QString(420,'X') + QString::fromUtf8("。原始几何距离与拆解间距不同。");
        auto state = f.snapshot(); state["diagnostic"] = diagnostic;
        f.bridge->pushTelemetry(state);
        QTest::qWait(40);
        auto* label = f.item("runDiagnostic");
        QCOMPARE(label->property("text").toString(),diagnostic);
        QVERIFY(label->height()>60);
        QVERIFY(label->property("contentWidth").toDouble()<=label->width()+1);
        QVERIFY(f.click("runDiagnostic"));
        QVERIFY(label->hasActiveFocus());
        QVERIFY(f.model.select("engine")); f.publish();
        QVERIFY(f.item("partSelectionStatus")->property("text").toString().contains(QString::fromUtf8("原始几何距离")));
        QVERIFY2(f.warnings.isEmpty(),qPrintable(f.warnings.join('\n')));
    }
};
int main(int argc,char** argv) {
    QQuickWindow::setGraphicsApi(QSGRendererInterface::OpenGL);
    QApplication app(argc,argv);
    if (app.arguments().contains("--manual")) {
        Fixture fixture;
        fixture.model.select("engine"); fixture.publish();
        fixture.click("partSpinRateEditor");
        QTimer::singleShot(90000,&app,&QApplication::quit);
        return app.exec();
    }
    ComponentTests tests;
    return QTest::qExec(&tests,argc,argv);
}
#include "component_tests.moc"
