#Python file for calculations used in the project
#For tracking expenses, comparing to budget, calculating total costs, and bill splitting

from flask import Flask, render_template, request, redirect, session, url_for
from math import isfinite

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