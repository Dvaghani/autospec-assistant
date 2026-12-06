from pathlib import Path
from urllib.request import urlretrieve

BASE = "https://www.autosar.org/fileadmin/standards/R26-11/CP/"
NAMES = ["AUTOSAR_CP_SWS_NVRAMManager", "AUTOSAR_CP_SWS_FlashEEPROMEmulation",
         "AUTOSAR_CP_SWS_MemoryAbstractionInterface", "AUTOSAR_CP_SWS_DiagnosticEventManager"]

raw = Path("data/raw")
raw.mkdir(parents=True, exist_ok=True)
for name in NAMES:
    dest = raw / f"{name}.pdf"
    if not dest.exists():
        print("Downloading", name)
        tmp = dest.with_suffix(".part")
        urlretrieve(BASE + name + ".pdf", tmp)
        tmp.rename(dest)