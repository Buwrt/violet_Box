#!/usr/bin/env bash
# 本地编译 APK（本环境无 Android SDK / JDK 17，需在你自己的机器上跑）
set -euo pipefail
cd "$(dirname "$0")"

: "${ANDROID_HOME:=${ANDROID_SDK_ROOT:-}}"
if [[ -z "$ANDROID_HOME" ]]; then
  echo "✗ 未设置 ANDROID_HOME / ANDROID_SDK_ROOT" >&2
  echo "  先安装 Android SDK：commandlinetools + platforms;android-36 + build-tools;36.0.0" >&2
  exit 1
fi
export ANDROID_HOME ANDROID_SDK_ROOT="$ANDROID_HOME"

java_ver=$(java -version 2>&1 | sed -n '1s/.*version "\([0-9]*\).*/\1/p')
if [[ "$java_ver" =~ ^[0-9]+$ ]] && (( java_ver < 17 )); then
  echo "✗ AGP 9.1.1 需要 JDK 17+，当前是 JDK $java_ver" >&2
  exit 1
fi

echo "==> ./gradlew :app:assembleDebug"
./gradlew :app:assembleDebug --no-daemon

out=app/build/outputs/apk/debug/app-debug.apk
[[ -f "$out" ]] || { echo "✗ 未找到 $out" >&2; exit 1; }
cp -f "$out" ./VioletBox-expanded-debug.apk
echo "==> 产物：./VioletBox-expanded-debug.apk"
sha256sum ./VioletBox-expanded-debug.apk
echo
echo "注意：build.gradle.kts 里 release 用 debug 签名，覆盖安装官方包会失败，需先卸载旧版。"
