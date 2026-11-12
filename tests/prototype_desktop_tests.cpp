#include "desktop_prototype.hpp"

#include "prototype_import.hpp"
#include "vehicle/common/io.hpp"

#include <QApplication>
#include <QComboBox>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QSlider>
#include <QString>
#include <QTemporaryDir>

#include <cmath>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
namespace app = vehicle::app;
namespace component_suspension = vehicle::component_suspension;
namespace desktop = vehicle::desktop;
namespace fs = std::filesystem;
namespace p = vehicle::prototype;

void require(bool condition, const std::string& message) {
    if (!condition)
        throw std::runtime_error(message);
}

QString fixture(const char* name) {
    return QString::fromUtf8(VEHICLE_PROTOTYPE_DATA) + QStringLiteral("/") +
           QString::fromUtf8(name);
}

fs::path fixturePath(const char* name) {
    return fs::path(VEHICLE_PROTOTYPE_DATA) / name;
}

std::shared_ptr<const app::PrototypeSnapshot>
snapshot(std::uint64_t step, double timeS, double speedMps, double rollRad,
         double pitchRad, double driveWorkJ) {
    app::PrototypeSnapshot::Data data;
    data.acceptedSteps = step;
    data.mechanical.timeS = timeS;
    data.mechanical.y[0] = speedMps;
    data.mechanical.y[4] = rollRad;
    data.mechanical.y[5] = pitchRad;
    data.mechanical.y[28] = driveWorkJ;
    data.hasElectrical = true;
    data.electrical.timeS = timeS;
    data.electrical.soc = .62 - .01 * static_cast<double>(step);
    data.hasThermal = true;
    data.thermal.timeS = timeS;
    data.thermal.temperatureK = 301. + static_cast<double>(step);
    return std::make_shared<const app::PrototypeSnapshot>(std::move(data));
}

void componentLayoutEditing() {
    QTemporaryDir temporary;
    require(temporary.isValid(), "temporary directory unavailable");
    desktop::PrototypeEditorPanel editor;
    QString error;
    require(editor.loadDefinition(fixture("definition-ice.json"), &error),
            error.toStdString());
    const auto original = editor.summary();
    require(original.totalMassKg > 0, "derived mass missing after load");

    require(!editor.setDerivedMass(QStringLiteral("totalMassKg"),
                                   QStringLiteral("1"), &error),
            "derived mass edit was accepted");
    require(error.contains(QStringLiteral("只读")),
            "derived mass rejection was not explicit");
    require(!editor.setComponentLocalCgY(QStringLiteral("chassis"),
                                         QStringLiteral("nan"), &error),
            "NaN layout edit was accepted");
    require(editor.summary().configurationSha256 ==
                original.configurationSha256,
            "invalid paste changed the definition or replaced it with zero");

    require(editor.setComponentLocalCgY(QStringLiteral("chassis"),
                                        QStringLiteral("0.08"), &error),
            error.toStdString());
    const auto edited = editor.summary();
    require(std::abs(edited.totalMassKg - original.totalMassKg) < 1e-12,
            "layout edit changed derived mass");
    require(edited.cgM[1] > original.cgM[1],
            "layout edit did not update aggregate CG");
    require(edited.configurationSha256 != original.configurationSha256,
            "layout edit did not create a new definition identity");

    const auto output =
        fs::path(temporary.path().toStdString()) / "definition-new.json";
    editor.setSolverRunning(true);
    require(!editor.commitAsNewDefinition(
                QString::fromStdString(output.string()), &error),
            "running solver accepted definition commit");
    require(!fs::exists(output),
            "running solver rejection still published a definition");
    editor.setSolverRunning(false);
    require(editor.commitAsNewDefinition(
                QString::fromStdString(output.string()), &error),
            error.toStdString());
    require(fs::is_regular_file(output),
            "new component definition was not published");
    const auto reloaded = vehicle::prototype_io::readDefinition(
        fixturePath("definition-ice.json"));
    require(reloaded.configurationSha256() == original.configurationSha256,
            "editing mutated the loaded baseline definition");
    std::cout << "component_layout=pass mass_unchanged=true cg_changed=true "
                 "nan_rejected=true running_commit_rejected=true "
                 "new_definition=pass\n";
}

void comparisonAndStaleFrames() {
    desktop::PrototypeComparisonPanel comparison;
    auto first = snapshot(1, .001, 6.4, .01, -.02, 100);
    auto second = snapshot(1, .001, 6.2, -.01, .02, 90);
    std::vector<desktop::PrototypeComparisonPoint> series{
        {"candidate-a", "candidate A", 7, 3, first, std::nullopt},
        {"candidate-b", "candidate B", 8, 4, second, std::nullopt}};
    QString error;
    require(comparison.setSeries(std::move(series), &error),
            error.toStdString());
    comparison.setTimeCursor(.001);
    require(comparison.rows().size() == 2,
            "comparison did not retain both candidates at one cursor");
    require(comparison.rows()[0].snapshotSha256 == first->sha256() ||
                comparison.rows()[1].snapshotSha256 == first->sha256(),
            "comparison row lost the input snapshot identity");
    require(comparison.rows()[0].snapshotSha256 == second->sha256() ||
                comparison.rows()[1].snapshotSha256 == second->sha256(),
            "comparison row fabricated a snapshot identity");

    component_suspension::FullStage stage;
    for (std::size_t i = 0; i < 4; ++i)
        stage.normalLoadN[i] = 1000. + 10. * static_cast<double>(i);
    app::PrototypeStepToken expected{7, 3, 2, first->sha256(), .002};
    auto newer = snapshot(2, .002, 6.5, .02, -.03, 120);
    app::PrototypeWorkerSnapshot stale{expected, newer};
    stale.token.epoch = 2;
    require(!comparison.applyWorkerFrame(
                expected, stale, "candidate-a", "candidate A", stage, &error),
            "stale worker frame entered the comparison");
    require(comparison.staleFrames() == 1,
            "stale worker frame count missing");
    require(comparison.rows().size() == 2,
            "stale worker frame changed committed comparison rows");

    app::PrototypeWorkerSnapshot accepted{expected, newer};
    require(comparison.applyWorkerFrame(
                expected, accepted, "candidate-a", "candidate A", std::move(stage),
                &error),
            error.toStdString());
    comparison.setTimeCursor(.002);
    bool foundAccepted = false;
    for (const auto& row : comparison.rows()) {
        require(std::isfinite(row.timeS) && std::isfinite(row.rollRad) &&
                    std::isfinite(row.pitchRad),
                "comparison emitted a non-finite display value");
        if (row.candidateId == "candidate-a" &&
            row.snapshotSha256 == newer->sha256())
            foundAccepted = true;
    }
    require(foundAccepted,
            "accepted candidate frame did not select its snapshot");
    auto* slider = comparison.findChild<QSlider*>(
        QStringLiteral("prototypeComparisonCursorSlider"));
    auto* cursor = comparison.findChild<QLineEdit*>(
        QStringLiteral("prototypeComparisonCursor"));
    require(slider && cursor, "comparison time cursor controls are missing");
    slider->setValue(slider->maximum());
    require(comparison.timeCursor() > .001,
            "time cursor slider did not move the committed snapshot selection");
    require(!comparison.setStudyDisposition(QStringLiteral("complete"), 1, 1,
                                            &error),
            "unfinished study was marked complete");
    require(comparison.setStudyDisposition(QStringLiteral("cancelled"), 1, 1,
                                           &error),
            error.toStdString());
    require(comparison.diagnostic().contains(QStringLiteral("cancelled")) &&
                comparison.diagnostic().contains(QStringLiteral("不伪装完整")) &&
                comparison.rows().size() == 2,
            "cancelled study hid completed comparison rows or claimed completeness");
    std::cout << "comparison=pass stale_dropped=1 journal_unchanged=true "
                 "snapshot_identity=pass cursor=pass partial_not_complete=true "
                 "scientific_acceptance=EXCLUDED\n";
}

void teachingFlow() {
    desktop::PrototypeTeachingPanel panel;
    auto* picker = panel.findChild<QComboBox*>(
        QStringLiteral("prototypeTeachingLesson"));
    auto* prepare = panel.findChild<QPushButton*>(
        QStringLiteral("prototypeTeachingPrepare"));
    auto* detail = panel.findChild<QLabel*>(
        QStringLiteral("prototypeTeachingDetail"));
    require(picker && prepare && detail,
            "teaching panel controls are missing");
    require(picker->count() == 4, "teaching lesson catalog is incomplete");
    picker->setCurrentIndex(3);
    require(!prepare->isEnabled(),
            "limited cooling lesson can run without figures");
    require(detail->text().contains(QStringLiteral("missing")),
            "cooling limitation is not visible");
    std::cout << "teaching_flow=pass limited_curve=false assumptions=assumed "
                 "scientific_acceptance=EXCLUDED\n";
}
} // namespace

int main(int argc, char** argv) {
    QApplication application(argc, argv);
    try {
        require(application.arguments().size() == 2, "selector required");
        const auto selector = application.arguments().at(1);
        if (selector == QStringLiteral("component_layout"))
            componentLayoutEditing();
        else if (selector == QStringLiteral("snapshot_compare"))
            comparisonAndStaleFrames();
        else if (selector == QStringLiteral("teaching_flow"))
            teachingFlow();
        else
            throw std::runtime_error("unknown selector");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
