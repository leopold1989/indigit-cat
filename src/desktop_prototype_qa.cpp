#include "desktop_prototype.hpp"

#include <QApplication>
#include <QComboBox>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QTabBar>
#include <QTabWidget>
#include <QTest>
#include <QWidget>

#include <cmath>
#include <stdexcept>
#include <string>

namespace {
void require(bool condition, const QString& message) {
    if (!condition)
        throw std::runtime_error(message.toStdString());
}

void writeLine(QFile& log, const QString& line) {
    require(log.write(line.toUtf8()) == line.toUtf8().size(),
            QStringLiteral("action log write failed"));
    require(log.write("\n") == 1, QStringLiteral("action log newline failed"));
    require(log.flush(), QStringLiteral("action log flush failed"));
}

void grab(QWidget* widget, const QString& path, const QString& step) {
    require(widget && widget->isVisible(), step + QStringLiteral(" widget hidden"));
    require(widget->grab().save(path), step + QStringLiteral(" grab failed"));
}

QString textOf(QWidget* root, const char* name) {
    auto* label = root->findChild<QLabel*>(QString::fromLatin1(name));
    require(label, QStringLiteral("missing label ") + QString::fromLatin1(name));
    return label->text();
}
} // namespace

int runPrototypeDesktopQa(QWidget& mainWindow, const QString& directory,
                          const QString& definitionPath) {
    require(!QFileInfo::exists(directory),
            QStringLiteral("QA directory must be new"));
    require(QDir().mkpath(directory), QStringLiteral("QA directory create failed"));
    QFile log(directory + QStringLiteral("/actions.log"));
    require(log.open(QIODevice::WriteOnly | QIODevice::Truncate),
            QStringLiteral("action log open failed"));
    writeLine(log, QStringLiteral("scientific_acceptance=EXCLUDED"));
    writeLine(log, QStringLiteral(
                       "external_ax=cannot_complete; screencapture=denied; "
                       "driving real widgets with QTest after the desktop button"));

    mainWindow.show();
    mainWindow.raise();
    mainWindow.activateWindow();
    QTest::qWait(200);
    auto* open = mainWindow.findChild<QPushButton*>(
        QStringLiteral("openPrototypeDesign"));
    require(open && open->isVisible(), QStringLiteral("原型设计 button missing"));
    QTest::mouseClick(open, Qt::LeftButton);
    QTest::qWait(200);
    auto* prototypeWidget = mainWindow.findChild<QWidget*>(
        QStringLiteral("prototypeDesktopWindow"));
    auto* prototype =
        static_cast<vehicle::desktop::PrototypeDesktopWindow*>(prototypeWidget);
    require(prototype && prototype->isWindow() && prototype->isVisible(),
            QStringLiteral("prototype window did not open from the desktop button"));
    grab(prototype, directory + QStringLiteral("/01-opened.png"),
         QStringLiteral("opened"));
    writeLine(log, QStringLiteral("clicked=原型设计 window=prototypeDesktopWindow"));

    QString error;
    require(prototype->editor()->loadDefinition(definitionPath, &error), error);
    QTest::qWait(100);
    const auto loadedMass = textOf(prototype, "prototypeDerivedMass");
    const auto loadedCg = textOf(prototype, "prototypeDerivedCg");
    const auto loadedSummary = prototype->editor()->summary();
    const auto loadedHash = loadedSummary.configurationSha256;
    writeLine(log, QStringLiteral("loaded path=%1 mass=%2 cg=%3")
                       .arg(definitionPath, loadedMass, loadedCg));
    grab(prototype, directory + QStringLiteral("/02-loaded.png"),
         QStringLiteral("loaded"));

    auto* instance =
        prototype->findChild<QLineEdit*>(QStringLiteral("prototypeInstanceId"));
    auto* localY =
        prototype->findChild<QLineEdit*>(QStringLiteral("prototypeLocalCgY"));
    auto* apply =
        prototype->findChild<QPushButton*>(QStringLiteral("prototypeApplyLayout"));
    require(instance && localY && apply, QStringLiteral("layout controls missing"));
    instance->setText(QStringLiteral("battery"));
    localY->setText(QStringLiteral("0.08"));
    QTest::keyClick(localY, Qt::Key_Return);
    QTest::mouseClick(apply, Qt::LeftButton);
    QTest::qWait(50);
    const auto batteryDiagnostic = textOf(prototype, "prototypeEditorDiagnostic");
    require(batteryDiagnostic.contains(QStringLiteral("未找到")),
            batteryDiagnostic);
    require(prototype->editor()->summary().configurationSha256 == loadedHash,
            QStringLiteral("missing battery edit changed the definition"));
    writeLine(log, QStringLiteral("battery_edit=%1").arg(batteryDiagnostic));

    instance->setText(QStringLiteral("chassis"));
    localY->clear();
    QTest::keyClicks(localY, QStringLiteral("nan"));
    QTest::mouseClick(apply, Qt::LeftButton);
    QTest::qWait(50);
    const auto nanDiagnostic = textOf(prototype, "prototypeEditorDiagnostic");
    require(nanDiagnostic.contains(QStringLiteral("非法")) ||
                nanDiagnostic.contains(QStringLiteral("有限")),
            nanDiagnostic);
    require(prototype->editor()->summary().configurationSha256 == loadedHash,
            QStringLiteral("NaN edit changed the definition"));
    writeLine(log, QStringLiteral("nan_edit=%1").arg(nanDiagnostic));

    localY->clear();
    QTest::keyClicks(localY, QStringLiteral("0.08"));
    QTest::mouseClick(apply, Qt::LeftButton);
    QTest::qWait(100);
    const auto edited = prototype->editor()->summary();
    require(edited.configurationSha256 != loadedHash,
            QStringLiteral("chassis Y edit did not create a new definition"));
    require(edited.cgM[1] > loadedSummary.cgM[1],
            QStringLiteral("chassis Y edit did not move aggregate CG"));
    writeLine(log, QStringLiteral("chassis_y=0.08 mass=%1 cg=%2 hash_changed=true")
                       .arg(textOf(prototype, "prototypeDerivedMass"),
                            textOf(prototype, "prototypeDerivedCg")));
    grab(prototype, directory + QStringLiteral("/03-edited.png"),
         QStringLiteral("edited"));

    const auto saved = directory + QStringLiteral("/definition-edited.json");
    require(prototype->editor()->commitAsNewDefinition(saved, &error), error);
    require(QFileInfo(saved).isFile(), QStringLiteral("saved definition missing"));
    const auto savedHash = prototype->editor()->summary().configurationSha256;
    require(prototype->editor()->loadDefinition(saved, &error), error);
    require(prototype->editor()->summary().configurationSha256 == savedHash,
            QStringLiteral("reopened definition hash differs"));
    writeLine(log, QStringLiteral("saved=%1 reopened_hash_match=true").arg(saved));
    grab(prototype, directory + QStringLiteral("/04-reopened.png"),
         QStringLiteral("reopened"));

    auto* tabs =
        prototype->findChild<QTabWidget*>(QStringLiteral("prototypeDesktopTabs"));
    require(tabs, QStringLiteral("prototype tabs missing"));
    QTest::mouseClick(tabs->tabBar(), Qt::LeftButton, Qt::NoModifier,
                      tabs->tabBar()->tabRect(1).center());
    QTest::qWait(50);
    writeLine(log, QStringLiteral("comparison=%1")
                       .arg(textOf(prototype, "prototypeComparisonDiagnostic")));
    grab(prototype, directory + QStringLiteral("/05-comparison.png"),
         QStringLiteral("comparison"));

    QTest::mouseClick(tabs->tabBar(), Qt::LeftButton, Qt::NoModifier,
                      tabs->tabBar()->tabRect(2).center());
    QTest::qWait(50);
    auto* lesson =
        prototype->findChild<QComboBox*>(QStringLiteral("prototypeTeachingLesson"));
    auto* prediction = prototype->findChild<QLineEdit*>(
        QStringLiteral("prototypeTeachingPrediction"));
    auto* prepare = prototype->findChild<QPushButton*>(
        QStringLiteral("prototypeTeachingPrepare"));
    require(lesson && prediction && prepare,
            QStringLiteral("teaching controls missing"));
    lesson->setCurrentIndex(3);
    QTest::qWait(50);
    require(!prepare->isEnabled(),
            QStringLiteral("limited cooling lesson enabled prepare"));
    writeLine(log, QStringLiteral("cooling=%1")
                       .arg(textOf(prototype, "prototypeTeachingDetail")));
    lesson->setCurrentIndex(0);
    prediction->clear();
    QTest::keyClicks(prediction, QStringLiteral("wrong prediction retained"));
    require(prepare->isEnabled(), QStringLiteral("mass lesson prepare disabled"));
    QTest::mouseClick(prepare, Qt::LeftButton);
    QTest::qWait(100);
    const auto teachingText = textOf(prototype, "prototypeTeachingDiagnostic");
    writeLine(log, QStringLiteral("teaching=%1").arg(teachingText));
    int copied = 0;
    for (int start = 0; (start = teachingText.indexOf(QLatin1Char('/'), start)) >= 0;) {
        const auto end = teachingText.indexOf(QStringLiteral(".json"), start);
        if (end < 0)
            break;
        const auto token = teachingText.mid(start, end + 5 - start);
        start = end + 5;
        if (token.contains(QLatin1Char(' ')) || token.contains(QLatin1Char('|')))
            continue;
        const QFileInfo info(token);
        if (!info.isFile())
            continue;
        const auto destDir = directory + QStringLiteral("/teaching/") + info.dir().dirName();
        require(QDir().mkpath(destDir), QStringLiteral("teaching evidence directory failed"));
        const auto entries = QDir(info.dir().absolutePath()).entryInfoList(QDir::Files);
        for (const auto& entry : entries) {
            const auto dest = destDir + QLatin1Char('/') + entry.fileName();
            if (!QFileInfo::exists(dest))
                require(QFile::copy(entry.absoluteFilePath(), dest),
                        QStringLiteral("teaching copy failed"));
        }
        ++copied;
    }
    require(copied >= 2, QStringLiteral("teaching configs were not retained"));
    writeLine(log, QStringLiteral("teaching_configs_copied=%1").arg(copied));
    grab(prototype, directory + QStringLiteral("/06-teaching.png"),
         QStringLiteral("teaching"));
    writeLine(log, QStringLiteral("result=pass file_dialog=not_driven zoom=not_present_on_editor"));
    return 0;
}
