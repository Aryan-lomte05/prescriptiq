"""
Checkout all frontend files and docs from origin/divyanshi onto the current Aryan branch.
This is a selective checkout — we only take what Divyanshi changed, preserving our backend.
"""
import subprocess
import sys

# All frontend/docs paths that differ on Divyanshi's branch (from git diff output)
DIVYANSHI_PATHS = [
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/src/App.jsx",
    "frontend/src/index.css",
    "frontend/src/components/layout/MainLayout.css",
    "frontend/src/components/layout/MainLayout.jsx",
    "frontend/src/components/ui/AdherenceCalendarStrip.css",
    "frontend/src/components/ui/AdherenceCalendarStrip.jsx",
    "frontend/src/components/ui/AllergyBanner.css",
    "frontend/src/components/ui/AllergyBanner.jsx",
    "frontend/src/components/ui/Badge.css",
    "frontend/src/components/ui/Card.css",
    "frontend/src/components/ui/Card.jsx",
    "frontend/src/components/ui/Input.jsx",
    "frontend/src/components/ui/SourceTag.css",
    "frontend/src/lib/adherence.js",
    "frontend/src/lib/i18n.jsx",
    "frontend/src/screens/CaretakerAccess.css",
    "frontend/src/screens/CaretakerAccess.jsx",
    "frontend/src/screens/CorrectionScreen.jsx",
    "frontend/src/screens/HomeDashboard.css",
    "frontend/src/screens/HomeDashboard.jsx",
    "frontend/src/screens/OnboardingScreen.jsx",
    "frontend/src/screens/PrescriptionScan.css",
    "frontend/src/screens/PrescriptionScan.jsx",
    "frontend/src/screens/ProfileVault.jsx",
    "frontend/src/screens/SymptomIntake.css",
    "frontend/src/screens/SymptomIntake.jsx",
    "frontend/src/screens/TransparencyCard.css",
    "frontend/src/screens/TransparencyCard.jsx",
    "frontend/src/screens/index.jsx",
    "docs/adherence-timeline-spec.md",
]

def run(cmd):
    print(f"  > {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"    WARN: {result.stderr.strip()}")
    else:
        print(f"    OK")
    return result.returncode == 0

print("Checking out Divyanshi's frontend files onto Aryan branch...")
success = 0
fail = 0
for path in DIVYANSHI_PATHS:
    ok = run(["git", "checkout", "origin/divyanshi", "--", path])
    if ok:
        success += 1
    else:
        fail += 1

print(f"\nDone: {success} files checked out, {fail} failures.")
print("Now stage and commit these changes.")
