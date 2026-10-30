pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window

Rectangle {
    id: panel
    objectName: "cardPanel"
    // The host supplies this exact QObject context property (DES-054).
    // qmllint disable unqualified
    readonly property var bridge: cardBridge
    property var ui: cardBridge.ui
    property var history: cardBridge.speedHistory
    // qmllint enable unqualified
    property bool motionEnabled: true
    color: uiTheme.panelBackground
    Accessible.name: "实验概览"
    function numericText(value, digits, unit) {
        return typeof value === "number" && isFinite(value) ? value.toFixed(digits) + unit : "缺失"
    }
    function revealFocus() {
        const item = panel.Window.window ? panel.Window.window.activeFocusItem : null
        if (!item || !item.visible) return
        let ancestor = item
        while (ancestor && ancestor !== stack) ancestor = ancestor.parent
        if (!ancestor) return
        const point = item.mapToItem(stack, 0, 0)
        if (point.y < scroll.contentY) scroll.contentY = Math.max(0, point.y - 12)
        else if (point.y + item.height > scroll.contentY + scroll.height) scroll.contentY = Math.min(scroll.contentHeight - scroll.height, point.y + item.height - scroll.height + 12)
    }
    Connections {
        target: panel.Window.window
        function onActiveFocusItemChanged() { Qt.callLater(panel.revealFocus) }
    }
    Column {
        id: heading
        x: 12; y: 12; width: parent.width - 24; spacing: 8
        RowLayout {
            width: parent.width
            Text { Layout.fillWidth: true; text: "实验概览"; color: uiTheme.text; font.pointSize: uiTheme.headingPointSize; font.weight: Font.Bold }
            ActionButton { objectName: "panelClassic"; text: "完整配置"; helpText: "打开工作台配置页；视图、结果、证据与 CFD 使用上方导航"; motionEnabled: panel.motionEnabled; onClicked: panel.bridge.showClassic() }
        }
        Text { width: parent.width; text: "未标定原型 · 显示不代表科学验收"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap }
    }
    Flickable {
        id: scroll
        objectName: "cardScroll"
        anchors.top: heading.bottom; anchors.topMargin: 12
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        contentWidth: width
        contentHeight: stack.height + 24
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        Column {
            id: stack
            objectName: "cardStack"
            x: 12; width: scroll.width - 24; spacing: 12
            Card {
                width: parent.width; objectName: "runCard"; title: "运行与状态"; caption: "实验"; motionEnabled: panel.motionEnabled
                Text { width: parent.width; text: panel.ui.statusText || "状态缺失"; color: panel.ui.stateKind === "failed" ? uiTheme.warningText : uiTheme.accent; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
                Column {
                    width: parent.width; spacing: 2
                    Text { text: "当前速度 / km/h"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize }
                    Text { width: parent.width; text: panel.numericText(panel.ui.speedKmh, 1, ""); color: uiTheme.text; font.pointSize: uiTheme.metricPointSize; font.weight: Font.Bold }
                }
                RowLayout {
                    width: parent.width; spacing: 16
                    Column {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                        Text { text: "仿真时间"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize }
                        Text { width: parent.width; text: panel.numericText(panel.ui.timeS, 2, " s"); color: uiTheme.text; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
                    }
                    Rectangle { Layout.preferredWidth: 1; Layout.preferredHeight: 36; color: uiTheme.border }
                    Column {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                        Text { text: "行驶距离"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize }
                        Text { width: parent.width; text: panel.numericText(panel.ui.distanceM, 1, " m"); color: uiTheme.text; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
                    }
                }
                GridLayout {
                    width: parent.width; columns: 2; columnSpacing: 8; rowSpacing: 8
                    Repeater {
                        model: [{key:"start",name:"runStart"},{key:"pause",name:"runPause"},{key:"step",name:"runStep"},{key:"reset",name:"runReset"}]
                        delegate: ActionButton {
                            required property var modelData
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            objectName: modelData.name
                            text: panel.ui[modelData.key + "Text"] || "文案缺失"
                            enabled: panel.ui[modelData.key + "Enabled"] === true
                            primary: modelData.key === "start"; motionEnabled: panel.motionEnabled
                            onClicked: panel.bridge.command(modelData.key)
                        }
                    }
                }
                TextEdit {
                    id: diagnostic
                    objectName: "runDiagnostic"
                    width: parent.width; height: contentHeight
                    visible: text.length > 0
                    text: panel.ui.diagnostic || ""; textFormat: TextEdit.PlainText
                    readOnly: true; selectByMouse: true; activeFocusOnTab: true
                    color: uiTheme.warningText; font.pointSize: uiTheme.bodyPointSize; wrapMode: TextEdit.Wrap
                    Accessible.name: "诊断"
                    Rectangle { anchors.fill: parent; color: "transparent"; border.width: 1; border.color: diagnostic.activeFocus ? uiTheme.focus : "transparent" }
                }
            }
            Card {
                width: parent.width; objectName: "setupCard"; title: "核心参数"; caption: "配置"; motionEnabled: panel.motionEnabled
                Text { width: parent.width; text: panel.ui.draftText || (panel.ui.draftPending ? "草稿尚未应用" : "参数草稿"); color: panel.ui.draftPending ? uiTheme.warningText : uiTheme.secondaryText; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
                Repeater {
                    model: [ {key:"wind",field:"windMps",name:"Wind",label:"风速",unit:"m/s",digits:1}, {key:"crosswind",field:"crossWindMps",name:"Crosswind",label:"侧风 +Y",unit:"m/s",digits:1}, {key:"mass",field:"massKg",name:"Mass",label:"质量",unit:"kg",digits:0}, {key:"throttle",field:"throttle",name:"Throttle",label:"油门",unit:"0–1",digits:2}, {key:"brake",field:"brake",name:"Brake",label:"制动",unit:"0–1",digits:2}, {key:"grade",field:"gradePercent",name:"Grade",label:"坡度",unit:"%",digits:1} ]
                    delegate: TinySlider {
                        required property var modelData
                        readonly property var range: panel.ui.numberRanges ? panel.ui.numberRanges[modelData.key] : null
                        width: parent.width; objectName: "parameter" + modelData.name
                        label: modelData.label; unit: modelData.unit; decimals: modelData.digits
                        value: typeof panel.ui[modelData.field] === "number" ? panel.ui[modelData.field] : NaN
                        minimum: range ? range.minimum : NaN; maximum: range ? range.maximum : NaN; step: range ? range.step : NaN
                        enabled: panel.ui.numberEnabled && panel.ui.numberEnabled[modelData.key] === true; motionEnabled: panel.motionEnabled
                        onValueEdited: function(v) { panel.bridge.number(modelData.key, v) }
                    }
                }
                ActionButton {
                    width: parent.width; objectName: "setupApply"; text: "应用草稿并重置"
                    enabled: panel.ui.parametersEnabled === true && panel.ui.resetEnabled === true && panel.ui.draftPending === true
                    motionEnabled: panel.motionEnabled; onClicked: panel.bridge.command("apply")
                }
            }
            Card {
                width: parent.width; objectName: "tunnelCard"; title: "风洞与烟雾"; caption: "示意"; motionEnabled: panel.motionEnabled
                Text { width: parent.width; text: "电影化示意，非 CFD"; color: uiTheme.secondaryText; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
                Repeater {
                    model: [{key:"tunnel",field:"windTunnel",name:"Tunnel",label:"风洞模式"},{key:"airflow",field:"showAirflow",name:"Airflow",label:"显示气流"},{key:"smokeOnly",field:"smokeOnly",name:"SmokeOnly",label:"仅显示烟雾"},{key:"structure",field:"showStructure",name:"Structure",label:"显示内部结构"},{key:"thermal",field:"showThermal",name:"Thermal",label:"显示热图"}]
                    delegate: ToggleRow {
                        required property var modelData
                        width: parent.width; objectName: "flag" + modelData.name; text: modelData.label
                        checked: panel.ui[modelData.field] === true; motionEnabled: panel.motionEnabled
                        enabled: panel.ui.flagEnabled && panel.ui.flagEnabled[modelData.key] === true
                        onToggleRequested: function(nextChecked) { panel.bridge.flag(modelData.key, nextChecked) }
                    }
                }
                TinySlider { width: parent.width; objectName: "density"; label: "流线密度"; enabled: panel.ui.numberEnabled && panel.ui.numberEnabled.density === true; value: typeof panel.ui.density === "number" ? panel.ui.density : NaN; minimum: 1; maximum: 3; step: 1; decimals: 0; motionEnabled: panel.motionEnabled; onValueEdited: function(v) { panel.bridge.number("density", v) } }
                ActionButton {
                    width: parent.width; objectName: "tunnelControls"; text: "风洞工况与实测数据…"
                    motionEnabled: panel.motionEnabled; onClicked: panel.bridge.command("tunnelControls")
                }
            }
            Card {
                width: parent.width; objectName: "telemetryCard"; title: "实时遥测"; caption: "显示历史"; motionEnabled: panel.motionEnabled
                Text { width: parent.width; text: panel.numericText(panel.ui.speedKmh,1," km/h") + "\n" + panel.numericText(panel.ui.timeS,2," s") + " · " + panel.numericText(panel.ui.distanceM,1," m"); color: uiTheme.text; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
                TelemetryChart { width: parent.width; objectName: "speedHistory"; history: panel.history }
                Text { width: parent.width; text: "最近界面速度趋势 / km/h\n仅 UI 历史，非科学记录"; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap }
            }
            PartCard { width: parent.width; bridge: panel.bridge; ui: panel.ui; motionEnabled: panel.motionEnabled }
        }
    }
}
