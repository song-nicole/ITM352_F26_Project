#Python file for calculations used in the project
#For tracking expenses, comparing to budget, calculating total costs, and bill splitting

from main import app, saved_items_for
from flask import Flask, render_template, request, redirect, session, url_for

# bill splitting
def split_bill(total, names, mode, percents=None):
    if mode == "even":
        amounts = (round(total / len(names), 2) * len(names))
    else:
        if any(p < 0 for p in percents):
            raise ValueError("Percent can not be negative.")
        if round(sum(percents), 2) != 100:
            raise ValueError("Percents must add up to 100.")
        amount = [round(total * p / 100, 2) for p in percents]
    # autofills the left over percent onto the last person to equal 100
    amounts[-1] = round(amount[-1] + total - sum(amounts), 2)
    return list(zip(names, amounts))



# -->>>> Move to main.py
@app.route("/split", methods=["GET", "POST"]) 
def split():
    results, error = None, None
    mode, total = "even", ""
    people = [{"name": "", "percent": ""}, {"name": "", "percent": ""}]
    if request.method == "POST":
        mode = request.form.get("mode", "even")
        total = request.form.get("total", "")
        names = [n.strip() for n in request.form.getlist("name")]
        percent_text = request.form.getlist("percent")
        people = [{"name": n, "percent": p} for n, p in zip(names, percent_text)]
        try:
            if not names or "" in names:
                raise ValueError("Enter a name for every person.")
            percents = None
            if mode == "percent":
                try:
                    percents = [float(p) for p in percent_text]
                except ValueError:
                    raise ValueError ("Enter a percent for every person")
            results = split_bill(float(total), names, mode, percents)
        except ValueError as e:
            error = str(e)
    return render_template("split.html", results=results, error=error, people=people, mode=mode, total=total)


#Calculates the total cost of user's selected flights, hotels, and activities in planning.html
def calculate_total_cost(return_total=False):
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
    )