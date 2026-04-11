"""
Currency conversion via Nunchuk's built-in price feed.

Provides a module-level convert() function as a convenience so callers
that don't already hold a NunchukService instance don't need to create one.
"""

from services.nunchuk import _run_cli


async def convert(amount: float, from_currency: str, to_currency: str) -> float:
    """
    Convert between currencies using the Nunchuk CLI price feed.

    Args:
        amount:        Amount to convert.
        from_currency: Source currency code ("USD", "BTC", "sat", "INR", …)
        to_currency:   Target currency code.

    Returns:
        Converted amount as a float.

    Examples:
        await convert(10.0, "USD", "sat")   → 15432.0
        await convert(15432, "sat", "USD")  → 10.01
        await convert(0.001, "BTC", "USD")  → 64.50
    """
    data = await _run_cli(["currency", "convert", str(amount), from_currency, to_currency])
    return float(data.get("amount", data.get("result", 0.0)))
