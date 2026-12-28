import json
from decimal import Decimal
from pathlib import Path
from xml.etree.ElementTree import fromstring

from builder import invoice

from efatura_denetim.cli import main
from efatura_denetim.reader import parse_invoice
from efatura_denetim.report import vat_summary


def write(folder, name, **changes):
    (folder / name).write_text(invoice(**changes), encoding="utf-8")


def test_clean_folder(tmp_path, capsys):
    write(tmp_path, "a.xml")
    assert main([str(tmp_path)]) == 0
    assert "1 fatura okundu, sorun bulunmadı." in capsys.readouterr().out


def test_errors_set_the_exit_code_and_reach_the_csv(tmp_path, capsys):
    write(tmp_path, "a.xml", payable="121.00")
    report = tmp_path / "bulgular.csv"
    assert main([str(tmp_path), "--csv", str(report)]) == 1
    assert "ODENECEK_TUTAR" in capsys.readouterr().out
    header, row = report.read_text(encoding="utf-8-sig").splitlines()
    assert header == "dosya;fatura_no;onem;kural;aciklama"
    assert "ABC2026000000001;HATA;ODENECEK_TUTAR;120,00 olmalı, 121,00 yazılmış" in row


def test_json_has_the_findings_unreadable_files_and_exact_amounts(tmp_path):
    write(tmp_path, "a.xml", payable="121.00")
    (tmp_path / "b.xml").write_text("<Invoice>", encoding="utf-8")
    report = tmp_path / "rapor.json"
    assert main([str(tmp_path), "--json", str(report)]) == 1
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["ozet"] == {"fatura": 1, "hata": 1, "uyari": 0}
    assert data["bulgular"] == [
        {
            "dosya": str(tmp_path / "a.xml"),
            "fatura_no": "ABC2026000000001",
            "onem": "HATA",
            "kural": "ODENECEK_TUTAR",
            "aciklama": "120,00 olmalı, 121,00 yazılmış",
        }
    ]
    assert len(data["okunamayan"]) == 1 and "b.xml" in data["okunamayan"][0]
    assert data["kdv"] == [{"ay": "2026-03", "oran": "20", "matrah": "100.00", "vergi": "20.00"}]


def test_json_is_written_even_when_nothing_could_be_read(tmp_path):
    (tmp_path / "a.xml").write_text("<Invoice>", encoding="utf-8")
    report = tmp_path / "rapor.json"
    assert main([str(tmp_path), "--json", str(report)]) == 2
    assert json.loads(report.read_text(encoding="utf-8"))["ozet"]["fatura"] == 0


def test_text_from_an_invoice_cannot_become_a_formula(tmp_path):
    write(tmp_path, "a.xml", number="=1+1")
    report = tmp_path / "bulgular.csv"
    main([str(tmp_path / "a.xml"), "--csv", str(report)])
    assert ";'=1+1;" in report.read_text(encoding="utf-8-sig")


def test_warnings_alone_do_not_fail(tmp_path, capsys):
    write(tmp_path, "a.xml", number="ABC2025000000001")
    assert main([str(tmp_path)]) == 0
    assert "1 fatura okundu, 1 tanesinde 1 uyarı var." in capsys.readouterr().out


def test_nothing_to_check(tmp_path, capsys):
    assert main([str(tmp_path)]) == 2
    assert main([str(tmp_path / "yok")]) == 2
    assert "Bulunamadı" in capsys.readouterr().err


def test_an_unreadable_file_is_not_reported_as_clean(tmp_path, capsys):
    write(tmp_path, "a.xml")
    (tmp_path / "b.xml").write_text("<Invoice>", encoding="utf-8")
    assert main([str(tmp_path)]) == 1
    assert "b.xml" in capsys.readouterr().err


def test_vat_summary_subtracts_returns_and_converts_currency():
    invoices = [
        parse_invoice(fromstring(invoice(**changes)), "a.xml")
        for changes in (
            {},
            dict(type_code="IADE"),
            dict(currency="USD", exchange_rate="40"),
            dict(currency="EUR"),  # no rate: left out
            dict(issue_date="2026-04-01"),
        )
    ]
    assert vat_summary(invoices) == {
        ("2026-03", Decimal(20)): (Decimal(4000), Decimal(800)),
        ("2026-04", Decimal(20)): (Decimal(100), Decimal(20)),
    }


def test_samples_in_the_repository(capsys):
    samples = Path(__file__).parent.parent / "ornekler"
    assert main([str(samples)]) == 1
    output = capsys.readouterr().out
    assert [rule for rule in ("SATIR_TUTARI", "ODENECEK_TUTAR", "KIMLIK_NO", "MUKERRER") if rule in output] == [
        "SATIR_TUTARI",
        "ODENECEK_TUTAR",
        "KIMLIK_NO",
        "MUKERRER",
    ]
    assert "4 fatura okundu, 3 tanesinde 4 hata, 0 uyarı var." in output
