from pathlib import Path
import subprocess,sys
h=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(h/"collect_suite.py")],stdout=(h/"collection.log").open("w"),stderr=subprocess.STDOUT,check=True)
subprocess.run([sys.executable,str(h/"offline.py"),str(h/"offline.xml")],check=True)
