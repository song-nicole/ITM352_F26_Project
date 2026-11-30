#Python file for calculations used in the project
#For tracking expenses, comparing to budget, calculating total costs, and bill splitting

import json
from pathlib import path
from flask import Flask, render_template, request, redirect, url_for

# bill splitting
def split_bill(total, names, mode, percent=None):
    if mode == "even":
        amounts = [round(total / len(names), 2] * len(names)
    else:
        if any(p < 0 for p in percents):
            raise ValueError("Percent can not be negative.")
        if round(sum(percents), 2) != 100:
            raise ValueError("Percents must add up to 100.")
        amount = [round(total * p / 100, 2) for p in percents]
    # autofills the left over percent onto the last person to equal 100
    amounts[-1] = round(amount[-1] + total - summ(amounts), 2)
    return list(zip(names, amounts))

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