#pragma once

#include "vehicle/prototype_application.hpp"
#include "vehicle/prototype_definition.hpp"
#include "vehicle/prototype_teaching.hpp"

#include <QLabel>
#include <QString>
#include <QWidget>

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

class QLineEdit;
class QPushButton;
class QSlider;
class QTableWidget;
class QComboBox;
class QTemporaryDir;

namespace vehicle::desktop {

struct PrototypeEditorSummary {
    double totalMassKg = 0;
    component::Vector3 cgM{};
    std::string configurationSha256;
    bool dirty = false;
    bool solverRunning = false;
};

class PrototypeEditorPanel final : public QWidget {
  public:
    explicit PrototypeEditorPanel(QWidget* parent = nullptr);

    bool loadDefinition(const QString& path, QString* error = nullptr);
    bool setComponentLocalCgY(const QString& instanceId, const QString& value,
                              QString* error = nullptr);
    bool setDerivedMass(const QString& field, const QString& value,
                        QString* error = nullptr);
    bool commitAsNewDefinition(const QString& path, QString* error = nullptr);
    void setSolverRunning(bool running);
    void setFrozenSessionHash(const QString& hash);

    PrototypeEditorSummary summary() const;
    QString frozenSessionHash() const { return frozenSessionHash_; }
    QString diagnostic() const { return diagnostic_->text(); }

  private:
    void refresh();
    bool reject(QString* error, const QString& message);
    std::optional<prototype::PrototypeDefinition> draft_;
    std::string baselineHash_;
    QString definitionPath_;
    QString frozenSessionHash_;
    bool solverRunning_ = false;
    QLineEdit* definitionPathEdit_ = nullptr;
    QLineEdit* instanceEdit_ = nullptr;
    QLineEdit* localCgYEdit_ = nullptr;
    QPushButton* loadButton_ = nullptr;
    QPushButton* saveButton_ = nullptr;
    QLabel* derivedMass_ = nullptr;
    QLabel* derivedCg_ = nullptr;
    QLabel* identity_ = nullptr;
    QLabel* layoutStatus_ = nullptr;
    QLabel* diagnostic_ = nullptr;
    QTableWidget* table_ = nullptr;
};

struct PrototypeComparisonPoint {
    std::string candidateId, label;
    std::uint64_t sessionId = 0, epoch = 0;
    std::shared_ptr<const app::PrototypeSnapshot> snapshot;
    std::optional<component_suspension::FullStage> stage;
};

struct PrototypeComparisonRow {
    std::string candidateId, label, snapshotSha256;
    double timeS = 0;
    std::uint64_t acceptedSteps = 0;
    double speedMps = 0, rollRad = 0, pitchRad = 0, driveWorkJ = 0;
    std::optional<double> soc, temperatureK;
    std::array<std::optional<double>, 4> normalLoadN{};
};

class PrototypeComparisonPanel final : public QWidget {
  public:
    explicit PrototypeComparisonPanel(QWidget* parent = nullptr);

    bool setSeries(std::vector<PrototypeComparisonPoint> points,
                   QString* error = nullptr);
    bool importJournal(const QString& path, QString* error = nullptr);
    bool applyWorkerFrame(const app::PrototypeStepToken& expected,
                          const app::PrototypeWorkerSnapshot& frame,
                          std::string candidateId, std::string label,
                          std::optional<component_suspension::FullStage> stage,
                          QString* error = nullptr);
    void setTimeCursor(double timeS);
    bool setStudyDisposition(const QString& status, int completedCases,
                             int unfinishedCases, QString* error = nullptr);
    double timeCursor() const noexcept { return cursorS_; }
    std::size_t staleFrames() const noexcept { return staleFrames_; }
    const std::vector<PrototypeComparisonRow>& rows() const noexcept {
        return rows_;
    }
    QString diagnostic() const { return diagnostic_->text(); }

  private:
    void refresh();
    void applyCursorFromSlider(int value);
    std::vector<PrototypeComparisonPoint> points_;
    std::vector<PrototypeComparisonRow> rows_;
    double cursorS_ = 0;
    std::size_t staleFrames_ = 0;
    QString studyStatus_ = QStringLiteral("none");
    QString journalSource_;
    int completedCases_ = 0;
    int unfinishedCases_ = 0;
    QTableWidget* table_ = nullptr;
    QLabel* diagnostic_ = nullptr;
    QSlider* cursorSlider_ = nullptr;
    QLineEdit* cursorEdit_ = nullptr;
};

class PrototypeTeachingPanel final : public QWidget {
  public:
    explicit PrototypeTeachingPanel(QWidget* parent = nullptr);
    ~PrototypeTeachingPanel() override;

  private:
    void selectLesson(int index);
    void prepareVariants();
    QComboBox* lessonPicker_ = nullptr;
    QLabel* lessonDetail_ = nullptr;
    QLineEdit* prediction_ = nullptr;
    QPushButton* prepareButton_ = nullptr;
    QLabel* diagnostic_ = nullptr;
    std::optional<prototype::TeachingLesson> lesson_;
    std::unique_ptr<QTemporaryDir> temporary_;
};

class PrototypeDesktopWindow final : public QWidget {
  public:
    explicit PrototypeDesktopWindow(QWidget* parent = nullptr);
    PrototypeEditorPanel* editor() const noexcept { return editor_; }
    PrototypeComparisonPanel* comparison() const noexcept {
        return comparison_;
    }
    PrototypeTeachingPanel* teaching() const noexcept { return teaching_; }

  private:
    PrototypeEditorPanel* editor_ = nullptr;
    PrototypeComparisonPanel* comparison_ = nullptr;
    PrototypeTeachingPanel* teaching_ = nullptr;
};

} // namespace vehicle::desktop
