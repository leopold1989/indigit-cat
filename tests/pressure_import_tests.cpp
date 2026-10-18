#include "pressure_surface_import.hpp"
#include "vehicle_scene.hpp"
#include <QApplication>
#include <QCryptographicHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTemporaryFile>
#include <iostream>
#include <limits>

int cameraInputTests(QApplication& app);

int main(int argc, char** argv) {
    QApplication app(argc, argv);
    try {
        if (argc == 2 && QByteArray(argv[1]) == "camera")
            return cameraInputTests(app);
        const auto check = [](bool ok) { if(!ok) throw std::runtime_error("pressure import regression"); };
        const QByteArray source = R"({"schema":"vehicle.pressure-surface.v1","bodyId":"original-fastback","geometryVersion":"modular-body-2","coverage":"partial_surface","frame":"body_display_datum_x_forward_y_left_z_up","lengthUnit":"m","pressureUnit":"Pa","pressureDefinition":"gauge","gaugeReferencePa":101325,"normalConvention":"solid_outward_winding","provenance":"assumed","sourceReference":"synthetic analytic patch, not vehicle data","case":{"flowXMps":-20,"flowYMps":0,"recordedTimeS":0,"roadGrade":0},"applicability":"fixed_imported_case_only","momentReferencePointM":[0,1,0],"triangles":[{"a":[0,0,1],"b":[1,0,1],"c":[0,1,1],"pressurePa":100}]})";
        QTemporaryFile file;
        check(file.open());
        const auto write = [&](const QByteArray& bytes) { check(file.resize(0));check(file.seek(0));check(file.write(bytes)==bytes.size());check(file.flush()); };
        write(source);
        const auto good = importPressureSurface(file.fileName());
        check(good->result.forceN.z == -50);
        check(good->sha256 == QString::fromLatin1(QCryptographicHash::hash(source, QCryptographicHash::Sha256).toHex()));
        const auto rejects = [&](QByteArray bytes) {
            write(bytes);
            bool rejected = false;
            try {
                (void)importPressureSurface(file.fileName());
            } catch (const std::exception&) {
                rejected = true;
            }
            check(rejected);
        };
        rejects("{}");
        rejects("{");
        auto duplicate = source;
        duplicate.insert(1, "\"schema\":\"duplicate\",");
        rejects(duplicate);
        for (const char* field : {"bodyId", "geometryVersion", "case", "normalConvention", "triangles"}) {
            auto o = QJsonDocument::fromJson(source).object();
            o.remove(QLatin1String(field));
            rejects(QJsonDocument(o).toJson());
        }
        for (const auto& pair : {std::pair{"pressureUnit", "kPa"}, std::pair{"coverage", "complete_surface"}, std::pair{"pressureDefinition", "absolute"}, std::pair{"provenance", "unknown"}, std::pair{"applicability", "live"}}) {
            auto o = QJsonDocument::fromJson(source).object();
            o[pair.first] = pair.second;
            rejects(QJsonDocument(o).toJson());
        }
        auto o = QJsonDocument::fromJson(source).object();
        o["gaugeReferencePa"] = "101325";
        rejects(QJsonDocument(o).toJson());
        o = QJsonDocument::fromJson(source).object();
        auto c = o["case"].toObject();
        c["roadGrade"] = .1;
        o["case"] = c;
        rejects(QJsonDocument(o).toJson());
        rejects(QByteArray(16 * 1024 * 1024 + 1, ' '));
        // Exercise the actual GUI adapter transaction without showing/starting GL.
        VehicleScene scene;
        auto previousGeometry = source;
        previousGeometry.replace("modular-body-2", "modular-body-1");
        write(previousGeometry);
        scene.importPressure(file.fileName());
        check(!scene.pressureScale()); // old surface must not silently fit a new shell
        write(source);
        scene.importPressure(file.fileName());
        check(scene.pressureSummary().contains("-50"));
        // Exercise the real imported face-color cache and its legend scale.
        auto scale = scene.pressureScale();
        check(scale && scale->constant() && scale->minimum == 100);
        check(scene.pressureFaceColor(0) == vehicle::display::scientific::map(100, *scale).color);
        check(!scene.pressureFaceColor(1));
        const auto originalSummary = scene.pressureSummary();
        check(originalSummary.contains(good->sha256) && originalSummary.contains(good->fileName));
        scene.setInspectionView(2);
        scene.showPressure = false;
        check(scene.pressureSummary() == originalSummary); // display cannot alter loads/source
        scene.showPressure = true;
        auto mixed = QJsonDocument::fromJson(source).object();
        auto faces = mixed["triangles"].toArray();
        auto negative = faces[0].toObject();
        negative["pressurePa"] = -20;
        faces.append(negative);
        mixed["triangles"] = faces;
        const auto mixedBytes = QJsonDocument(mixed).toJson();
        write(mixedBytes);
        const auto mixedImport = importPressureSurface(file.fileName());
        scene.importPressure(file.fileName());
        scale = scene.pressureScale();
        check(scale && scale->minimum == -20 && scale->maximum == 100 && scale->midpoint == 0);
        check(scene.pressureFaceColor(0) == vehicle::display::scientific::map(100, *scale).color);
        check(scene.pressureFaceColor(1) == vehicle::display::scientific::map(-20, *scale).color);
        check(scene.pressureSummary().contains(mixedImport->sha256));
        check(scene.pressureSummary().contains("-40")); // same physical integral, not color feedback
        for (double u : {0., .25, .5, .75, 1.}) {
            const auto legendValue = vehicle::display::scientific::valueAt(*scale, u);
            const auto mapped = vehicle::display::scientific::map(legendValue, *scale);
            check(mapped.status == vehicle::display::scientific::Status::Valid);
            check(std::abs(mapped.fraction - u) < 1e-12);
        }
        write("{}");
        scene.importPressure(file.fileName());
        check(!scene.pressureSummary().contains("-50"));
        check(!scene.pressureScale() && !scene.pressureFaceColor(0));
        write(source);
        scene.importPressure(file.fileName());
        scene.bodyProfile = vehicle::display::BodyProfile::Coupe;
        check(!scene.pressureSummary().contains("-50"));
        scene.bodyProfile = vehicle::display::BodyProfile::Fastback;
        check(!scene.pressureSummary().contains("-50")); // no resurrection
        scene.importPressure(file.fileName());
        scene.state.speedMps = 100;
        check(scene.pressureSummary().contains("-50")); // fixed case, no scaling
        scene.state.roadGrade = .1;
        check(!scene.pressureSummary().contains("-50"));
        scene.state.roadGrade = 0;
        scene.importPressure(file.fileName());
        scene.state.positionM = std::numeric_limits<double>::quiet_NaN();
        check(!scene.pressureSummary().contains("-50"));
        scene.clearPressure();
        std::cout << "strict Qt file and publication source checks passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
