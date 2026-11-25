"""One stable-input runner: validate approved auxiliary repair, then re-anchor P21."""
from pathlib import Path
import runpy
HERE=Path(__file__).resolve().parent
if __name__=='__main__':
    runpy.run_path(str(HERE/'repair/verify.py'),run_name='__main__')
    runpy.run_path(str(HERE/'verify.py'),run_name='__main__')
