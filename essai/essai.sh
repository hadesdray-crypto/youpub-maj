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
if [ "$NOM" = "telephone" ]; then
  # Essai de la mise à jour : on part de la version publiée d'avant, l'appli doit se mettre à jour toute seule.
  curl -sL -o app629.apk https://github.com/hadesdray-crypto/youpub-maj/releases/download/v1.0.629/YouPub.apk
  ls -l app629.apk; sha256sum app629.apk
  adb install -r app629.apk
else
  adb install -r app.apk
  # Petit serveur de l'essai (adresse 10.0.2.2 vue du téléphone virtuel) : une vidéo en fichier et la même en direct découpé, en http.
  sudo apt-get install -y -qq ffmpeg > /dev/null 2>&1 || true
  mkdir -p srv/v
  ffmpeg -loglevel error -f lavfi -i testsrc=size=640x360:rate=25 -f lavfi -i sine=frequency=440 -t 120 -c:v libx264 -pix_fmt yuv420p -g 50 -c:a aac srv/v/film.mp4
  ffmpeg -loglevel error -i srv/v/film.mp4 -c copy -hls_time 4 -hls_list_size 0 -hls_segment_filename 'srv/v/seg%03d.ts' srv/v/direct.m3u8
  ls -l srv/v | head -8
  (cd srv && python3 -m http.server 8000 > ../sortie/serveur.txt 2>&1 &)
  sleep 2; curl -sI http://127.0.0.1:8000/v/film.mp4 | head -3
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
grep -i "youpub\|AndroidRuntime" sortie/logcat-complet.txt | tail -n 1500 > sortie/logcat.txt 2>/dev/null || true
rm -f sortie/logcat-complet.txt
exit 0
