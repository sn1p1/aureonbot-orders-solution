from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Order:
    exchange: str
    market: str
    pair: str
    order_id: str
    status: str
    filled: Decimal


@dataclass(frozen=True)
class _OrderFormat:
    symbol_key: str
    id_key: str
    status_key: str
    filled_key: str
    statuses: dict[str, str]
    suffixes: dict[str, str]


_FORMATS = {
    "binance": _OrderFormat(
        "symbol", "orderId", "status", "executedQty",
        statuses={
            "NEW": "open",
            "PARTIALLY_FILLED": "partial",
            "FILLED": "filled",
            "CANCELED": "cancelled",
        },
        suffixes={"spot": "USDT", "futures": "USDT"},
    ),
    "bybit": _OrderFormat(
        "symbol", "orderId", "orderStatus", "cumExecQty",
        statuses={
            "New": "open",
            "PartiallyFilled": "partial",
            "Filled": "filled",
            "Cancelled": "cancelled",
        },
        suffixes={"spot": "USDT", "futures": "USDT"},
    ),
    "okx": _OrderFormat(
        "instId", "ordId", "state", "accFillSz",
        statuses={
            "live": "open",
            "partially_filled": "partial",
            "filled": "filled",
            "canceled": "cancelled",
        },
        suffixes={"spot": "-USDT", "futures": "-USDT-SWAP"},
    ),
}


def _parse_filled(value: str) -> Decimal:
    if not isinstance(value, str):
        raise ValueError("Filled quantity must be a string")
    # Decimal silently removes underscores, even in strings such as "1__2".
    if "_" in value:
        raise ValueError(f"Invalid filled quantity: {value!r}")
    try:
        filled = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid filled quantity: {value!r}") from exc
    if not filled.is_finite() or filled < 0:
        raise ValueError("Filled quantity must be finite and non-negative")
    return filled


def normalize(exchange: str, market: str, row: dict) -> Order:
    spec = _FORMATS.get(exchange)
    if spec is None:
        raise ValueError(f"Unknown exchange: {exchange!r}")
    suffix = spec.suffixes.get(market)
    if suffix is None:
        raise ValueError(f"Unknown market: {market!r}")

    try:
        symbol = row[spec.symbol_key]
        order_id = row[spec.id_key]
        raw_status = row[spec.status_key]
        quantity = row[spec.filled_key]
    except KeyError as exc:
        raise ValueError(f"Missing {exchange} order field: {exc}") from exc

    if not isinstance(raw_status, str):
        raise ValueError("Order status must be a string")
    status = spec.statuses.get(raw_status)
    if status is None:
        raise ValueError(f"Unknown {exchange} order status: {raw_status!r}")

    return Order(
        exchange=exchange,
        market=market,
        pair=symbol.removesuffix(suffix) + "/USDT",
        order_id=str(order_id),
        status=status,
        filled=_parse_filled(quantity),
    )
