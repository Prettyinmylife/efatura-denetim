"""Check digits of Turkish tax (VKN) and citizen (TCKN) numbers."""

# Placeholders allowed in place of a real number: a retail customer without a TCKN, a customer abroad.
PLACEHOLDERS = {"11111111111", "2222222222"}


def is_valid_vkn(value: str) -> bool:
    if len(value) != 10 or not (value.isascii() and value.isdigit()):
        return False
    total = 0
    for i, char in enumerate(value[:9]):
        shifted = (int(char) + 9 - i) % 10
        weighted = shifted * 2 ** (9 - i) % 9
        total += 9 if shifted and not weighted else weighted
    return (10 - total % 10) % 10 == int(value[9])


def is_valid_tckn(value: str) -> bool:
    if len(value) != 11 or not (value.isascii() and value.isdigit()) or value[0] == "0":
        return False
    d = [int(char) for char in value]
    tenth = (7 * sum(d[0:9:2]) - sum(d[1:8:2])) % 10
    return d[9] == tenth and d[10] == sum(d[:10]) % 10
