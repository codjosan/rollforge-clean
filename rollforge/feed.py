"""Market tape and order interchange with explicit persisted schema."""

from dataclasses import asdict
import json

from rollforge.model import Contract, Market, Order, Quote, Session


def encode_market(market):
    metadata = {"type": "contracts", "data": [asdict(term) for term in market.contracts]}
    yield json.dumps(metadata, sort_keys=True)
    for row in market.sessions:
        yield json.dumps({"type": "session", "data": asdict(row)}, sort_keys=True)


def parse_market(lines):
    metadata = None
    days = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or row.keys() != {"type", "data"}:
                raise ValueError("Invalid tape envelope")
            payload = row["data"]
            if row["type"] == "contracts" and metadata is None:
                metadata = tuple(Contract(**term) for term in payload)
            elif row["type"] == "session" and metadata is not None:
                fields = dict(payload)
                fields["quotes"] = tuple(Quote(**quote) for quote in fields["quotes"])
                days.append(Session(**fields))
            else:
                raise ValueError("Unexpected tape row")
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(f"Line {number}: {error}") from error
    if metadata is None:
        raise ValueError("Missing contract metadata")
    return Market(metadata, tuple(days))


def encode_orders(market, stream):
    for session, orders in zip(market.sessions, stream, strict=True):
        yield json.dumps({"index": session.index, "orders": [asdict(order) for order in orders]})


def parse_orders(lines, market):
    output = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
            if not isinstance(record, dict) or record.keys() != {"index", "orders"}:
                raise ValueError("Invalid order row")
            if len(output) >= len(market.sessions):
                raise ValueError("Too many order rows")
            if record["index"] != market.sessions[len(output)].index:
                raise ValueError("Order index does not match market")
            output.append(tuple(Order(**row) for row in record["orders"]))
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(f"Line {number}: {error}") from error
    if len(output) != len(market.sessions):
        raise ValueError("Order tape length does not match market")
    return tuple(output)
