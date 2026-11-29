#!/usr/bin/env python3
"""
Patch the DECODED AndroidManifest.xml in place to register ConfigServerActivity.

Why in place: the original app manifest declares hundreds of components (activities,
services, providers, receivers, permissions). Replacing the whole file with a short
hand-written manifest drops all of them and the app will not boot. So we only INSERT
our activity right before </application>, keeping everything else intact.

The activity is launched programmatically on first run by the smali patch
(z0/b.smali -> attachBaseContext, see patch_smali.py), so it does NOT need a LAUNCHER
intent-filter (that would create a second launcher icon).

Usage:
  python patch_manifest.py omlet-build/AndroidManifest.xml
"""
import re
import sys

ACTIVITY = (
    '        <activity\n'
    '            android:name="mobisocial.arcade.ConfigServerActivity"\n'
    '            android:exported="true"\n'
    '            android:theme="@style/Theme.AppCompat.Light.NoActionBar"\n'
    '            android:screenOrientation="portrait"\n'
    '            android:windowSoftInputMode="adjustResize" />\n'
)


def patch(path):
    with open(path, encoding="utf-8") as f:
        content = f.read()

    if "mobisocial.arcade.ConfigServerActivity" in content:
        print("Manifest already has ConfigServerActivity; nothing to do.")
        return True

    # Insert right before the LAST </application> tag.
    idx = content.rfind("</application>")
    if idx == -1:
        print("ERROR: </application> not found in manifest.")
        return False

    new_content = content[:idx] + ACTIVITY + content[idx:]
    with open(path, "w", encoding="utf-8") as f:
        f.write(new_content)
    print("ConfigServerActivity inserted into manifest (in place).")
    return True


if __name__ == "__main__":
    manifest = sys.argv[1] if len(sys.argv) > 1 else "omlet-build/AndroidManifest.xml"
    sys.exit(0 if patch(manifest) else 1)
