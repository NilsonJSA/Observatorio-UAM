
from .settings import *

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory


# Base de datos temporal exclusiva para pruebas.
_DIRECTORIO_PRUEBAS = TemporaryDirectory(
    prefix="astrouam_tests_"
)

DATABASES = deepcopy(DATABASES)

DATABASES["default"]["TEST"] = {
    **DATABASES["default"].get("TEST", {}),
    "NAME": str(
        Path(_DIRECTORIO_PRUEBAS.name)
        / "test_astrouam.sqlite3"
    ),
}
