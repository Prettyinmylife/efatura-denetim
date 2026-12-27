import argparse
import sys
from pathlib import Path

from .reader import UnreadableFile, read_all
from .report import findings_text, vat_summary_text, write_csv
from .rules import ERROR, check_invoice, find_duplicates


def main(argv: list[str] | None = None) -> int:
    """Exit code: 0 clean, 1 errors found, 2 nothing could be checked."""
    parser = argparse.ArgumentParser(
        prog="efatura-denetim",
        description="UBL-TR e-fatura dosyalarında hesap, kimlik ve mükerrer kayıt hatalarını bulur.",
    )
    parser.add_argument("yol", nargs="+", type=Path, help="XML dosyası, ZIP arşivi ya da klasör")
    parser.add_argument("--csv", type=Path, metavar="DOSYA", help="bulguları Excel'de açılan bir CSV'ye yaz")
    parser.add_argument("--kdv", action="store_true", help="aylık KDV özetini de göster")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    if missing := [path for path in args.yol if not path.exists()]:
        print(f"Bulunamadı: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2

    invoices, unreadable = [], []
    for item in read_all(args.yol):
        (unreadable if isinstance(item, UnreadableFile) else invoices).append(item)
    for error in unreadable:
        print(f"Okunamadı: {error}", file=sys.stderr)
    if not invoices:
        print("Denetlenecek fatura bulunamadı.", file=sys.stderr)
        return 2

    findings = [finding for invoice in invoices for finding in check_invoice(invoice)] + find_duplicates(invoices)
    if findings:
        print(findings_text(findings), end="\n\n")
    if args.kdv:
        print(vat_summary_text(invoices), end="\n\n")
    if args.csv:
        write_csv(findings, args.csv)

    errors = sum(finding.severity == ERROR for finding in findings)
    flawed = len({(finding.source, finding.invoice) for finding in findings})
    print(f"{len(invoices)} fatura okundu, {flawed} tanesinde {errors} hata, {len(findings) - errors} uyarı var.")
    return 1 if errors or unreadable else 0
