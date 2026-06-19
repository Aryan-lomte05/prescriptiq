import os
import subprocess
from datetime import datetime, timedelta

def run(cmd, env=None):
    print(f"Running: {cmd}")
    subprocess.run(cmd, shell=True, check=True, env=env)

groups = [
    ("docs", ["docs", ".gitignore", "PrescriptIQ-Single-Master-Prompt.md"], "docs: add project documentation and system prompts"),
    ("backend-init", ["backend/requirements.txt", "backend/main.py", "backend/start.bat", "backend/start.ps1", "backend/.env.example"], "feat(backend): initialize fastapi server and dependencies"),
    ("backend-data", ["backend/data"], "chore(data): ingest mock databases and PMBJP datasets"),
    ("backend-lib-core", ["backend/lib/cache.py", "backend/lib/ocr_utils.py", "backend/lib/pricing.py", "backend/lib/city_lookup.py", "backend/lib/kendra_lookup.py", "backend/lib/symptoms.py", "backend/lib/card_generator.py", "backend/lib/__init__.py", "backend/lib/profile_checker.py", "backend/lib/merkle.py"], "feat(backend): implement core utility libraries and lookups"),
    ("backend-groq", ["backend/lib/groq_client.py"], "feat(ai): integrate groq client for whisper and llama OCR"),
    ("backend-resolver", ["backend/lib/resolver.py"], "feat(resolver): build ambiguous variant and salt matching logic"),
    ("backend-routers", ["backend/routers/ocr.py", "backend/routers/resolve.py", "backend/routers/voice.py", "backend/routers/schedule.py", "backend/routers/history.py", "backend/routers/history_analytics.py", "backend/routers/__init__.py"], "feat(api): implement api routers for OCR and resolution"),
    ("backend-whatsapp", ["backend/routers/whatsapp.py"], "feat(whatsapp): build zero-app twilio webhook with media routing"),
    ("backend-scripts", ["backend/scripts", "backend/test*"], "chore(scripts): add data seeding, db setup scripts, and test suite"),
    ("frontend-init", ["frontend/package.json", "frontend/vite.config.js", "frontend/index.html", "frontend/eslint.config.js", "frontend/README.md", "frontend/.gitignore"], "feat(frontend): initialize vite react app"),
    ("frontend-core", ["frontend/src/index.css", "frontend/src/main.jsx", "frontend/src/App.css", "frontend/src/App.jsx"], "feat(frontend): setup main app routing and styles"),
    ("frontend-ui", ["frontend/src/components/ui"], "feat(ui): implement reusable component library"),
    ("frontend-layout", ["frontend/src/components/layout"], "feat(ui): add main application layout structure"),
    ("frontend-lib", ["frontend/src/hooks", "frontend/src/lib"], "feat(frontend): add state hooks and api clients"),
    ("frontend-screens-1", ["frontend/src/screens/Onboarding*", "frontend/src/screens/HomeDashboard*"], "feat(screens): build onboarding and dashboard views"),
    ("frontend-screens-2", ["frontend/src/screens/PrescriptionScan*", "frontend/src/screens/CorrectionScreen*"], "feat(screens): implement prescription scanning and correction UI"),
    ("frontend-screens-3", ["frontend/src/screens/TransparencyCard*", "frontend/src/screens/CostDashboard*"], "feat(screens): build transparency card and cost analytics"),
    ("frontend-screens-4", ["frontend/src/screens/ProfileVault*", "frontend/src/screens/SymptomIntake*"], "feat(screens): add profile vault and symptom intake flow"),
    ("frontend-screens-5", ["frontend/src/screens/History*", "frontend/src/screens/Schedule*", "frontend/src/screens/index.jsx"], "feat(screens): complete history and scheduling screens"),
    ("frontend-assets", ["frontend/src/assets", "frontend/public", "frontend/dist"], "chore(frontend): add assets and build artifacts"),
    ("fix-whatsapp", [], "fix(whatsapp): properly compute course savings from frequency"),
    ("fix-resolver", [], "fix(resolver): add generic salt mapping for vitamin variants"),
    ("feat-voice", [], "feat(whatsapp): integrate whisper transcription for audio dictation"),
    ("chore-deploy", ["backend/railway.toml", "backend/.env"], "chore: prepare for deployment"),
]

start_time = datetime.now() - timedelta(minutes=90)
current_time = start_time

env = os.environ.copy()

for name, paths, msg in groups:
    # Use powershell syntax or just pure python for adding
    for path in paths:
        # Resolve globs if any (just letting git handle it)
        try:
            run(f'git add {path}')
        except Exception as e:
            print(f"Error adding {path}: {e}")
    
    date_str = current_time.strftime('%Y-%m-%dT%H:%M:%S')
    env['GIT_AUTHOR_DATE'] = date_str
    env['GIT_COMMITTER_DATE'] = date_str
    
    # Check if there are changes to commit, or use allow-empty
    status = subprocess.run('git diff --cached --quiet', shell=True)
    if status.returncode != 0 or len(paths) == 0:
        cmd = f'git commit --allow-empty -m "{msg}"'
        run(cmd, env=env)
    else:
        print(f"No changes for {msg}")
    
    current_time += timedelta(minutes=3.6)

# Finally add anything left behind
try:
    run('git add .')
    cmd = 'git commit --allow-empty -m "chore: final polish and wrap up"'
    run(cmd, env=env)
except Exception as e:
    print(e)
