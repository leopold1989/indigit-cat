#pragma once

#include <QString>
#include <QTableWidgetItem>

#include <cmath>
#include <filesystem>
#include <string>
#include <string_view>

namespace vehicle::desktop::detail {

inline QString fromBytes(std::string_view bytes) {
    return QString::fromUtf8(bytes.data(), static_cast<qsizetype>(bytes.size()));
}

inline QString shortHash(std::string_view hash) {
    return fromBytes(hash.substr(0, 12));
}

inline QString number(double value, int precision = 6) {
    return std::isfinite(value) ? QString::number(value, 'f', precision)
                                : QStringLiteral("UNKNOWN");
}

inline std::filesystem::path pathFromQt(const QString& path) {
#if defined(_WIN32)
    return std::filesystem::path(path.toStdWString());
#else
    const auto bytes = path.toUtf8();
    return std::filesystem::path(
        std::string(bytes.constData(), static_cast<std::size_t>(bytes.size())));
#endif
}

inline bool rejectMessage(QString* error, const QString& message) {
    if (error)
        *error = message;
    return false;
}

inline QTableWidgetItem* item(const QString& text) {
    auto* value = new QTableWidgetItem(text);
    value->setFlags(value->flags() & ~Qt::ItemIsEditable);
    return value;
}

} // namespace vehicle::desktop::detail
