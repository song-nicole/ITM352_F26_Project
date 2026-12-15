#Main python file for the project
#Used to store sessions and manage user data

#Names: Nicole Song and Kaili Takara
#Date: December 12, 2026

from calculations import *  # Imports all functions from calculations.py
from json_files import *  # Imports all functions from json_files.py
from decimal import Decimal, InvalidOperation
from datetime import date, time as datetime_time
import os
import serpapi
from flask import Flask, flash, render_template, request, redirect, url_for, session
from flights_and_hotels_search import create_flight_options, search_serpapi_flights, create_hotel_options, search_serpapi_hotels

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "development-only-secret-key")


@app.template_filter("time12")
def format_time_12_hour(value):
    if not value:
        return ""
    try:
        parsed_time = datetime_time.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    return parsed_time.strftime("%I:%M %p").lstrip("0")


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

#Checks if user selected any flights, hotels, or activities
def has_selected_items():
    return any(
        request.form.getlist(field)
        for field in ("show_flights", "show_hotels", "show_activities")
    )

#planning.html
@app.route('/planning', methods=["GET", "POST"])
def planning():
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_budgets = load_budgets()
    user_budget = all_budgets.get(session["passcode"], {})
    if user_budget:
        session["budget"] = user_budget["amount"]
        session["budget_type"] = user_budget["type"]
    else:
        session.pop("budget", None)
        session.pop("budget_type", None)

    if request.method == "POST":
        if "destination" in request.form:
            session["destination"] = request.form.get("destination", "").strip()

        if request.form.get("action") == "save_budget":
            if request.form.get("no_budget") == "on":
                all_budgets.pop(session["passcode"], None)
                save_budgets(all_budgets)
                session.pop("budget", None)
                session.pop("budget_type", None)
                return redirect(url_for("planning"))

            budget_input = request.form.get("budget", "").strip()
            budget_type = request.form.get("budget_type", "").strip()

            try:
                budget_value = Decimal(budget_input)
                if not budget_value.is_finite() or budget_value <= 0:
                    raise ValueError
                if budget_value != budget_value.quantize(Decimal("0.01")):
                    raise ValueError
                if budget_type not in {"strict", "flexible"}:
                    raise ValueError

                session["budget"] = format(budget_value, ".2f")
                session["budget_type"] = budget_type
                all_budgets[session["passcode"]] = {
                    "amount": session["budget"],
                    "type": budget_type,
                }
                save_budgets(all_budgets)
            except (InvalidOperation, ValueError):
                return render_template(
                    "planning.html",
                    **saved_items_for(session["passcode"]),
                    budget=session.get("budget"),
                    budget_input=budget_input,
                    budget_type=budget_type,
                    no_budget=False,
                    budget_error="Enter a valid budget greater than zero and choose strict or flexible.",
                    show_budget_form=True,
                )

            return redirect(url_for("planning"))

        if request.form.get("action") == "calculate_total":
            if not has_selected_items():
                return render_template(
                    "planning.html",
                    **saved_items_for(session["passcode"]),
                    selected_flights=[],
                    selected_hotels=[],
                    selected_activities=[],
                    selection_error="** Note: When saving a scenario or calculating the total, please ensure that you selected the checkboxes of the items you would like to save.",
                    budget=session.get("budget"),
                    budget_input=session.get("budget", ""),
                    budget_type=session.get("budget_type"),
                )

        return calculate_total_cost() #function from calculations.py

    return render_template("planning.html", 
                           **saved_items_for(session["passcode"]),
                           budget=session.get("budget"),
                           budget_input=session.get("budget", ""),
                           budget_type=session.get("budget_type"),
                           no_budget=not session.get("budget"),
                           show_budget_form=False)

#Prevents user from submitting an exact copy of a saved flight, hotel, or activity
def is_duplicate_message(records, item, fields, label):
    for record in records:
        if all(record.get(field) == item.get(field) for field in fields):
            return f"This {label} is already saved."
    return None

#planning.html flights api search form
@app.route("/flights/api", methods=["POST"])
def flights_api():
    if "passcode" not in session:
        return redirect(url_for("index"))

    departure_airport = request.form.get("departure_airport_api", "").strip().upper()
    destination_airport = request.form.get("destination_airport_api", "").strip().upper()
    departure_date = request.form.get("departure_date_api", "").strip()
    return_date = request.form.get("return_date_api", "").strip()

    if not all([departure_airport, destination_airport, departure_date]):
        return render_template(
            "planning.html",
            flights_error="Enter departure airport, destination airport, and departure date.",
            **saved_items_for(session["passcode"]),
        )

    if not all(
            len(code) == 3 and code.isascii() and code.isalpha()
            for code in (departure_airport, destination_airport)
        ):
            return render_template(
                "planning.html",
                flights_error="Enter 3-letter airport codes.",
                **saved_items_for(session["passcode"]),
            )

    try:
        outbound = date.fromisoformat(departure_date)
        inbound = date.fromisoformat(return_date) if return_date else None
    except ValueError:
        return render_template(
            "planning.html",
            flights_error="Enter valid departure and return dates.",
            **saved_items_for(session["passcode"]),
        )

    if outbound < date.today():
            return render_template(
                "planning.html",
                flights_error="Departure date cannot be in the past.",
                **saved_items_for(session["passcode"]),
            )

    if inbound and inbound < outbound:
        return render_template(
            "planning.html",
            flights_error="Return date cannot be before the departure date.",
            **saved_items_for(session["passcode"]),
        )

    try:
        results = search_serpapi_flights(
            departure_airport,
            destination_airport,
            departure_date,
            return_date or None,
        )
    except serpapi.HTTPError as error:
        return render_template(
            "planning.html",
            flights_error=("The search function is currently unavailable. Please try again later."),
            **saved_items_for(session["passcode"]),
        )
    except RuntimeError as error:
        return render_template(
            "planning.html",
            flights_error=str(error),
            **saved_items_for(session["passcode"]),
        )

    if results.get("error"):
        return render_template(
            "planning.html",
            flights_error=f"Flight search failed: {results['error']}",
            **saved_items_for(session["passcode"]),
        )

    search_metadata = results.get("search_metadata") or {}
    google_flights_url = search_metadata.get("google_flights_url")

    flight_options = create_flight_options(results)
    session["api_flight_options"] = flight_options

    return render_template(
        "planning.html",
        **saved_items_for(session["passcode"]),
        google_flights_url=google_flights_url,
        flight_options=flight_options,
        selected_api_flights=[],
    )

'''
The function below was created by Copilot using the prompt:
"add code that saves the information for the api flights the user selects with the checkbox"
'''
#planning.html save selected api flights form
@app.route("/save_api_flights", methods=["POST"])
def save_api_flights():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]
    options = session.get("api_flight_options", [])
    selected_values = request.form.getlist("selected_api_flights")

    if not selected_values:
        return redirect(url_for("planning"))

    if not all(
        value.isdecimal() and int(value) < len(options)
        for value in selected_values
    ):
        return render_template(
            "planning.html",
            **saved_items_for(passcode),
            flight_options=options,
            selected_api_flights=selected_values,
            flights_error="Invalid flight selection.",
        )

    data = load_flights()
    records = data.setdefault(passcode, {}).setdefault("flights", [])

    for index in dict.fromkeys(int(value) for value in selected_values):
            option = options[index]
            api_details = {
                "flights": option["flights"],
                "price": option["price"],
                "layovers": option["layovers"],
            }
            flight_price = option.get("price")
            record = {
                "flight_price": "" if flight_price is None else str(flight_price),
                "api_details": api_details,
            }
    
            if not any(saved.get("api_details") == api_details for saved in records):
                records.append(record)

    save_flights(data)
    session.pop("api_flight_options", None)
    return redirect(url_for("planning"))

#planning.html flights manual input form
@app.route('/flights', methods=["GET", "POST"])
def flights():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]
    flights = load_flights()

    if request.method == "POST":
        #Get the user's input for the airport destination
        destination_airport = request.form.get("destination_airport", "").strip().upper()
        flight_number = request.form.get("flight_number", "").strip()
        departure_date = request.form.get("departure_date", "").strip()
        departure_time = request.form.get("departure_time", "").strip()
        return_airport = request.form.get("return_airport", "").strip().upper() 
        return_date = request.form.get("return_date", "").strip()
        return_time = request.form.get("return_time", "").strip()
        flight_price = request.form.get("flight_price", "").strip()
        
        #Store the user's input in flights.json
        user_flights = flights.setdefault(passcode, {})
        flight_records = user_flights.setdefault("flights", [])

        flight_record = {
            "destination_airport": destination_airport,
            "flight_number": flight_number,
            "departure_date": departure_date,
            "departure_time": departure_time,
            "return_airport": return_airport,
            "return_date": return_date,
            "return_time": return_time,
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
            if any([destination_airport, flight_number, departure_date, departure_time, return_airport, return_date, return_time]):
                flight_records.append(flight_record)
            save_flights(flights)

    return redirect(url_for("planning"))



#planning.html hotels api seach form
@app.route("/hotels/api", methods=["POST"])
def hotels_api():
    if "passcode" not in session:
        return redirect(url_for("index"))

    hotel_name = request.form.get("hotel_name_api").strip().lower().capitalize()
    check_in_date = request.form.get("check_in_date_api").strip()
    check_out_date = request.form.get("check_out_date_api").strip()

    if not all([hotel_name, check_in_date, check_out_date]):
            return render_template(
                "planning.html",
                hotels_error="Enter hotel name, check-in date, and check-out date.",
                **saved_items_for(session["passcode"]),
            )

    try:
        check_in = date.fromisoformat(check_in_date)
        check_out = date.fromisoformat(check_out_date)
    except ValueError:
        return render_template(
            "planning.html",
            hotels_error="Enter valid check-in and check-out dates.",
            **saved_items_for(session["passcode"]),
        )

    if check_in < date.today():
        return render_template(
            "planning.html",
            hotels_error="Check-in date cannot be in the past.",
            **saved_items_for(session["passcode"]),
        )

    if check_out <= check_in:
        return render_template(
            "planning.html",
            hotels_error="Check-out date must be after check-in.",
            **saved_items_for(session["passcode"]),
        )

    try:
        results = search_serpapi_hotels(
            hotel_name, check_in_date, check_out_date
        )
    except serpapi.HTTPError as error:
        return render_template(
            "planning.html",
            hotels_error=("The search function is currently unavailable. Please try again later."),
            **saved_items_for(session["passcode"]),
        )
    except RuntimeError as error:
        return render_template(
            "planning.html",
            hotels_error=str(error),
            **saved_items_for(session["passcode"]),
        )

    search_metadata = results.get("search_metadata") or {}
    google_hotels_url = search_metadata.get("google_hotels_url")
    hotel_options = create_hotel_options(results)
    for option in hotel_options:
        option["check_in_date"] = check_in_date
        option["check_out_date"] = check_out_date
    
    session["api_hotel_options"] = hotel_options

    return render_template(
            "planning.html",
            **saved_items_for(session["passcode"]),
            google_hotels_url=google_hotels_url,
            hotel_options=hotel_options,
            selected_api_hotels=[],
        )

#planning.html save selected api hotels form
@app.route("/save_api_hotels", methods=["POST"])
def save_api_hotels():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]
    options = session.get("api_hotel_options", [])
    selected_values = request.form.getlist("selected_api_hotels")

    if not selected_values:
        return redirect(url_for("planning"))

    if not all(
        value.isdecimal() and int(value) < len(options)
        for value in selected_values
    ):
        return render_template(
            "planning.html",
            **saved_items_for(passcode),
            hotel_options=options,
            selected_api_hotels=selected_values,
            hotels_error="Invalid hotel selection.",
        )

    data = load_hotels()
    records = data.setdefault(passcode, {}).setdefault("hotels", [])

    for index in dict.fromkeys(int(value) for value in selected_values):
        option = options[index]
        hotel_price = option.get("total_price")
        if hotel_price is None:
            hotel_price = option.get("price_per_night")
        record = {
            "hotel_name": option.get("name") or "",
            "check_in_date": option.get("check_in_date", ""),
            "check_out_date": option.get("check_out_date", ""),
            "hotel_price": "" if hotel_price is None else str(hotel_price),
        }

        if record not in records:
            records.append(record)

    save_hotels(data)
    session.pop("api_hotel_options", None)
    return redirect(url_for("planning"))

#planning.html hotels manual input form
@app.route('/hotels', methods=["GET", "POST"])
def hotels():
    if "passcode" not in session:
        return redirect(url_for("index"))

    passcode = session["passcode"]
    hotels = load_hotels()

    if request.method == "POST":
        #Get the user's input for the hotel information
        hotel_name = request.form.get("hotel_name", "").strip().lower().capitalize()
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
        activity_name = request.form.get("activity_name", "").strip().lower().capitalize()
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

    #Used to keep selected checkboxes checked after the user clicks 'Save Scenario'
    selected_flights = request.form.getlist("show_flights")
    selected_hotels = request.form.getlist("show_hotels")
    selected_activities = request.form.getlist("show_activities")

    if not (selected_flights or selected_hotels or selected_activities):
        return render_template(
            "planning.html",
            **saved_items_for(passcode),
            selected_flights=selected_flights,
            selected_hotels=selected_hotels,
            selected_activities=selected_activities,
            selection_error="** Note: When saving a scenario or calculating the total, please ensure that you selected the checkboxes of the items you would like to save.",
            budget=session.get("budget"),
            budget_input=session.get("budget", ""),
            budget_type=session.get("budget_type"),
        )

    items = saved_items_for(passcode)
    scenarios = load_scenarios()
    user_scenarios = scenarios.setdefault(passcode, [])
    total = calculate_total_cost(return_total=True)

    user_scenarios.append({
        "name": request.form.get("scenario_name", "").strip().lower().capitalize(),
        "flights": selected_items(items["saved_flights"], "show_flights"),
        "hotels": selected_items(items["saved_hotels"], "show_hotels"),
        "activities": selected_items(items["saved_activities"], "show_activities"),
        "total_cost": f"{total:.2f}",
    })
     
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



# Ledger for payment log, copiolt was used to help create the format of what is desired for the payment log.
# Copiolt helps assist with creating each person's log and saving it for tracking purposes
def payment_ledger_for(all_payment_data, passcode):
    if passcode not in all_payment_data:
        return {"people": [], "entries": []}

    ledger = all_payment_data[passcode]
    if isinstance(ledger, list):
        names_by_key = {}
        entries = []
        for payment in ledger:
            name = payment["name"].strip()
            name_key = name.casefold()
            names_by_key.setdefault(name_key, name)
            canonical_name = names_by_key[name_key]
            entries.append({
                "date": None,
                "description": payment["description"],
                "person": canonical_name,
                "amount": payment["amount"],
            })

        ledger = {
            "people": [
                {"name": name, "active": True}
                for name in names_by_key.values()
            ],
            "entries": entries,
        }
        all_payment_data[passcode] = ledger
        save_payments(all_payment_data)
    elif "entries" not in ledger:
        entries = []
        for purchase in ledger.get("purchases", []):
            for name, raw_amount in purchase.get("amounts", {}).items():
                amount = Decimal(str(raw_amount or "0.00"))
                if amount > 0:
                    entries.append({
                        "date": None,
                        "description": purchase["description"],
                        "person": name,
                        "amount": str(raw_amount),
                    })

        ledger["entries"] = entries
        ledger.pop("purchases", None)
        all_payment_data[passcode] = ledger
        save_payments(all_payment_data)

    return ledger

'''
Tracks expenses for the signed-in user, Copiolt was used to help merge 
the split bill function with the tracking function and create a form 
for the user to input their expenses
'''
@app.route("/tracking", methods=["GET", "POST"])
def tracking():
    if "passcode" not in session:
        return redirect(url_for("index"))

    currency_error = None
    display_currency = session.get("display_currency", "USD")
    if display_currency not in SUPPORTED_CURRENCIES:
        display_currency = "USD"
        session["display_currency"] = display_currency
        currency_error = "Your saved currency was invalid, so USD is being shown."

    budget_data = load_budgets().get(session["passcode"], {})
    budget = budget_data.get("amount")
    budget_type = budget_data.get("type")
    saved_scenarios = load_scenarios().get(session["passcode"], [])
    all_expenses = load_expenses()
    user_expenses = all_expenses.get(session["passcode"], [])
    all_payments = load_payments()
    payment_ledger = payment_ledger_for(all_payments, session["passcode"])
    payment_people = payment_ledger["people"]
    user_payment_entries = payment_ledger["entries"]
    active_payment_people = [
        person for person in payment_people if person["active"]
    ]
    all_bill_splits = load_bill_splits()
    user_bill_splits = all_bill_splits.get(session["passcode"], [])
    error = None
    confirm_scenario_import_index = None
    split_error = None
    payment_error = None
    payment_person_filter = request.args.get("payment_person", "").strip()
    if payment_person_filter and not any(
        person["name"] == payment_person_filter for person in payment_people
    ):
        payment_error = "Choose a person in the payment log to filter."
        payment_person_filter = ""
    form_data = {}
    split_mode = "even"
    split_total = ""
    split_people = [{"name": "", "percent": ""}, {"name": "", "percent": ""}]
    payment_entry = {
        "date": date.today().isoformat(),
        "description": "",
        "person": active_payment_people[0]["name"] if active_payment_people else "",
        "amount": "",
    }

    if request.method == "POST":
        action = request.form.get(
            "action",
            "split" if request.path == url_for("split") else "expense",
        )
        if action == "set_currency":
            requested_currency = request.form.get("currency", "")
            if requested_currency not in SUPPORTED_CURRENCIES:
                currency_error = "Choose a supported currency."
            else:
                try:
                    get_exchange_rate(requested_currency)
                except ExchangeRateError as exception:
                    currency_error = str(exception)
                else:
                    session["display_currency"] = requested_currency
                    return redirect(url_for("tracking"))
        elif action == "import_scenario":
            try:
                scenario_index = int(request.form.get("scenario_index", ""))
                if scenario_index < 0 or scenario_index >= len(saved_scenarios):
                    raise ValueError

                scenario = saved_scenarios[scenario_index]
                scenario_expenses = []
                for category, items, description_field, price_field in (
                    ("Flight", scenario.get("flights", []), "flight_number", "flight_price"),
                    ("Hotel", scenario.get("hotels", []), "hotel_name", "hotel_price"),
                    ("Activity", scenario.get("activities", []), "activity_name", "activity_price"),
                ):
                    for item in items:
                        if not isinstance(item, dict):
                            raise ValueError
                        raw_amount = item.get(price_field)
                        if raw_amount is None or raw_amount == "":
                            raw_amount = "0"
                        amount = Decimal(str(raw_amount))
                        if (
                            not amount.is_finite()
                            or amount < 0
                            or amount > Decimal("9999999.99")
                            or amount != amount.quantize(Decimal("0.01"))
                        ):
                            raise ValueError
                        description = item.get(description_field, "")
                        if category == "Flight" and not description:
                            api_details = item.get("api_details", {})
                            api_segments = (
                                api_details.get("flights", [])
                                if isinstance(api_details, dict)
                                else []
                            )
                            description = ", ".join(
                                segment["flight_number"].strip()
                                for segment in api_segments
                                if isinstance(segment, dict)
                                and isinstance(segment.get("flight_number"), str)
                                and segment["flight_number"].strip()
                            )
                        if not isinstance(description, str):
                            raise ValueError
                        description = description.strip()
                        if not description:
                            raise ValueError
                        scenario_expenses.append({
                            "category": category,
                            "description": description,
                            "amount": format(amount, ".2f"),
                        })

                if not scenario_expenses:
                    error = "The selected scenario has no items to import."
                else:
                    scenario_total = sum(
                        (Decimal(expense["amount"]) for expense in scenario_expenses),
                        Decimal("0.00"),
                    )
                    previous_total = sum(
                        (Decimal(expense["amount"]) for expense in user_expenses),
                        Decimal("0.00"),
                    )
                    budget_value = Decimal(budget) if budget is not None else None
                    exceeds_budget = (
                        budget_value is not None
                        and previous_total + scenario_total > budget_value
                    )
                    if (
                        exceeds_budget
                        and request.form.get("confirm_over_budget") != "on"
                    ):
                        confirm_scenario_import_index = scenario_index
                        error = "The selected scenario would exceed your budget."
                    else:
                        user_expenses.extend(scenario_expenses)
                        all_expenses[session["passcode"]] = user_expenses
                        save_expenses(all_expenses)
                        return redirect(url_for("tracking"))
            except (InvalidOperation, KeyError, TypeError, ValueError):
                error = "Select a valid saved scenario to import."
        elif action == "split":
            split_mode = request.form.get("mode", "even")
            split_total = request.form.get("total", "").strip()
            names = [name.strip() for name in request.form.getlist("name")]
            percent_text = request.form.getlist("percent")
            split_people = [
                {
                    "name": name,
                    "percent": percent_text[index] if index < len(percent_text) else "",
                }
                for index, name in enumerate(names)
            ]
            if not split_people:
                split_people = [{"name": "", "percent": ""}, {"name": "", "percent": ""}]

            try:
                if not names or any(not name for name in names):
                    raise ValueError("Enter a name for every person.")
                total_amount = Decimal(split_total)
                if not total_amount.is_finite() or total_amount <= 0:
                    raise ValueError("Enter a valid total greater than zero.")

                percents = None
                if split_mode == "percent":
                    if len(percent_text) != len(names):
                        raise ValueError("Enter a percent for every person.")
                    decimal_percents = [Decimal(percent.strip()) for percent in percent_text]
                    if any(
                        not percent.is_finite() or percent < 0 or percent > 100
                        for percent in decimal_percents
                    ):
                        raise ValueError("Percents must be between 0 and 100.")
                    if abs(sum(decimal_percents) - Decimal("100")) > Decimal("0.01"):
                        raise ValueError("Percents must add up to 100.")
                    percents = [float(percent) for percent in decimal_percents]

                split_results = split_bill(
                    float(total_amount),
                    names,
                    split_mode,
                    percents,
                )
                saved_people = []
                for index, (name, amount) in enumerate(split_results):
                    person = {"name": name, "amount": f"{amount:.2f}"}
                    if split_mode == "percent":
                        person["percent"] = format(decimal_percents[index], "f")
                    saved_people.append(person)

                user_bill_splits.append({
                    "total": format(total_amount, "f"),
                    "mode": split_mode,
                    "people": saved_people,
                })
                all_bill_splits[session["passcode"]] = user_bill_splits
                save_bill_splits(all_bill_splits)
                return redirect(url_for("tracking"))
            except (InvalidOperation, ValueError) as exception:
                split_error = str(exception) or "Enter a valid total and percentages."
        elif action == "add_payment_person":
            name = request.form.get("payment_person_name", "").strip()
            if not name:
                payment_error = "Enter a person's name."
            else:
                existing_person = next(
                    (
                        person for person in payment_people
                        if person["name"].casefold() == name.casefold()
                    ),
                    None,
                )
                if existing_person and existing_person["active"]:
                    payment_error = "That person is already in the payment log."
                else:
                    if existing_person:
                        existing_person["active"] = True
                    else:
                        payment_people.append({"name": name, "active": True})
                    all_payments[session["passcode"]] = payment_ledger
                    save_payments(all_payments)
                    return redirect(url_for("tracking"))
        elif action == "remove_payment_person":
            name = request.form.get("payment_person_name", "").strip()
            person = next(
                (person for person in payment_people if person["name"] == name),
                None,
            )
            if not person or not person["active"]:
                payment_error = "That person is not active in the payment log."
            else:
                person["active"] = False
                all_payments[session["passcode"]] = payment_ledger
                save_payments(all_payments)
                return redirect(url_for("tracking"))
        elif action == "delete_payment_person":
            name = request.form.get("payment_person_name", "").strip()
            person = next(
                (person for person in payment_people if person["name"] == name),
                None,
            )
            if not person:
                payment_error = "That person is not in the payment log."
            else:
                payment_people.remove(person)
                payment_ledger["entries"] = [
                    entry
                    for entry in user_payment_entries
                    if entry["person"] != name
                ]
                all_payments[session["passcode"]] = payment_ledger
                save_payments(all_payments)
                return redirect(url_for("tracking"))
        elif action == "add_payment_entry":
            payment_entry = {
                "date": request.form.get("payment_date", "").strip(),
                "description": request.form.get("payment_description", "").strip(),
                "person": request.form.get("payment_person", "").strip(),
                "amount": request.form.get("payment_amount", "").strip(),
            }
            if not active_payment_people:
                payment_error = "Add a person before recording a payment."
            elif not all(payment_entry.values()):
                payment_error = "Complete the date, person, description, and amount."
            elif not any(
                person["name"] == payment_entry["person"]
                for person in active_payment_people
            ):
                payment_error = "Choose an active person."
            else:
                try:
                    payment_date = date.fromisoformat(payment_entry["date"])
                except ValueError:
                    payment_error = "Enter a valid payment date."
                else:
                    try:
                        amount = Decimal(payment_entry["amount"])
                        if (
                            not amount.is_finite()
                            or amount <= 0
                            or amount > Decimal("9999999.99")
                        ):
                            raise ValueError(
                                "Enter an amount greater than zero and no more than 9,999,999.99."
                            )
                        if amount != amount.quantize(Decimal("0.01")):
                            raise ValueError("Enter amounts with no more than two decimal places.")

                        user_payment_entries.append({
                            "date": payment_date.isoformat(),
                            "description": payment_entry["description"],
                            "person": payment_entry["person"],
                            "amount": format(amount.quantize(Decimal("0.01")), "f"),
                        })
                        all_payments[session["passcode"]] = payment_ledger
                        save_payments(all_payments)
                        return redirect(url_for("tracking"))
                    except InvalidOperation:
                        payment_error = "Enter a valid payment amount."
                    except ValueError as exception:
                        payment_error = str(exception)
        else:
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
                        previous_total = sum(
                            (Decimal(expense["amount"]) for expense in user_expenses),
                            Decimal("0.00"),
                        )
                        budget_value = Decimal(budget) if budget is not None else None

                        if (
                            budget_type == "strict"
                            and budget_value is not None
                            and previous_total + amount > budget_value
                        ):
                            flash(
                                "Failed to add expense: Strict budget exceeded.",
                                "budget_warning",
                            )
                        else:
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
    # Visual for budget allowance and usage, Copilot was used to help create the budget allowance and usage visual for the user
    budget_usage_percent = None
    budget_bar_percent = None
    budget_battery_percent = None
    budget_remaining = None
    budget_is_over = False
    if budget:
        budget_value = Decimal(str(budget))
        budget_usage_percent = (
            total * Decimal("100") / budget_value
        ).quantize(Decimal("0.1"))
        budget_bar_percent = min(budget_usage_percent, Decimal("100.0"))
        budget_battery_percent = max(
            Decimal("0.0"),
            Decimal("100.0") - budget_usage_percent,
        )
        budget_remaining = abs(budget_value - total)
        budget_is_over = total > budget_value

    for person in payment_people:
        person["total"] = sum(
            (
                Decimal(entry["amount"])
                for entry in user_payment_entries
                if entry["person"] == person["name"]
            ),
            Decimal("0.00"),
        )

    payment_entries = sorted(
        enumerate(user_payment_entries),
        key=lambda indexed_entry: (
            bool(indexed_entry[1].get("date")),
            indexed_entry[1].get("date") or "",
        ),
        reverse=True,
    )
    if payment_person_filter:
        payment_entries = [
            indexed_entry
            for indexed_entry in payment_entries
            if indexed_entry[1]["person"] == payment_person_filter
        ]
    payment_view_total = sum(
        (Decimal(entry["amount"]) for _, entry in payment_entries),
        Decimal("0.00"),
    )

    display_currency = session.get("display_currency", "USD")
    try:
        exchange_rate = get_exchange_rate(display_currency)
    except ExchangeRateError as exception:
        currency_error = currency_error or (
            f"{exception} Displaying amounts in USD instead."
        )
        display_currency = "USD"
        exchange_rate = Decimal("1")
        session["display_currency"] = display_currency

    return render_template(
        "tracking.html",
        expenses=user_expenses,
        total=total,
        budget_usage_percent=budget_usage_percent,
        budget_bar_percent=budget_bar_percent,
        budget_battery_percent=budget_battery_percent,
        budget_remaining=budget_remaining,
        budget_is_over=budget_is_over,
        payment_people=payment_people,
        active_payment_people=active_payment_people,
        payment_entries=payment_entries,
        payment_person_filter=payment_person_filter,
        payment_view_total=payment_view_total,
        payment_error=payment_error,
        payment_entry=payment_entry,
        budget=budget,
        budget_type=budget_type,
        saved_scenarios=saved_scenarios,
        confirm_scenario_import_index=confirm_scenario_import_index,
        error=error,
        form_data=form_data,
        split_error=split_error,
        saved_bill_splits=user_bill_splits,
        split_mode=split_mode,
        split_total=split_total,
        split_people=split_people,
        currency_options=CURRENCY_OPTIONS,
        display_currency=display_currency,
        exchange_rate=exchange_rate,
        format_currency=format_currency,
        currency_error=currency_error,
    )

# Allow user to delete a saved expense
@app.route("/delete_expense/<int:index>", methods=["POST"])
def delete_expense(index):
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_expenses = load_expenses()
    user_expenses = all_expenses.get(session["passcode"], [])

    if delete_at_index(user_expenses, index):
        save_expenses(all_expenses)

    return redirect(url_for("tracking"))

# Allow user to delete all saved expenses
@app.route("/delete_all_expenses", methods=["POST"])
def delete_all_expenses():
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_expenses = load_expenses()
    all_expenses[session["passcode"]] = []
    save_expenses(all_expenses)

    return redirect(url_for("tracking"))

# Allow user to delete a saved payment entry
@app.route("/delete_payment/<int:index>", methods=["POST"])
def delete_payment(index):
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_payments = load_payments()
    user_ledger = payment_ledger_for(all_payments, session["passcode"])

    if delete_at_index(user_ledger["entries"], index):
        all_payments[session["passcode"]] = user_ledger
        save_payments(all_payments)

    return redirect(url_for("tracking"))

# Allow user to delete a saved bill split
@app.route("/delete_bill_split/<int:index>", methods=["POST"])
def delete_bill_split(index):
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_bill_splits = load_bill_splits()
    user_bill_splits = all_bill_splits.get(session["passcode"], [])

    if delete_at_index(user_bill_splits, index):
        save_bill_splits(all_bill_splits)

    return redirect(url_for("tracking"))

# Allow user to access the split bill page from the tracking page
@app.route("/split", methods=["GET", "POST"])
def split():
    if request.method == "POST":
        return tracking()
    return redirect(url_for("tracking"))



# This function allows the user to create an itinerary for their trip, including the date, time, title, location, and notes for each plan. It also allows the user to edit and delete plans, as well as reorder them. The itinerary is saved in a JSON file and is associated with the user's passcode.
# Copiolt was used to help with the overall functionalilty  of the page like moving plans up and down or editing an existing plan. Copiolt was also used to help with the error handling for the itinerary page.
@app.route("/itinerary", methods=["GET", "POST"])
def itinerary():
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_itineraries = load_itineraries()
    passcode = session["passcode"]
    entries = all_itineraries.get(passcode, [])
    error = None
    editing_index = None
    raw_editing_index = request.form.get("edit_index") if request.method == "POST" else None
    if raw_editing_index is not None:
        try:
            editing_index = int(raw_editing_index)
        except ValueError:
            error = "The selected plan could not be edited. Refresh the itinerary and try again."

    form_data = {
        "date": date.today().isoformat(),
        "plans": [{"time": "", "end_time": "", "title": "", "location": "", "notes": ""}],
    }
    inline_edit_index = None
    inline_edit_data = None

    if request.method == "POST":
        if (
            request.form.get("inline_edit") == "1"
            and editing_index is not None
            and 0 <= editing_index < len(entries)
        ):
            inline_edit_index = editing_index

        submitted_plans = {
            field: [value.strip() for value in request.form.getlist(field)]
            for field in ("time", "end_time", "title", "location", "notes")
        }
        plan_count = max(1, *(len(values) for values in submitted_plans.values()))
        form_data = {
            "date": request.form.get("date", "").strip(),
            "plans": [
                {
                    field: submitted_plans[field][index]
                    if index < len(submitted_plans[field])
                    else ""
                    for field in submitted_plans
                }
                for index in range(plan_count)
            ],
        }
        if inline_edit_index is not None and form_data["plans"]:
            inline_edit_data = {
                "date": form_data["date"],
                **form_data["plans"][0],
            }
        if not form_data["date"]:
            error = "Choose a date for these plans."
        else:
            try:
                entry_date = date.fromisoformat(form_data["date"])
            except ValueError:
                error = "Enter a valid date."
            else:
                new_entries = []
                for plan in form_data["plans"]:
                    if not any(plan.values()):
                        continue
                    if not plan["title"]:
                        error = "Add an activity to each plan row you have filled in."
                        break
                    try:
                        entry_time = (
                            datetime_time.fromisoformat(plan["time"])
                            if plan["time"]
                            else None
                        )
                        entry_end_time = (
                            datetime_time.fromisoformat(plan["end_time"])
                            if plan["end_time"]
                            else None
                        )
                    except ValueError:
                        error = "Enter a valid time for each plan."
                        break
                    if entry_end_time and not entry_time:
                        error = "Enter a start time when you add an end time."
                        break
                    if entry_time and entry_end_time and entry_end_time <= entry_time:
                        error = "An activity's end time must be later than its start time."
                        break
                    new_entries.append({
                        "date": entry_date.isoformat(),
                        "time": entry_time.isoformat(timespec="minutes") if entry_time else "",
                        "end_time": entry_end_time.isoformat(timespec="minutes") if entry_end_time else "",
                        "title": plan["title"],
                        "location": plan["location"],
                        "notes": plan["notes"],
                    })

                if (
                    not error
                    and editing_index is not None
                    and not 0 <= editing_index < len(entries)
                ):
                    error = "The selected plan could not be found. Refresh the itinerary and try again."
                if not error and editing_index is not None and len(new_entries) > 1:
                    error = "Edit one saved plan at a time."
                if not error and not new_entries:
                    error = "Add at least one plan for this day."
                if not error:
                    entries = all_itineraries.setdefault(passcode, [])
                    if editing_index is None:
                        day_entries = [
                            entry for entry in entries
                            if entry.get("date") == entry_date.isoformat()
                        ]
                        ordered_entries = [
                            entry for entry in day_entries
                            if "schedule_order" in entry
                        ]
                        if ordered_entries:
                            next_order = max(
                                entry["schedule_order"] for entry in ordered_entries
                            ) + 1
                            for offset, entry in enumerate(new_entries):
                                entry["schedule_order"] = next_order + offset
                        entries.extend(new_entries)
                    else:
                        existing_entry = entries[editing_index]
                        updated_entry = new_entries[0]
                        if (
                            existing_entry.get("date") == updated_entry["date"]
                            and "schedule_order" in existing_entry
                        ):
                            updated_entry["schedule_order"] = existing_entry["schedule_order"]
                        else:
                            day_entries = [
                                entry for entry in entries
                                if entry.get("date") == updated_entry["date"]
                            ]
                            ordered_entries = [
                                entry for entry in day_entries
                                if "schedule_order" in entry
                            ]
                            if ordered_entries:
                                updated_entry["schedule_order"] = max(
                                    entry["schedule_order"] for entry in ordered_entries
                                ) + 1
                        entries[editing_index] = new_entries[0]
                    save_itineraries(all_itineraries)
                    return redirect(url_for("itinerary"))

    if inline_edit_index is not None:
        form_data = {
            "date": date.today().isoformat(),
            "plans": [{"time": "", "end_time": "", "title": "", "location": "", "notes": ""}],
        }

    grouped_entries = {}
    for entry_index, entry in enumerate(entries):
        grouped_entries.setdefault(entry.get("date", ""), []).append((entry_index, entry))

    itinerary_days = []
    for day_date, day_plans in sorted(grouped_entries.items()):
        try:
            parsed_day = date.fromisoformat(day_date)
            display_date = parsed_day.strftime("%A, %B %d, %Y").replace(" 0", " ")
        except ValueError:
            display_date = day_date
        if day_plans and all(
            "schedule_order" in entry for _, entry in day_plans
        ):
            day_plans.sort(key=lambda indexed_entry: indexed_entry[1]["schedule_order"])
        else:
            day_plans.sort(
                key=lambda indexed_entry: (
                    not bool(indexed_entry[1].get("time", "")),
                    indexed_entry[1].get("time", ""),
                    indexed_entry[0],
                )
            )
        itinerary_days.append({
            "date": day_date,
            "display_date": display_date,
            "plans": day_plans,
        })

    return render_template(
        "itinerary.html",
        itinerary_days=itinerary_days,
        form_data=form_data,
        itinerary_error=error,
        editing_index=editing_index,
        inline_edit_index=inline_edit_index,
        inline_edit_data=inline_edit_data,
    )

 # This is the reording function for the itinerary page.
@app.route("/reorder_itinerary", methods=["POST"])
def reorder_itinerary():
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_itineraries = load_itineraries()
    entries = all_itineraries.get(session["passcode"], [])
    day_date = request.form.get("date", "")
    try:
        ordered_indices = [int(value) for value in request.form.getlist("entry_index")]
    except ValueError:
        return redirect(url_for("itinerary"))

    day_indices = [
        entry_index
        for entry_index, candidate in enumerate(entries)
        if candidate.get("date") == day_date
    ]
    if (
        day_date
        and day_indices
        and len(ordered_indices) == len(day_indices)
        and set(ordered_indices) == set(day_indices)
    ):
        for schedule_order, entry_index in enumerate(ordered_indices):
            entries[entry_index]["schedule_order"] = schedule_order
        save_itineraries(all_itineraries)

    return redirect(url_for("itinerary"))

# Allow user to delete a saved itinerary entry
@app.route("/delete_itinerary/<int:index>", methods=["POST"])
def delete_itinerary(index):
    if "passcode" not in session:
        return redirect(url_for("index"))

    all_itineraries = load_itineraries()
    entries = all_itineraries.get(session["passcode"], [])
    if delete_at_index(entries, index):
        save_itineraries(all_itineraries)

    return redirect(url_for("itinerary"))

# Allow user to access the notes page from the index page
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



#Allows user to log out
@app.route("/logout")
def logout():
    session.pop("name", None)
    session.pop("passcode", None)
    return redirect(url_for("index"))

def preload_exchange_rates():
    try:
        refresh_exchange_rates()
    except ExchangeRateError as error:
        app.logger.warning("Exchange-rate refresh at startup failed: %s", error)

def main():
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        preload_exchange_rates()
    app.run(debug=True)

if __name__ == "__main__":
    main()