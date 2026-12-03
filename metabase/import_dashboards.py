#!/usr/bin/env python3
"""
Metabase Dashboard Import Script
Imports pre-built dashboards into Metabase via API.
"""

import json
import os
import sys
import time
import requests
from pathlib import Path

# Configuration
METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000")
METABASE_USER = os.getenv("METABASE_USER", "admin@example.com")
METABASE_PASSWORD = os.getenv("METABASE_PASSWORD", "admin")
DASHBOARDS_DIR = Path(__file__).parent / "dashboards"

class MetabaseClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session_token = None

    def login(self, username: str, password: str) -> bool:
        """Authenticate and get session token."""
        response = self.session.post(
            f"{self.base_url}/api/session",
            json={"username": username, "password": password}
        )
        if response.status_code == 200:
            self.session_token = response.json()["id"]
            self.session.headers.update({"X-Metabase-Session": self.session_token})
            print(f"✓ Logged in successfully")
            return True
        else:
            print(f"✗ Login failed: {response.status_code} - {response.text}")
            return False

    def check_health(self) -> bool:
        """Check if Metabase is ready."""
        try:
            response = self.session.get(f"{self.base_url}/api/health", timeout=5)
            return response.status_code == 200
        except:
            return False

    def wait_for_ready(self, timeout: int = 120) -> bool:
        """Wait for Metabase to be ready."""
        print("Waiting for Metabase to be ready...")
        start = time.time()
        while time.time() - start < timeout:
            if self.check_health():
                print("✓ Metabase is ready")
                return True
            time.sleep(5)
        print("✗ Metabase did not become ready in time")
        return False

    def get_databases(self):
        """List available databases."""
        response = self.session.get(f"{self.base_url}/api/database")
        if response.status_code == 200:
            return response.json()
        return []

    def import_dashboard(self, dashboard_json: dict) -> dict:
        """Import a dashboard."""
        response = self.session.post(
            f"{self.base_url}/api/dashboard",
            json=dashboard_json
        )
        if response.status_code == 200:
            return response.json()
        else:
            raise Exception(f"Failed to import dashboard: {response.status_code} - {response.text}")

    def update_dashboard(self, dashboard_id: int, dashboard_json: dict) -> dict:
        """Update an existing dashboard."""
        response = self.session.put(
            f"{self.base_url}/api/dashboard/{dashboard_id}",
            json=dashboard_json
        )
        if response.status_code == 200:
            return response.json()
        else:
            raise Exception(f"Failed to update dashboard: {response.status_code} - {response.text}")

    def get_dashboard(self, dashboard_id: int) -> dict:
        """Get dashboard by ID."""
        response = self.session.get(f"{self.base_url}/api/dashboard/{dashboard_id}")
        if response.status_code == 200:
            return response.json()
        return None


def load_dashboard_file(filepath: Path) -> dict:
    """Load dashboard JSON from file."""
    with open(filepath, 'r') as f:
        return json.load(f)


def main():
    print("=" * 60)
    print("Metabase Dashboard Import Tool")
    print("=" * 60)

    # Initialize client
    client = MetabaseClient(METABASE_URL)

    # Wait for Metabase
    if not client.wait_for_ready():
        sys.exit(1)

    # Login
    if not client.login(METABASE_USER, METABASE_PASSWORD):
        sys.exit(1)

    # Check databases
    databases = client.get_databases()
    print(f"\nAvailable databases: {len(databases)}")
    for db in databases:
        print(f"  - {db['name']} (ID: {db['id']})")

    # Import dashboards
    dashboard_files = [
        "executive_kpi_dashboard.json",
        "sales_performance_dashboard.json",
        "customer_analytics_dashboard.json",
        "inventory_dashboard.json"
    ]

    print("\n" + "=" * 60)
    print("Importing Dashboards")
    print("=" * 60)

    for filename in dashboard_files:
        filepath = DASHBOARDS_DIR / filename
        if not filepath.exists():
            print(f"✗ File not found: {filepath}")
            continue

        print(f"\nImporting {filename}...")
        try:
            dashboard = load_dashboard_file(filepath)
            result = client.import_dashboard(dashboard)
            print(f"✓ Imported: {result['name']} (ID: {result['id']})")
        except Exception as e:
            print(f"✗ Failed to import {filename}: {e}")

    print("\n" + "=" * 60)
    print("Import Complete!")
    print("=" * 60)
    print(f"\nAccess dashboards at: {METABASE_URL}")
    print("Navigate to 'Our Analytics' → 'Dashboards'")


if __name__ == "__main__":
    main()