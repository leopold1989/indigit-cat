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
    spacing: 6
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
        Text { Layout.fillWidth: true; text: control.label + (control.unit ? " / " + control.unit : ""); color: control.enabled ? uiTheme.text : uiTheme.disabledText; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
        TextField {
            id: editor
            objectName: control.objectName + "Editor"
            Layout.preferredWidth: 104
            Layout.preferredHeight: 40
            enabled: control.available
            placeholderText: "缺失"
            color: enabled ? uiTheme.text : uiTheme.disabledText
            placeholderTextColor: uiTheme.mutedText
            selectionColor: uiTheme.selectionBackground
            selectedTextColor: uiTheme.text
            font.pointSize: uiTheme.bodyPointSize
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
            background: Rectangle { radius: 6; color: editor.enabled ? uiTheme.inputBackground : uiTheme.disabledBackground; border.color: control.inputError ? uiTheme.warningBorder : editor.activeFocus ? uiTheme.focus : !editor.enabled ? uiTheme.disabledBorder : editor.hovered ? uiTheme.buttonBorder : uiTheme.inputBorder; border.width: editor.activeFocus ? 2 : 1 }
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
            width: slider.availableWidth; height: 4; radius: 2; color: slider.enabled ? uiTheme.inputBorder : uiTheme.disabledBorder
            Rectangle { width: slider.visualPosition * parent.width; height: parent.height; radius: 2; color: slider.enabled ? uiTheme.accent : uiTheme.disabledBorder }
        }
        handle: Rectangle {
            x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
            y: slider.topPadding + slider.availableHeight / 2 - height / 2
            implicitWidth: slider.pressed ? 16 : 13; implicitHeight: implicitWidth; radius: width / 2
            color: slider.enabled ? uiTheme.text : uiTheme.disabledText
            border.width: slider.activeFocus ? 3 : 0; border.color: uiTheme.focus
            Behavior on implicitWidth { NumberAnimation { duration: control.motionEnabled ? 120 : 0 } }
        }
    }
    Text { width: parent.width; visible: text.length > 0; text: control.inputError; color: uiTheme.warningText; font.pointSize: uiTheme.captionPointSize; wrapMode: Text.Wrap }
}
