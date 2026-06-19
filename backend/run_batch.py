"""
run_batch.py - simple runner for batch_eval that avoids PowerShell quoting issues
"""
import sys
sys.argv = [
    'batch_eval.py',
    '--zip', r'C:\Users\Aryan\Downloads\archive (2).zip',
    '--api', 'http://localhost:8000',
    '--out', r'e:\Hackathons\PrescriptIQ\backend\batch_eval_results.json',
]

import importlib.util, pathlib
spec = importlib.util.spec_from_file_location("batch_eval", pathlib.Path(__file__).parent / "scripts" / "batch_eval.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
mod.main()
