#include "card_panel_bridge.hpp"

#include <QApplication>
#include <QThread>
#include <QStringList>
#include <cmath>
#include <utility>
#include <tuple>
#include <stdexcept>

namespace vehicle::desktop {
namespace {
bool numeric(const QVariant& value) {
    const auto type = value.metaType().id();
    return (type == QMetaType::Double || type == QMetaType::Float || type == QMetaType::Int ||
            type == QMetaType::UInt || type == QMetaType::LongLong || type == QMetaType::ULongLong) &&
           std::isfinite(value.toDouble());
}

bool validPartPayload(const QString& action, const QString& id, const QVariantMap& values) {
    const QStringList global{"clear", "playExpand", "playCollapse", "pause", "continue", "reset", "progress"};
    const QStringList local{"select", "beginVector", "vector", "cancelVector", "defaultVector", "spin", "axis", "spinRate"};
    const QStringList parts{"body", "cabin", "wheels", "engine", "drivetrain", "suspension", "aeroTrim", "interior"};
    if (global.contains(action) ? !id.isEmpty() : !local.contains(action) || !parts.contains(id))
        return false;
    QStringList keys;
    if (local.contains(action) && values.contains("instance")) {
        if (id != "wheels" || values.value("instance").metaType().id() != QMetaType::QString ||
            !QStringList{"FL", "FR", "RL", "RR"}.contains(values.value("instance").toString()))
            return false;
        keys << "instance";
    }
    if (action == "progress" || action == "spinRate") {
        const QString key = action == "progress" ? "value" : "rateDegPerSec";
        if (!numeric(values.value(key)) || values.value(key).toDouble() < 0 ||
            values.value(key).toDouble() > (action == "progress" ? 1 : 180))
            return false;
        keys << key;
    } else if (action == "vector") {
        for (const auto& key : {"x", "y", "z"}) {
            if (!numeric(values.value(key)))
                return false;
            keys << key;
        }
        const double length = std::hypot(values.value("x").toDouble(), values.value("y").toDouble(), values.value("z").toDouble());
        if (length < .05 || length > 1.5)
            return false;
    } else if (action == "spin") {
        if (values.value("enabled").metaType().id() != QMetaType::Bool)
            return false;
        keys << "enabled";
    } else if (action == "axis") {
        if (values.value("axis").metaType().id() != QMetaType::QString ||
            !QStringList{"X", "Y", "Z"}.contains(values.value("axis").toString()))
            return false;
        keys << "axis";
    }
    for (auto it = values.cbegin(); it != values.cend(); ++it)
        if (!keys.contains(it.key()))
            return false;
    return true;
}
} // namespace

CardPanelBridge::CardPanelBridge(Bindings bindings, QObject* parent)
    : QObject(parent), bindings_(std::move(bindings)) {
    if (!guiThread())
        throw std::logic_error("CardPanelBridge must be constructed on the GUI thread");
    if (bindings_.host) {
        if (bindings_.host->thread() != thread())
            throw std::logic_error("CardPanelBridge host must belong to the GUI thread");
        connect(bindings_.host, &QObject::destroyed, this, [this] {
            bindings_ = {};
            refresh();
        });
    }
    refresh();
}

bool CardPanelBridge::guiThread() const {
    if (qApp && QThread::currentThread() == qApp->thread())
        return true;
    qWarning("CardPanelBridge requires the GUI thread");
    return false;
}

bool CardPanelBridge::reject(const QString& diagnostic) {
    diagnostic_ = diagnostic;
    refresh();
    return false;
}

void CardPanelBridge::refresh(bool historyChanged) {
    auto next = snapshot_;
    for (const auto& [key, button] : {std::pair{"start", bindings_.start}, {"pause", bindings_.pause}, {"step", bindings_.step}, {"reset", bindings_.reset}}) {
        next[QString(key) + "Enabled"] = bindings_.host && button && button->isEnabled();
        next[QString(key) + "Text"] = button ? button->text() : QString{};
    }
    QVariantMap ranges, numberEnabled, flagEnabled;
    for (const auto& [action, key, editor] : {
             std::tuple{"wind", "windMps", bindings_.wind}, {"crosswind", "crossWindMps", bindings_.crosswind}, {"mass", "massKg", bindings_.mass}, {"throttle", "throttle", bindings_.throttle}, {"brake", "brake", bindings_.brake}, {"grade", "gradePercent", bindings_.grade}}) {
        next.remove(key);
        numberEnabled[action] = bindings_.host && editor && editor->isEnabled() && snapshot_.value("parametersEnabled").toBool();
        if (editor) {
            next[key] = editor->value();
            ranges[action] = QVariantMap{{"minimum", editor->minimum()}, {"maximum", editor->maximum()}, {"step", editor->singleStep()}};
        }
    }
    next["numberRanges"] = ranges;
    numberEnabled["density"] = bindings_.host && bindings_.density && bindings_.density->isEnabled() && bindings_.density->count() >= 3;
    next["numberEnabled"] = numberEnabled;
    next.remove("density");
    if (bindings_.density && bindings_.density->currentIndex() >= 0)
        next["density"] = bindings_.density->currentIndex() + 1;
    next["windTunnel"] = bindings_.tunnel && bindings_.tunnel->currentIndex() == 1;
    flagEnabled["tunnel"] = bindings_.host && bindings_.tunnel && bindings_.tunnel->isEnabled() && bindings_.tunnel->count() >= 2;
    for (const auto& [key, control] : {std::pair{"showAirflow", bindings_.airflow}, {"smokeOnly", bindings_.smokeOnly}, {"showStructure", bindings_.structure}, {"showThermal", bindings_.thermal}})
        next[key] = control && control->isChecked();
    for (const auto& [key, control] : {std::pair{"airflow", bindings_.airflow}, {"smokeOnly", bindings_.smokeOnly}, {"structure", bindings_.structure}, {"thermal", bindings_.thermal}})
        flagEnabled[key] = bindings_.host && control && control->isEnabled() && control->isCheckable();
    next["flagEnabled"] = flagEnabled;
    next["parametersEnabled"] = bindings_.host && snapshot_.value("parametersEnabled").toBool();
    if (!diagnostic_.isEmpty()) {
        const auto hostDiagnostic = snapshot_.value("diagnostic").toString();
        next["diagnostic"] = hostDiagnostic.isEmpty() ? diagnostic_ : hostDiagnostic + "\n" + diagnostic_;
    }
    if (next != ui_ || historyChanged) {
        ui_ = std::move(next);
        emit stateChanged();
    }
}

bool CardPanelBridge::command(QString name) {
    if (!guiThread())
        return false;
    if (name == "tunnelControls") {
        if (!bindings_.host || !bindings_.showTunnelControls)
            return reject("Tunnel controls unavailable");
        const auto callback = bindings_.showTunnelControls;
        callback();
        return true;
    }
    QPointer<QPushButton> button;
    if (name == "start")
        button = bindings_.start;
    else if (name == "pause")
        button = bindings_.pause;
    else if (name == "step")
        button = bindings_.step;
    else if (name == "reset" || name == "apply")
        button = bindings_.reset;
    else
        return reject("Unknown command: " + name);
    if (!bindings_.host || !button || !button->isEnabled() ||
        (name == "apply" && (snapshot_.value("stateKind") != "ready" || !snapshot_.value("parametersEnabled").toBool())))
        return reject("Command unavailable: " + name);
    diagnostic_.clear();
    const QPointer<CardPanelBridge> alive(this);
    button->click();
    if (alive)
        refresh();
    return true;
}

bool CardPanelBridge::number(QString name, double value) {
    if (!guiThread())
        return false;
    if (!bindings_.host || !std::isfinite(value))
        return reject("Invalid number or expired host: " + name);
    const QPointer<CardPanelBridge> alive(this);
    if (name == "density") {
        const auto editor = bindings_.density;
        if (!editor || !editor->isEnabled() || value < 1 || value > 3 || std::trunc(value) != value || value > editor->count())
            return reject("Density unavailable or outside integer range 1..3");
        diagnostic_.clear();
        editor->setCurrentIndex(static_cast<int>(value) - 1);
    } else {
        QPointer<QDoubleSpinBox> editor;
        if (name == "wind")
            editor = bindings_.wind;
        else if (name == "crosswind")
            editor = bindings_.crosswind;
        else if (name == "mass")
            editor = bindings_.mass;
        else if (name == "throttle")
            editor = bindings_.throttle;
        else if (name == "brake")
            editor = bindings_.brake;
        else if (name == "grade")
            editor = bindings_.grade;
        else
            return reject("Unknown number: " + name);
        if (!snapshot_.value("parametersEnabled").toBool() || !editor || !editor->isEnabled() ||
            value < editor->minimum() || value > editor->maximum())
            return reject("Number unavailable or outside editor range: " + name);
        diagnostic_.clear();
        editor->setValue(value);
    }
    if (alive)
        refresh();
    return true;
}

bool CardPanelBridge::flag(QString name, bool enabled) {
    if (!guiThread())
        return false;
    if (!bindings_.host)
        return reject("Display host expired");
    const QPointer<CardPanelBridge> alive(this);
    if (name == "tunnel") {
        const auto control = bindings_.tunnel;
        if (!control || !control->isEnabled() || control->count() < 2)
            return reject("Tunnel control unavailable");
        diagnostic_.clear();
        const auto callback = bindings_.setTunnel;
        if (callback)
            callback(enabled);
        else
            control->setCurrentIndex(enabled ? 1 : 0);
    } else {
        QPointer<QAbstractButton> control;
        if (name == "airflow")
            control = bindings_.airflow;
        else if (name == "smokeOnly")
            control = bindings_.smokeOnly;
        else if (name == "structure")
            control = bindings_.structure;
        else if (name == "thermal")
            control = bindings_.thermal;
        else
            return reject("Unknown flag: " + name);
        if (!control || !control->isEnabled() || !control->isCheckable())
            return reject("Display control unavailable: " + name);
        diagnostic_.clear();
        control->setChecked(enabled);
    }
    if (alive)
        refresh();
    return true;
}

bool CardPanelBridge::partCommand(QString action, QString id, QVariantMap values) {
    if (!guiThread())
        return false;
    if (!bindings_.host || !bindings_.partCommand || !validPartPayload(action, id, values))
        return reject("Invalid or unavailable part command: " + action + " / " + id);
    diagnostic_.clear();
    const auto callback = bindings_.partCommand;
    const QPointer<CardPanelBridge> alive(this);
    const bool accepted = callback(action, id, values);
    if (!alive)
        return accepted;
    if (!accepted)
        return reject("Part command rejected by host: " + action + " / " + id);
    refresh();
    return true;
}

void CardPanelBridge::showClassic() {
    if (!guiThread())
        return;
    if (!bindings_.host || !bindings_.showClassic) {
        reject("Classic host unavailable");
        return;
    }
    diagnostic_.clear();
    const auto callback = bindings_.showClassic;
    const QPointer<CardPanelBridge> alive(this);
    callback();
    if (alive)
        refresh();
}

void CardPanelBridge::pushTelemetry(QVariantMap snapshot) {
    if (!guiThread())
        return;
    if (!bindings_.host) {
        reject("Telemetry host expired");
        return;
    }
    for (const auto& key : {"speedKmh", "timeS", "distanceM"})
        if (snapshot.contains(key) && !numeric(snapshot.value(key))) {
            reject(QString("Invalid telemetry: ") + key);
            return;
        }
    bool historyChanged = false;
    if (snapshot.contains("speedKmh")) {
        const auto time = snapshot.value("timeS"), speed = snapshot.value("speedKmh");
        if (time.isValid() && lastTime_.isValid() && time.toDouble() < lastTime_.toDouble())
            history_.clear();
        if (time != lastTime_ || speed != lastSpeed_) {
            history_.append(speed);
            if (history_.size() > 120)
                history_.removeFirst();
            historyChanged = true;
        }
        lastTime_ = time;
        lastSpeed_ = speed;
    }
    snapshot_ = std::move(snapshot);
    refresh(historyChanged);
}

} // namespace vehicle::desktop
