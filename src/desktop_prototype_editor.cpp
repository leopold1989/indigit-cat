#include "desktop_prototype.hpp"

#include "desktop_prototype_support.hpp"
#include "prototype_import.hpp"

#include <QAbstractItemView>
#include <QDir>
#include <QFileDialog>
#include <QFileInfo>
#include <QFormLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QTableWidget>
#include <QVBoxLayout>

#include <algorithm>
#include <cmath>
#include <exception>
#include <utility>

namespace vehicle::desktop {
namespace {
using detail::fromBytes;
using detail::item;
using detail::number;
using detail::pathFromQt;
using detail::rejectMessage;
using detail::shortHash;
} // namespace

PrototypeEditorPanel::PrototypeEditorPanel(QWidget* parent)
    : QWidget(parent) {
    setObjectName(QStringLiteral("prototypeEditorPanel"));
    auto* root = new QVBoxLayout(this);
    root->setContentsMargins(8, 8, 8, 8);
    root->setSpacing(8);

    auto* fileRow = new QHBoxLayout;
    definitionPathEdit_ = new QLineEdit;
    definitionPathEdit_->setObjectName(QStringLiteral("prototypeDefinitionPath"));
    definitionPathEdit_->setPlaceholderText(
        QStringLiteral("选择 prototype-definition-1 JSON"));
    loadButton_ = new QPushButton(QStringLiteral("打开定义…"));
    loadButton_->setObjectName(QStringLiteral("prototypeLoadDefinition"));
    fileRow->addWidget(definitionPathEdit_, 1);
    fileRow->addWidget(loadButton_);
    root->addLayout(fileRow);

    auto* editGroup = new QGroupBox(QStringLiteral("组件位置 · SI / 车体坐标"));
    auto* editForm = new QFormLayout(editGroup);
    instanceEdit_ = new QLineEdit(QStringLiteral("chassis"));
    instanceEdit_->setObjectName(QStringLiteral("prototypeInstanceId"));
    localCgYEdit_ = new QLineEdit(QStringLiteral("0"));
    localCgYEdit_->setObjectName(QStringLiteral("prototypeLocalCgY"));
    localCgYEdit_->setToolTip(
        QStringLiteral("车体 +Y 向左。只接受有限 m 数值；NaN、Inf 或非法粘贴被拒绝，不会替换为 0。"));
    editForm->addRow(QStringLiteral("组件实例"), instanceEdit_);
    editForm->addRow(QStringLiteral("局部 CG Y [m]"), localCgYEdit_);
    root->addWidget(editGroup);

    auto* actions = new QHBoxLayout;
    auto* apply = new QPushButton(QStringLiteral("应用到新草稿"));
    apply->setObjectName(QStringLiteral("prototypeApplyLayout"));
    saveButton_ = new QPushButton(QStringLiteral("保存为新定义…"));
    saveButton_->setObjectName(QStringLiteral("prototypeSaveDefinition"));
    saveButton_->setEnabled(false);
    actions->addWidget(apply);
    actions->addWidget(saveButton_);
    actions->addStretch();
    root->addLayout(actions);

    auto* derivedGroup =
        new QGroupBox(QStringLiteral("派生物量 · 只读 / 由组件装配计算"));
    auto* derivedForm = new QFormLayout(derivedGroup);
    derivedMass_ = new QLabel(QStringLiteral("UNKNOWN"));
    derivedMass_->setObjectName(QStringLiteral("prototypeDerivedMass"));
    derivedCg_ = new QLabel(QStringLiteral("UNKNOWN"));
    derivedCg_->setObjectName(QStringLiteral("prototypeDerivedCg"));
    identity_ = new QLabel(QStringLiteral("NO DEFINITION"));
    identity_->setObjectName(QStringLiteral("prototypeDefinitionIdentity"));
    derivedForm->addRow(QStringLiteral("总质量 [kg]"), derivedMass_);
    derivedForm->addRow(QStringLiteral("总 CG [m]"), derivedCg_);
    derivedForm->addRow(QStringLiteral("定义哈希"), identity_);
    root->addWidget(derivedGroup);

    table_ = new QTableWidget(0, 4);
    table_->setObjectName(QStringLiteral("prototypeComponentTable"));
    table_->setHorizontalHeaderLabels(
        {QStringLiteral("组件"), QStringLiteral("CG X [m]"),
         QStringLiteral("CG Y [m]"), QStringLiteral("CG Z [m]")});
    table_->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    table_->verticalHeader()->hide();
    table_->setAlternatingRowColors(true);
    table_->setSelectionBehavior(QAbstractItemView::SelectRows);
    root->addWidget(table_, 1);

    layoutStatus_ = new QLabel(
        QStringLiteral("包络/冲突图：缺失。不会把未提供的布局图判为通过。"));
    layoutStatus_->setObjectName(QStringLiteral("prototypeLayoutLimitation"));
    layoutStatus_->setWordWrap(true);
    root->addWidget(layoutStatus_);
    diagnostic_ = new QLabel;
    diagnostic_->setObjectName(QStringLiteral("prototypeEditorDiagnostic"));
    diagnostic_->setWordWrap(true);
    diagnostic_->setTextFormat(Qt::PlainText);
    root->addWidget(diagnostic_);

    connect(loadButton_, &QPushButton::clicked, this, [this] {
        const auto selected = QFileDialog::getOpenFileName(
            this, QStringLiteral("选择原型定义"),
            definitionPath_.isEmpty() ? QDir::currentPath()
                                      : QFileInfo(definitionPath_).absolutePath(),
            QStringLiteral("Prototype definition (*.json)"));
        if (!selected.isEmpty()) {
            QString error;
            if (!loadDefinition(selected, &error))
                diagnostic_->setText(error);
        }
    });
    connect(apply, &QPushButton::clicked, this, [this] {
        QString error;
        if (!setComponentLocalCgY(instanceEdit_->text(), localCgYEdit_->text(),
                                  &error))
            diagnostic_->setText(error);
    });
    connect(saveButton_, &QPushButton::clicked, this, [this] {
        const auto selected = QFileDialog::getSaveFileName(
            this, QStringLiteral("保存为新原型定义"),
            definitionPath_.isEmpty() ? QStringLiteral("prototype-definition.json")
                                      : QFileInfo(definitionPath_).absolutePath() +
                                            QStringLiteral("/prototype-definition-new.json"),
            QStringLiteral("Prototype definition (*.json)"));
        if (selected.isEmpty())
            return;
        QString error;
        if (!commitAsNewDefinition(selected, &error))
            diagnostic_->setText(error);
    });
}

bool PrototypeEditorPanel::reject(QString* error, const QString& message) {
    diagnostic_->setText(message);
    return rejectMessage(error, message);
}

bool PrototypeEditorPanel::loadDefinition(const QString& path, QString* error) {
    if (solverRunning_)
        return reject(error,
                      QStringLiteral("求解器运行中；定义编辑被拒绝，运行配置不变。"));
    try {
        auto definition = prototype_io::readDefinition(pathFromQt(path));
        baselineHash_ = definition.configurationSha256();
        draft_.emplace(std::move(definition));
        definitionPath_ = path;
        definitionPathEdit_->setText(path);
        refresh();
        diagnostic_->setText(
            QStringLiteral("定义已加载；修改先进入新草稿，运行中的会话不会被改写。"));
        return true;
    } catch (const std::exception& failure) {
        return reject(error, QStringLiteral("定义打开失败：%1")
                                 .arg(QString::fromUtf8(failure.what())));
    }
}

bool PrototypeEditorPanel::setComponentLocalCgY(const QString& instanceId,
                                                const QString& value,
                                                QString* error) {
    if (solverRunning_)
        return reject(error,
                      QStringLiteral("求解器运行中；布局编辑被拒绝，运行身份不变。"));
    if (!draft_)
        return reject(error, QStringLiteral("请先打开一个原型定义。"));
    if (instanceId.trimmed().isEmpty())
        return reject(error, QStringLiteral("组件实例 ID 不能为空。"));
    bool parsed = false;
    const double y = value.trimmed().toDouble(&parsed);
    if (!parsed || !std::isfinite(y) || std::abs(y) > 10.)
        return reject(error,
                      QStringLiteral("局部 CG Y 必须是 [-10, 10] m 内的有限数；非法输入未写入，也不会变成 0。"));
    try {
        auto input = draft_->input();
        auto found = std::find_if(
            input.assembly.elements.begin(), input.assembly.elements.end(),
            [&](const prototype::AssemblyMassElement& element) {
                return element.instanceId == instanceId.toStdString();
            });
        if (found == input.assembly.elements.end())
            return reject(error,
                          QStringLiteral("未找到组件实例：%1").arg(instanceId));
        if (!found->localCgM.value)
            return reject(error, QStringLiteral(
                                     "组件局部 CG 缺失；拒绝写入，不会补成 0。"));
        (*found->localCgM.value)[1] = y;
        prototype::PrototypeDefinition candidate(std::move(input));
        draft_.emplace(std::move(candidate));
        refresh();
        diagnostic_->setText(
            QStringLiteral("已生成新草稿；总质量与 CG 由装配重新计算，尚未影响运行会话。"));
        return true;
    } catch (const std::exception& failure) {
        return reject(error, QStringLiteral("布局草稿拒绝：%1")
                                 .arg(QString::fromUtf8(failure.what())));
    }
}

bool PrototypeEditorPanel::setDerivedMass(const QString& field,
                                          const QString&,
                                          QString* error) {
    return reject(error,
                  QStringLiteral("派生质量字段 %1 只读；请修改组件来源或位置。")
                      .arg(field));
}

bool PrototypeEditorPanel::commitAsNewDefinition(const QString& path,
                                                 QString* error) {
    if (solverRunning_)
        return reject(error,
                      QStringLiteral("求解器运行中；保存被拒绝，当前运行配置保持不变。"));
    if (!draft_)
        return reject(error, QStringLiteral("没有可保存的定义草稿。"));
    if (draft_->configurationSha256() == baselineHash_)
        return reject(error, QStringLiteral("草稿没有变化；未创建重复定义。"));
    try {
        prototype_io::writeDefinition(*draft_, pathFromQt(path));
        definitionPath_ = path;
        definitionPathEdit_->setText(path);
        baselineHash_ = draft_->configurationSha256();
        refresh();
        diagnostic_->setText(
            QStringLiteral("新定义已发布：%1。原运行会话身份未改变。").arg(path));
        return true;
    } catch (const std::exception& failure) {
        return reject(error, QStringLiteral("发布新定义失败：%1")
                                 .arg(QString::fromUtf8(failure.what())));
    }
}

void PrototypeEditorPanel::setSolverRunning(bool running) {
    solverRunning_ = running;
    refresh();
}

void PrototypeEditorPanel::setFrozenSessionHash(const QString& hash) {
    frozenSessionHash_ = hash;
    refresh();
}

PrototypeEditorSummary PrototypeEditorPanel::summary() const {
    PrototypeEditorSummary value;
    value.solverRunning = solverRunning_;
    if (draft_) {
        value.totalMassKg = draft_->assembly().total().massKg;
        value.cgM = draft_->assembly().total().cgM;
        value.configurationSha256 = draft_->configurationSha256();
        value.dirty = draft_->configurationSha256() != baselineHash_;
    }
    return value;
}

void PrototypeEditorPanel::refresh() {
    const auto value = summary();
    saveButton_->setEnabled(draft_.has_value() &&
                            value.dirty && !solverRunning_);
    if (!draft_) {
        derivedMass_->setText(QStringLiteral("UNKNOWN"));
        derivedCg_->setText(QStringLiteral("UNKNOWN"));
        identity_->setText(QStringLiteral("NO DEFINITION"));
        table_->setRowCount(0);
        return;
    }
    derivedMass_->setText(number(value.totalMassKg) + QStringLiteral(" kg"));
    derivedCg_->setText(QStringLiteral("(%1, %2, %3) m")
                            .arg(number(value.cgM[0]))
                            .arg(number(value.cgM[1]))
                            .arg(number(value.cgM[2])));
    identity_->setText(shortHash(value.configurationSha256));
    identity_->setToolTip(fromBytes(value.configurationSha256));
    table_->setRowCount(static_cast<int>(draft_->input().assembly.elements.size()));
    int row = 0;
    for (const auto& element : draft_->input().assembly.elements) {
        table_->setItem(row, 0, item(fromBytes(element.instanceId)));
        const auto& localCg = element.localCgM.value;
        table_->setItem(row, 1,
                        item(localCg ? number((*localCg)[0])
                                     : QStringLiteral("UNKNOWN")));
        table_->setItem(row, 2,
                        item(localCg ? number((*localCg)[1])
                                     : QStringLiteral("UNKNOWN")));
        table_->setItem(row, 3,
                        item(localCg ? number((*localCg)[2])
                                     : QStringLiteral("UNKNOWN")));
        ++row;
    }
    if (!frozenSessionHash_.isEmpty()) {
        identity_->setToolTip(QStringLiteral("草稿 %1\n运行会话 %2")
                                  .arg(fromBytes(value.configurationSha256),
                                       frozenSessionHash_));
    }
}

} // namespace vehicle::desktop
