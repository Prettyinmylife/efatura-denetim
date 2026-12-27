import zipfile
from decimal import Decimal

from builder import invoice, line

from efatura_denetim.reader import Invoice, UnreadableFile, read_all


def write(path, content):
    path.write_text(content, encoding="utf-8")
    return path


def test_reads_the_fields_of_an_invoice(tmp_path):
    [result] = read_all([write(tmp_path / "a.xml", invoice(lines=[line(discount="5.00", total="95.00")]))])
    assert (result.number, result.type_code, result.currency) == ("ABC2026000000001", "SATIS", "TRY")
    assert (result.supplier.tax_id, result.customer.scheme) == ("1460415308", "VKN")
    assert result.lines[0].allowances == Decimal("5.00")
    assert result.taxes[0].percent == 20
    assert result.payable == Decimal("120.00")


def test_reads_folders_and_archives(tmp_path):
    (tmp_path / "mart").mkdir()
    write(tmp_path / "mart" / "a.xml", invoice())
    with zipfile.ZipFile(tmp_path / "nisan.zip", "w") as archive:
        archive.writestr("b.xml", invoice(number="ABC2026000000002"))
        archive.writestr("fatura.pdf", b"%PDF")
    assert [i.number for i in read_all([tmp_path])] == ["ABC2026000000001", "ABC2026000000002"]


def test_reads_every_invoice_in_an_envelope(tmp_path):
    envelope = f"<Zarf>{invoice()}{invoice(number='ABC2026000000002')}</Zarf>"
    assert len(list(read_all([write(tmp_path / "zarf.xml", envelope)]))) == 2


def test_a_broken_file_does_not_stop_the_others(tmp_path):
    write(tmp_path / "a.xml", "<Invoice>")
    write(tmp_path / "b.xml", invoice())
    (tmp_path / "c.zip").write_bytes(b"not a zip")
    broken, good, broken_zip = read_all([tmp_path])
    assert isinstance(broken, UnreadableFile)
    assert isinstance(good, Invoice)
    assert isinstance(broken_zip, UnreadableFile)


def test_external_entities_are_refused(tmp_path):
    secret = write(tmp_path / "secret.txt", "gizli")
    attack = f'<!DOCTYPE x [<!ENTITY e SYSTEM "{secret.as_uri()}">]><Invoice>&e;</Invoice>'
    [result] = read_all([write(tmp_path / "a.xml", attack)])
    assert isinstance(result, UnreadableFile)
    assert "gizli" not in str(result)


def test_a_file_without_an_invoice_is_skipped(tmp_path):
    assert list(read_all([write(tmp_path / "yanit.xml", "<ApplicationResponse/>")])) == []
