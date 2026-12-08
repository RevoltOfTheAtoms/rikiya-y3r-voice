"""Locations of the tools and game data the pipeline reads.

Every path can be overridden with the environment variable named next to it. Relative defaults are resolved
against RIKIYA_WORK (default: the current directory), the working folder that holds Applio, vgmstream and the data.
"""

import os
from pathlib import Path


def _path(var: str, default: str | Path) -> Path:
    return Path(os.environ.get(var, default))


WIN = os.name == "nt"
WORK = _path("RIKIYA_WORK", ".")
APPLIO = _path("APPLIO_DIR", WORK / "applio")
APPLIO_PYTHON = _path("APPLIO_PYTHON", APPLIO / ("env/Scripts/python.exe" if WIN else "env/bin/python"))
RMVPE_WEIGHTS = _path("RMVPE_WEIGHTS", APPLIO / "rvc/models/predictors/rmvpe.pt")
VGMSTREAM = _path("VGMSTREAM", WORK / "tools_vgmstream" / ("vgmstream-cli.exe" if WIN else "vgmstream-cli"))

STEAM = "C:/Program Files (x86)/Steam/steamapps/common"
K3_DIR = _path("K3_DIR", f"{STEAM}/YakuzaKiwami3")
K3_DATA = K3_DIR / "runtime/media/data"
K3_STREAM = K3_DATA / "stream"
Y3_DIR = _path("Y3_DIR", f"{STEAM}/Yakuza 3")

RVC_MODEL = _path("RVC_MODEL", APPLIO / "logs/rikiya_y3v2/rikiya_y3v2_300e_8400s.pth")
RVC_INDEX_FILE = _path("RVC_INDEX_FILE", APPLIO / "logs/rikiya_y3v2/rikiya_y3v2.index")
RIKIYA_REF_DIR = _path("RIKIYA_REF_DIR", WORK / "dataset_v3")  # clean Y3R Rikiya lines: the voice reference

# Approved conversion settings (chosen by ear, 2026-12-06).
RVC_SETTINGS = {"index_rate": 0.4, "protect": 0.35, "f0_method": "fcpe"}

RIKIYA_SPEAKER_ID = "148"  # speaker id of Rikiya in K3's subtitle tables
