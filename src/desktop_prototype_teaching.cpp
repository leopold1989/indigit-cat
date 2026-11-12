#include "desktop_prototype.hpp"

#include "desktop_prototype_support.hpp"

#include <QComboBox>
#include <QDir>
#include <QFormLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QStringList>
#include <QTemporaryDir>
#include <QVBoxLayout>

#include <filesystem>
#include <memory>
#include <stdexcept>

namespace vehicle::desktop {
namespace {
QString utf8(const std::string& value) {
    return QString::fromUtf8(value.data(), static_cast<qsizetype>(value.size()));
}

QString lessonPath(const char* name) {
    return QDir(QString::fromUtf8(VEHICLE_PROTOTYPE_DATA))
        .filePath(QString::fromUtf8(name));
}
} // namespace

PrototypeTeachingPanel::PrototypeTeachingPanel(QWidget* parent)
    : QWidget(parent) {
    setObjectName(QStringLiteral("prototypeTeachingPanel"));
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(8, 8, 8, 8);
    root->setSpacing(8);
    auto* group = new QGroupBox(QStringLiteral("共享内核教学 · assumed"));
    auto* form = new QFormLayout(group);
    lessonPicker_ = new QComboBox;
    lessonPicker_->setObjectName(QStringLiteral("prototypeTeachingLesson"));
    for (const auto& item : {
             QStringList{QStringLiteral("质量位置"), QStringLiteral("teaching-mass-position.json")},
             QStringList{QStringLiteral("传动比"), QStringLiteral("teaching-drive-ratio.json")},
             QStringList{QStringLiteral("轮胎附着"), QStringLiteral("teaching-tire-grip.json")},
             QStringList{QStringLiteral("冷却限制"), QStringLiteral("teaching-cooling.json")}}) {
        lessonPicker_->addItem(item[0], item[1]);
    }
    lessonDetail_ = new QLabel;
    lessonDetail_->setObjectName(QStringLiteral("prototypeTeachingDetail"));
    lessonDetail_->setWordWrap(true);
    lessonDetail_->setTextFormat(Qt::PlainText);
    prediction_ = new QLineEdit;
    prediction_->setObjectName(QStringLiteral("prototypeTeachingPrediction"));
    prediction_->setPlaceholderText(QStringLiteral("先写预测；错误预测会保留供讨论"));
    prepareButton_ = new QPushButton(QStringLiteral("准备两组 CLI 配置"));
    prepareButton_->setObjectName(QStringLiteral("prototypeTeachingPrepare"));
    form->addRow(QStringLiteral("实验"), lessonPicker_);
    form->addRow(QStringLiteral("预测"), prediction_);
    form->addRow(QString(), prepareButton_);
    form->addRow(QStringLiteral("课程"), lessonDetail_);
    root->addWidget(group);
    diagnostic_ = new QLabel;
    diagnostic_->setObjectName(QStringLiteral("prototypeTeachingDiagnostic"));
    diagnostic_->setWordWrap(true);
    diagnostic_->setTextFormat(Qt::PlainText);
    root->addWidget(diagnostic_);
    root->addStretch();
    connect(lessonPicker_, &QComboBox::currentIndexChanged, this,
            [this](int index) { selectLesson(index); });
    connect(prepareButton_, &QPushButton::clicked, this,
            [this] { prepareVariants(); });
    selectLesson(0);
}

PrototypeTeachingPanel::~PrototypeTeachingPanel() = default;

void PrototypeTeachingPanel::selectLesson(int index) {
    lesson_.reset();
    temporary_.reset();
    if (index < 0) {
        lessonDetail_->setText(QStringLiteral("MISSING"));
        prepareButton_->setEnabled(false);
        return;
    }
    try {
        lesson_ = prototype::readTeachingLesson(detail::pathFromQt(
            lessonPath(lessonPicker_->itemData(index)
                           .toString()
                           .toUtf8()
                           .constData())));
        QStringList detail{utf8(lesson_->title),
                           utf8(lesson_->predictionPrompt),
                           QStringLiteral("locked derived: %1")
                               .arg(lesson_->lockedFields.empty()
                                        ? QStringLiteral("none")
                                        : QString::fromStdString(
                                              lesson_->lockedFields.front()))};
        for (const auto& missing : lesson_->missingFigures)
            detail << QStringLiteral("missing: ") + utf8(missing);
        lessonDetail_->setText(detail.join(QStringLiteral("\n")));
        prepareButton_->setEnabled(
            lesson_->availability ==
            prototype::TeachingAvailability::Runnable);
        diagnostic_->setText(
            lesson_->availability ==
                    prototype::TeachingAvailability::Runnable
                ? QStringLiteral("教学输入 loaded；数值只由共享原型 CLI/solver 产生。")
                : QStringLiteral("教学限制：缺少图/边界；不会显示预录曲线。"));
    } catch (const std::exception& error) {
        lessonDetail_->setText(QStringLiteral("MISSING"));
        prepareButton_->setEnabled(false);
        diagnostic_->setText(QString::fromUtf8(error.what()));
    }
}

void PrototypeTeachingPanel::prepareVariants() {
    if (!lesson_)
        return;
    try {
        prototype::TeachingExperiment experiment(*lesson_);
        experiment.recordPrediction(prediction_->text().toUtf8().toStdString());
        temporary_ = std::make_unique<QTemporaryDir>(
            QDir::temp().filePath(QStringLiteral("vehicle-teaching-XXXXXX")));
        if (!temporary_->isValid())
            throw std::runtime_error("temporary teaching directory unavailable");
        QStringList prepared;
        for (const auto& variant : lesson_->variants) {
            const auto result = experiment.prepare(
                variant.id,
                detail::pathFromQt(QDir(temporary_->path())
                                       .filePath(QString::fromStdString(variant.id))));
            prepared << QString::fromStdString(result.configPath.string());
        }
        diagnostic_->setText(
            QStringLiteral("教学配置已 materialize：%1\n"
                           "尚待共享 vehicle_cli 运行；scientific_acceptance=EXCLUDED")
                .arg(prepared.join(QStringLiteral(" | "))));
    } catch (const std::exception& error) {
        diagnostic_->setText(QStringLiteral("教学配置拒绝：%1")
                                 .arg(QString::fromUtf8(error.what())));
    }
}

} // namespace vehicle::desktop
