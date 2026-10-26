#pragma once

#include <QStringList>

namespace vehicle::desktop {

// Presentation-only QA options. Validate before constructing a native window so
// malformed automation input cannot leave a modal startup dialog waiting.
struct CardQaOptions {
    QString directory;
    QString dynamicConfig;
    bool explode = false;
    bool failSource = false;
    bool active() const { return !directory.isEmpty(); }
};

CardQaOptions cardQaOptions(const QStringList& arguments, bool nativeQaAvailable);

} // namespace vehicle::desktop
