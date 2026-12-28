import argparse
import sys
from pathlib import Path

from .audit import audit
from .reader import read_all
from .report import findings_text, vat_summary_text, write_csv, write_json


def main(argv: list[str] | None = None) -> int:
    """Exit code: 0 clean, 1 errors found, 2 nothing could be checked."""
    parser = argparse.ArgumentParser(
        prog="efatura-denetim",
        description="UBL-TR e-fatura dosyalarında hesap, kimlik ve mükerrer kayıt hatalarını bulur.",
    )
    parser.add_argument("yol", nargs="+", type=Path, help="XML dosyası, ZIP arşivi ya da klasör")
    parser.add_argument("--csv", type=Path, metavar="DOSYA", help="bulguları Excel'de açılan bir CSV'ye yaz")
    parser.add_argument("--json", type=Path, metavar="DOSYA", help="sonucu başka programlar için JSON olarak yaz")
    parser.add_argument("--kdv", action="store_true", help="aylık KDV özetini de göster")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    if missing := [path for path in args.yol if not path.exists()]:
        print(f"Bulunamadı: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2

    result = audit(read_all(args.yol))
    for error in result.unreadable:
        print(f"Okunamadı: {error}", file=sys.stderr)
    if args.json:
        write_json(result, args.json)
    if not result.invoices:
        print("Denetlenecek fatura bulunamadı.", file=sys.stderr)
        return 2

    if result.findings:
        print(findings_text(result.findings), end="\n\n")
    if args.kdv:
        print(vat_summary_text(result.invoices), end="\n\n")
    if args.csv:
        write_csv(result.findings, args.csv)
    print(result.summary())
    return 1 if result.errors or result.unreadable else 0
