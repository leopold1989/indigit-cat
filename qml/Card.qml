import QtQuick
import QtQuick.Controls.Basic

Item {
    id: card
    property string title: ""
    property string caption: ""
    property bool expanded: true
    property bool motionEnabled: true
    default property alias content: body.data
    implicitHeight: header.height + reveal.height + 16
    Rectangle {
        anchors.fill: parent
        radius: 10
        color: uiTheme.cardBackground
        border.color: header.hovered ? uiTheme.inputBorder : uiTheme.border
        border.width: 1
        Behavior on border.color { ColorAnimation { duration: card.motionEnabled ? 160 : 0 } }
    }
    Button {
        id: header
        objectName: card.objectName + "Header"
        width: parent.width
        height: 56
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: card.title
        Accessible.description: card.expanded ? "折叠卡片" : "展开卡片"
        onClicked: card.expanded = !card.expanded
        background: Rectangle { color: "transparent"; radius: 10; border.color: header.activeFocus ? uiTheme.focus : "transparent"; border.width: 2 }
        contentItem: Item {
            Text { anchors.left: parent.left; anchors.leftMargin: 16; anchors.right: captionLabel.left; anchors.rightMargin: 12; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: card.title; color: uiTheme.text; font.pointSize: uiTheme.headingPointSize; font.weight: Font.DemiBold }
            Text {
                anchors.right: arrow.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                id: captionLabel; text: card.caption; color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize
            }
            Text {
                id: arrow
                anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter
                text: "⌄"; color: uiTheme.secondaryText; font.pointSize: uiTheme.headingPointSize
                rotation: card.expanded ? 0 : -90
                Behavior on rotation { NumberAnimation { duration: card.motionEnabled ? 220 : 0; easing.type: Easing.OutCubic } }
            }
        }
    }
    Item {
        id: reveal
        x: 16; y: header.height; width: parent.width - 32
        height: card.expanded ? body.implicitHeight : 0
        clip: true
        opacity: card.expanded ? 1 : 0
        enabled: card.expanded
        visible: height > 0
        Behavior on height { NumberAnimation { duration: card.motionEnabled ? 260 : 0; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: card.motionEnabled ? 180 : 0 } }
        Column { id: body; width: parent.width; spacing: 12 }
    }
}
