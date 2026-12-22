import json
import os
from datetime import datetime, timezone
import requests
from fast_flights import FlightQuery, Passengers, create_query, get_flights

CONFIG_PATH = "config.json"
HISTORY_PATH = "history.json"


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def send_discord_alert(webhook_url: str, message: str):
    if not webhook_url:
        return
    resp = requests.post(webhook_url, json={"content": message}, timeout=15)
    resp.raise_for_status()


def main():
    cfg = load_json(CONFIG_PATH, {})
    history = load_json(HISTORY_PATH, [])

    flight = FlightQuery(
        date=cfg["date"],
        from_airport=cfg["from_airport"],
        to_airport=cfg["to_airport"],
        max_stops=cfg.get("max_stops"),
    )

    query = create_query(
        flights=[flight],
        passengers=Passengers(adults=1),
        trip=cfg.get("trip", "one-way"),
        seat=cfg.get("seat", "economy"),
        currency=cfg.get("currency", "GBP"),
        max_price=cfg.get("max_price"),
    )

    try:
        result = get_flights(query)
    except Exception as exc:
        print(f"Fetch/parse failed ({type(exc).__name__}): {exc}")
        return
    
    flights = getattr(result, "flights", []) or []

    parsed_prices = []
    for item in flights:
        price_val = getattr(item, "price", None)
        if isinstance(price_val, (int, float)):
            parsed_prices.append(float(price_val))
        elif isinstance(price_val, str):
            digits = "".join(ch for ch in price_val if ch.isdigit() or ch == ".")
            if digits:
                try:
                    parsed_prices.append(float(digits))
                except ValueError:
                    pass

    lowest = min(parsed_prices) if parsed_prices else None
    entry = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "route": f"{cfg['from_airport']}->{cfg['to_airport']}",
        "date": cfg["date"],
        "seat": cfg.get("seat", "economy"),
        "lowest_price": lowest,
        "results_count": len(flights),
    }
    history.append(entry)

    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    max_price = cfg.get("max_price")

    if lowest is not None and max_price is not None and lowest <= max_price:
        msg = (
            f"Flight deal alert: **{cfg['from_airport']} → {cfg['to_airport']}** "
            f"on `{cfg['date']}` ({cfg.get('seat', 'economy')}) hit **{lowest} {cfg.get('currency', 'GBP')}** "
            f"(target: <= {max_price})."
        )
        send_discord_alert(webhook_url, msg)
        print(msg)
    else:
        print(f"Checked {entry['route']} on {entry['date']}; lowest={lowest}")


if __name__ == "__main__":
    main()
