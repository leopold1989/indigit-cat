#pragma once
#include "vehicle/pressure_surface.hpp"
#include <QString>
#include <memory>

struct ImportedPressure {
    vehicle::pressure::Field field;
    vehicle::pressure::Result result;
    QString fileName, sha256;
};
// Strict file adapter. Throws; the caller must clear old data before importing.
std::shared_ptr<const ImportedPressure> importPressureSurface(const QString& path);
