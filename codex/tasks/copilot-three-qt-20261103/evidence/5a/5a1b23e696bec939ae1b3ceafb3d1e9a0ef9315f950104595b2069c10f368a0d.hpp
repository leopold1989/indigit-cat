#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>
#include <optional>
#include <string>
#include <string_view>

namespace vehicle::display {

using PartVector = std::array<double, 3>; // display X forward, Y left, Z up; metres

inline bool finitePartVector(const PartVector& value) {
    return std::all_of(value.begin(), value.end(), [](double x) { return std::isfinite(x); });
}

// Rigid display transform only. Normals use R; picking uses R^T, never a
// general matrix inverse. Source vertices/normals remain owned by the renderer.
class PartTransform {
  public:
    static std::optional<PartTransform> make(PartVector pivot, PartVector translation, int axis, double angleRad) {
        if (!finitePartVector(pivot) || !finitePartVector(translation) || axis < 0 || axis > 2 || !std::isfinite(angleRad))
            return std::nullopt;
        return PartTransform(pivot, translation, axis, angleRad);
    }
    PartVector normal(PartVector value) const { return rotate(value, sine_); }
    PartVector inverseNormal(PartVector value) const { return rotate(value, -sine_); }
    PartVector point(PartVector value) const {
        for (int i = 0; i < 3; ++i)
            value[i] -= pivot_[i];
        value = normal(value);
        for (int i = 0; i < 3; ++i)
            value[i] += pivot_[i] + translation_[i];
        return value;
    }
    PartVector inversePoint(PartVector value) const {
        for (int i = 0; i < 3; ++i)
            value[i] -= pivot_[i] + translation_[i];
        value = inverseNormal(value);
        for (int i = 0; i < 3; ++i)
            value[i] += pivot_[i];
        return value;
    }
    // OpenGL column-major M = T(pivot + translation) R T(-pivot).
    std::array<double, 16> matrix() const {
        std::array<double, 16> result{};
        for (int column = 0; column < 3; ++column) {
            PartVector basis{};
            basis[column] = 1;
            const auto rotated = normal(basis);
            for (int row = 0; row < 3; ++row)
                result[4 * column + row] = rotated[row];
        }
        const auto origin = point({0, 0, 0});
        for (int row = 0; row < 3; ++row)
            result[12 + row] = origin[row];
        result[15] = 1;
        return result;
    }

  private:
    PartVector pivot_, translation_;
    int axis_;
    double cosine_, sine_;
    PartTransform(PartVector pivot, PartVector translation, int axis, double angle)
        : pivot_(pivot), translation_(translation), axis_(axis), cosine_(std::cos(angle)), sine_(std::sin(angle)) {}
    PartVector rotate(PartVector value, double sine) const {
        const int a = (axis_ + 1) % 3, b = (axis_ + 2) % 3;
        const double x = value[a], y = value[b];
        value[a] = cosine_ * x - sine * y;
        value[b] = sine * x + cosine_ * y;
        return value;
    }
};

struct DisplayPart {
    std::string_view id, canonicalPart, instance, displayName;
    bool separable = false;
    std::string_view mergedInto;
    double progress = 0;
    PartVector pivot{}, defaultOffsetM{}, offsetM{};
    int spinAxis = 2; // 0/1/2 = X/Y/Z
    double spinAngleRad = 0, spinRateDegPerSec = 15;
    bool spinEnabled = false;
    PartVector appliedOffsetM() const {
        auto value = offsetM;
        for (auto& x : value)
            x *= progress;
        return value;
    }
    bool operator==(const DisplayPart&) const = default;
};

// Task-6 adapter API: entries()/part() are immutable snapshots; configure()
// declares ACTUAL drawing boundaries/pivots (initially unavailable). Canonical
// commands address a group; optional instance is valid only for wheels. Group
// edits also affect its four instances; defaultVector restores each own vector.
// Rejected commands change diagnostic() only. No solver, Qt, records or geometry.
class DisplayParts {
  public:
    static constexpr std::array<std::string_view, 8> canonicalIds = {
        "body", "cabin", "wheels", "engine", "drivetrain", "suspension", "aeroTrim", "interior"};
    static constexpr std::array<std::string_view, 4> wheelIds = {"FL", "FR", "RL", "RR"};
    static constexpr double durationS = 1.5, staggerS = .1, partDurationS = .8;

    DisplayParts() {
        constexpr std::array<PartVector, 8> pivots = {{{0, 0, .45}, {0, 0, 1.10}, {0, 0, .35}, {-.25, 0, .65}, {-.85, 0, .45}, {0, 0, .42}, {0, 0, .30}, {0, 0, .95}}};
        constexpr std::array<PartVector, 8> offsets = {{{0, 0, .55}, {-.30, 0, 1.05}, {0, .42, 0}, {0, 0, .70}, {-.50, 0, .25}, {0, 0, -.35}, {0, 0, .30}, {.20, 0, .55}}};
        constexpr std::array<std::string_view, 8> names = {"车身外壳", "座舱/玻璃", "四轮组", "发动机/动力单元", "传动/后桥", "悬架/轮端", "气动/外部附件", "内饰/座椅"};
        for (std::size_t i = 0; i < canonicalIds.size(); ++i) {
            auto& p = parts_[i];
            p.id = p.canonicalPart = canonicalIds[i];
            p.displayName = names[i];
            p.pivot = pivots[i];
            p.offsetM = p.defaultOffsetM = offsets[i];
            p.spinAxis = defaultAxes[i];
        }
        for (std::size_t i = 0; i < wheelIds.size(); ++i) {
            auto& p = parts_[8 + i];
            p = parts_[2];
            p.id = p.instance = wheelIds[i];
            p.pivot = {i < 2 ? 1.4 : -1.4, i % 2 == 0 ? .86 : -.86, .35};
            p.offsetM = p.defaultOffsetM = {0, i % 2 == 0 ? .42 : -.42, 0};
        }
    }
    const std::array<DisplayPart, 12>& entries() const { return parts_; }
    const DisplayPart* part(std::string_view id, std::string_view instance = {}) const {
        const auto i = index(id, instance);
        return i ? &parts_[*i] : nullptr;
    }
    std::string_view selectedPart() const { return selectedPart_; }
    std::string_view selectedInstance() const { return selectedInstance_; }
    bool timelinePlaying() const { return playing_; }
    double explodeProgress() const { return globalProgress_; }
    double displayTimeS() const { return static_cast<double>(timeS_); }
    const std::string& diagnostic() const { return diagnostic_; }

    // Unavailable: false/empty. Merged: false/actual independent owner ID.
    // A merge target must already be separable; chains/cycles are disallowed.
    bool configure(std::string_view id, PartVector pivot, bool separable, std::string_view mergedInto = {}, std::string_view instance = {}) {
        const auto i = index(id, instance), owner = index(mergedInto, {});
        if (!i || !finitePartVector(pivot) || (separable && !mergedInto.empty()) ||
            (!mergedInto.empty() && (!owner || *owner == canonicalIndex(*i) || !parts_[*owner].separable)))
            return reject("invalid renderer boundary or pivot");
        // Do not invalidate another group's previously declared owner.
        if (!separable && instance.empty())
            for (const auto& p : parts_)
                if (p.mergedInto == id)
                    return reject("renderer boundary is still a merge owner");
        forTargets(*i, [&](std::size_t j) {
            parts_[j].separable = separable;
            parts_[j].mergedInto = owner ? canonicalIds[*owner] : std::string_view{};
        });
        parts_[*i].pivot = pivot;
        return accept();
    }

    bool select(std::string_view id, std::string_view instance = {}) {
        const auto i = index(id, instance);
        if (!i)
            return reject("unknown part or wheel instance");
        selectedPart_ = canonicalIds[canonicalIndex(*i)];
        selectedInstance_ = parts_[*i].instance;
        playing_ = false;
        if (const auto owner = effectiveIndex(*i)) {
            beginTransition(true, false);
            active_.fill(false);
            forTargets(*owner, [&](std::size_t j) { active_[j] = true; });
            playing_ = true;
        }
        return accept();
    }
    void clear() {
        selectedPart_ = selectedInstance_ = {};
        accept();
    }
    void playExpand() { beginTransition(true, true); }
    void playCollapse() { beginTransition(false, true); }
    void pause() {
        playing_ = false;
        accept();
    }
    void continuePlayback() {
        if (manual_) {
            beginTransition(expanding_, true);
        } else if (elapsedS_ < transitionDuration()) {
            startTimeS_ = timeS_ - elapsedS_;
            playing_ = true;
        }
        accept();
    }
    // Global slider maps the same staggered schedule and holds until continue.
    bool setProgress(double value) {
        if (!std::isfinite(value) || value < 0 || value > 1)
            return reject("progress must be finite in [0,1]");
        globalProgress_ = value;
        for (std::size_t i = 0; i < parts_.size(); ++i)
            parts_[i].progress = value == 1 ? 1 : curve((value * durationS - staggerS * canonicalIndex(i)) / partDurationS);
        playing_ = false;
        manual_ = true;
        return accept();
    }
    bool beginVector(std::string_view id, std::string_view instance = {}) {
        const auto i = editableIndex(id, instance);
        if (!i)
            return false;
        forTargets(*i, [&](std::size_t j) {
            if (!vectorBefore_[j])
                vectorBefore_[j] = parts_[j].offsetM;
        });
        return accept();
    }
    bool setVector(std::string_view id, PartVector vectorM, std::string_view instance = {}) {
        const auto i = editableIndex(id, instance);
        if (!i)
            return false;
        const double length = std::hypot(vectorM[0], vectorM[1], vectorM[2]);
        if (!finitePartVector(vectorM) || length < .05 || length > 1.5)
            return reject("vector length must be finite in [0.05,1.5] m");
        forTargets(*i, [&](std::size_t j) { parts_[j].offsetM = vectorM; });
        return accept();
    }
    bool cancelVector(std::string_view id, std::string_view instance = {}) {
        const auto i = editableIndex(id, instance);
        if (!i)
            return false;
        bool complete = true;
        forTargets(*i, [&](std::size_t j) { complete = complete && vectorBefore_[j].has_value(); });
        if (!complete)
            return reject("no matching vector edit to cancel");
        forTargets(*i, [&](std::size_t j) {
            parts_[j].offsetM = *vectorBefore_[j];
            vectorBefore_[j].reset();
        });
        return accept();
    }
    bool defaultVector(std::string_view id, std::string_view instance = {}) {
        const auto i = editableIndex(id, instance);
        if (!i)
            return false;
        forTargets(*i, [&](std::size_t j) { parts_[j].offsetM = parts_[j].defaultOffsetM; });
        return accept();
    }
    bool setSpin(std::string_view id, bool enabled, std::string_view instance = {}) {
        const auto i = editableIndex(id, instance);
        if (!i)
            return false;
        forTargets(*i, [&](std::size_t j) {
            anchorSpin(j);
            parts_[j].spinEnabled = enabled;
        });
        return accept();
    }
    bool setAxis(std::string_view id, int axis, std::string_view instance = {}) {
        const auto i = editableIndex(id, instance);
        if (!i)
            return false;
        if (axis < 0 || axis > 2)
            return reject("axis must be 0/1/2 = X/Y/Z");
        forTargets(*i, [&](std::size_t j) { parts_[j].spinAxis = axis; });
        return accept();
    }
    bool setSpinRate(std::string_view id, double rateDegPerSec, std::string_view instance = {}) {
        const auto i = editableIndex(id, instance);
        if (!i)
            return false;
        if (!std::isfinite(rateDegPerSec) || rateDegPerSec < 0 || rateDegPerSec > 180)
            return reject("spin rate must be finite in [0,180] deg/s");
        forTargets(*i, [&](std::size_t j) {
            anchorSpin(j);
            parts_[j].spinRateDegPerSec = rateDegPerSec;
        });
        return accept();
    }
    // Caller-owned display time only. advance accepts dt, capped at .25 s.
    // advanceTo accepts an absolute monotonic display clock; first call anchors,
    // backwards/nonfinite clocks reject. Paused elapsed wall time is consumed,
    // never replayed on continue. Use one clock entry consistently per adapter.
    bool advance(double seconds) {
        if (!std::isfinite(seconds) || seconds < 0)
            return reject("display delta must be finite and nonnegative");
        timeS_ += std::min(seconds, .25);
        evaluate();
        return accept();
    }
    bool advanceTo(double seconds) {
        if (!std::isfinite(seconds) || seconds < 0 || (callerTimeS_ && seconds < *callerTimeS_))
            return reject("display clock must be finite and monotonic");
        const double delta = callerTimeS_ ? seconds - *callerTimeS_ : 0;
        callerTimeS_ = seconds;
        return advance(delta);
    }
    void reset() {
        playing_ = manual_ = false;
        expanding_ = true;
        globalProgress_ = 0;
        elapsedS_ = transitionDuration();
        selectedPart_ = selectedInstance_ = {};
        vectorBefore_.fill(std::nullopt);
        for (std::size_t i = 0; i < parts_.size(); ++i) {
            auto& p = parts_[i];
            p.progress = p.spinAngleRad = 0;
            p.spinEnabled = false;
            p.spinRateDegPerSec = 15;
            p.spinAxis = defaultAxes[canonicalIndex(i)];
            p.offsetM = p.defaultOffsetM;
            anchorSpin(i);
        }
        accept();
    }
    // Merged IDs use their declared owner's transform. Unconfigured boundaries
    // have no transform. Wheels use accepted rolling angle OR analysis spin,
    // never both; rolling is about Y even when an analysis axis was edited.
    std::optional<PartTransform> transform(std::string_view id, std::string_view instance = {}, double rollingAngleRad = 0) const {
        const auto i = index(id, instance);
        if (!i || !std::isfinite(rollingAngleRad))
            return std::nullopt;
        const auto owner = effectiveIndex(*i);
        if (!owner)
            return std::nullopt;
        const auto& p = parts_[*owner];
        const bool rolling = p.canonicalPart == "wheels" && !p.spinEnabled;
        return PartTransform::make(p.pivot, p.appliedOffsetM(), rolling ? 1 : p.spinAxis, rolling ? rollingAngleRad : p.spinAngleRad);
    }

  private:
    static constexpr std::array<int, 8> defaultAxes = {2, 2, 1, 0, 1, 0, 2, 2};
    std::array<DisplayPart, 12> parts_{};
    std::array<std::optional<PartVector>, 12> vectorBefore_{};
    std::array<double, 12> from_{}, spinFrom_{};
    std::array<long double, 12> spinStartS_{};
    std::array<bool, 12> active_{};
    std::string_view selectedPart_, selectedInstance_;
    std::string diagnostic_;
    bool playing_ = false, expanding_ = true, global_ = true, manual_ = false;
    double globalProgress_ = 0, globalFrom_ = 0;
    long double timeS_ = 0, startTimeS_ = 0, elapsedS_ = durationS;
    std::optional<double> callerTimeS_;

    static std::size_t canonicalIndex(std::size_t i) { return i < 8 ? i : 2; }
    static std::optional<std::size_t> index(std::string_view id, std::string_view instance) {
        for (std::size_t i = 0; i < canonicalIds.size(); ++i)
            if (id == canonicalIds[i]) {
                if (instance.empty())
                    return i;
                if (id == "wheels")
                    for (std::size_t j = 0; j < wheelIds.size(); ++j)
                        if (instance == wheelIds[j])
                            return 8 + j;
                return std::nullopt;
            }
        return std::nullopt;
    }
    std::optional<std::size_t> effectiveIndex(std::size_t i) const {
        if (parts_[i].separable)
            return i;
        return index(parts_[i].mergedInto, {});
    }
    std::optional<std::size_t> editableIndex(std::string_view id, std::string_view instance) {
        const auto i = index(id, instance);
        if (!i || !parts_[*i].separable) {
            reject("unknown or nonseparable part/instance");
            return std::nullopt;
        }
        return i;
    }
    template <class F>
    static void forTargets(std::size_t i, F apply) {
        apply(i);
        if (i == 2)
            for (std::size_t j = 8; j < 12; ++j)
                apply(j);
    }
    bool reject(std::string_view reason) {
        diagnostic_ = reason;
        return false;
    }
    bool accept() {
        diagnostic_.clear();
        return true;
    }
    static double curve(double u) {
        if (u <= 0)
            return 0;
        if (u >= 1)
            return 1;
        return (1 - (1 + 8 * u) * std::exp(-8 * u)) / (1 - 9 * std::exp(-8.));
    }
    double transitionDuration() const { return global_ ? durationS : partDurationS; }
    void beginTransition(bool expand, bool global) {
        expanding_ = expand;
        global_ = global;
        manual_ = false;
        playing_ = true;
        startTimeS_ = timeS_;
        elapsedS_ = 0;
        globalFrom_ = globalProgress_;
        active_.fill(true);
        for (std::size_t i = 0; i < parts_.size(); ++i)
            from_[i] = parts_[i].progress;
        accept();
    }
    void anchorSpin(std::size_t i) {
        spinFrom_[i] = parts_[i].spinAngleRad;
        spinStartS_[i] = timeS_;
    }
    void evaluate() {
        if (playing_) {
            const double duration = transitionDuration();
            elapsedS_ = std::min(timeS_ - startTimeS_, static_cast<long double>(duration));
            // Absorb accumulated floating-point error only at the exact end.
            if (duration - elapsedS_ < 1e-12L)
                elapsedS_ = duration;
            const double elapsed = static_cast<double>(elapsedS_);
            const double target = expanding_ ? 1 : 0;
            for (std::size_t i = 0; i < parts_.size(); ++i)
                if (active_[i]) {
                    const double u = (elapsed - (global_ ? staggerS * canonicalIndex(i) : 0)) / partDurationS;
                    parts_[i].progress = elapsed == duration ? target : from_[i] + (target - from_[i]) * curve(u);
                }
            if (global_)
                globalProgress_ = elapsed == duration ? target : globalFrom_ + (target - globalFrom_) * elapsed / duration;
            if (elapsed == duration)
                playing_ = false;
        }
        for (std::size_t i = 0; i < parts_.size(); ++i)
            if (parts_[i].spinEnabled) {
                const long double angle = spinFrom_[i] + (timeS_ - spinStartS_[i]) * parts_[i].spinRateDegPerSec * std::numbers::pi_v<long double> / 180;
                parts_[i].spinAngleRad = static_cast<double>(std::fmod(angle, 2 * std::numbers::pi_v<long double>));
                // Conversion can round a remainder just below 2*pi up to the
                // double endpoint. Keep the public angle in [0,2*pi).
                if (parts_[i].spinAngleRad >= 2 * std::numbers::pi)
                    parts_[i].spinAngleRad = 0;
            }
    }
};

} // namespace vehicle::display
