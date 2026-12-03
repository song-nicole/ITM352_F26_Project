#Main python file for the project
#Used to store sessions and manage user data

#Names: Nicole Song and Kaili Takara
#Date: December 2, 2026

from calculations import *  # Imports all functions from calculations.py
from json_files import *  # Imports all functions from json_files.py
from decimal import Decimal, InvalidOperation
from flask import Flask, render_template, request, redirect, url_for, session
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "development-only-secret-key")

#index.html
@app.route('/', methods=["GET", "POST"])
def index():
    if request.method == "POST":
        #Ask the user to sign in and decide whether to create a new travel planner or access an existing one
        name = request.form.get("name", "").strip()
        passcode = request.form.get("passcode", "").strip()
        if name:
            session["name"] = name
        if passcode:
            session["passcode"] = passcode

        users = load_users()
        passcode_exists = False
        usernum = None
        for user_name, user_data in users.items():
            if user_data.get("passcode") == passcode:
                passcode_exists = True
                usernum = user_name
                break

        if name not in users:
            #User is a new collaborator of an existing travel planner
            if passcode_exists and name not in users[usernum]["collaborators"]:
                users[usernum]["collaborators"].append(name)
                save_users(users)
            #User is an existing collaborator of an existing travel planner
            elif passcode_exists and name in users[usernum]["collaborators"]:
                pass
            #New user and travel planner
            else:
                users[name] = {"passcode": passcode, "collaborators": []}
                save_users(users)

        if name in users:
            #Existing user is a new collaborator of an existing travel planner
            if passcode_exists and name != users[name] and users[name]["passcode"] != passcode:
                users[usernum]["collaborators"].append(name)
                save_users(users)
            #Wrong passcode for existing user
            elif users[name].get("passcode") != passcode:
                return render_template(
                    "index.html",
                    sign_in_error="Sign in failed. \n This username already exists and the access code does not match the username.",
                )
            
    return render_template(
        "index.html",
        name=session.get("name"),
        passcode=session.get("passcode"),
    )

#Used to retrieve and display saved flights, hotels, and activities for the user in planning.html
def saved_items_for(passcode):
    return {
        "saved_flights": load_flights().get(passcode, {}).get("flights", []),
        "saved_hotels": load_hotels().get(passcode, {}).get("hotels", []),
        "saved_activities": load_activities().get(passcode, {}).get("activities", []),
    }

#planning.html
@app.route('/planning', methods=["GET", "POST"])
def planning():
    if "passcode" not in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        return calculate_total_cost() #function from calculations.py

    return render_template("planning.html", 
                           **saved_items_for(session["passcode"]),)

#Prevents user from submitting an exact copy of a saved flight, hotel, or activity
def is_duplicate_message(records, item, fields, label):
    for record in records:
        if all(record.get(field) == item.get(field) for field in fields):
            return f"This {label} is already saved."
    return None

#planning.html flights api search form
from flights_and_hotels_search import (
    create_flight_options,
    search_serpapi_flights,
)


@app.route("/flights/api", methods=["POST"])
def flights_api():
    if "passcode" not in session:
        return redirect(url_for("index"))

    departure_airport = request.form.get("departure_airport_api", "").strip()
    destination_airport = request.form.get("destination_airport_api", "").strip()
    departure_date = request.form.get("departure_date_api", "").strip()
    return_date = request.form.get("return_date_api", "").strip()

    if not all([departure_airport, destination_airport, departure_date]):
        return render_template(
            "planning.html",
            flights_error="Enter departure airport, destination airport, and departure date.",
            **saved_items_for(session["passcode"]),
        )

    results = search_serpapi_flights(
        departure_airport,
        destination_airport,
        departure_date,
        return_date or None,
    )

    return render_template(
        "planning.html",
        **saved_items_for(session["passcode"]),
        flight_options=create_flight_options(results),
    )

#planning.html flights form
@app.route('/flights', methods=["GET", "POST"])
def flights():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]
    flights = load_flights()

    if request.method == "POST":
        #Get the user's input for the airport destination
        destination_airport = request.form.get("destination_airport", "").strip().lower()
        flight_number = request.form.get("flight_number", "").strip()
        departure_date = request.form.get("departure_date", "").strip()
        return_airport = request.form.get("return_airport", "").strip().lower()
        return_date = request.form.get("return_date", "").strip()
        flight_price = request.form.get("flight_price", "").strip()
        
        #Store the user's input in flights.json
        user_flights = flights.setdefault(passcode, {})
        flight_records = user_flights.setdefault("flights", [])

        flight_record = {
            "destination_airport": destination_airport,
            "flight_number": flight_number,
            "departure_date": departure_date,
            "return_airport": return_airport,
            "return_date": return_date,
            "flight_price": flight_price,
        }

        flight_fields = [key for key in flight_record]

        message = is_duplicate_message(flight_records, flight_record, flight_fields, "flight")

        if message:
            return render_template(
                "planning.html",
                flights_error=message,
                **saved_items_for(passcode),)

        #Makes sure either destination_airport or flight_number is entered, otherwise an error message will be displayed
        #Uses 'and' instead of 'or'
        if not destination_airport and not flight_number and not return_airport:
            return render_template("planning.html", 
                                   flights_error="Incomplete. Please enter more information.",
                                   **saved_items_for(passcode),)
        else:
            if any([destination_airport, flight_number, departure_date, return_airport, return_date]):
                flight_records.append(flight_record)
            save_flights(flights)

    return redirect(url_for("planning"))

#planning.html hotels form
@app.route('/hotels', methods=["GET", "POST"])
def hotels():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]
    hotels = load_hotels()

    if request.method == "POST":
        #Get the user's input for the hotel information
        hotel_name = request.form.get("hotel_name", "").strip().lower()
        check_in_date = request.form.get("check_in_date", "").strip()
        check_out_date = request.form.get("check_out_date", "").strip()
        hotel_price = request.form.get("hotel_price", "").strip()

        #Store the user's input in hotels.json
        user_hotels = hotels.setdefault(passcode, {})
        hotel_records = user_hotels.setdefault("hotels", [])

        hotel_record = {
            "hotel_name": hotel_name,
            "check_in_date": check_in_date,
            "check_out_date": check_out_date,
            "hotel_price": hotel_price
        }

        hotel_fields = [key for key in hotel_record]

        message = is_duplicate_message(hotel_records, hotel_record, hotel_fields, "hotel")

        if message:
            return render_template(
                "planning.html",
                hotels_error=message,
                **saved_items_for(passcode),)

        #Makes sure either hotel_name or check_in_date is entered, otherwise an error message will be displayed
        #Uses 'and' instead of 'or'
        if not hotel_name and not check_in_date:
            return render_template("planning.html", 
                                   hotels_error="Incomplete. Please enter more information.",
                                   **saved_items_for(passcode),)
        else:
            if any([hotel_name, check_in_date, check_out_date]):
                hotel_records.append(hotel_record)
                save_hotels(hotels)

    return redirect(url_for("planning"))

#planning.html activities form
@app.route('/activities', methods=["GET", "POST"])
def activities():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]
    activities = load_activities()

    if request.method == "POST":
        #Get the user's input for the activity information
        activity_name = request.form.get("activity_name", "").strip().lower()
        activity_date = request.form.get("activity_date", "").strip()
        activity_price = request.form.get("activity_price", "").strip()

        #Store the user's input in activities.json
        user_activities = activities.setdefault(passcode, {})
        activity_records = user_activities.setdefault("activities", [])

        activity_record = {
            "activity_name": activity_name,
            "activity_date": activity_date,
            "activity_price": activity_price
        }

        activity_fields = [key for key in activity_record]

        message = is_duplicate_message(activity_records, activity_record, activity_fields, "activity")

        if message:
            return render_template(
                "planning.html",
                activities_error=message,
                **saved_items_for(passcode),)

        #Makes sure either activity_name or activity_date is entered, otherwise an error message will be displayed
        #Uses 'and' instead of 'or'
        if not activity_name and not activity_date:
            return render_template("planning.html", 
                                   activities_error="Incomplete. Please enter more information.",
                                   **saved_items_for(passcode),)
        else:
            if any([activity_name, activity_date]):
                activity_records.append(activity_record)
                save_activities(activities)

    return redirect(url_for("planning"))

'''
The following two functions were created by Copilot using the prompt:
"create a function and buttons that lets the user delete a flight, hotel, activity, or scenario
 and change the loop index to match"
'''
#Function to delete a saved flight, hotel, activity, or scenario
def delete_at_index(records, index):
    if index >= 0 and index < len(records):
        del records[index]
        return True
    return False

#planning.html delete buttons
@app.route("/delete_item/<item_type>/<int:index>", methods=["POST"])
def delete_item(item_type, index):
    if "passcode" not in session:
        return redirect(url_for("index"))

    saved_info = {
        "flight": (load_flights, save_flights, "flights"),
        "hotel": (load_hotels, save_hotels, "hotels"),
        "activity": (load_activities, save_activities, "activities"),
    }

    if item_type not in saved_info:
        return redirect(url_for("planning"))

    load_data, save_data, key = saved_info[item_type]
    data = load_data()
    records = data.get(session["passcode"], {}).get(key, [])

    if delete_at_index(records, index):
        save_data(data)

    return redirect(url_for("planning"))

def selected_items(records, field_name):
    selected_indexes = set(request.form.getlist(field_name))
    return [
        record for index, record in enumerate(records)
        if str(index) in selected_indexes
    ]

#planning.html save scenario button
@app.route("/save_scenario", methods=["POST"])
def save_scenario():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]

    items = saved_items_for(passcode)
    scenarios = load_scenarios()
    user_scenarios = scenarios.setdefault(passcode, [])
    total = calculate_total_cost(return_total=True)

    user_scenarios.append({
        "flights": selected_items(items["saved_flights"], "show_flights"),
        "hotels": selected_items(items["saved_hotels"], "show_hotels"),
        "activities": selected_items(items["saved_activities"], "show_activities"),
        "total_cost": f"{total:.2f}",
    })
    
    #Used to keep selected checkboxes checked after the user clicks 'Save Scenario'
    selected_flights = request.form.getlist("show_flights")
    selected_hotels = request.form.getlist("show_hotels")
    selected_activities = request.form.getlist("show_activities")


    save_scenarios(scenarios)
    return render_template("planning.html",
                           **saved_items_for(passcode),
                           selected_flights=selected_flights,
                           selected_hotels=selected_hotels,
                           selected_activities=selected_activities,)

#scenarios.html
@app.route("/scenarios")
def scenarios():
    if "passcode" not in session:
        return redirect(url_for("index"))

    saved_scenarios = load_scenarios().get(session["passcode"], [])
    return render_template("scenarios.html", scenarios=saved_scenarios)

'''
The function below was also created by Copilot using the prompt:
"create a function and buttons that lets the user delete a flight, hotel, activity, or scenario
 and change the loop index to match"
'''
#scenarios.html delete button
@app.route("/delete_scenario/<int:index>", methods=["POST"])
def delete_scenario(index):
    if "passcode" not in session:
        return redirect(url_for("index"))

    data = load_scenarios()
    records = data.get(session["passcode"], [])

    if delete_at_index(records, index):
        save_scenarios(data)

    return redirect(url_for("scenarios"))


#Allows user to log out
@app.route("/logout")
def logout():
    session.pop("name", None)
    session.pop("passcode", None)
    return redirect(url_for("index"))

def main():
    app.run(debug=True)


# Creates a page where users can split the total cost of their trip evenly or by percentage among collaborators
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

# Tracks expenses for the signed-in user
@app.route("/tracking", methods=["GET", "POST"])
def tracking():
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_expenses = load_expenses()
    user_expenses = all_expenses.get(session["passcode"], [])
    error = None
    form_data = {}

    if request.method == "POST":
        form_data = {
            "category": request.form.get("category", "").strip(),
            "description": request.form.get("description", "").strip(),
            "amount": request.form.get("amount", "").strip(),
        }

        if not all(form_data.values()):
            error = "Please complete every field."
        else:
            try:
                amount = Decimal(form_data["amount"])
                if not amount.is_finite() or amount <= 0 or amount > Decimal("9999999.99"):
                    error = "Enter an amount greater than zero and no more than 9,999,999.99."
                elif amount != amount.quantize(Decimal("0.01")):
                    error = "Enter an amount with no more than two decimal places."
                else:
                    formatted_amount = format(amount.quantize(Decimal("0.01")), "f")
                    user_expenses.append({
                        "category": form_data["category"],
                        "description": form_data["description"],                        
                        "amount": formatted_amount,
                    })
                    all_expenses[session["passcode"]] = user_expenses
                    save_expenses(all_expenses)
                    return redirect(url_for("tracking"))
            except InvalidOperation:
                error = "Enter a valid expense amount."

    total = sum((Decimal(expense["amount"]) for expense in user_expenses), Decimal("0.00"))
    return render_template(
        "tracking.html",
        expenses=user_expenses,
        total=total,
        error=error,
        form_data=form_data,
    )

# Routing for the notes page and add notes functionality
@app.route('/notes', methods=["GET", "POST"])
def notes():
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_notes = load_notes()
    user_notes = all_notes.get(session["passcode"], [])

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        if title and content:
            user_notes.append({"title": title, "content": content})
            all_notes[session["passcode"]] = user_notes
            save_notes(all_notes)
            return redirect(url_for("notes"))

    return render_template("notes.html", notes=user_notes)

# Delete a save note from the notes page
@app.route("/delete_note/<int:index>", methods=["POST"])
def delete_note(index):
    if "passcode" not in session:
        return redirect(url_for("index"))

    data = load_notes()
    records = data.get(session["passcode"], [])

    if delete_at_index(records, index):
        save_notes(data)

    return redirect(url_for("notes"))


if __name__ == "__main__":
    main()