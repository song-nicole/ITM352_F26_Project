#Python file for handling JSON files used in the project

import json
from pathlib import Path

#File paths for JSON files
users_json = Path(__file__).parent / "userDATA" / "users.json"
flights_json = Path(__file__).parent / "userDATA" / "flights.json"
hotels_json = Path(__file__).parent / "userDATA" / "hotels.json"
activities_json = Path(__file__).parent / "userDATA" / "activities.json"
scenarios_json = Path(__file__).parent / "userDATA" / "scenarios.json"
notes_json = Path(__file__).parent / "userDATA" / "notes.json"
itineraries_json = Path(__file__).parent / "userDATA" / "itinerary.json"
expenses_json = Path(__file__).parent / "userDATA" / "expenses.json"
budgets_json = Path(__file__).parent / "userDATA" / "budgets.json"
payments_json = Path(__file__).parent / "userDATA" / "payments.json"
bill_splits_json = Path(__file__).parent / "userDATA" / "bill_splits.json"

#Access data from the JSON files
def load_users():
    with open(users_json, "r") as file:
        return json.load(file)

def load_flights():
    with open(flights_json, "r") as file:
        return json.load(file)

def load_hotels():
    with open(hotels_json, "r") as file:
        return json.load(file)

def load_activities():
    with open(activities_json, "r") as file:
        return json.load(file)

def load_scenarios():
    with open(scenarios_json, "r") as file:
        return json.load(file)

def load_notes():
    with open(notes_json, "r") as file:
        return json.load(file)

def load_itineraries():
    with open(itineraries_json, "r") as file:
        return json.load(file)

def load_expenses():
    with open(expenses_json, "r") as file:
        return json.load(file)

def load_budgets():
    with open(budgets_json, "r") as file:
        return json.load(file)

def load_payments():
    with open(payments_json, "r") as file:
        return json.load(file)

def load_bill_splits():
    with open(bill_splits_json, "r") as file:
        return json.load(file)


#Save data to JSON files
def save_users(users):
    with open(users_json, "w") as file:
        json.dump(users, file, indent=4)

def save_flights(flights):
    with open(flights_json, "w") as file:
        json.dump(flights, file, indent=4)

def save_hotels(hotels):
    with open(hotels_json, "w") as file:
        json.dump(hotels, file, indent=4)

def save_activities(activities):
    with open(activities_json, "w") as file:
        json.dump(activities, file, indent=4)

def save_scenarios(scenarios):
    with open(scenarios_json, "w") as file:
        json.dump(scenarios, file, indent=4)

def save_notes(notes):
    with open(notes_json, "w") as file:
        json.dump(notes, file, indent=4)

def save_itineraries(itineraries):
    with open(itineraries_json, "w") as file:
        json.dump(itineraries, file, indent=4)

def save_expenses(expenses):
    with open(expenses_json, "w") as file:
        json.dump(expenses, file, indent=4)

def save_budgets(budgets):
    with open(budgets_json, "w") as file:
        json.dump(budgets, file, indent=4)

def save_payments(payments):
    with open(payments_json, "w") as file:
        json.dump(payments, file, indent=4)

def save_bill_splits(bill_splits):
    with open(bill_splits_json, "w") as file:
        json.dump(bill_splits, file, indent=4)
