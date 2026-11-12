#include "desktop_prototype.hpp"

#include <QTabWidget>
#include <QVBoxLayout>

namespace vehicle::desktop {

PrototypeDesktopWindow::PrototypeDesktopWindow(QWidget* parent)
    : QWidget(parent) {
    setObjectName(QStringLiteral("prototypeDesktopWindow"));
    setWindowTitle(QStringLiteral("原型设计 · 编辑 / 比较 · 未验证"));
    resize(1180, 760);
    auto* root = new QVBoxLayout(this);
    auto* tabs = new QTabWidget;
    tabs->setObjectName(QStringLiteral("prototypeDesktopTabs"));
    editor_ = new PrototypeEditorPanel;
    comparison_ = new PrototypeComparisonPanel;
    teaching_ = new PrototypeTeachingPanel;
    tabs->addTab(editor_, QStringLiteral("组件与布置"));
    tabs->addTab(comparison_, QStringLiteral("候选比较"));
    tabs->addTab(teaching_, QStringLiteral("教学目标"));
    root->addWidget(tabs);
}

} // namespace vehicle::desktop
