#include "card_panel_host.hpp"

#include <QCoreApplication>
#include <QTemporaryDir>
#include <QtTest/QTest>
#include <stdexcept>

// No GUI/harness substitutes: these tests cover only the pre-window CLI gate.
// Visible QML events and co-render evidence are exercised by vehicle_desktop.
class CardQaCliTests : public QObject {
    Q_OBJECT
  private slots:
    void normal() {
        const auto options = vehicle::desktop::cardQaOptions({"desktop", "--card-ui-qa-dir", "fresh-qa"}, true);
        QVERIFY(options.active());
        QCOMPARE(options.directory, "fresh-qa");
        QVERIFY(!options.explode && !options.failSource);
        const auto parts = vehicle::desktop::cardQaOptions({"desktop", "--explode-qa-dir", "fresh-parts"}, true);
        QVERIFY(parts.explode);
        const auto fallback = vehicle::desktop::cardQaOptions({"desktop", "--card-ui-qa-dir", "fresh-fallback", "--card-ui-fail-source"}, true);
        QVERIFY(fallback.failSource);
    }
    void malformed() {
        const QList<QStringList> invalid{
            {"--card-ui-qa-dir"}, {"--explode-qa-dir", ""}, {"--card-ui-qa-dir", "--card-ui-fail-source"}, {"--card-ui-qa-dir", "a", "--card-ui-qa-dir", "b"}, {"--card-ui-qa-dir", "a", "--explode-qa-dir", "b"}, {"--explode-qa-dir", "a", "--card-ui-fail-source"}, {"--card-ui-dynamic-config", "missing.json"}, {"--card-ui-qa-dir", "a", "--card-ui-dynamic-config", "missing.json"}};
        for (const auto& arguments : invalid)
            QVERIFY_EXCEPTION_THROWN(vehicle::desktop::cardQaOptions(arguments, true), std::invalid_argument);
        QTemporaryDir existing;
        QVERIFY(existing.isValid());
        QVERIFY_EXCEPTION_THROWN(vehicle::desktop::cardQaOptions({"--card-ui-qa-dir", existing.path()}, true), std::invalid_argument);
    }
    void testingOff() {
        for (const auto& flag : {"--card-ui-qa-dir", "--card-ui-fail-source", "--explode-qa-dir", "--card-ui-dynamic-config"})
            QVERIFY_EXCEPTION_THROWN(vehicle::desktop::cardQaOptions({flag, "unused"}, false), std::invalid_argument);
        QVERIFY(!vehicle::desktop::cardQaOptions({"desktop", "--shot", "old-qa"}, false).active());
    }
};

QTEST_GUILESS_MAIN(CardQaCliTests)
#include "card_ui_native_tests.moc"
