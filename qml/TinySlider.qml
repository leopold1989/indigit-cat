import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Column {
    id: control
    property string label: ""
    property string unit: ""
    property real value: NaN
    property real minimum: NaN
    property real maximum: NaN
    property real step: NaN
    property int decimals: 2
    property bool motionEnabled: true
    readonly property bool available: isFinite(value) && isFinite(minimum) && isFinite(maximum) && minimum < maximum && isFinite(step) && step > 0
    property string inputError: ""
    property string editBuffer: ""
    property bool editorDirty: false
    signal valueEdited(real newValue)
    spacing: 4
    function commit() {
        if (!editorDirty) return
        if (!enabled || !available) { editorDirty = false; return }
        const parsed = Number(editBuffer)
        if (editBuffer.trim() === "" || !isFinite(parsed) || parsed < minimum || parsed > maximum) {
            inputError = "请输入范围内的有限数值"
            return
        }
        inputError = ""
        valueEdited(parsed)
        editorDirty = false
        editor.text = control.available ? control.value.toFixed(control.decimals) : ""
    }
    RowLayout {
        width: parent.width
        spacing: 8
        Text { Layout.fillWidth: true; text: control.label + (control.unit ? " / " + control.unit : ""); color: "#EAF6FC"; font.family: "Microsoft YaHei UI"; font.pixelSize: 14; wrapMode: Text.Wrap }
        TextField {
            id: editor
            objectName: control.objectName + "Editor"
            Layout.preferredWidth: 88
            Layout.preferredHeight: 34
            enabled: control.available
            placeholderText: "缺失"
            color: "#EAF6FC"
            selectionColor: "#345363"
            font.pixelSize: 14
            selectByMouse: true
            horizontalAlignment: TextInput.AlignRight
            Accessible.name: control.label
            Accessible.description: control.unit + "，范围 " + control.minimum + " 至 " + control.maximum
            validator: DoubleValidator { bottom: control.minimum; top: control.maximum; decimals: 6; notation: DoubleValidator.StandardNotation; locale: "C" }
            onEditingFinished: control.commit()
            onTextEdited: { control.editBuffer = text; control.editorDirty = true }
            onActiveFocusChanged: {
                if (activeFocus) { control.editBuffer = text; control.editorDirty = false }
            }
            Keys.priority: Keys.AfterItem
            Keys.onPressed: function(event) {
                if (event.key !== Qt.Key_Tab && event.key !== Qt.Key_Backtab && !(event.modifiers & Qt.ControlModifier))
                    event.accepted = true
            }
            background: Rectangle { radius: 6; color: "#0C1922"; border.color: control.inputError ? "#E7B38C" : editor.activeFocus ? "#72E0EC" : "#4D6B78"; border.width: editor.activeFocus ? 2 : 1 }
            ToolTip.visible: hovered
            ToolTip.text: Accessible.description
        }
    }
    Binding {
        target: editor
        property: "text"
        value: control.available ? control.value.toFixed(control.decimals) : ""
        when: !editor.activeFocus
        restoreMode: Binding.RestoreNone
    }
    Slider {
        id: slider
        objectName: control.objectName + "Slider"
        width: parent.width; height: 28
        enabled: control.available
        from: control.available ? control.minimum : 0
        to: control.available ? control.maximum : 1
        stepSize: control.available ? control.step : 1
        value: control.available ? control.value : 0
        snapMode: Slider.SnapAlways
        focusPolicy: Qt.StrongFocus
        Accessible.name: control.label
        Accessible.description: control.unit
        onMoved: {
            control.inputError = ""
            control.valueEdited(value)
            value = Qt.binding(function() { return control.available ? control.value : 0 })
        }
        background: Rectangle {
            x: slider.leftPadding; y: slider.topPadding + slider.availableHeight / 2 - height / 2
            width: slider.availableWidth; height: 4; radius: 2; color: "#345363"
            Rectangle { width: slider.visualPosition * parent.width; height: parent.height; radius: 2; color: slider.enabled ? "#72E0EC" : "#4D6B78" }
        }
        handle: Rectangle {
            x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
            y: slider.topPadding + slider.availableHeight / 2 - height / 2
            implicitWidth: slider.pressed ? 16 : 13; implicitHeight: implicitWidth; radius: width / 2
            color: slider.enabled ? "#EAF6FC" : "#9DBBCA"
            border.width: slider.visualFocus ? 3 : 0; border.color: "#72E0EC"
            Behavior on implicitWidth { NumberAnimation { duration: control.motionEnabled ? 120 : 0 } }
        }
    }
    Text { width: parent.width; visible: text.length > 0; text: control.inputError; color: "#E7B38C"; font.pixelSize: 12; wrapMode: Text.Wrap }
}
