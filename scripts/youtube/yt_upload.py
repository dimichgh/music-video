"""publish.py (vendored from DAW Pro, unchanged), with uploads that survive a dropped or intercepted connection.

    python -u yt_upload.py --token T <publish.py args>          (validate | upload | verify; see publish.py)

The retry behaviour lives in yt_upload_patch.py: network and TLS failures retry on the same upload session, with
certificate checks on, for up to an hour.
"""
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yt_upload_patch  # noqa: E402,F401

PUB = str(Path(__file__).resolve().parent / "publish.py")
sys.argv = [PUB] + sys.argv[1:]
sys.path.insert(0, str(Path(PUB).parent))
runpy.run_path(PUB, run_name="__main__")
