"""Indian Rupee (INR) currency formatting and scale conversion utilities."""


def to_crores(amount_inr: float) -> float:
    """Convert INR amount to Crores (1 Cr = 10,000,000 INR)."""
    return float(amount_inr) / 10_000_000.0


def to_lakhs(amount_inr: float) -> float:
    """Convert INR amount to Lakhs (1 L = 100,000 INR)."""
    return float(amount_inr) / 100_000.0


def from_crores(amount_cr: float) -> float:
    """Convert Crores to INR."""
    return float(amount_cr) * 10_000_000.0


def from_lakhs(amount_l: float) -> float:
    """Convert Lakhs to INR."""
    return float(amount_l) * 100_000.0


def format_inr(amount: float, precision: int = 2) -> str:
    """Format an INR monetary value into human-readable Indian financial notation.

    Examples:
        format_inr(48_200_000) -> "₹4.82 Cr"
        format_inr(3_750_000)  -> "₹37.5 L"
        format_inr(45_000)     -> "₹45.0 K"
        format_inr(500)        -> "₹500"
        format_inr(0)          -> "₹0"
    """
    if amount is None:
        return "₹0"

    sign = "-" if amount < 0 else ""
    abs_amt = abs(float(amount))

    if abs_amt >= 10_000_000.0:
        cr = abs_amt / 10_000_000.0
        val_str = f"{cr:.{precision}f}".rstrip("0").rstrip(".") if precision > 0 else f"{cr:.0f}"
        return f"{sign}₹{val_str} Cr"

    if abs_amt >= 100_000.0:
        lakh = abs_amt / 100_000.0
        val_str = (
            f"{lakh:.{precision}f}".rstrip("0").rstrip(".")
            if precision > 0
            else f"{lakh:.0f}"
        )
        return f"{sign}₹{val_str} L"

    if abs_amt >= 1_000.0:
        k = abs_amt / 1_000.0
        val_str = f"{k:.{precision}f}".rstrip("0").rstrip(".") if precision > 0 else f"{k:.0f}"
        return f"{sign}₹{val_str} K"

    if abs_amt == 0.0:
        return "₹0"

    return f"{sign}₹{abs_amt:.{precision}f}".rstrip("0").rstrip(".")
