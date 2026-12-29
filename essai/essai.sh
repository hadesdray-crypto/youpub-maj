#!/usr/bin/env bash
# Lancé dans l'appareil virtuel. Tout ce qui sort va dans « sortie », chiffré ensuite.
set -u
NOM="$1"; P=fr.hadesdray.youpub
mkdir -p sortie
{
adb wait-for-device
adb shell input keyevent KEYCODE_WAKEUP; adb shell wm dismiss-keyguard || true
adb shell settings put system accelerometer_rotation 0
adb shell settings put secure immersive_mode_confirmations confirmed || true
if true; then
  adb install -r app.apk
fi
adb root; sleep 4; adb wait-for-device
# Version concepteur (comme le code des grands), pour passer l'écran de verrouillage de l'appli.
adb shell "D=/data/data/$P; mkdir -p \$D/shared_prefs; printf '<?xml version=\"1.0\" encoding=\"utf-8\" standalone=\"yes\" ?>\n<map><boolean name=\"owner\" value=\"true\" /></map>\n' > \$D/shared_prefs/youpub_licence.xml; U=\$(stat -c %u \$D); chown -R \$U:\$U \$D/shared_prefs; chmod 660 \$D/shared_prefs/youpub_licence.xml; restorecon -R \$D/shared_prefs || true"
adb logcat -G 16M || true
adb logcat -c
} > sortie/preparation.txt 2>&1
pip install --break-system-packages pillow > /dev/null 2>&1 || pip install pillow > /dev/null 2>&1 || true
timeout 3900 python3 essai/robot.py sortie "$NOM" > sortie/robot-sortie.txt 2>&1 || true
adb logcat -d -v time > sortie/logcat-complet.txt 2>&1 || true
grep -n "FATAL EXCEPTION" -A 30 sortie/logcat-complet.txt > sortie/plantages.txt 2>/dev/null || true
grep -i "youpub\|AndroidRuntime\|sherpa\|onnx\|F/DEBUG\|F/libc" sortie/logcat-complet.txt | tail -n 2500 > sortie/logcat.txt 2>/dev/null || true
rm -f sortie/logcat-complet.txt
exit 0
# Le petit serveur est arrêté, sinon l'étape ne se termine jamais.
pkill -f "http.server 8000" || true
