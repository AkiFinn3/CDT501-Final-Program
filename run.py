"""Re-extract source PDF, run all methods, then verify report consistency."""
import os, subprocess, sys
from pathlib import Path
root=Path(__file__).resolve().parent
env=dict(os.environ,PYTHONIOENCODING="utf-8")
subprocess.run([sys.executable,str(root/"scripts/run_evaluation.py"),*sys.argv[1:]],check=True,env=env)
subprocess.run([sys.executable,str(root/"scripts/verify_report.py")],check=True,env=env)
