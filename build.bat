@echo off
rem Builds the release app and installs it on the connected phone.
cd /d "%~dp0customer_app"
py fix_manifest.py || exit /b 1
call flutter build apk --release --dart-define=API_URL=https://arrival-rp1h.onrender.com --dart-define=GOOGLE_WEB_CLIENT_ID=993548371269-u702ma7fukjek4n3p0qavcqan26cvv9g.apps.googleusercontent.com || exit /b 1
"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" -d install -r build\app\outputs\flutter-apk\app-release.apk
