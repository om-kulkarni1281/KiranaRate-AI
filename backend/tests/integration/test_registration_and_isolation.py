"""Integration tests for store owner registration, validation, and store data isolation."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.models import Store, User


def _csrf(client: TestClient) -> str:
    res = client.get("/api/v1/auth/status")
    assert res.status_code == 200
    return res.json()["csrf_token"]


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), color=color).save(buf, format="PNG")
    return buf.getvalue()


def test_store_registration_validation_duplicates_and_isolation(client: TestClient) -> None:
    csrf = _csrf(client)

    # 1. Missing CSRF rejected
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "store_name": "Store One",
                "owner_name": "Owner One",
                "email": "one@store.in",
                "username": "owner_one",
                "password": "Password123",
                "confirm_password": "Password123",
            },
        ).status_code
        == 403
    )

    # 2. Invalid email, weak password, password mismatch rejected (422)
    assert (
        client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "store_name": "Store One",
                "owner_name": "Owner One",
                "email": "bad-email",
                "username": "owner_one",
                "password": "Password123",
                "confirm_password": "Password123",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "store_name": "Store One",
                "owner_name": "Owner One",
                "email": "one@store.in",
                "username": "owner_one",
                "password": "weak",
                "confirm_password": "weak",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "store_name": "Store One",
                "owner_name": "Owner One",
                "email": "one@store.in",
                "username": "owner_one",
                "password": "Password123",
                "confirm_password": "Different123",
            },
        ).status_code
        == 422
    )

    # 3. Successful Store A registration (creates STORE_OWNER, never ADMIN)
    reg_a = client.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": csrf},
        json={
            "store_name": "Ganesh Kirana",
            "owner_name": "Ramesh Kulkarni",
            "email": "ramesh@ganesh.in",
            "username": "ramesh_k",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert reg_a.status_code == 201
    body_a = reg_a.json()
    assert body_a["role"] == "STORE_OWNER"
    assert body_a["store_name"] == "Ganesh Kirana"
    assert body_a["owner_name"] == "Ramesh Kulkarni"
    assert body_a["store_id"] is not None
    assert "password" not in body_a and "password_hash" not in body_a

    # 4. Duplicate email & duplicate username rejected (409)
    csrf = _csrf(client)
    assert (
        client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "store_name": "Other Store",
                "owner_name": "Other Owner",
                "email": "ramesh@ganesh.in",
                "username": "other_user",
                "password": "Password123",
                "confirm_password": "Password123",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "store_name": "Other Store",
                "owner_name": "Other Owner",
                "email": "other@store.in",
                "username": "ramesh_k",
                "password": "Password123",
                "confirm_password": "Password123",
            },
        ).status_code
        == 409
    )

    # 5. Store A logs in and creates SKU + supplier + invoice
    li_a = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "ramesh_k", "password": "Password123"},
    )
    assert li_a.status_code == 200
    csrf_a = li_a.json()["csrf_token"]

    prod_a = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "sku_code": "OIL-1L",
            "name": "Fortune Oil",
            "pack_size_label": "1 L",
            "pack_value": "1",
            "pack_unit": "l",
        },
    )
    assert prod_a.status_code == 201
    sup_a = client.post(
        "/api/v1/suppliers",
        headers={"X-CSRF-Token": csrf_a},
        json={"name": "Metro Wholesale"},
    )
    assert sup_a.status_code == 201
    inv_a = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf_a},
        files={"file": ("bill_a.png", _png_bytes((20, 40, 60)), "image/png")},
    )
    assert inv_a.status_code == 201
    inv_a_id = inv_a.json()["id"]

    # Logout Store A, register & login Store B
    lo = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_a})
    assert lo.status_code == 200
    csrf_b = lo.json()["csrf_token"]

    reg_b = client.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": csrf_b},
        json={
            "store_name": "Lakshmi Mart",
            "owner_name": "Suresh Patil",
            "email": "suresh@lakshmi.in",
            "username": "suresh_p",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert reg_b.status_code == 201
    csrf_b = _csrf(client)
    li_b = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf_b},
        json={"identifier": "suresh@lakshmi.in", "password": "Password123"},
    )
    assert li_b.status_code == 200
    csrf_b = li_b.json()["csrf_token"]

    # 6. Store B cannot see or access Store A's data
    assert client.get("/api/v1/products").json() == []
    assert client.get("/api/v1/suppliers").json() == []
    assert client.get("/api/v1/invoices").json()["items"] == []
    assert client.get(f"/api/v1/invoices/{inv_a_id}").status_code == 404
    assert client.get(f"/api/v1/suppliers/{sup_a.json()['id']}").status_code == 404

    # Store B can create the same SKU code and supplier name in its own isolated store
    assert (
        client.post(
            "/api/v1/products",
            headers={"X-CSRF-Token": csrf_b},
            json={
                "sku_code": "OIL-1L",
                "name": "Fortune Oil",
                "pack_size_label": "1 L",
                "pack_value": "1",
                "pack_unit": "l",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/suppliers",
            headers={"X-CSRF-Token": csrf_b},
            json={"name": "Metro Wholesale"},
        ).status_code
        == 201
    )

    # 7. Store alert/notification isolation: Store A's Telegram chat must not receive Store B's alerts
    from app.core.config import Settings
    from app.core.database import build_engine, build_session_factory
    from app.models import NotificationLog, PriceAlert, Product, Purchase, Supplier
    from app.services.notification_service import enqueue_notifications_for_alerts
    from datetime import date
    from decimal import Decimal

    db_url = client.app.state.settings.v2_database_url  # type: ignore[attr-defined]
    eng = build_engine(db_url)
    SL = build_session_factory(eng)
    with SL() as db:
        u_a = db.scalar(select(User).where(User.username == "ramesh_k"))
        u_b = db.scalar(select(User).where(User.username == "suresh_p"))
        assert u_a is not None and u_b is not None
        u_a.telegram_chat_id = "11111111"
        p_b = db.scalar(select(Product).where(Product.store_id == u_b.store_id))
        s_b = db.scalar(select(Supplier).where(Supplier.store_id == u_b.store_id))
        inv_b_id = client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": csrf_b},
            files={"file": ("bill_b.png", _png_bytes((90, 90, 90)), "image/png")},
        ).json()["id"]
        pur_b = Purchase(
            store_id=u_b.store_id,
            invoice_id=inv_b_id,
            invoice_line_id=1,
            product_id=p_b.id,
            supplier_id=s_b.id,
            purchase_date=date(2026, 12, 1),
            quantity=Decimal("1"),
            unit="l",
            normalized_quantity=Decimal("1000"),
            net_amount_paise=15000,
            normalized_unit_price_paise=15000,
            canonical_unit_key="1000_ml",
        )
        # Attach a dummy InvoiceLine so FK on invoice_line_id is valid
        from app.models import InvoiceLine
        ln_b = InvoiceLine(invoice_id=inv_b_id, line_number=99, raw_product_name="Oil", product_id=p_b.id)
        db.add(ln_b)
        db.flush()
        pur_b.invoice_line_id = ln_b.id
        db.add(pur_b)
        db.flush()
        alert_b = PriceAlert(
            store_id=u_b.store_id,
            dedup_key=f"iso-test:{u_b.store_id}",
            product_id=p_b.id,
            trigger_purchase_id=pur_b.id,
            high_supplier_id=s_b.id,
            low_supplier_id=s_b.id,
            canonical_unit_key="1000_ml",
            high_unit_price_paise=15000,
            low_unit_price_paise=13000,
            price_diff_paise=2000,
            pct_diff=Decimal("15.38"),
            high_purchase_date=date(2026, 12, 1),
            low_purchase_date=date(2026, 12, 1),
            explanation="Isolation check",
        )
        db.add(alert_b)
        db.commit()
        logs = enqueue_notifications_for_alerts(
            db, alert_ids=[alert_b.id], cfg=client.app.state.settings  # type: ignore[attr-defined]
        )
        # Store B has no Telegram chat linked -> Store A MUST NOT receive Store B's alert!
        assert logs == []
    eng.dispose()


def test_registration_disabled_blocks_new_signups(migrated_db_url: str, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(
        app_env="test",
        secret_key="reg-control-test-secret-key-32-chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        allow_self_registration=False,
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as rl_client:
        st = rl_client.get("/api/v1/auth/status").json()
        assert st["allow_self_registration"] is False
        csrf = st["csrf_token"]
        res = rl_client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "store_name": "Blocked Store",
                "owner_name": "Blocked Owner",
                "email": "blocked@store.in",
                "username": "blocked_u",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        )
        assert res.status_code == 403


def test_staff_accounts_and_rbac_restrictions(client: TestClient) -> None:
    csrf = _csrf(client)
    reg = client.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": csrf},
        json={
            "store_name": "RBAC Mart",
            "owner_name": "Owner One",
            "email": "owner1@rbac.in",
            "username": "owner_rbac",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert reg.status_code == 201
    csrf = _csrf(client)
    li = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "owner_rbac", "password": "Password123"},
    )
    assert li.status_code == 200
    csrf = li.json()["csrf_token"]

    # Owner creates a STAFF account
    staff_res = client.post(
        "/api/v1/auth/staff",
        headers={"X-CSRF-Token": csrf},
        json={
            "full_name": "Ramesh Clerk",
            "username": "ramesh_staff",
            "email": "ramesh@rbac.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert staff_res.status_code == 201
    staff_id = staff_res.json()["id"]
    assert staff_res.json()["role"] == "STAFF"
    assert len(client.get("/api/v1/auth/staff").json()) == 1

    # Logout owner, login as STAFF
    lo = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    csrf_s = lo.json()["csrf_token"]
    li_s = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf_s},
        json={"identifier": "ramesh_staff", "password": "Password123"},
    )
    assert li_s.status_code == 200
    assert li_s.json()["user"]["role"] == "STAFF"
    csrf_s = li_s.json()["csrf_token"]

    # Staff can upload an invoice, but cannot approve, reject, or manage staff
    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf_s},
        files={"file": ("staff_bill.png", _png_bytes((33, 66, 99)), "image/png")},
    )
    assert up.status_code == 201
    inv_id = up.json()["id"]

    assert client.get("/api/v1/auth/staff").status_code == 403
    assert (
        client.post(
            f"/api/v1/invoices/{inv_id}/approve",
            headers={"X-CSRF-Token": csrf_s},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/invoices/{inv_id}/reject",
            headers={"X-CSRF-Token": csrf_s},
            json={"reason": "Not allowed"},
        ).status_code
        == 403
    )

    # Owner disables staff -> staff session is invalidated
    lo_s = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_s})
    csrf_o = lo_s.json()["csrf_token"]
    li_o = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf_o},
        json={"identifier": "owner_rbac", "password": "Password123"},
    )
    csrf_o = li_o.json()["csrf_token"]
    dis = client.patch(
        f"/api/v1/auth/staff/{staff_id}",
        headers={"X-CSRF-Token": csrf_o},
        json={"is_active": False},
    )
    assert dis.status_code == 200
    assert dis.json()["is_active"] is False
