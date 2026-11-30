"""
tests/test_sidebar_ux.py
========================
Test suite for KiranaIQ ChatGPT-Inspired Collapsible Sidebar Navigation.
Verifies:
1. Presence of sidebar toggle buttons (both desktop and navbar)
2. Presence of mobile slide-out drawer elements & backdrop
3. Presence of all required navigation items (Operations & System) with proper routes
4. Tooltip data-attributes for icon-only compact mode
5. JavaScript state persistence logic (localStorage key)
"""

from __future__ import annotations

import re
import pytest
from starlette.testclient import TestClient

from app.main import app
from app.models import User
from app.services.auth import hash_password
from app.storage.sqlite_store import SQLiteStore


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    return m.group(1) if m else ""


def test_sidebar_structure_and_chatgpt_features():
    with TestClient(app) as client:
        store: SQLiteStore = app.state.store

    # Ensure admin user exists for dashboard access
    user = store.get_user_by_identifier("sidebar_test_admin")
    if not user:
        user = User(
            user_id="usr_sidebar_test",
            username="sidebar_test_admin",
            email="sidebar@test.local",
            password_hash=hash_password("Password123!"),
            role="admin",
        )
        store.insert_user(user)

    # Sign in
    login_page = client.get("/ui/login")
    csrf = _extract_csrf(login_page.text)
    login_res = client.post(
        "/ui/login",
        data={
            "username": "sidebar_test_admin",
            "password": "Password123!",
            "csrf_token": csrf,
        },
        follow_redirects=True,
    )
    assert login_res.status_code == 200

    # Fetch dashboard with sidebar
    dash_res = client.get("/ui/bills?view=overview")
    assert dash_res.status_code == 200
    html = dash_res.text

    # 1. Collapsible sidebar header and toggle buttons
    assert 'id="sidebarToggleBtn"' in html
    assert 'id="navbarToggleBtn"' in html
    assert 'id="sidebarCloseMobileBtn"' in html
    assert 'id="sidebarBackdrop"' in html

    # 2. Operations links and tooltips
    assert 'href="/ui/bills?view=overview"' in html
    assert 'data-tooltip="Overview"' in html

    assert 'href="/ui/bills?view=bills"' in html
    assert 'data-tooltip="Bills & Invoices"' in html

    assert 'href="/ui/bills?view=price-intelligence"' in html
    assert 'data-tooltip="Price Intelligence"' in html

    assert 'href="/ui/bills?view=suppliers"' in html
    assert 'data-tooltip="Suppliers"' in html

    assert 'href="/ui/bills?view=gst-itc"' in html
    assert 'data-tooltip="GST & Tax Credits"' in html

    # 3. System links and tooltips
    assert 'href="/ui/bills?view=activity"' in html
    assert 'data-tooltip="Activity Center"' in html

    assert 'href="/ui/bills?view=settings"' in html
    assert 'data-tooltip="Settings"' in html

    # 4. Persistence key and floating tooltip
    assert "kiranaiq_sidebar_collapsed" in html
    assert "sidebar-floating-tooltip" in html
    assert "mobile-drawer-open" in html
