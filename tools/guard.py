"""The Buffer guard as one file, so a hook can start it from any folder. See mos/guard.py."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["MOS_ROOT"] = str(ROOT)
sys.path.insert(0, str(ROOT))
from mos.guard import main  # noqa: E402

sys.exit(main())
