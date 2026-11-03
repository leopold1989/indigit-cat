#pragma once

#include <QString>
#include "vehicle/studio_display.hpp"
class QWidget;

namespace vehicle::studio {
// Reusable display-only geometry for the driving / wind-tunnel scene.
// The caller owns the current OpenGL context and model-view transform.
void renderDisplayPacket(const DisplayPacket&);
void renderDisplayBody(bool electric);
void renderDisplayCabin();
void renderDisplayWheel(int side);
} // namespace vehicle::studio

// An independent presentation workspace; receives no mutable simulation objects.
QWidget* createModelStudio(QWidget* parent = nullptr);
int runModelStudioQa(const QString& directory);
