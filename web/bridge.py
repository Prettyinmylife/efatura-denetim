"""Called by engine.js after it has put the invoices into the browser's in-memory file system."""

import json
import os
import shutil
from pathlib import Path

from efatura_denetim.audit import audit
from efatura_denetim.reader import read_all
from efatura_denetim.report import as_data, write_csv

FOLDER = Path("/faturalar")
CSV = "/bulgular.csv"


def clear() -> None:
    os.chdir("/")
    shutil.rmtree(FOLDER, ignore_errors=True)
    Path(CSV).unlink(missing_ok=True)
    FOLDER.mkdir()


def check() -> str:
    os.chdir(FOLDER)  # so that the report names the files as the visitor knows them
    result = audit(read_all([Path(".")]))
    write_csv(result.findings, Path(CSV))
    return json.dumps(as_data(result) | {"cumle": result.summary()})
