#include "card_panel_host.hpp"

#include <QFileInfo>
#include <stdexcept>

namespace vehicle::desktop {

CardQaOptions cardQaOptions(const QStringList& arguments, bool nativeQaAvailable) {
    CardQaOptions result;
    const QStringList flags{"--card-ui-qa-dir", "--explode-qa-dir", "--card-ui-fail-source", "--card-ui-dynamic-config"};
    for (const auto& flag : flags) {
        if (arguments.count(flag) > 1)
            throw std::invalid_argument(("Duplicate QA option: " + flag).toStdString());
        if (!nativeQaAvailable && arguments.contains(flag))
            throw std::invalid_argument("Native card/explode QA unavailable: build with BUILD_TESTING=ON");
    }
    const auto value = [&arguments](const QString& flag) {
        const int index = arguments.indexOf(flag);
        if (index < 0)
            return QString{};
        if (index + 1 == arguments.size() || arguments[index + 1].isEmpty() || arguments[index + 1].startsWith("--"))
            throw std::invalid_argument((flag + " requires a value").toStdString());
        return arguments[index + 1];
    };
    const auto cards = value(flags[0]);
    const auto parts = value(flags[1]);
    result.failSource = arguments.contains(flags[2]);
    result.dynamicConfig = value(flags[3]);
    if (!cards.isEmpty() && !parts.isEmpty())
        throw std::invalid_argument("Choose one of --card-ui-qa-dir and --explode-qa-dir");
    result.directory = cards.isEmpty() ? parts : cards;
    result.explode = !parts.isEmpty();
    if (result.failSource && result.explode)
        throw std::invalid_argument("--card-ui-fail-source requires card UI QA or an interactive launch");
    if (!result.dynamicConfig.isEmpty() && (cards.isEmpty() || result.failSource))
        throw std::invalid_argument("--card-ui-dynamic-config requires normal card UI QA");
    if (!result.directory.isEmpty() && QFileInfo::exists(result.directory))
        throw std::invalid_argument("Card QA requires a NEW output directory");
    if (!result.dynamicConfig.isEmpty() && !QFileInfo(result.dynamicConfig).isFile())
        throw std::invalid_argument("Card QA dynamic config file is missing");
    return result;
}

} // namespace vehicle::desktop
