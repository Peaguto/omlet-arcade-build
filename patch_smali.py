#!/usr/bin/env python3
"""
Patch the Application base class (z0/b.smali) to launch ConfigServerActivity
on first run, from attachBaseContext.

The injected code needs 3 scratch registers. The target method is declared
with ".locals N" (z0/b uses ".locals 0"), so we MUST raise the register count,
otherwise ART rejects the class at load time with:
    VerifyError: register index out of range
We bump ".locals N" to ".locals N+3" and use the three new registers (vN..vN+2),
which never collide with the method's existing locals (v0..vN-1) or its params
(p-notation is remapped automatically when .locals grows).

Used by the GitHub Actions workflow.
"""

import re
import sys
import os


def patch_application_class(smali_path):
    if not os.path.exists(smali_path):
        print(f"ERROR: File not found: {smali_path}")
        return False

    with open(smali_path, "r", encoding="utf-8") as f:
        content = f.read()

    if "ConfigServerActivity" in content:
        print("Already patched")
        return True

    match = re.search(
        r'(\.method protected attachBaseContext\(Landroid/content/Context;\)V\s*\n)(.*?)(\.end method)',
        content, re.DOTALL)
    if not match:
        print("ERROR: Could not find attachBaseContext method")
        return False

    body = match.group(2)

    # Raise the local register count by 3 and pick the three new scratch regs.
    mloc = re.search(r'\.locals (\d+)', body)
    if not mloc:
        print("ERROR: attachBaseContext does not use .locals (uses .registers?) — needs manual handling")
        return False
    n = int(mloc.group(1))
    if n + 2 > 15:
        print(f"ERROR: .locals {n} too high; invoke-* needs regs <= 15. Manual handling required.")
        return False
    s0, s1, s2 = f"v{n}", f"v{n + 1}", f"v{n + 2}"
    body = body.replace(f".locals {n}", f".locals {n + 3}", 1)

    # Insert right after the super.attachBaseContext() call.
    super_match = re.search(
        r'invoke-super \{p0, p1\}, L[^;]+;->attachBaseContext\(Landroid/content/Context;\)V', body)
    if not super_match:
        print("ERROR: Could not find super.attachBaseContext")
        return False
    insert_pos = super_match.end()

    patch_code = f"""
    # ---- ConfigServerActivity Launch Patch ----
    invoke-static {{p0}}, Lmobisocial/arcade/ConfigServerActivity;->isConfigured(Landroid/content/Context;)Z
    move-result {s0}
    if-nez {s0}, :config_already_set
    new-instance {s1}, Landroid/content/Intent;
    const-class {s2}, Lmobisocial/arcade/ConfigServerActivity;
    invoke-direct {{{s1}, p0, {s2}}}, Landroid/content/Intent;-><init>(Landroid/content/Context;Ljava/lang/Class;)V
    const/high16 {s2}, 0x10000000
    invoke-virtual {{{s1}, {s2}}}, Landroid/content/Intent;->setFlags(I)Landroid/content/Intent;
    invoke-virtual {{p0, {s1}}}, Landroid/app/Application;->startActivity(Landroid/content/Intent;)V
    :config_already_set
    # ---- End Patch ----
"""

    body = body[:insert_pos] + patch_code + body[insert_pos:]
    new_content = content[:match.start(2)] + body + content[match.end(2):]
    with open(smali_path, "w", encoding="utf-8") as f:
        f.write(new_content)
    print(f"Patched successfully (.locals {n} -> {n + 3}, scratch {s0}/{s1}/{s2})")
    return True


if __name__ == "__main__":
    smali_file = sys.argv[1] if len(sys.argv) > 1 else "omlet-build/smali/z0/b.smali"
    sys.exit(0 if patch_application_class(smali_file) else 1)
