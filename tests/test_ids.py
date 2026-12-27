import pytest

from efatura_denetim.ids import is_valid_tckn, is_valid_vkn


@pytest.mark.parametrize("value", ["1460415308", "7750409379"])
def test_published_tax_numbers_are_valid(value):
    assert is_valid_vkn(value)


def test_every_single_digit_typo_in_a_tax_number_is_caught():
    number = "7750409379"
    for i, original in enumerate(number):
        for digit in "0123456789":
            if digit != original:
                assert not is_valid_vkn(number[:i] + digit + number[i + 1 :])


@pytest.mark.parametrize("value", ["", "146041530", "14604153080", "14604153O8", "١٤٦٠٤١٥٣٠٨"])
def test_malformed_tax_numbers_are_invalid(value):
    assert not is_valid_vkn(value)


def test_citizen_number():
    assert is_valid_tckn("10000000146")
    assert not is_valid_tckn("10000000147")
    assert not is_valid_tckn("00000000000")
    assert not is_valid_tckn("1000000014")
