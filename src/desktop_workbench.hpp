#pragma once

#include <QDoubleSpinBox>
#include <QFormLayout>
#include <QLabel>

namespace vehicle::desktop {
// Presentation metadata only: never adjust accepted parameter domains or values.
inline void describeForm(QFormLayout& form) {
    for (int row = 0; row < form.rowCount(); ++row) {
        auto* item = form.itemAt(row, QFormLayout::FieldRole);
        auto* editor = item ? item->widget() : nullptr;
        auto* label = editor ? qobject_cast<QLabel*>(form.labelForField(editor)) : nullptr;
        if (!label)
            continue;
        label->setBuddy(editor);
        editor->setAccessibleName(label->text());
        if (auto* number = qobject_cast<QDoubleSpinBox*>(editor)) {
            number->setKeyboardTracking(false);
            const auto range = QStringLiteral("范围 %1 – %2%3；步长 %4%3。Enter 或离开输入框确认草稿；应用后参与求解。")
                                   .arg(number->minimum()).arg(number->maximum()).arg(number->suffix()).arg(number->singleStep());
            editor->setToolTip(editor->toolTip().isEmpty() ? range : editor->toolTip() + "\n" + range);
        }
    }
}
} // namespace vehicle::desktop
