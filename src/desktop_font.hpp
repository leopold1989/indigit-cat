#pragma once

#include "desktop_theme.hpp"

#include <QFont>
#include <QFontDatabase>
#include <QString>

namespace vehicle::desktop {
struct ApplicationFontResult {
    QFont font;
    QString error;
    explicit operator bool() const { return error.isEmpty(); }
};

// Call once after QApplication construction, before creating any windows.
// The caller must surface error and decide whether startup can continue.
inline ApplicationFontResult loadApplicationFont(const QString& path = QStringLiteral(":/fonts/SourceHanSansSC-VF.ttf")) {
    const int id = QFontDatabase::addApplicationFont(path);
    if (id < 0)
        return {{}, QStringLiteral("无法加载离线字体 %1；请重新安装包含字体资源的完整应用包。").arg(path)};
    const auto families = QFontDatabase::applicationFontFamilies(id);
    if (families.isEmpty()) {
        QFontDatabase::removeApplicationFont(id);
        return {{}, QStringLiteral("离线字体 %1 没有可用字体族；请检查字体文件与 Qt 字体支持。").arg(path)};
    }
    QFont font(families.first());
    font.setPointSizeF(tokens::bodyPointSize);
    font.setWeight(QFont::Normal);
    return {font, {}};
}
} // namespace vehicle::desktop
