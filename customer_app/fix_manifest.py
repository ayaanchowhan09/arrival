"""Release builds need the INTERNET permission in the main manifest."""
from pathlib import Path
m = Path(__file__).parent / "android/app/src/main/AndroidManifest.xml"
text = m.read_text(encoding="utf-8")
if "android.permission.INTERNET" not in text:
    m.write_text(text.replace("<application", '<uses-permission android:name="android.permission.INTERNET"/>\n    <application', 1), encoding="utf-8")
