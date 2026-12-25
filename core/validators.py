"""Field validators shared by the batch pipeline and online claims (D6)."""

import re

# Current UK style: two letters, two digits, three letters, e.g. "AB34 CDE".
_REGISTRATION = re.compile(r"[A-Z]{2}[0-9]{2} ?[A-Z]{3}")


def valid_registration(registration: str) -> bool:
    """True when the text has the UK format. Case and the middle space do not matter."""
    return _REGISTRATION.fullmatch(registration.strip().upper()) is not None
