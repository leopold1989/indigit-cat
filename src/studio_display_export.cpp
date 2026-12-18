#include "vehicle/studio_display.hpp"
#include "vehicle/common/sha256.hpp"
#include <charconv>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>

using namespace vehicle::studio;
namespace {
double number(const std::string& s) {
    double v = 0;
    const auto [end, ec] = std::from_chars(s.data(), s.data() + s.size(), v);
    if (ec != std::errc{} || end != s.data() + s.size() || !std::isfinite(v))
        throw std::invalid_argument("expected finite number");
    return v;
}
bool boolean(const std::string& s) {
    if (s == "true")
        return true;
    if (s == "false")
        return false;
    throw std::invalid_argument("expected true or false");
}
void write(const std::filesystem::path& p, const std::string& b) {
    std::ofstream f(p, std::ios::binary);
    f.exceptions(std::ios::failbit | std::ios::badbit);
    f.write(b.data(), static_cast<std::streamsize>(b.size()));
    f.close();
}
} // namespace
int main(int argc, char** argv) {
    try {
        StudioDisplayRequest r;
        std::filesystem::path output;
        std::string component;
        std::set<std::string> seen;
        if (argc == 2 && std::string_view(argv[1]) == "--help") {
            std::cout << "vehicle_studio_display_export --output NEW_DIRECTORY [--surface sculpted-scene|model-studio] [--object body|engine] [--mode 0|1|2|3] [--phase-deg NUMBER] [--hood-deg 0..65] [--electric true|false] [--awd true|false] [--neutral-track true|false] [--structure true|false] [--effects true|false] [--appearance A|B] [--presentation native|design] [--curve A|B] [--component NATIVE_COMPONENT]\n";
            return 0;
        }
        for (int i = 1; i < argc; i += 2) {
            const std::string key = argv[i];
            if (i + 1 >= argc || !seen.insert(key).second)
                throw std::invalid_argument("missing value or duplicate option: " + key);
            const std::string value = argv[i + 1];
            if (key == "--output")
                output = value;
            else if (key == "--surface") {
                if (value == "sculpted-scene")
                    r.surface = DisplaySurface::SculptedScene;
                else if (value == "model-studio")
                    r.surface = DisplaySurface::ModelStudio;
                else
                    throw std::invalid_argument("unknown surface");
            } else if (key == "--object") {
                if (value == "body")
                    r.object = DisplayObject::Body;
                else if (value == "engine")
                    r.object = DisplayObject::Engine;
                else
                    throw std::invalid_argument("unknown object");
            } else if (key == "--mode") {
                const double v = number(value);
                if (v < 0 || v > 3 || std::floor(v) != v)
                    throw std::invalid_argument("unknown mode");
                r.mode = static_cast<EngineMode>(static_cast<int>(v));
            } else if (key == "--phase-deg")
                r.crankRadians = number(value) * pi / 180;
            else if (key == "--hood-deg")
                r.hoodDegrees = number(value);
            else if (key == "--electric")
                r.electric = boolean(value);
            else if (key == "--awd")
                r.awd = boolean(value);
            else if (key == "--neutral-track")
                r.neutralTrack = boolean(value);
            else if (key == "--structure")
                r.showStructure = boolean(value);
            else if (key == "--effects")
                r.effects = boolean(value);
            else if (key == "--appearance") {
                if (value != "A" && value != "B")
                    throw std::invalid_argument("unknown appearance");
                r.alternatePaint = value == "B";
            } else if (key == "--presentation") {
                if (value == "native")
                    r.presentation = DisplayPresentation::Native;
                else if (value == "design")
                    r.presentation = DisplayPresentation::Design;
                else
                    throw std::invalid_argument("unknown presentation");
            } else if (key == "--curve") {
                if (value == "A")
                    r.designCurve = DesignCurve::A;
                else if (value == "B")
                    r.designCurve = DesignCurve::B;
                else
                    throw std::invalid_argument("unknown design curve");
            } else if (key == "--component")
                component = value;
            else
                throw std::invalid_argument("unknown option: " + key);
        }
        if (output.empty())
            throw std::invalid_argument("--output NEW_DIRECTORY is required");
        DisplayPacket packet;
        if (component.empty())
            packet = makeStudioDisplay(r);
        else {
            bool found = false;
            for (int i = 0; i <= static_cast<int>(DisplayComponent::SceneSuspension); ++i) {
                const auto c = static_cast<DisplayComponent>(i);
                if (component == studioDisplayComponentName(c)) {
                    packet = makeStudioDisplayComponent(c, r, {wheelX, wheelY, 0});
                    found = true;
                    break;
                }
            }
            if (!found)
                throw std::invalid_argument("unknown component");
        }
        const auto payload = studioDisplayPayload(packet, r);
        if (std::filesystem::exists(output))
            throw std::invalid_argument("output directory already exists");
        std::filesystem::create_directories(output);
        write(output / "display.bin", payload.binary);
        write(output / "display.json", payload.manifest);
        std::cout << "PASS native display export; batches=" << packet.size() << " bytes=" << payload.binary.size() << " bufferSha256=" << vehicle::common::sha256(payload.binary) << " sourceInputSha256=" << studioDisplaySourceFingerprint() << " output=" << output.string() << " scientificStatus=UNKNOWN\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "display export rejected: " << e.what() << '\n';
        return 2;
    }
}
