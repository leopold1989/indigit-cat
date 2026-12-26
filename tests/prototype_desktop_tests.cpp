#include "desktop_prototype.hpp"

#include "prototype_import.hpp"
#include "vehicle/common/io.hpp"

#include <QApplication>
#include <QComboBox>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QSlider>
#include <QTableWidget>
#include <QString>
#include <QTemporaryDir>

#include <charconv>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <numbers>
#include <stdexcept>
#include <string>
#include <string_view>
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
snapshot(std::uint64_t step, double timeS, double vxMps, double rollRad,
         double pitchRad, double driveWorkJ, double yawRad = 0.,
         double vyMps = 0., double xM = 123.) {
    app::PrototypeSnapshot::Data data;
    data.acceptedSteps = step;
    data.mechanical.timeS = timeS;
    // FullState DES-037: position and velocity are different coordinates.
    data.mechanical.y[0] = xM;
    data.mechanical.y[1] = -321.;
    data.mechanical.y[2] = yawRad;
    data.mechanical.y[14] = vxMps;
    data.mechanical.y[15] = vyMps;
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

std::string exact(double value) {
    char buffer[64];
    const auto result = std::to_chars(buffer, buffer + sizeof buffer,
                                      value == 0 ? 0 : value,
                                      std::chars_format::general, 17);
    require(result.ec == std::errc{}, "test number encoding failed");
    return {buffer, result.ptr};
}

std::string hex(std::string_view bytes) {
    static constexpr char digits[] = "0123456789abcdef";
    std::string result(2 * bytes.size(), '0');
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        const auto value = static_cast<unsigned char>(bytes[i]);
        result[2 * i] = digits[value >> 4];
        result[2 * i + 1] = digits[value & 15];
    }
    return result;
}

void writeJournal(const fs::path& path,
                  const std::vector<std::shared_ptr<const app::PrototypeSnapshot>>& rows,
                  bool corruptHash = false) {
    std::ofstream stream(path, std::ios::binary | std::ios::trunc);
    stream.exceptions(std::ios::failbit | std::ios::badbit);
    stream << "# schema=prototype-session-journal-1\n"
           << "# configuration_sha256=" << std::string(64, 'a') << "\n"
           << "accepted_step,time_s,snapshot_sha256,drive_work_j,aero_work_j,"
              "soc,temperature_k,state_hex\n";
    for (const auto& row : rows) {
        const auto work = row->workJ();
        stream << row->acceptedSteps() << ',' << exact(row->timeS()) << ','
               << (corruptHash ? std::string(64, '0') : row->sha256()) << ','
               << exact(work[0]) << ',' << exact(work[1]) << ','
               << (row->hasElectrical() ? exact(row->electrical().soc) : "")
               << ','
               << (row->hasThermal()
                       ? exact(row->thermal().temperatureK)
                       : "")
               << ',' << hex(row->canonicalBytes()) << '\n';
    }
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

// Read both the immutable row projection and the actual Qt table cell.
void requireComparisonSpeed(const desktop::PrototypeComparisonPanel& panel,
                            const std::string& candidate, double expected) {
    auto* table = panel.findChild<QTableWidget*>(
        QStringLiteral("prototypeComparisonTable"));
    require(table && table->rowCount() == static_cast<int>(panel.rows().size()),
            "comparison table is missing or does not reflect the rows");
    for (std::size_t i = 0; i < panel.rows().size(); ++i) {
        const auto& row = panel.rows()[i];
        if (row.candidateId != candidate)
            continue;
        require(std::abs(row.speedMps - expected) < 1e-10,
                "comparison row longitudinal speed mismatch for " + candidate +
                    ": expected " + std::to_string(expected) + ", got " +
                    std::to_string(row.speedMps));
        bool parsed = false;
        auto* cell = table->item(static_cast<int>(i), 4);
        require(cell != nullptr, "comparison speed cell is missing");
        const auto displayed = cell->text().toDouble(&parsed);
        require(parsed && std::abs(displayed - expected) < 1e-8,
                "comparison table longitudinal speed mismatch for " + candidate);
        return;
    }
    throw std::runtime_error("comparison candidate missing: " + candidate);
}

void comparisonAndStaleFrames() {
    desktop::PrototypeComparisonPanel comparison;
    auto first = snapshot(1, .001, 6.4, .01, -.02, 100, 0., -8., 123.);
    auto second = snapshot(1, .001, 3., -.01, .02, 90,
                           std::numbers::pi / 4., 4., -456.);
    std::vector<desktop::PrototypeComparisonPoint> series{
        {"candidate-a", "candidate A", 7, 3, first, std::nullopt},
        {"candidate-b", "candidate B", 8, 4, second, std::nullopt}};
    QString error;
    require(comparison.setSeries(std::move(series), &error),
            error.toStdString());
    comparison.setTimeCursor(.001);
    require(comparison.rows().size() == 2,
            "comparison did not retain both candidates at one cursor");
    requireComparisonSpeed(comparison, "candidate-a", 6.4);
    requireComparisonSpeed(comparison, "candidate-b", 7. / std::sqrt(2.));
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
    auto newer = snapshot(2, .002, 9.5, .02, -.03, 120,
                          std::numbers::pi / 2., -2.5, 789.);
    app::PrototypeWorkerSnapshot stale{expected, newer};
    stale.token.epoch = 2;
    require(!comparison.applyWorkerFrame(
                expected, stale, "candidate-a", "candidate A", stage, &error),
            "stale worker frame entered the comparison");
    require(comparison.staleFrames() == 1,
            "stale worker frame count missing");
    require(comparison.rows().size() == 2,
            "stale worker frame changed committed comparison rows");

    requireComparisonSpeed(comparison, "candidate-a", 6.4);
    app::PrototypeWorkerSnapshot accepted{expected, newer};
    require(comparison.applyWorkerFrame(
                expected, accepted, "candidate-a", "candidate A", std::move(stage),
                &error),
            error.toStdString());
    comparison.setTimeCursor(.002);
    requireComparisonSpeed(comparison, "candidate-a", -2.5);
    requireComparisonSpeed(comparison, "candidate-b", 7. / std::sqrt(2.));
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

    const auto realJournal = qEnvironmentVariable("VEHICLE_PROTOTYPE_JOURNAL");
    if (!realJournal.isEmpty()) {
        desktop::PrototypeComparisonPanel realPanel;
        require(realPanel.importJournal(realJournal, &error), error.toStdString());
        require(!realPanel.rows().empty(),
                "real prototype journal imported no candidate");
    }

    QTemporaryDir temporary;
    require(temporary.isValid(), "journal temporary directory unavailable");
    const auto journalPath =
        fs::path(temporary.path().toStdString()) / "imported.csv";
    const auto journalInitial = snapshot(0, 0., 0., 0., 0., 80.,
                                         0., 9., 98.);
    const auto journalLater = snapshot(1, .001, -4., .02, -.03, 120.,
                                       std::numbers::pi / 2., 6., 123.);
    writeJournal(journalPath, {journalInitial, journalLater});
    desktop::PrototypeComparisonPanel importedPanel;
    require(importedPanel.importJournal(
                QString::fromStdString(journalPath.string()), &error),
            error.toStdString());
    require(importedPanel.rows().size() == 1,
            "journal import did not add a candidate");
    requireComparisonSpeed(importedPanel, "imported", 0.);
    importedPanel.setTimeCursor(.001);
    requireComparisonSpeed(importedPanel, "imported", 6.);
    require(importedPanel.rows().front().snapshotSha256 ==
                journalLater->sha256(),
            "journal import did not preserve snapshot identity");
    require(importedPanel.diagnostic().contains(
                QStringLiteral("source=imported.csv")),
            "journal import source is not visible");
    const auto badJournalPath =
        fs::path(temporary.path().toStdString()) / "bad.csv";
    writeJournal(badJournalPath,
                 {snapshot(0, 0., 6.3, 0., 0., 80.)}, true);
    desktop::PrototypeComparisonPanel badPanel;
    require(!badPanel.importJournal(
                QString::fromStdString(badJournalPath.string()), &error),
            "tampered journal was accepted");
    require(badPanel.rows().empty(),
            "tampered journal left comparison rows behind");
    std::cout << "comparison=pass stale_dropped=1 journal_unchanged=true "
                 "snapshot_identity=pass cursor=pass partial_not_complete=true "
                 "journal_import=pass tamper_atomic_reject=pass "
                 "longitudinal_speed_live_worker_journal=pass "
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
