# Placeholder so the infrastructure and deployment can be tested end to end.
# Person 2 replaces this with the real Flask API (GET /api/chargers etc.).
import os

from flask import Flask, jsonify

app = Flask(__name__)


@app.get("/")
def index():
    return "Campus EV Charger Dashboard - deployment OK"


@app.get("/health")
def health():
    # Shows which storage settings the app received from Terraform (no secrets).
    return jsonify(
        status="ok",
        table_endpoint=os.environ.get("TABLE_ENDPOINT"),
        table_name=os.environ.get("TABLE_NAME"),
        auth="connection-string"
        if os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
        else "managed-identity",
    )
