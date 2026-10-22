#pragma once

#include "vehicle/simulation.hpp"

#include <QDoubleSpinBox>
#include <QComboBox>
#include <QFormLayout>
#include <QLabel>
#include <QPointer>
#include <QSignalBlocker>
#include <QVariant>
#include <vector>

namespace vehicle::desktop {
struct ActionAvailability {
    bool advance, pause, reset, save, edit;
};
inline ActionAvailability actionAvailability(RunStatus status, bool stable, bool dynamic, bool completeRecording) {
    return {stable && (status == RunStatus::Ready || status == RunStatus::Paused),
            status == RunStatus::Running, stable,
            stable && status != RunStatus::Failed && (!dynamic || (status == RunStatus::Completed && completeRecording)),
            stable && !dynamic && status == RunStatus::Ready};
}

// UI drafts are not a physics config. The session remains the source of truth.
class DraftValues {
  public:
    void watch(QWidget* editor) { editors_.push_back(editor); }
    void commitEdits() {
        for (const auto& editor : editors_)
            if (auto* number = qobject_cast<QDoubleSpinBox*>(editor.data()))
                number->interpretText();
    }
    void capture() {
        applied_.clear();
        for (const auto& editor : editors_)
            applied_.push_back(value(editor));
    }
    int changedCount() const {
        int count = 0;
        for (std::size_t i = 0; i < applied_.size(); ++i)
            if (editors_[i] && value(editors_[i]) != applied_[i])
                ++count;
        return count;
    }
    void restore() {
        for (std::size_t i = 0; i < applied_.size(); ++i) {
            auto* editor = editors_[i].data();
            if (!editor)
                continue;
            const QSignalBlocker blocker(editor);
            if (auto* number = qobject_cast<QDoubleSpinBox*>(editor))
                number->setValue(applied_[i].toDouble());
            else if (auto* combo = qobject_cast<QComboBox*>(editor))
                combo->setCurrentIndex(applied_[i].toInt());
        }
    }

  private:
    static QVariant value(const QPointer<QWidget>& editor) {
        if (auto* number = qobject_cast<QDoubleSpinBox*>(editor.data()))
            return number->value();
        if (auto* combo = qobject_cast<QComboBox*>(editor.data()))
            return combo->currentIndex();
        return {};
    }
    std::vector<QPointer<QWidget>> editors_;
    std::vector<QVariant> applied_;
};

inline int filterForm(QFormLayout& form, const QString& query) {
    const auto needle = query.trimmed();
    int matches = 0;
    for (int row = 0; row < form.rowCount(); ++row) {
        auto* item = form.itemAt(row, QFormLayout::FieldRole);
        auto* editor = item ? item->widget() : nullptr;
        auto* label = editor ? qobject_cast<QLabel*>(form.labelForField(editor)) : nullptr;
        QString searchable = label ? label->text() : QString{};
        if (auto* number = qobject_cast<QDoubleSpinBox*>(editor))
            searchable += number->suffix();
        const bool visible = needle.isEmpty() || searchable.contains(needle, Qt::CaseInsensitive);
        form.setRowVisible(row, visible);
        matches += visible ? 1 : 0;
    }
    return matches;
}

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
