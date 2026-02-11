import sys
import time

def log(msg):
    print(f"[DEBUG] {msg}")
    sys.stdout.flush()

log("Starting debug imports...")

try:
    log("Importing os...")
    import os
    log("Importing json...")
    import json
    log("Importing fastapi...")
    import fastapi
    log("FastAPI version: " + fastapi.__version__)
    
    log("Importing google.auth...")
    import google.auth
    log("google.auth imported")

    log("Importing google.cloud.firestore...")
    from google.cloud import firestore
    log("google.cloud.firestore imported")

    log("Importing firebase_admin...")
    import firebase_admin
    log("firebase_admin imported")

    log("All imports successful!")

except Exception as e:
    log(f"ERROR: {e}")
