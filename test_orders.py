import json
import unittest
from decimal import Decimal
from pathlib import Path

from orders import Order, normalize

EXAMPLES = json.loads(Path(__file__).with_name("examples.json").read_text(encoding="utf-8"))


class OrderTests(unittest.TestCase):
    def test_examples(self):
        expected = [
            ("binance", "spot", "BTC/USDT", "101", "open", "0"),
            ("binance", "futures", "ETH/USDT", "102", "filled", "0.15"),
            ("bybit", "spot", "ETH/USDT", "103", "partial", "0.03"),
            ("bybit", "futures", "BTC/USDT", "104", "cancelled", "0.001"),
            ("okx", "spot", "BTC/USDT", "105", "filled", "0.007"),
            ("okx", "futures", "ETH/USDT", "106", "partial", "3"),
        ]
        self.assertEqual(len(EXAMPLES), len(expected))
        for args, values in zip(EXAMPLES, expected):
            with self.subTest(exchange=args[0], market=args[1]):
                result = normalize(*args)
                self.assertIsInstance(result.filled, Decimal)
                self.assertEqual(result, Order(*values[:-1], Decimal(values[-1])))

    def test_unknown_status(self):
        exchange, market, row = EXAMPLES[0]
        with self.assertRaises(ValueError):
            normalize(exchange, market, dict(row, status="UNKNOWN"))

    def test_new_pair_and_decimal_precision(self):
        row = {
            "symbol": "1000PEPEUSDT",
            "orderId": "00042",
            "orderStatus": "Filled",
            "cumExecQty": "123456789.123456789012345678901",
        }
        order = normalize("bybit", "spot", row)
        self.assertEqual(order.pair, "1000PEPE/USDT")
        self.assertEqual(order.order_id, "00042")
        self.assertEqual(order.status, "filled")
        self.assertEqual(order.filled, Decimal("123456789.123456789012345678901"))

    def test_additional_statuses_keep_filled_quantity(self):
        cases = [
            (EXAMPLES[1], {"status": "PARTIALLY_FILLED"}, "partial", "0.15"),
            (EXAMPLES[1], {"status": "CANCELED"}, "cancelled", "0.15"),
            (EXAMPLES[2], {"orderStatus": "New", "cumExecQty": "0"}, "open", "0"),
            (EXAMPLES[4], {"state": "live", "accFillSz": "0"}, "open", "0"),
            (EXAMPLES[5], {"state": "canceled"}, "cancelled", "3"),
        ]
        for (exchange, market, row), changes, status, filled in cases:
            with self.subTest(exchange=exchange, status=status):
                order = normalize(exchange, market, row | changes)
                self.assertEqual(order.status, status)
                self.assertEqual(order.filled, Decimal(filled))

    def test_invalid_filled_quantity(self):
        for args, field in [
            (EXAMPLES[0], "executedQty"),
            (EXAMPLES[2], "cumExecQty"),
            (EXAMPLES[5], "accFillSz"),
        ]:
            exchange, market, row = args
            for value in ("", "abc", "-0.01", "NaN", "sNaN", "Infinity", "-Infinity", None):
                with self.subTest(exchange=exchange, value=value):
                    with self.assertRaises(ValueError):
                        normalize(exchange, market, row | {field: value})

    def test_non_string_status(self):
        fields = {"binance": "status", "bybit": "orderStatus", "okx": "state"}
        for exchange, market, row in EXAMPLES:
            for status in ([], {}):
                with self.subTest(exchange=exchange, market=market, status=status):
                    with self.assertRaises(ValueError):
                        normalize(exchange, market, row | {fields[exchange]: status})

    def test_underscores_in_filled_quantity(self):
        fields = {"binance": "executedQty", "bybit": "cumExecQty", "okx": "accFillSz"}
        for exchange, market, row in EXAMPLES:
            for value in ("1__2", "1_2", "_12", "12_"):
                with self.subTest(exchange=exchange, market=market, value=value):
                    with self.assertRaises(ValueError):
                        normalize(exchange, market, row | {fields[exchange]: value})

    def test_missing_required_fields(self):
        for exchange, market, row in EXAMPLES:
            for field in row:
                with self.subTest(exchange=exchange, market=market, field=field):
                    incomplete = row.copy()
                    del incomplete[field]
                    with self.assertRaises(ValueError):
                        normalize(exchange, market, incomplete)

    def test_unknown_exchange_or_market(self):
        exchange, market, row = EXAMPLES[0]
        with self.assertRaises(ValueError):
            normalize("unknown", market, row)
        with self.assertRaises(ValueError):
            normalize(exchange, "margin", row)

    def test_statuses_are_exchange_specific(self):
        with self.assertRaises(ValueError):
            normalize("bybit", "spot", dict(EXAMPLES[2][2], orderStatus="NEW"))
        with self.assertRaises(ValueError):
            normalize("okx", "spot", dict(EXAMPLES[4][2], state="Cancelled"))


if __name__ == "__main__":
    unittest.main()
