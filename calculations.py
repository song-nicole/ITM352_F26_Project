#Python file for calculations used in the project
#For tracking expenses, comparing to budget, calculating total costs, and bill splitting

from flask import Flask, render_template, request, redirect, session, url_for
import json
from math import isfinite
from decimal import Decimal, InvalidOperation
import os
import ssl
from time import time
from urllib.error import URLError
from urllib.request import Request, urlopen

CURRENCY_OPTIONS = (
    ("USD", "United States"),
    ("EUR", "Euro Area"),
    ("CAD", "Canada"),
    ("GBP", "United Kingdom"),
    ("JPY", "Japan"),
    ("AUD", "Australia"),
    ("NZD", "New Zealand"),
    ("CHF", "Switzerland"),
    ("MXN", "Mexico"),
)
SUPPORTED_CURRENCIES = tuple(code for code, _ in CURRENCY_OPTIONS)
CURRENCY_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "CAD": "C$",
    "GBP": "£",
    "JPY": "¥",
    "AUD": "A$",
    "NZD": "NZ$",
    "CHF": "CHF ",
    "MXN": "MX$",
}
EXCHANGE_RATE_URL = "https://open.er-api.com/v6/latest/USD"
_exchange_rates = {}
_exchange_rates_expire_at = 0


class ExchangeRateError(Exception):
    pass


def _exchange_rate_ssl_context():
    if os.name != "nt":
        return ssl.create_default_context()

    windows_certificates = ssl.enum_certificates("ROOT")
    trusted_roots = "".join(
        ssl.DER_cert_to_PEM_cert(certificate)
        for certificate, encoding, _ in windows_certificates
        if encoding == "x509_asn"
    )
    if not trusted_roots:
        raise ExchangeRateError("No trusted Windows root certificates are available.")

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=trusted_roots)
    return context


def get_exchange_rate(currency_code):
    global _exchange_rates, _exchange_rates_expire_at

    if currency_code not in SUPPORTED_CURRENCIES:
        raise ValueError("Choose a supported currency.")
    if currency_code == "USD":
        return Decimal("1")

    now = time()
    if now >= _exchange_rates_expire_at:
        request = Request(EXCHANGE_RATE_URL, headers={"User-Agent": "ITM352-F26-Project"})
        try:
            with urlopen(
                request,
                timeout=5,
                context=_exchange_rate_ssl_context(),
            ) as response:
                data = json.load(response)
        except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ExchangeRateError(
                "Could not retrieve exchange rates. Please try again later."
            ) from error

        if not isinstance(data, dict) or data.get("result") != "success":
            raise ExchangeRateError("ExchangeRate-API returned an unsuccessful response.")

        rates = data.get("rates")
        if not isinstance(rates, dict):
            raise ExchangeRateError("ExchangeRate-API returned invalid rate data.")

        next_update = data.get("time_next_update_unix")
        if not isinstance(next_update, (int, float)) or next_update <= now:
            next_update = now + 24 * 60 * 60
        _exchange_rates = rates
        _exchange_rates_expire_at = next_update

    try:
        rate = Decimal(str(_exchange_rates[currency_code]))
    except (KeyError, InvalidOperation, TypeError) as error:
        raise ExchangeRateError(
            f"ExchangeRate-API did not return a rate for {currency_code}."
        ) from error

    if not rate.is_finite() or rate <= 0:
        raise ExchangeRateError(
            f"ExchangeRate-API returned an invalid rate for {currency_code}."
        )
    return rate


def format_currency(amount, currency_code, exchange_rate):
    converted_amount = (
        Decimal(str(amount)) * Decimal(str(exchange_rate))
    ).quantize(Decimal("0.01"))
    return f"{CURRENCY_SYMBOLS[currency_code]}{converted_amount:,.2f}"

# bill splitting
def split_bill(total, names, mode, percents=None):
    if not names:
        raise ValueError("Enter a name for every person.")
    if not isfinite(total) or total <= 0:
        raise ValueError("Enter a valid total greater than zero.")

    if mode == "even":
        amounts = [round(total / len(names), 2) for _ in names]
    elif mode == "percent":
        if percents is None or len(percents) != len(names):
            raise ValueError("Enter a percent for every person.")
        if any(not isfinite(p) or p < 0 or p > 100 for p in percents):
            raise ValueError("Percents must be between 0 and 100.")
        if abs(sum(percents) - 100) > 0.01:
            raise ValueError("Percents must add up to 100.")
        amounts = [round(total * p / 100, 2) for p in percents]
    else:
        raise ValueError("Choose an even or percentage split.")

    amounts[-1] = round(amounts[-1] + total - sum(amounts), 2)
    return list(zip(names, amounts))

#Calculates the total cost of user's selected flights, hotels, and activities in planning.html
def calculate_total_cost(return_total=False):
    from main import saved_items_for

    items = saved_items_for(session["passcode"])

    selected_flights = request.form.getlist("show_flights")
    selected_hotels = request.form.getlist("show_hotels")
    selected_activities = request.form.getlist("show_activities")

    total = 0.00

    for index, flight in enumerate(items["saved_flights"]):
        if str(index) in selected_flights:
            total += float(flight.get("flight_price") or "0")

    for index, hotel in enumerate(items["saved_hotels"]):
        if str(index) in selected_hotels:
            total += float(hotel.get("hotel_price") or "0")

    for index, activity in enumerate(items["saved_activities"]):
        if str(index) in selected_activities:
            total += float(activity.get("activity_price") or "0")

    if return_total:
        return total

    return render_template(
        "planning.html",
        **items,
        selected_flights=selected_flights,
        selected_hotels=selected_hotels,
        selected_activities=selected_activities,
        total_cost=f"{total:.2f}",
        budget=session.get("budget"),
        budget_input=session.get("budget", ""),
        budget_type=session.get("budget_type"),
    )