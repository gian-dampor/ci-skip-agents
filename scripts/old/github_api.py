"""
Shared helper for talking to the GitHub API. Scripts 01 and 03 import this.

It reads GITHUB_TOKEN from the .env file and handles the rate limit:
  - out of calls  -> wait until GitHub resets the limit, then try again
  - 403 otherwise -> stop, because the token is probably wrong
"""

import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("GITHUB_TOKEN")
if not TOKEN:
    print("WARNING: no GITHUB_TOKEN found in .env, so you only get 60 calls per hour.")

HEADERS = {"Accept": "application/vnd.github+json"}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


def get(url, params=None):
    """GET a GitHub API url. Returns the JSON, or None if it doesn't exist (404)."""
    while True:
        r = requests.get(url, headers=HEADERS, params=params, timeout=30)
        if r.status_code == 404:
            return None
        out_of_calls = r.status_code == 429 or (
            r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0")
        if r.status_code == 403 and not out_of_calls:
            sys.exit(f"403 Forbidden for {url}. Check GITHUB_TOKEN in your .env file.")
        if out_of_calls:
            reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset - time.time(), 5)
            print(f"  out of API calls, waiting {wait / 60:.0f} min (this is normal)")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r.json()


def get_raw(url):
    """Download a plain file (like a workflow .yml). These downloads don't use up API calls."""
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    return r.text
