pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Card {
    id: card
    objectName: "partCard"
    title: "部件分析"
    caption: "显示分析"
    required property var bridge
    property var ui: bridge.ui
    readonly property var parts: ui.parts || []
    // All selection paths, including native picking, read the same host snapshot.
    readonly property string wheelInstance: ui.selectedInstance || ""
    readonly property var selected: {
        const id = ui.selectedPart || ""
        if (id === "wheels" && typeof ui.selectedInstance !== "string") return null
        return parts.find(function(p) { return p.canonicalPart === id && (id !== "wheels" || (p.instance || "") === card.wheelInstance) }) || null
    }
    property var vectorTarget: null
    property real vectorX: 0
    property real vectorY: 0
    property real vectorZ: 0
    readonly property string selectedKey: selected ? selected.canonicalPart + "/" + (selected.instance || "") : ""
    readonly property real hostRate: selected && typeof selected.spinRateDegPerSec === "number" && isFinite(selected.spinRateDegPerSec) && selected.spinRateDegPerSec >= 0 && selected.spinRateDegPerSec <= 180 ? selected.spinRateDegPerSec : NaN
    property real requestedRate: hostRate
    onSelectedKeyChanged: {
        vectorTarget = null
        requestedRate = hostRate
    }
    onHostRateChanged: requestedRate = hostRate
    function mergedName(id) {
        const owner = parts.find(function(p) { return p.canonicalPart === id })
        return owner ? owner.displayName : id
    }
    function send(action, part, values) {
        const payload = Object.assign({}, values || {})
        if (part && part.instance) payload.instance = part.instance
        return bridge.partCommand(action, part ? part.canonicalPart : "", payload)
    }
    function beginVector() {
        if (selected && send("beginVector", selected, {})) {
            vectorTarget = selected
            vectorX = selected.offsetM[0]; vectorY = selected.offsetM[1]; vectorZ = selected.offsetM[2]
        }
    }
    Text { width: parent.width; text: "显示层拆解，非 CAD/BOM/工程验证"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap }
    Text { width: parent.width; visible: card.parts.length === 0; text: "暂无可用部件。可返回经典面板检查模型。"; color: uiTheme.secondaryText; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
    Column {
        width: parent.width; spacing: 6
        Repeater {
            model: card.parts
            delegate: ActionButton {
                required property var modelData
                width: parent.width
                objectName: "partSelect_" + modelData.canonicalPart + (modelData.instance ? "_" + modelData.instance : "")
                text: modelData.displayName + (modelData.instance ? " · " + modelData.instance : "") + (!modelData.separable ? " · 并入 " + card.mergedName(modelData.mergedInto) : "")
                helpText: modelData.separable ? "选中、聚焦并拆出该部件" : "此部件并入 " + card.mergedName(modelData.mergedInto) + "，不能独立拆解"
                enabled: !card.vectorTarget
                primary: card.selected !== null && card.selected.canonicalPart === modelData.canonicalPart && (card.selected.instance || "") === (modelData.instance || "")
                motionEnabled: card.motionEnabled
                onClicked: card.send("select", modelData, {})
            }
        }
    }
    GridLayout {
        width: parent.width; columns: 2; columnSpacing: 8; rowSpacing: 8
        Repeater {
            model: [ {name:"partExpand", text:"展开", action:"playExpand"}, {name:"partCollapse", text:"合拢", action:"playCollapse"}, {name:"partPause", text:"暂停拆解", action:"pause"}, {name:"partContinue", text:"继续拆解", action:"continue"}, {name:"partClear", text:"清除选择", action:"clear"}, {name:"partReset", text:"显示复位", action:"reset"} ]
            delegate: ActionButton {
                required property var modelData
                Layout.fillWidth: true; Layout.preferredWidth: 1
                objectName: modelData.name; text: modelData.text
                motionEnabled: card.motionEnabled
                enabled: card.parts.length > 0 && !card.vectorTarget
                helpText: modelData.action === "reset" ? "仅复位显示，不重置实验" : modelData.action === "pause" ? "仅暂停拆解时间轴，分析自转独立继续" : modelData.text
                onClicked: card.send(modelData.action, null, {})
            }
        }
    }
    TinySlider {
        width: parent.width; objectName: "partProgress"; label: "全局拆解进度"; unit: "%"
        enabled: card.parts.length > 0 && !card.vectorTarget
        value: typeof card.ui.explodeProgress === "number" ? card.ui.explodeProgress * 100 : NaN
        minimum: 0; maximum: 100; step: 1; decimals: 0; motionEnabled: card.motionEnabled
        onValueEdited: function(v) { card.send("progress", null, {value: v / 100}) }
    }
    Text {
        width: parent.width; text: card.ui.timelinePlaying ? "显示时间轴播放中" : "显示时间轴已暂停 · 手动调整后请按继续"
        objectName: "partTimelineStatus"
        color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap
    }
    Text { width: parent.width; text: "暂停拆解仅暂停时间轴；分析自转由独立开关控制。"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap }
    Text {
        width: parent.width
        objectName: "partSelectionStatus"
        text: card.selected ? "选中：" + card.selected.displayName + (card.selected.instance ? " · " + card.selected.instance : "") + "\n原始几何距离由视口测量显示" : "请选择部件；车轮实例与场景选择同步。"
        color: uiTheme.text; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap
    }
    Text {
        width: parent.width; visible: card.selected !== null
        text: card.selected ? "偏移向量 / m：" + card.selected.offsetM.join(", ") + "\n枢轴 / m：" + card.selected.pivot.join(", ") : ""
        color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap
    }
    ActionButton {
        width: parent.width; objectName: "partVectorBegin"; text: "编辑偏移向量"
        enabled: card.selected !== null && card.selected.separable && !card.vectorTarget
        motionEnabled: card.motionEnabled; onClicked: card.beginVector()
    }
    Column {
        width: parent.width; spacing: 6; visible: card.vectorTarget !== null
        Text { width: parent.width; text: "编辑：" + (card.vectorTarget ? card.vectorTarget.displayName : "") + "\n向量 / m · X 前、Y 左、Z 上\n应用长度须为 0.05–1.5 m"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap }
        TinySlider { width: parent.width; objectName: "partVectorX"; label: "X"; unit: "m"; value: card.vectorX; minimum: -1.5; maximum: 1.5; step: 0.1; motionEnabled: card.motionEnabled; onValueEdited: function(v) { card.vectorX = v } }
        TinySlider { width: parent.width; objectName: "partVectorY"; label: "Y"; unit: "m"; value: card.vectorY; minimum: -1.5; maximum: 1.5; step: 0.1; motionEnabled: card.motionEnabled; onValueEdited: function(v) { card.vectorY = v } }
        TinySlider { width: parent.width; objectName: "partVectorZ"; label: "Z"; unit: "m"; value: card.vectorZ; minimum: -1.5; maximum: 1.5; step: 0.1; motionEnabled: card.motionEnabled; onValueEdited: function(v) { card.vectorZ = v } }
        RowLayout {
            width: parent.width; spacing: 8
            ActionButton { Layout.fillWidth: true; Layout.preferredWidth: 1; objectName: "partVectorApply"; text: "应用向量"; motionEnabled: card.motionEnabled; onClicked: { if (card.send("vector", card.vectorTarget, {x:card.vectorX, y:card.vectorY, z:card.vectorZ})) card.vectorTarget = null } }
            ActionButton { Layout.fillWidth: true; Layout.preferredWidth: 1; objectName: "partVectorCancel"; text: "取消编辑"; motionEnabled: card.motionEnabled; onClicked: { if (card.send("cancelVector", card.vectorTarget, {})) card.vectorTarget = null } }
        }
        TextArea {
            id: vectorDiagnostic
            objectName: "partVectorDiagnostic"
            width: parent.width
            visible: text.length > 0
            text: card.ui.diagnostic || ""
            textFormat: TextEdit.PlainText
            readOnly: true; selectByMouse: true; activeFocusOnTab: true
            wrapMode: TextEdit.Wrap
            color: uiTheme.warningText; font.pointSize: uiTheme.bodyPointSize
            Accessible.name: "向量编辑诊断"
            background: Rectangle { color: "transparent"; border.width: 1; border.color: vectorDiagnostic.activeFocus ? uiTheme.focus : "transparent" }
        }
    }
    ActionButton {
        width: parent.width; objectName: "partVectorDefault"; text: "恢复默认向量"
        enabled: card.selected !== null && card.selected.separable && !card.vectorTarget
        motionEnabled: card.motionEnabled; onClicked: card.send("defaultVector", card.selected, {})
    }
    ToggleRow {
        width: parent.width; objectName: "partSpin"; text: "分析自转"
        enabled: card.selected !== null && card.selected.separable && !card.vectorTarget
        checked: card.selected ? card.selected.spinEnabled : false
        helpText: "仅显示分析；与接受快照的车轮滚转互斥"
        motionEnabled: card.motionEnabled; onToggleRequested: function(nextChecked) { card.send("spin", card.selected, {enabled: nextChecked}) }
    }
    RowLayout {
        width: parent.width; spacing: 8
        Repeater {
            model: ["X", "Y", "Z"]
            delegate: ActionButton {
                required property string modelData
                required property int index
                Layout.fillWidth: true; Layout.preferredWidth: 1
                objectName: "partAxis" + modelData; text: modelData + " 轴"
                primary: card.selected !== null && card.selected.spinAxis === index
                enabled: card.selected !== null && card.selected.separable && !card.vectorTarget
                motionEnabled: card.motionEnabled; onClicked: card.send("axis", card.selected, {axis:modelData})
            }
        }
    }
    Text {
        width: parent.width; text: card.selected && isFinite(card.selected.spinAngleRad) ? "显示转角：" + (card.selected.spinAngleRad * 180 / Math.PI).toFixed(1) + "°" : "显示转角：缺失"
        color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap
    }
    TinySlider {
        width: parent.width; objectName: "partSpinRate"; label: "目标自转速率"; unit: "°/s"
        enabled: card.selected !== null && card.selected.separable && !card.vectorTarget && isFinite(card.hostRate)
        value: card.requestedRate; minimum: 0; maximum: 180; step: 1; decimals: 0; motionEnabled: card.motionEnabled
        onValueEdited: function(v) { card.requestedRate = v }
    }
    ActionButton {
        width: parent.width; objectName: "partSpinRateApply"; text: "设置目标速率"
        enabled: card.selected !== null && card.selected.separable && !card.vectorTarget && isFinite(card.hostRate) && isFinite(card.requestedRate)
        motionEnabled: card.motionEnabled; onClicked: card.send("spinRate", card.selected, {rateDegPerSec:card.requestedRate})
    }
}
