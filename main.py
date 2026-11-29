#Main python file for the project
#Used to store sessions and manage user data

#Names: Nicole Song and Kaili Takara
#Date: November 28, 2026

from calculations import *  # Imports all functions from calculations.py
from json_files import *  # Imports all functions from json_files.py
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

        """The following block of code is the same as above.
        If it's removed, the 'if name not in users' block will not work properly."""
        #Needs furthur investigation to determine why this is the case and try to fix it
        passcode_exists = False
        usernum = None
        for user_name, user_data in users.items():
            if user_data.get("passcode") == passcode:
                passcode_exists = True
                usernum = user_name
                break
        if name in users:
            #Existing user is a new collaborator of an existing travel planner
            if passcode_exists and name != users[name] and users[name]["passcode"] != passcode:
                users[usernum]["collaborators"].append(name)
                save_users(users)
            
    return render_template(
        "index.html",
        name=session.get("name"),
        passcode=session.get("passcode"),
    )

#planning.html
@app.route('/planning', methods=["GET", "POST"])
def planning():
    if "passcode" not in session:
        return redirect(url_for("index"))

    flights = load_flights()
    
    if request.method == "POST":
        #Get the user's input for the airport destination
        destination_airport = request.form.get("destination_airport", "").strip().lower()
        flight_number = request.form.get("flight_number", "").strip()
        departure_date = request.form.get("departure_date", "").strip()
        return_airport = request.form.get("return_airport", "").strip().lower()
        return_date = request.form.get("return_date", "").strip()
        
        #Store the user's input in flights.json
        passcode = session["passcode"]
        user_data = flights.setdefault(passcode, {})
        records = user_data.setdefault("flights", [])

        if destination_airport == "" or flight_number == "": #Needs more troubleshooting to determine why the error message is not displaying properly
            return render_template("planning.html", error="Incomplete. Please enter more information.")
        else:
            if any([destination_airport, departure_date, return_airport, return_date]):
                records.append({
                    "destination_airport": destination_airport,
                    "flight_number": flight_number,
                    "departure_date": departure_date,
                    "return_airport": return_airport,
                    "return_date": return_date,
            })
            save_flights(flights)

    return render_template(
        "planning.html"
        )

#Allows user to log out
@app.route("/logout")
def logout():
    session.pop("name", None)
    session.pop("passcode", None)
    return redirect(url_for("index"))

def main():
    app.run(debug=True)

if __name__ == "__main__":
    main()
