import QtQuick
import QtQuick.Controls.Basic

Item {
    id: card
    property string title: ""
    property string caption: ""
    property bool expanded: true
    property bool motionEnabled: true
    default property alias content: body.data
    implicitHeight: header.height + reveal.height + 14
    Rectangle {
        anchors.fill: parent
        anchors.topMargin: 3
        radius: 14
        color: "#40000000"
    }
    Rectangle {
        anchors.fill: parent
        anchors.bottomMargin: 3
        radius: 14
        gradient: Gradient {
            GradientStop { position: 0; color: "#E01B303E" }
            GradientStop { position: 1; color: "#C813202B" }
        }
        border.color: header.hovered ? "#7C72E0EC" : "#334D6B78"
        border.width: 1
        Behavior on border.color { ColorAnimation { duration: card.motionEnabled ? 160 : 0 } }
    }
    Button {
        id: header
        objectName: card.objectName + "Header"
        width: parent.width
        height: 54
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: card.title
        Accessible.description: card.expanded ? "折叠卡片" : "展开卡片"
        onClicked: card.expanded = !card.expanded
        background: Rectangle { color: "transparent"; radius: 14; border.color: header.visualFocus ? "#72E0EC" : "transparent"; border.width: 2 }
        contentItem: Item {
            Text { x: 14; anchors.verticalCenter: parent.verticalCenter; text: card.title; color: "#EAF6FC"; font.family: "Microsoft YaHei UI"; font.pixelSize: 16; font.weight: Font.DemiBold }
            Text {
                anchors.right: arrow.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                text: card.caption; color: "#9DBBCA"; font.pixelSize: 12
            }
            Text {
                id: arrow
                anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                text: "⌄"; color: "#9DBBCA"; font.pixelSize: 18
                rotation: card.expanded ? 0 : -90
                Behavior on rotation { NumberAnimation { duration: card.motionEnabled ? 220 : 0; easing.type: Easing.OutCubic } }
            }
        }
    }
    Item {
        id: reveal
        x: 14; y: header.height; width: parent.width - 28
        height: card.expanded ? body.implicitHeight : 0
        clip: true
        opacity: card.expanded ? 1 : 0
        enabled: card.expanded
        visible: height > 0
        Behavior on height { NumberAnimation { duration: card.motionEnabled ? 260 : 0; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: card.motionEnabled ? 180 : 0 } }
        Column { id: body; width: parent.width; spacing: 10 }
    }
}
