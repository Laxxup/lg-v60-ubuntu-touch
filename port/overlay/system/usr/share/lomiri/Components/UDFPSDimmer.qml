import QtQuick 2.15
import Lomiri.Components 1.3
import Powerd 0.1

/* Official symbolic auth-fingerprint-symbolic.svg (Adwaita/Ubuntu, 16x16 viewBox)
 * styled as Ubuntu Yaru Glass + #E95420 press accent + #C7162B fail flash,
 * with a dimmed Suru "lock" state (lockedByReboot) when !secureFingerprint,
 * and a dynamic compensating black dim layer ONLY while fp_lhbm=1 is active
 * (works for both screen-on touch and screen-off synthetic LPWG LONG_DOWN).
 * PointHandler / TapHandler track interactions without stealing CoverPage swipes. */
Item {
    id: udfps

    property bool failedFlash: false
    property bool lockedByReboot: false

    signal lockedTapped()

    readonly property real centerX: udfps.width * 0.5
    readonly property real centerY: udfps.height * 0.9012

    // Linear compensating dim opacity: bl<=15 -> 0.80, bl>=200 -> 0.0
    // (panel0-backlight max=365; Powerd.highBrightnessModeEnabled tracks dummy
    //  /run/timelm-udfps-ring toggled by timelm-udfps-bridge ONLY during fp_lhbm=1)
    readonly property bool lhbmDimActive: !udfps.lockedByReboot && (pressHandler.active || Powerd.highBrightnessModeEnabled)
    readonly property real dimOpacity: 0.72

    function flashFail() {
        udfps.failedFlash = true;
        failFlashTimer.restart();
    }

    Timer {
        id: failFlashTimer
        interval: 350
        repeat: false
        onTriggered: udfps.failedFlash = false
    }

    // Compensating black dim layer behind the fingerprint circle (0ms on/off)
    Rectangle {
        anchors.fill: parent
        color: "#000000"
        opacity: udfps.lhbmDimActive ? udfps.dimOpacity : 0.0
        visible: udfps.lhbmDimActive
    }

    Rectangle {
        id: circle
        width: units.gu(7.6)
        height: units.gu(7.6)
        radius: width / 2
        opacity: udfps.lockedByReboot ? 0.65 : 1.0
        color: "#42181818"
        border.width: (!udfps.lockedByReboot && (udfps.failedFlash || pressHandler.active)) ? units.dp(2) : units.dp(1.2)
        border.color: udfps.lockedByReboot
                      ? "#40FFFFFF"
                      : (udfps.failedFlash ? "#C7162B" : (pressHandler.active ? "#E95420" : "#66FFFFFF"))
        x: udfps.centerX - width / 2
        y: udfps.centerY - height / 2

        PointHandler {
            id: pressHandler
            enabled: !udfps.lockedByReboot
            acceptedDevices: PointerDevice.TouchScreen | PointerDevice.Mouse
        }

        TapHandler {
            enabled: udfps.lockedByReboot
            acceptedDevices: PointerDevice.TouchScreen | PointerDevice.Mouse
            onTapped: {
                Haptics.play();
                udfps.lockedTapped();
            }
        }

        Image {
            visible: !udfps.lockedByReboot
            anchors.centerIn: parent
            width: units.gu(4.2)
            height: units.gu(4.2)
            sourceSize.width: Math.max(64, Math.round(width * 2))
            sourceSize.height: Math.max(64, Math.round(height * 2))
            smooth: true
            source: "data:image/svg+xml;utf8," + encodeURIComponent(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">' +
                '<path fill="#F7F7F7" d="m 8.074219 0 c -1.203125 -0.0117188 -2.40625 0.285156 -3.492188 0.890625 c -0.480469 0.269531 -0.652343 0.878906 -0.382812 1.359375 c 0.269531 0.484375 0.878906 0.65625 1.359375 0.386719 c 1.550781 -0.867188 3.4375 -0.847657 4.972656 0.050781 c 1.53125 0.898438 2.46875 2.535156 2.46875 4.3125 v 1 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -1 c 0 -0.019531 0 -0.039062 -0.003906 -0.054688 c -0.019532 -2.460937 -1.332032 -4.738281 -3.457032 -5.984374 c -1.070312 -0.628907 -2.265624 -0.9492192 -3.46875 -0.960938 z m -5.199219 2.832031 c -0.066406 0 -0.132812 0.007813 -0.195312 0.023438 c -0.257813 0.058593 -0.484376 0.21875 -0.625 0.445312 c -0.6875 1.109375 -1.054688 2.390625 -1.054688 3.699219 v 5.0625 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -5.0625 c 0 -0.933594 0.261719 -1.851562 0.753906 -2.644531 c 0.292969 -0.46875 0.148438 -1.082031 -0.320312 -1.375 c -0.167969 -0.105469 -0.363282 -0.15625 -0.558594 -0.148438 z m 5.125 0.167969 c -2.199219 0 -4 1.800781 -4 4 v 1 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -1 c 0 -1.117188 0.882812 -2 2 -2 s 2 0.882812 2 2 v 5 s 0.007812 0.441406 0.175781 0.941406 s 0.5 1.148438 1.117188 1.765625 c 0.390625 0.390625 1.023437 0.390625 1.414062 0 s 0.390625 -1.023437 0 -1.414062 c -0.382812 -0.382813 -0.550781 -0.734375 -0.632812 -0.984375 s -0.074219 -0.308594 -0.074219 -0.308594 v -5 c 0 -2.199219 -1.800781 -4 -4 -4 z m 0 3 c -0.550781 0 -1 0.449219 -1 1 v 5 s 0 0.59375 0.144531 1.320312 c 0.144531 0.726563 0.414063 1.652344 1.148438 2.386719 c 0.390625 0.390625 1.023437 0.390625 1.414062 0 s 0.390625 -1.023437 0 -1.414062 c -0.265625 -0.265625 -0.496093 -0.839844 -0.601562 -1.363281 c -0.105469 -0.523438 -0.105469 -0.929688 -0.105469 -0.929688 v -5 c 0 -0.550781 -0.449219 -1 -1 -1 z m -3 4 c -0.550781 0 -1 0.449219 -1 1 v 3 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -3 c 0 -0.550781 -0.449219 -1 -1 -1 z m 9 0 c -0.550781 0 -1 0.449219 -1 1 s 0.449219 1 1 1 s 1 -0.449219 1 -1 s -0.449219 -1 -1 -1 z m 0 0"/>' +
                '</svg>'
            )
        }

        Icon {
            visible: udfps.lockedByReboot
            anchors.centerIn: parent
            name: "lock"
            width: units.gu(3.6)
            height: units.gu(3.6)
            color: "#F7F7F7"
        }
    }
}
