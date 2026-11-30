"""
app/services/sample_generator.py
================================
Generates realistic sample wholesale invoice receipts for the KiranaIQ demo playground.
Allows recruiters, interviewers, and store owners to test AI scanning with 1 click.
"""

from __future__ import annotations

import io
from typing import Optional
from PIL import Image, ImageDraw, ImageFont


SAMPLE_METADATA = [
    {
        "id": "fmcg_metro",
        "title": "Metro FMCG Tax Invoice",
        "badge": "FMCG / GST",
        "supplier": "Metro Cash & Carry India",
        "filename": "Metro_FMCG_Tax_Invoice.jpg",
        "description": "Aashirvaad Atta, Fortune Oil, Tata Salt, Surf Excel (GST 5% & 18%)",
        "total_inr": "5,294.00",
    },
    {
        "id": "mandi_grain",
        "title": "APMC Mandi Cash Receipt",
        "badge": "Agri / Mandi",
        "supplier": "Shri Ganesh Mandi Artiya",
        "filename": "APMC_Mandi_Pulses_Receipt.jpg",
        "description": "Tur Dal (50kg Bag), Chana Dal (30kg Bag), Royal Basmati Rice (25kg)",
        "total_inr": "31,350.00",
    },
    {
        "id": "distributor_slip",
        "title": "Distributor Dot-Matrix Slip",
        "badge": "Wholesale Slip",
        "supplier": "Balaji Wholesale Distributors",
        "filename": "Balaji_Distributor_DotMatrix.jpg",
        "description": "Parle-G Biscuits, Maggi 2-Min Noodles, Dettol Soap Box",
        "total_inr": "5,688.00",
    },
]


def create_metro_invoice_image() -> bytes:
    """Generate high-contrast Metro Cash & Carry style tax invoice."""
    img = Image.new("RGB", (650, 850), color="#ffffff")
    draw = ImageDraw.Draw(img)

    # Header border & banner
    draw.rectangle([(20, 20), (630, 830)], outline="#0f172a", width=2)
    draw.rectangle([(20, 20), (630, 110)], fill="#f8fafc", outline="#0f172a", width=1)

    draw.text((40, 32), "METRO CASH & CARRY INDIA PVT LTD", fill="#0f172a")
    draw.text((40, 52), "TAX INVOICE / CASH MEMO — WHOLESALE DIVISION", fill="#475569")
    draw.text((40, 72), "GSTIN: 27AABCM1234F1Z5 | PAN: AABCM1234F", fill="#64748b")
    draw.text((40, 90), "Store: Yeshwanthpur Distribution Center, Bengaluru", fill="#64748b")

    # Invoice Details Block
    draw.line([(20, 150), (630, 150)], fill="#cbd5e1", width=1)
    draw.text((40, 122), "Invoice No: MTR-2026-98231", fill="#0f172a")
    draw.text((40, 134), "Billed To: Laxmi Kirana & General Stores", fill="#334155")
    draw.text((420, 122), "Date: 30-Nov-2026", fill="#0f172a")
    draw.text((420, 134), "POS Counter: #04 (Cash)", fill="#334155")

    # Table Header
    draw.rectangle([(20, 160), (630, 185)], fill="#f1f5f9", outline="#cbd5e1", width=1)
    draw.text((30, 166), "Item Description", fill="#0f172a")
    draw.text((340, 166), "Qty", fill="#0f172a")
    draw.text((410, 166), "Rate", fill="#0f172a")
    draw.text((500, 166), "GST", fill="#0f172a")
    draw.text((560, 166), "Amount", fill="#0f172a")

    # Line Items
    items = [
        ("1. Aashirvaad Shudh Chakki Atta 10kg", "5 BAG", "410.00", "5%", "2,050.00"),
        ("2. Fortune Sunlite Refined Oil 1L Pouch", "10 PC", "135.00", "5%", "1,350.00"),
        ("3. Tata Salt Vacuum Evaporated 1kg", "20 PK", "24.00", "0%", "480.00"),
        ("4. Surf Excel Quick Wash Detergent 1kg", "6 PK", "175.00", "18%", "1,050.00"),
    ]

    y = 200
    for desc, qty, rate, gst, amt in items:
        draw.text((30, y), desc, fill="#1e293b")
        draw.text((340, y), qty, fill="#334155")
        draw.text((410, y), rate, fill="#334155")
        draw.text((505, y), gst, fill="#64748b")
        draw.text((560, y), amt, fill="#0f172a")
        y += 35
        draw.line([(30, y - 10), (620, y - 10)], fill="#f1f5f9", width=1)

    # Tax & Total Summary
    y = 360
    draw.line([(20, y), (630, y)], fill="#0f172a", width=2)
    y += 15
    draw.text((360, y), "Taxable Subtotal:", fill="#475569")
    draw.text((550, y), "₹4,930.00", fill="#0f172a")

    y += 24
    draw.text((360, y), "CGST + SGST Output:", fill="#475569")
    draw.text((550, y), "₹364.00", fill="#0f172a")

    y += 24
    draw.text((360, y), "Round Off:", fill="#475569")
    draw.text((550, y), "₹0.00", fill="#0f172a")

    y += 28
    draw.rectangle([(340, y - 6), (620, y + 26)], fill="#ecfdf5", outline="#a7f3d0", width=1)
    draw.text((355, y), "NET AMOUNT PAYABLE:", fill="#065f46")
    draw.text((540, y), "₹5,294.00", fill="#065f46")

    # Barcode representation
    y = 480
    draw.text((230, y), "||| | ||||| || |||||| | ||||||| |||| |", fill="#0f172a")
    draw.text((245, y + 20), "* MTR-2026-98231 *", fill="#64748b")

    # Footer
    y = 780
    draw.text((40, y), "Thank you for shopping at Metro Wholesale. Returns accepted within 7 days.", fill="#94a3b8")
    draw.text((40, y + 20), "Computer-generated invoice. Authorized Signatory: METRO CASH & CARRY", fill="#94a3b8")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def create_mandi_invoice_image() -> bytes:
    """Generate Mandi cash memo style grain receipt."""
    img = Image.new("RGB", (650, 750), color="#fffdf7")
    draw = ImageDraw.Draw(img)

    # Double border
    draw.rectangle([(15, 15), (635, 735)], outline="#78350f", width=2)
    draw.rectangle([(22, 22), (628, 728)], outline="#b45309", width=1)

    draw.text((160, 40), "॥ श्री गणेशाय नमः ॥", fill="#b45309")
    draw.text((120, 65), "SHRI GANESH TRADERS & GRAIN COMMISSION AGENT", fill="#78350f")
    draw.text((140, 85), "Shop No. 42, Dana Mandi, APMC Market Yard", fill="#92400e")
    draw.text((180, 105), "Tel: 022-27891234 | Mandi Lic: APMC-M-4921", fill="#b45309")

    draw.line([(30, 135), (620, 135)], fill="#d97706", width=2)
    draw.text((40, 145), "Kachha / Pakka Bill No: 1482", fill="#78350f")
    draw.text((440, 145), "Date: 29-Nov-2026", fill="#78350f")
    draw.text((40, 165), "Customer: Sharma Kirana Store", fill="#92400e")

    # Table Header
    draw.rectangle([(30, 195), (620, 225)], fill="#fef3c7", outline="#d97706", width=1)
    draw.text((40, 202), "Jins / Commodity", fill="#78350f")
    draw.text((320, 202), "Bags/Wt", fill="#78350f")
    draw.text((420, 202), "Rate/Bag", fill="#78350f")
    draw.text((540, 202), "Amount", fill="#78350f")

    items = [
        ("1. Tur Dal Desi Grade A (50kg)", "2 BAG", "7,200.00", "14,400.00"),
        ("2. Chana Dal Premium (30kg)", "3 BAG", "2,850.00", "8,550.00"),
        ("3. Royal Rozana Basmati Rice (25kg)", "4 BAG", "2,100.00", "8,400.00"),
    ]

    y = 245
    for desc, bags, rate, amt in items:
        draw.text((40, y), desc, fill="#1c1917")
        draw.text((320, y), bags, fill="#44403c")
        draw.text((420, y), rate, fill="#44403c")
        draw.text((535, y), amt, fill="#78350f")
        y += 40
        draw.line([(40, y - 10), (610, y - 10)], fill="#fde68a", width=1)

    y = 390
    draw.line([(30, y), (620, y)], fill="#78350f", width=2)
    y += 18
    draw.text((350, y), "Kul Rashi (Subtotal):", fill="#92400e")
    draw.text((530, y), "₹31,350.00", fill="#78350f")

    y += 30
    draw.rectangle([(330, y - 6), (615, y + 26)], fill="#fef3c7", outline="#b45309", width=1)
    draw.text((345, y), "TOTAL PAYABLE:", fill="#78350f")
    draw.text((530, y), "₹31,350.00", fill="#b45309")

    # Stamp / Signature
    y = 520
    draw.rectangle([(420, y), (590, y + 70)], outline="#d97706", width=1)
    draw.text((435, y + 10), "SHRI GANESH TRADERS", fill="#92400e")
    draw.text((455, y + 45), "Authorised Signatory", fill="#b45309")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def create_distributor_invoice_image() -> bytes:
    """Generate dot-matrix style packaged goods wholesale slip."""
    img = Image.new("RGB", (650, 750), color="#f8fafc")
    draw = ImageDraw.Draw(img)

    # Dotted outer border
    draw.rectangle([(15, 15), (635, 735)], outline="#334155", width=1)

    draw.text((50, 35), "==========================================================", fill="#475569")
    draw.text((150, 55), "BALAJI WHOLESALE DISTRIBUTORS (PVT) LTD", fill="#0f172a")
    draw.text((180, 75), "FMCG C&F AGENT & BULK STOCKIST", fill="#334155")
    draw.text((160, 95), "GSTIN: 27AABCB9921D1ZO | PH: 9820011223", fill="#475569")
    draw.text((50, 115), "==========================================================", fill="#475569")

    draw.text((50, 135), "MEMO NO : BLJ-44910", fill="#0f172a")
    draw.text((430, 135), "DATE : 30/11/2026", fill="#0f172a")
    draw.text((50, 155), "PARTY   : APNA BAZAAR SUPERSTORE", fill="#0f172a")
    draw.text((430, 155), "TIME : 11:42 AM", fill="#0f172a")

    draw.text((50, 180), "----------------------------------------------------------", fill="#64748b")
    draw.text((50, 195), "SN  PRODUCT / SKU               QTY    RATE       AMOUNT", fill="#0f172a")
    draw.text((50, 210), "----------------------------------------------------------", fill="#64748b")

    items = [
        ("01  PARLE-G GLUCO 800G (BOX 12)  4 BX   840.00    3360.00"),
        ("02  MAGGI 2-MIN NOODLES (PK 24)  3 CS   336.00    1008.00"),
        ("03  DETTOL SOAP 75G (BUY3 GET1)  8 PK   165.00    1320.00"),
    ]

    y = 230
    for it in items:
        draw.text((50, y), it, fill="#1e293b")
        y += 28

    draw.text((50, y + 10), "----------------------------------------------------------", fill="#64748b")
    y += 25
    draw.text((50, y), "TOTAL ITEMS: 3                 TOTAL UNITS: 15 PCS", fill="#334155")
    y += 22
    draw.text((50, y), "GRAND TOTAL AMOUNT (NET INR):               Rs 5,688.00", fill="#0f172a")
    draw.text((50, y + 20), "==========================================================", fill="#475569")

    draw.text((50, 480), "TERMS: GOODS ONCE SOLD WILL NOT BE TAKEN BACK.", fill="#64748b")
    draw.text((50, 500), "SUBJECT TO MUMBAI JURISDICTION ONLY.", fill="#64748b")
    draw.text((50, 540), "SIGNATURE: _______________________", fill="#334155")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def get_sample_image_bytes(sample_id: str) -> Optional[bytes]:
    """Retrieve JPEG image bytes for the requested sample invoice."""
    if sample_id == "fmcg_metro":
        return create_metro_invoice_image()
    elif sample_id == "mandi_grain":
        return create_mandi_invoice_image()
    elif sample_id == "distributor_slip":
        return create_distributor_invoice_image()
    return None
