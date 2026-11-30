import json
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for

@app.route("/notes", methods=["GET", "POST"])
def notes():
    notes = load_json("notes.json")
    if request.method == "POST":
        notes.append({
            "title": request.form["title"],
            "body": request.form["body"]
        })
        save_json("notes.json", notes)
    return render_template("notes.html", notes=notes)