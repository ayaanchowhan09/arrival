"""Run once from customer_app: copies google-services.json and adds the Gradle plugin."""
import shutil
from pathlib import Path

shutil.copy("../../../secrets/google-services.json", "android/app/google-services.json")

def patch(file, after, line):
    p = Path(file)
    text = p.read_text(encoding="utf-8")
    if "com.google.gms.google-services" in text:
        return
    assert after in text, f"Could not edit {file}"
    p.write_text(text.replace(after, after + "\n" + line, 1), encoding="utf-8")

patch("android/settings.gradle.kts", 'id("dev.flutter.flutter-plugin-loader") version "1.0.0"',
      '    id("com.google.gms.google-services") version "4.6.0" apply false')
patch("android/app/build.gradle.kts", 'id("com.android.application")', '    id("com.google.gms.google-services")')
m = Path("android/app/src/main/AndroidManifest.xml")
text = m.read_text(encoding="utf-8")
if "POST_NOTIFICATIONS" not in text:
    m.write_text(text.replace("<application", '<uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>\n    <application', 1), encoding="utf-8")
ignore = Path("../.gitignore")
old = ignore.read_text() if ignore.exists() else ""
if "google-services.json" not in old:
    ignore.write_text(old.rstrip() + "\ngoogle-services.json\n*firebase-key*.json\n*.csv\n")
print("Firebase setup done")
