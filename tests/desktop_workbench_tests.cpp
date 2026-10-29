#include "desktop_theme.hpp"
#include "desktop_workbench.hpp"

#include <QApplication>
#include <QDoubleSpinBox>
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>

static void require(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}

int main(int argc, char** argv) {
    QApplication app(argc, argv);
    app.setStyle("Fusion");
    app.setStyleSheet(vehicle::desktop::theme());
    try {
        const auto luminance = [](const QColor& color) {
            const auto linear = [](double value) {
                return value <= 0.04045 ? value / 12.92 : std::pow((value + 0.055) / 1.055, 2.4);
            };
            return 0.2126 * linear(color.redF()) + 0.7152 * linear(color.greenF()) + 0.0722 * linear(color.blueF());
        };
        const auto contrast = [&luminance](const QColor& first, const QColor& second) {
            const double a = luminance(first), b = luminance(second);
            return (std::max(a, b) + 0.05) / (std::min(a, b) + 0.05);
        };
        using namespace vehicle::desktop::tokens;
        require(contrast(inputBorder.color(), inputBackground.color()) >= 3.0,
                "editable control boundary must remain distinguishable from its input surface");
        require(contrast(text.color(), panelBackground.color()) >= 4.5, "body text contrast");
        require(contrast(mutedText.color(), panelBackground.color()) >= 4.5, "secondary text contrast");
        require(contrast(accentText.color(), accent.color()) >= 4.5, "primary action text contrast");
        require(contrast(warningText.color(), warningBackground.color()) >= 4.5, "warning text contrast");
        require(contrast(focus.color(), buttonBackground.color()) >= 3.0, "keyboard focus contrast");
        QWidget page;
        QFormLayout form(&page);
        auto* mass = new QDoubleSpinBox;
        mass->setRange(300, 5000);
        mass->setValue(1600);
        mass->setSuffix(" kg");
        form.addRow(QStringLiteral("质量"), mass);
        vehicle::desktop::describeForm(form);
        const auto* label = qobject_cast<QLabel*>(form.labelForField(mass));
        require(label && label->buddy() == mass, "parameter label must identify its editor");
        require(mass->accessibleName() == QStringLiteral("质量"), "accessible parameter name");
        require(mass->toolTip().contains("300") && mass->toolTip().contains("kg"), "range and unit help");
        require(mass->value() == 1600 && mass->minimum() == 300, "semantics must not change values/ranges");
        auto* heat = new QDoubleSpinBox;
        heat->setValue(40);
        heat->setSuffix(" C");
        heat->setEnabled(false);
        form.addRow(QStringLiteral("温度"), heat);
        require(vehicle::desktop::filterForm(form, "kg") == 1, "search matches unit");
        require(!mass->isHidden() && heat->isHidden(), "search filters actual widgets");
        require(vehicle::desktop::filterForm(form, "missing") == 0, "search has an empty state");
        require(vehicle::desktop::filterForm(form, "  ") == 2, "blank restores all rows");
        require(!heat->isHidden() && !heat->isEnabled() && heat->value() == 40, "search preserves capability and values");
        auto* mode = new QComboBox(&page);
        mode->addItems({"A", "B"});
        vehicle::desktop::DraftValues draft;
        draft.watch(mode);
        draft.watch(mass);
        draft.capture();
        require(draft.changedCount() == 0, "initial frozen draft");
        QObject::connect(mode, &QComboBox::currentIndexChanged, mass, [mass] { mass->setValue(500); });
        mode->setCurrentIndex(1);
        mass->setValue(1800);
        require(draft.changedCount() == 2, "count changed editors");
        draft.restore();
        require(mode->currentIndex() == 0 && mass->value() == 1600 && draft.changedCount() == 0,
                "restore exact values without preset signal side effects");
        auto* temporary = new QDoubleSpinBox;
        draft.watch(temporary);
        draft.capture();
        delete temporary;
        draft.restore();
        require(draft.changedCount() == 0, "deleted controls are safely ignored");
        using vehicle::RunStatus;
        const auto ready = vehicle::desktop::actionAvailability(RunStatus::Ready, true, false, false);
        require(ready.advance && ready.reset && ready.save && ready.edit && !ready.pause, "Ready actions");
        const auto running = vehicle::desktop::actionAvailability(RunStatus::Running, false, false, false);
        require(running.pause && !running.advance && !running.reset && !running.save && !running.edit, "Running actions");
        const auto queued = vehicle::desktop::actionAvailability(RunStatus::Ready, false, false, false);
        require(!queued.advance && !queued.reset && !queued.save && !queued.edit, "queued commands block mutations");
        const auto paused = vehicle::desktop::actionAvailability(RunStatus::Paused, true, false, false);
        require(paused.advance && paused.save && !paused.edit, "Paused resumes frozen configuration");
        const auto failed = vehicle::desktop::actionAvailability(RunStatus::Failed, true, false, false);
        require(!failed.advance && !failed.save && failed.reset, "failure cannot be replayable success");
        require(!vehicle::desktop::actionAvailability(RunStatus::Paused, true, true, false).save, "dynamic partial export blocked");
        require(!vehicle::desktop::actionAvailability(RunStatus::Completed, true, true, false).save, "dynamic incomplete recording blocked");
        require(vehicle::desktop::actionAvailability(RunStatus::Completed, true, true, true).save, "dynamic complete recording export");
        std::vector<QPushButton*> buttons;
        for (int i = 0; i < 5; ++i)
            buttons.push_back(new QPushButton(QStringLiteral("Experiment action %1").arg(i)));
        vehicle::desktop::ActionBar actions(buttons);
        actions.resize(420, 180);
        actions.show();
        QApplication::processEvents();
        require(actions.columns() < 5, "narrow action row must wrap");
        const int narrowColumns = actions.columns();
        actions.resize(1600, 180);
        QApplication::processEvents();
        require(actions.columns() == 5 && actions.columns() > narrowColumns, "wide action row uses all columns");
        require(actions.findChildren<QPushButton*>().size() == 5, "reflow preserves buttons and ownership");
        std::cout << "workbench widget behavior passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
