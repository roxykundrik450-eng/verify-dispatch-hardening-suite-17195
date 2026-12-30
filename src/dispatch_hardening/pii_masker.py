"""Contact field presentation for manifests and driver handouts.

Manifest rows travel to the finance desk and to partner depots, and
the handout printer needs a phone number a driver can dial from the
cab. This module owns how phone and address values are rendered on
those documents so every export formats them the same way.
"""


def phone_digits(phone):
    """Return only the digit characters of a phone value."""
    if not phone:
        return ""
    return "".join(ch for ch in str(phone) if ch.isdigit())


def last_four(phone):
    """Return the final four digits of a phone value."""
    digits = phone_digits(phone)
    return digits[-4:] if len(digits) >= 4 else digits


def city_of(address):
    """Return the city portion after the final comma, if present."""
    if not address:
        return address
    parts = [part.strip() for part in str(address).split(",")]
    return parts[-1] if parts else address


def street_of(address):
    """Return the street portion before the first comma."""
    if not address:
        return address
    return str(address).split(",", 1)[0].strip()


def format_phone(phone):
    """Render a phone value for a manifest row."""
    return phone


def format_address(address):
    """Render an address value for a manifest row."""
    return address


def format_contact(phone, address):
    """Render the pair of contact fields for one manifest row."""
    return format_phone(phone), format_address(address)


def contact_present(shipment):
    """Return True when a shipment still carries contact fields."""
    return bool(shipment.get("phone") or shipment.get("address"))


def dialable(phone):
    """Return True when a phone value has enough digits to dial."""
    return len(phone_digits(phone)) >= 7
