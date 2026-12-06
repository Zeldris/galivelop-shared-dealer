"""GVSDealer: núcleo y CLI `gvsd` (Python ≥3.10, solo la biblioteca estándar)."""

import os as _os
import sys as _sys

__version__ = "0.1.0.dev0"

# Instalado, la copia vendorizada de gart vive en `gvsd/_vendor/gart` (no hay un `gart` de primer nivel que choque con
# el real). Su carpeta va primera en `sys.path` para que `import gart` la encuentre. En el checkout no existe.
_VENDOR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "_vendor")
if _os.path.isdir(_os.path.join(_VENDOR, "gart")) and _VENDOR not in _sys.path:
    _sys.path.insert(0, _VENDOR)
