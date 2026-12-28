"""One audit from files to findings, shared by the command line and the web page."""

from collections.abc import Iterable
from dataclasses import dataclass

from .reader import Invoice, UnreadableFile
from .rules import ERROR, Finding, check_invoice, find_duplicates


@dataclass(frozen=True)
class Audit:
    invoices: list[Invoice]
    unreadable: list[UnreadableFile]
    findings: list[Finding]

    @property
    def errors(self) -> int:
        return sum(finding.severity == ERROR for finding in self.findings)

    @property
    def warnings(self) -> int:
        return len(self.findings) - self.errors

    @property
    def flawed(self) -> int:
        """How many invoices have at least one finding."""
        return len({(finding.source, finding.invoice) for finding in self.findings})

    def summary(self) -> str:
        if not self.findings:
            return f"{len(self.invoices)} fatura okundu, sorun bulunmadı."
        counts = [(self.errors, "hata"), (self.warnings, "uyarı")]
        found = ", ".join(f"{count} {name}" for count, name in counts if count)
        return f"{len(self.invoices)} fatura okundu, {self.flawed} tanesinde {found} var."


def audit(items: Iterable[Invoice | UnreadableFile]) -> Audit:
    invoices, unreadable = [], []
    for item in items:
        (unreadable if isinstance(item, UnreadableFile) else invoices).append(item)
    findings = [finding for invoice in invoices for finding in check_invoice(invoice)]
    return Audit(invoices, unreadable, findings + find_duplicates(invoices))
