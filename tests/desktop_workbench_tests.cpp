#include "desktop_workbench.hpp"

#include <QApplication>
#include <QDoubleSpinBox>
#include <iostream>
#include <stdexcept>

static void require(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}

int main(int argc, char** argv) {
    QApplication app(argc, argv);
    try {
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
        std::cout << "workbench widget behavior passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
