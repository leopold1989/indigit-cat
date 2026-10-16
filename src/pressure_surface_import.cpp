#include "pressure_surface_import.hpp"
#include "strict_json.hpp"
#include <QCryptographicHash>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QSet>
#include <stdexcept>

namespace {
void require(bool ok, const char* text) {
    if (!ok)
        throw std::invalid_argument(text);
}
void keys(const QJsonObject& o, std::initializer_list<const char*> names) {
    QSet<QString> wanted;
    for (auto name : names)
        wanted.insert(QString::fromLatin1(name));
    const auto actualKeys = o.keys();
    require(QSet<QString>(actualKeys.begin(), actualKeys.end()) == wanted, "missing or unknown JSON keys");
}
QString string(const QJsonObject& o, const char* key) {
    const auto v = o.value(QLatin1String(key));
    require(v.isString() && !v.toString().trimmed().isEmpty(), "required nonempty JSON string");
    require(v.toString().size() <= 4096, "oversized JSON string");
    return v.toString();
}
double number(const QJsonObject& o, const char* key) {
    const auto v = o.value(QLatin1String(key));
    require(v.isDouble() && std::isfinite(v.toDouble()), "required finite JSON number");
    return v.toDouble();
}
vehicle::display::Point point(const QJsonObject& o, const char* key) {
    const auto v = o.value(QLatin1String(key));
    require(v.isArray(), "required point array");
    const auto a = v.toArray();
    require(a.size() == 3, "point must have three coordinates");
    for (const auto x : a)
        require(x.isDouble() && std::isfinite(x.toDouble()), "invalid point coordinate");
    return {a[0].toDouble(), a[1].toDouble(), a[2].toDouble()};
}
} // namespace
std::shared_ptr<const ImportedPressure> importPressureSurface(const QString& path) {
    QFile file(path);
    require(file.open(QIODevice::ReadOnly), "cannot open pressure file");
    constexpr qint64 limit = 16 * 1024 * 1024;
    require(file.size() > 0 && file.size() <= limit, "pressure file exceeds 16 MiB or is empty");
    const auto bytes = file.read(limit + 1);
    require(file.error() == QFileDevice::NoError && bytes.size() <= limit, "pressure file read failed or too large");
    QJsonParseError error;
    // The shared lexical parser also rejects duplicate keys and excessive nesting.
    (void)vehicle::dynamic_io::parse(std::string_view(bytes.constData(), static_cast<std::size_t>(bytes.size())));
    const auto doc = QJsonDocument::fromJson(bytes, &error);
    require(error.error == QJsonParseError::NoError && doc.isObject(), "invalid pressure JSON object");
    const auto o = doc.object();
    keys(o, {"schema", "bodyId", "geometryVersion", "coverage", "frame", "lengthUnit", "pressureUnit", "pressureDefinition", "gaugeReferencePa", "normalConvention", "provenance", "sourceReference", "case", "applicability", "momentReferencePointM", "triangles"});
    require(string(o, "applicability") == "fixed_imported_case_only", "unsupported pressure applicability");
    require(string(o, "schema") == "vehicle.pressure-surface.v1" && string(o, "coverage") == "partial_surface", "unsupported pressure schema/coverage");
    require(string(o, "frame") == "body_display_datum_x_forward_y_left_z_up" && string(o, "lengthUnit") == "m" && string(o, "pressureUnit") == "Pa", "unsupported pressure frame/units");
    require(string(o, "pressureDefinition") == "gauge" && string(o, "normalConvention") == "solid_outward_winding", "unsupported pressure/normal convention");
    auto value = std::make_shared<ImportedPressure>();
    auto& f = value->field;
    f.bodyId = string(o, "bodyId").toStdString();
    f.geometryVersion = string(o, "geometryVersion").toStdString();
    f.provenance = string(o, "provenance").toStdString();
    f.sourceReference = string(o, "sourceReference").toStdString();
    f.gaugeReferencePa = number(o, "gaugeReferencePa");
    f.referencePointM = point(o, "momentReferencePointM");
    require(o.value("case").isObject(), "missing pressure case");
    const auto c = o.value("case").toObject();
    keys(c, {"flowXMps", "flowYMps", "recordedTimeS", "roadGrade"});
    require(number(c, "roadGrade") == 0, "pressure case requires flat road");
    f.flowXMps = number(c, "flowXMps");
    f.flowYMps = number(c, "flowYMps");
    f.recordedTimeS = number(c, "recordedTimeS");
    require(o.value("triangles").isArray(), "missing pressure triangles");
    const auto triangles = o.value("triangles").toArray();
    require(!triangles.isEmpty() && triangles.size() <= static_cast<qsizetype>(vehicle::pressure::maximumTriangles), "pressure triangle limit");
    f.triangles.reserve(static_cast<std::size_t>(triangles.size()));
    for (const auto& t : triangles) {
        require(t.isObject(), "triangle must be object");
        const auto a = t.toObject();
        keys(a, {"a", "b", "c", "pressurePa"});
        f.triangles.push_back({point(a, "a"), point(a, "b"), point(a, "c"), number(a, "pressurePa")});
    }
    value->result = vehicle::pressure::integrate(f);
    value->fileName = QFileInfo(path).fileName();
    value->sha256 = QString::fromLatin1(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex());
    return value;
}
