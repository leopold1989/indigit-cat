#include "mean_flow_import.hpp"
#include "../adapters/dynamic/strict_json.hpp"
#include "vehicle/common/io.hpp"
#include <fstream>
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
using namespace vehicle::flow_io;
void check(bool ok) {
    if (!ok)
        throw std::runtime_error("mean-flow regression");
}
void near(double a, double b) {
    check(std::abs(a - b) < 1e-12);
}
void checkTimes(const TraceResult& result) {
    check(result.timesS.size() == result.points.size());
    check(!result.timesS.empty());
    near(result.timesS.front(), 0);
    near(result.timesS.back(), result.elapsedS);
    for (std::size_t i = 1; i < result.timesS.size(); ++i) {
        check(std::isfinite(result.timesS[i]));
        check(result.timesS[i] > result.timesS[i - 1]);
    }
}
template <class F>
void rejects(F f) {
    bool bad = false;
    try {
        f();
    } catch (const std::exception&) {
        bad = true;
    }
    check(bad);
}
int main(int argc, char** argv) {
    try {
        if (argc > 1) {
            for (int i = 1; i < argc; ++i) {
                const auto f = loadMeanFlow(argv[i]);
                check(f.sourceBytesVerified || !f.packageHash.empty());
                std::cout << f.sourceMember << " y=" << f.yM << " nodes=" << f.u.size() << " verified=" << f.sourceBytesVerified << '\n';
            }
            return 0;
        }
        const MeanFlow uniform({0, 1, 3}, {0, 2}, std::vector<double>(6, 1), std::vector<double>(6, 0), std::vector<bool>(6, true));
        auto r = trace(uniform, {.1, 1}, .5);
        check(r.status == TraceStatus::Complete);
        near(r.points.back().x, .6);
        near(r.elapsedS, .5);
        checkTimes(r);
        r = trace(uniform, {.1, 1}, .6);
        checkTimes(r);
        check(r.timesS.size() == 4);
        near(r.timesS[1], .25);
        near(r.timesS[2], .5);
        near(r.timesS[3], .6);
        near(r.points.back().x, .7);
        r = trace(uniform, {.1, 1}, 1, 1);
        check(r.status == TraceStatus::BudgetExceeded);
        near(r.elapsedS, .25);
        checkTimes(r);
        check(r.timesS.size() == 2);
        checkTimes(trace(uniform, {.1, 1}, 1, 0));
        checkTimes(trace(uniform, {.1, 1}, 0));
        checkTimes(trace(uniform, {-1, 1}, 1));
        r = trace(uniform, {2.6, 1}, 1);
        checkTimes(r);
        check(r.status == TraceStatus::OutsideDomain);
        near(r.elapsedS, .25);
        check(r.timesS.size() == 2);
        check(!sample(uniform, {-1, 1}));
        check(trace(uniform, {-1, 1}, 0).status == TraceStatus::OutsideDomain);
        check(trace(uniform, {2.9, 1}, 1).status == TraceStatus::OutsideDomain);
        const MeanFlow zero({0, 1}, {0, 1}, {0, 0, 0, 0}, {0, 0, 0, 0}, {true, true, true, true});
        r = trace(zero, {.5, .5}, 123);
        near(r.points.back().x, .5);
        near(r.elapsedS, 123);
        checkTimes(r);
        const MeanFlow reverse({0, 1}, {0, 1}, {-1, -1, -1, -1}, {0, 0, 0, 0}, {true, true, true, true});
        near(trace(reverse, {.8, .5}, .5).points.back().x, .3);
        // assumed analytic u=2*x+3*z+x*z, w=x-z on nonuniform axes.
        const MeanFlow linear({0, 1, 3}, {0, 2}, {0, 2, 6, 6, 10, 18}, {0, 1, 3, -2, -1, 1}, std::vector<bool>(6, true));
        auto v = sample(linear, {2, 1});
        check(v.has_value());
        near(v->u, 9);
        near(v->w, 1);
        const MeanFlow masked({0, 1, 2}, {0, 1}, {1, 1, 1, 1, 1, 1}, {0, 0, 0, 0, 0, 0}, {true, true, false, true, true, false});
        check(!sample(masked, {1.5, .5}));
        r = trace(masked, {.9, .5}, .5);
        check(r.status == TraceStatus::Masked);
        near(r.elapsedS, 0);
        checkTimes(r);
        check(r.timesS.size() == 1);
        r = trace(masked, {.6, .5}, 1);
        checkTimes(r);
        check(r.status == TraceStatus::Masked);
        near(r.elapsedS, .25);
        check(r.timesS.size() == 2);
        rejects([&] { trace(uniform, {0, 0}, -1); });
        rejects([&] { sample(uniform, {std::numeric_limits<double>::quiet_NaN(), 0}); });
        rejects([] { MeanFlow f({0, 0}, {0, 1}, {0, 0, 0, 0}, {0, 0, 0, 0}, {true, true, true, true}); });
        rejects([] { MeanFlow f({0, 1}, {0, 1}, {0}, {0}, {true}); });
        rejects([] { loadMeanFlow("missing-flow.json"); });
        // Assumed oracle x'=x: midpoint RK2 has second-order refinement.
        const auto exponential = [](double spacing) {
            std::vector<double> axis, u, w;
            std::vector<bool> valid;
            for (int i = 0; i <= int(2 / spacing); ++i)
                axis.push_back(i * spacing);
            for (int row = 0; row < 2; ++row)
                for (double x : axis) {
                    u.push_back(x);
                    w.push_back(0);
                    valid.push_back(true);
                }
            return MeanFlow(axis, {0, 2}, u, w, valid);
        };
        const double exact = .5 * std::exp(.5);
        const double e1 = std::abs(trace(exponential(.5), {.5, 1}, .5).points.back().x - exact);
        const double e2 = std::abs(trace(exponential(.25), {.5, 1}, .5).points.back().x - exact);
        check(e1 / e2 > 3.7 && e1 / e2 < 4.1);
        // Endpoints valid, but segment clips a masked side cell near a corner.
        std::vector<bool> mask(16, true);
        mask[2] = false;
        const MeanFlow corner({0, 1, 2, 3}, {0, 1, 2, 3}, std::vector<double>(16, 1), std::vector<double>(16, 1), mask);
        check(sample(corner, {.97, .94}).has_value());
        check(!sample(corner, {1.01, .98}));
        check(sample(corner, {1.146, 1.116}).has_value());
        check(sample(corner, {1.055, 1.025}).has_value());
        check(trace(corner, {.97, .94}, .17).status == TraceStatus::Masked);
        rejects([&] { trace(uniform, {0, 0}, 1, 1000001); });
        rejects([] { MeanFlow f({0, 1e-13}, {0, 1}, {0, 0, 0, 0}, {0, 0, 0, 0}, {true, true, true, true}); });
        rejects([] { MeanFlow f({0, 1}, {0, 1}, {0, 0, 0, std::numeric_limits<double>::infinity()}, {0, 0, 0, 0}, {true, true, true, true}); });
        // Self-written assumed validator fixture; declared measured metadata is
        // never evidence that these synthetic arrays came from measured bytes.
        using namespace vehicle::dynamic_io;
        auto package = parse(R"({"schema":"mean-flow-2d-1","source":{"id":"10.17028/rd.lboro.12881213.v1;file=24605960","sha256":"25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc","member":"FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat","url":"https://ndownloader.figshare.com/files/24605960","license":"CC-BY-NC-4.0","authors":["Varney","Passmore","Wittmeier","Kuthada"],"provenance":"measured"},"scientificState":"unvalidated","map_eligible":false,"frame":"source_xz","units":{"position":"m","velocity":"m/s"},"x":[0,1],"z":[0,1],"y_m":0,"u":[0,-1,null,0],"w":[0,0,null,0],"valid":[true,true,false,true]})");
        vehicle::common::ScratchDirectory scratch;
        const auto file = scratch.file("assumed-validator-fixture.json");
        const auto write = [&](const std::string& bytes) {std::ofstream out(file,std::ios::binary);out<<bytes;out.close();check(bool(out)); };
        write(compact(package));
        const auto loaded = loadMeanFlow(file);
        check(!loaded.sourceBytesVerified);
        check(!loaded.packageHash.empty());
        check(!loaded.valid[2]);
        near(loaded.u[1], -1);
        const auto rejectPackage = [&](Json bad) {write(compact(bad));rejects([&]{loadMeanFlow(file);}); };
        auto bad = package;
        bad.object["units"].object["velocity"] = Json::string("km/h");
        rejectPackage(bad);
        bad = package;
        bad.object["source"].object["sha256"] = Json::string(std::string(64, '0'));
        rejectPackage(bad);
        bad = package;
        bad.object["source"].object["license"] = Json::string("CC0");
        rejectPackage(bad);
        bad = package;
        bad.object["scientificState"] = Json::string("validated");
        rejectPackage(bad);
        bad = package;
        bad.object["map_eligible"] = Json::flag(true);
        rejectPackage(bad);
        bad = package;
        bad.object["y_m"] = Json::number(.1);
        rejectPackage(bad);
        bad = package;
        bad.object["x"].array[1] = Json::number(0);
        rejectPackage(bad);
        bad = package;
        bad.object["u"].array[2] = Json::number(0);
        rejectPackage(bad);
        bad = package;
        bad.object["valid"].array.pop_back();
        rejectPackage(bad);
        bad = package;
        bad.object["unexpected"] = Json::flag(true);
        rejectPackage(bad);
        write("{\"schema\":0,\"schema\":1}");
        rejects([&] { loadMeanFlow(file); });
        write("unregistered assumed DAT fixture");
        rejects([&] { loadMeanFlow(file); });
        write(std::string(12U * 1024 * 1024 + 1, ' '));
        rejects([&] { loadMeanFlow(file); });
        std::cout << "mean-flow software oracles passed (assumed fixtures)\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
