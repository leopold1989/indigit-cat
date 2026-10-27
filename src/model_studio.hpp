#pragma once

#include <QString>
class QWidget;

// An independent presentation workspace; receives no mutable simulation objects.
QWidget* createModelStudio(QWidget* parent = nullptr);
int runModelStudioQa(const QString& directory);
