"""
Shablonlarni Flask'siz tekshirish:
  1. Har bir url_for() endpoint'i haqiqatan mavjudmi
  2. Har bir POST forma CSRF tokeniga egami
  3. 4 ta rolning har biri uchun barcha sahifalar xatosiz render bo'ladimi
  4. Rollar bo'yicha menyu va tugmalar to'g'ri yashiriladimi
"""
import re
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import os
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from template_helpers import (
    status_color, payment_color, status_icon, category_icon, uzs, whole, qty, date_uz,
    datetime_uz,
)
from utils import today_local

fails = []

# ---------------------------------------------------------------- 1. endpointlar
ROUTE_FILES = ["auth.py", "main.py", "clients.py", "orders.py", "finance.py",
               "stock.py", "suppliers.py", "settings.py", "managers.py", "hr.py",
               "money.py", "xisoblovchi.py"]
endpoints = set()
for fname in ROUTE_FILES:
    src = open(f"{APP}/{fname}").read()
    m = re.search(r'(\w+)\s*=\s*Blueprint\("(\w+)"', src)
    if not m:
        continue
    bp_var, bp_name = m.groups()
    for fm in re.finditer(
        r'@' + bp_var + r'\.route\([^)]*\)\s*\n(?:@[\w.]+(?:\([^)]*\))?\s*\n)*def (\w+)', src
    ):
        endpoints.add(f"{bp_name}.{fm.group(1)}")

print(f"Topilgan route'lar ({len(endpoints)}):")
for e in sorted(endpoints):
    print("   ", e)

# shablonlardagi url_for chaqiruvlari
import os
template_files = []
for root, _, files in os.walk(f"{APP}/templates"):
    for f in files:
        if f.endswith(".html"):
            template_files.append(os.path.join(root, f))

print("\n=== url_for() endpointlari tekshiruvi ===")
referenced = set()
for tf in template_files:
    content = open(tf).read()
    for m in re.finditer(r"url_for\(\s*'([\w.]+)'", content):
        referenced.add((m.group(1), os.path.relpath(tf, f"{APP}/templates")))

bad = [(ep, tf) for ep, tf in referenced if ep not in endpoints and ep != "static"]
if bad:
    for ep, tf in sorted(bad):
        fails.append(f"MAVJUD BO'LMAGAN endpoint '{ep}' ({tf})")
        print(f"  FAIL {ep}  <- {tf}")
else:
    print(f"  OK   {len(set(e for e, _ in referenced))} ta noyob endpoint — barchasi mavjud")

# ---------------------------------------------------------------- 2. CSRF
print("\n=== CSRF tokeni tekshiruvi (har bir POST forma) ===")
for tf in template_files:
    content = open(tf).read()
    rel = os.path.relpath(tf, f"{APP}/templates")
    for m in re.finditer(r'<form[^>]*method=["\']post["\'][^>]*>(.*?)</form>', content, re.S | re.I):
        body = m.group(1)
        if "csrf()" not in body and "csrf_token" not in body:
            snippet = m.group(0)[:70].replace("\n", " ")
            fails.append(f"CSRF YO'Q: {rel} — {snippet}")
            print(f"  FAIL {rel}: {snippet}")
post_forms = sum(
    len(re.findall(r'<form[^>]*method=["\']post["\']', open(t).read(), re.I))
    for t in template_files
)
if not any("CSRF YO'Q" in f for f in fails):
    print(f"  OK   {post_forms} ta POST forma — barchasida CSRF tokeni bor")

# ---------------------------------------------------------------- 3. render
ROLE_PERMISSIONS = {
    "admin": {"orders.view", "orders.create", "orders.edit", "orders.manage", "orders.delete",
              "orders.status",
              "clients.view", "clients.create", "clients.delete",
              "expenses.view", "expenses.create",
              "stock.view", "stock.manage", "stock.adjust", "stock.delete",
              "suppliers.view", "suppliers.manage", "suppliers.delete",
              "reports.view", "reports.export",
              "managers.view", "managers.manage",
              "hr.view", "hr.manage", "hr.pay",
              "users.manage", "settings.manage",
              "money.view", "money.confirm", "money.fund", "money.adjust",
              "calc.view", "calc.edit"},
    "menejer": {"orders.view", "orders.create", "orders.edit", "orders.manage",
                "clients.view", "clients.create",
                "managers.view",
                "calc.view",
                "money.view"},
    "xarajatchi": {"expenses.view", "expenses.create", "orders.view", "orders.status",
                   "stock.view", "stock.manage",
                   "suppliers.view", "suppliers.manage",
                   "reports.view",
                   "hr.view", "hr.pay",
                   "managers.view",
                   "calc.view", "calc.edit",
                   "money.view", "money.confirm", "money.fund"},
    "boss": {"expenses.view",
             "reports.view", "reports.export",
             "managers.view",
             "calc.view",
             "hr.view", "hr.pay",
             "money.view", "money.confirm", "money.fund"},
}
ROLE_LABELS = {"admin": "Administrator", "menejer": "Menejer",
               "xarajatchi": "Ish boshqaruvchi", "boss": "Boss"}

# Yuqoridagi nusxa `permissions.py` bilan bir xilligini tekshiramiz — qo'lda
# ko'chirilgani uchun ular ajralib qolishi mumkin edi.
_perm_src = "\n".join(
    line for line in open(f"{APP}/permissions.py", encoding="utf-8").read().splitlines()
    if not line.startswith(("from flask", "import flask"))
)
_perm_ns = {}
exec(compile(_perm_src, "permissions.py", "exec"), _perm_ns)
if _perm_ns["ROLE_PERMISSIONS"] != ROLE_PERMISSIONS:
    for r in set(_perm_ns["ROLE_PERMISSIONS"]) | set(ROLE_PERMISSIONS):
        real, copy = _perm_ns["ROLE_PERMISSIONS"].get(r), ROLE_PERMISSIONS.get(r)
        if real != copy:
            fails.append(f"ROLE_PERMISSIONS['{r}'] permissions.py bilan mos emas: "
                         f"permissions.py={real}, test={copy}")
if _perm_ns["ROLE_LABELS"] != ROLE_LABELS:
    fails.append(f"ROLE_LABELS mos emas: permissions.py={_perm_ns['ROLE_LABELS']}, "
                 f"test={ROLE_LABELS}")


def fake_url_for(endpoint, **kw):
    if endpoint == "static":
        return f"/static/{kw.get('filename', '')}"
    if endpoint not in endpoints:
        raise AssertionError(f"NOMA'LUM ENDPOINT: {endpoint}")
    return f"/_/{endpoint}"


class FakePagination:
    def __init__(self, items, total=None, page=1, pages=3):
        self.items = items
        self.total = total if total is not None else len(items)
        self.page = page
        self.pages = pages
        self.has_prev = page > 1
        self.has_next = page < pages
        self.prev_num = page - 1
        self.next_num = page + 1

    def iter_pages(self, **kw):
        return [1, 2, None, self.pages]


TODAY = today_local()
NOW_DT = datetime(2026, 11, 17, 12, 0)

user = SimpleNamespace(id=1, username="admin", full_name="Test Admin",
                       display_name="Test Admin", role="admin", is_active_user=True)
client = SimpleNamespace(
    id=1, name="Test MChJ", phone="+998901234567", address="Toshkent",
    notes="Izoh matni", total_debt=Decimal("15000.00"), orders_count=3,
    is_deleted=False, deleted_at=None, company="Test Poligrafiya MChJ",
)
payment = SimpleNamespace(id=1, amount=Decimal("20000.00"), paid_on=TODAY,
                          note="Naqd", payment_method="Naqd", creator=user)
ORDER_PAYMENT_METHODS_TEST = [
    "Naqd", "Karta", "Terminal",
    "Dogovor Marvel", "Dogovor MyPrint", "Dogovor YaTT Nazarova", "Dogovor Yatt Ergashev",
    "Birja",
]
order_file = SimpleNamespace(id=1, original_name="maket.pdf", size_human="1.2 MB",
                             created_at=datetime.now(), creator=user)
tg_settings = SimpleNamespace(id=1, is_enabled=True, bot_token="123:ABC",
                              manager_chat_id="999", notify_new_order=True,
                              notify_payment=False, notify_daily=True, is_ready=True)
company = SimpleNamespace(id=1, name="Test Poligrafiya MChJ", address="Toshkent sh.",
                          phone="+998901234567", email="info@test.uz", tax_id="123456789",
                          bank_name="Ipoteka Bank", bank_account="20208000900001234567",
                          bank_mfo="00443", invoice_note="To'lov 5 kun ichida")
item_a = SimpleNamespace(id=1, order_type="Vizitka", description="Yaltiroq laminat",
                         quantity=100, unit_price=Decimal("500.00"),
                         total_price=Decimal("50000.00"), position=0)
item_b = SimpleNamespace(id=2, order_type="Buklet", description="",
                         quantity=50, unit_price=Decimal("2000.00"),
                         total_price=Decimal("100000.00"), position=1)
material = SimpleNamespace(
    id=1, name="Qog'oz A4 80g", unit="list", quantity=Decimal("240.000"),
    last_price=Decimal("450.00"), min_qty=Decimal("100.000"), is_active=True,
    note="Sifatli ofset", stock_value=Decimal("108000.00"), is_low=False,
    location="A-2 raf",
)
move_in = SimpleNamespace(
    id=1, material=material, kind="kirim", quantity=Decimal("500.000"),
    unit_price=Decimal("450.00"), moved_on=TODAY, order=None, note="Bozordan",
    creator=user, total=Decimal("225000.00"), signed_quantity=Decimal("500.000"),
)
order_expense = SimpleNamespace(id=2, date=TODAY, category="xomashyo",
                                amount=Decimal("12000.00"), description="Qog'oz",
                                creator=user, order_id=1)

supplier = SimpleNamespace(
    id=1, name="Andijon Qog'oz MChJ", phone="+998901112233", address="Andijon",
    note="Ofset qog'oz yetkazadi", is_active=True, is_deleted=False, deleted_at=None,
    purchase_count=4, total_purchased=Decimal("620000.00"),
    total_paid=Decimal("200000.00"), debt=Decimal("420000.00"), credit=Decimal("0.00"),
)
supplier_no_debt = SimpleNamespace(
    id=2, name="Toshkent Plyonka", phone="", address="", note="", is_active=True,
    is_deleted=False, deleted_at=None,
    purchase_count=1, total_purchased=Decimal("50000.00"),
    total_paid=Decimal("50000.00"), debt=Decimal("0.00"), credit=Decimal("0.00"),
)
supplier_payment = SimpleNamespace(id=1, amount=Decimal("200000.00"), paid_on=TODAY,
                                   note="Qisman to'lov", creator=user)
supplier_purchase = SimpleNamespace(id=3, date=TODAY, description="Qog'oz A4 80g — 500 list",
                                    amount=Decimal("225000.00"), is_paid=False)

order = SimpleNamespace(
    id=1, order_number="B-2026-0001", client=client, client_id=1, order_type="Vizitka",
    description="Test tavsif", quantity=100, unit_price=Decimal("500.00"),
    total_price=Decimal("50000.00"), status="ishlab chiqarishda", payment_status="qisman",
    paid_amount_calc=Decimal("20000.00"), remaining=Decimal("30000.00"),
    debt=Decimal("30000.00"), overpaid=Decimal("0.00"),
    deadline=TODAY + timedelta(days=5), created_at=datetime.now(),
    creator=user, payments=[payment], is_overdue=False, days_left=5,
    version=1, is_deleted=False, deleted_at=None, files=[order_file],
    items=[item_a, item_b], items_summary="Vizitka +1 ta",
    expenses=[order_expense], expenses_total=Decimal("129000.00"), expenses_complete=True,
    direct_expenses=Decimal("12000.00"), stock_cost=Decimal("117000.00"),
    materials_used=[], profit=Decimal("-79000.00"), cancel_reason=None,
)
overdue_order = SimpleNamespace(
    id=2, order_number="B-2026-0002", client=client, client_id=1, order_type="Banner",
    description="", quantity=2, unit_price=Decimal("250000.00"),
    total_price=Decimal("500000.00"), status="buyurtma yaratildi", payment_status="to'lanmagan",
    paid_amount_calc=Decimal("0.00"), remaining=Decimal("500000.00"),
    debt=Decimal("500000.00"), overpaid=Decimal("0.00"),
    deadline=TODAY - timedelta(days=3), created_at=datetime.now(),
    creator=user, payments=[], is_overdue=True, days_left=-3,
    version=1, is_deleted=False, deleted_at=None, files=[],
    items=[], items_summary="Banner",
    expenses=[], expenses_total=Decimal("0.00"), expenses_complete=False,
    direct_expenses=Decimal("0.00"), stock_cost=Decimal("0.00"),
    materials_used=[], profit=Decimal("500000.00"), cancel_reason=None,
)
move_out = SimpleNamespace(
    id=2, material=material, material_id=material.id, kind="chiqim", quantity=Decimal("260.000"),
    unit_price=Decimal("450.00"), moved_on=TODAY, order=order, note=None,
    creator=user, total=Decimal("117000.00"), signed_quantity=Decimal("-260.000"),
)
# `order` yuqorida e'lon qilingan, lekin `move_out` shundan keyin yaratiladi —
# shu sabab ombordan sarflangan qatorni shu yerda orqaga bog'laymiz
# (orders/detail.html'dagi tahrirlash/o'chirish tugmalarini sinash uchun).
order.materials_used = [move_out]

expense = SimpleNamespace(id=1, date=TODAY, category="ijara",
                          amount=Decimal("500000.00"), description="Ofis ijarasi",
                          creator=user, order=None, order_id=None,
                          supplier=None, is_paid=True, payment_method=None, paid_via=None)
linked_expense = SimpleNamespace(id=2, date=TODAY, category="xomashyo",
                                 amount=Decimal("12000.00"), description="Qog'oz",
                                 creator=user, order=order, order_id=1,
                                 supplier=None, is_paid=True, payment_method=None, paid_via=None)
transfer_expense = SimpleNamespace(id=3, date=TODAY, category="xomashyo",
                                   amount=Decimal("300000.00"), description="Ombor kirimi: Bo'yoq",
                                   creator=user, order=None, order_id=None,
                                   supplier=SimpleNamespace(id=1, name="Andijon Qog'oz MChJ"),
                                   is_paid=True, payment_method="perechisleniye",
                                   paid_via="Marvel Creative MChJ")
debt_expense = SimpleNamespace(id=4, date=TODAY, category="xomashyo",
                               amount=Decimal("150000.00"), description="Ombor kirimi: Plyonka",
                               creator=user, order=None, order_id=None,
                               supplier=SimpleNamespace(id=2, name="Toshkent Plyonka"),
                               is_paid=False, payment_method=None, paid_via=None)
order_type = SimpleNamespace(id=1, name="Vizitka", unit="dona",
                             default_price=Decimal("150.00"), is_active=True)
UZ_MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
             "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"]
months_rows = [
    {"name": name,
     "income": Decimal("4000000.00"),
     "expense": Decimal("2583333.33"),
     "profit": Decimal("1416666.67")}
    for name in UZ_MONTHS
]

audit = SimpleNamespace(id=1, created_at=datetime.now(), user=user, action="create",
                        entity="order", entity_id=1, detail="B-2026-0001 yaratildi")

# ---- "Pullar" — naqd/karta pul topshirish mocklari (2026-09-07/08) ----
xarajatchi_user = SimpleNamespace(id=6, username="xarajatchi1", full_name="Sherzod Yusupov",
                                  display_name="Sherzod Yusupov", role="xarajatchi",
                                  is_active_user=True)
boss_user = SimpleNamespace(id=7, username="boss1", full_name="Zoxidjon Ergashev",
                            display_name="Zoxidjon Ergashev", role="boss",
                            is_active_user=True)
handover_pending = SimpleNamespace(
    id=1, amount=Decimal("50000.00"), status="kutilmoqda", channel="naqd", is_card=False,
    from_user=user, from_user_id=1, to_user=xarajatchi_user, to_user_id=6,
    order=order, order_id=1, created_at=datetime.now(), confirmed_at=None,
)
handover_confirmed = SimpleNamespace(
    id=2, amount=Decimal("100000.00"), status="qabul qilindi", channel="naqd", is_card=False,
    from_user=user, from_user_id=1, to_user=xarajatchi_user, to_user_id=6,
    order=overdue_order, order_id=2, created_at=datetime.now(), confirmed_at=datetime.now(),
)
card_handover_pending = SimpleNamespace(
    id=3, amount=Decimal("75000.00"), status="kutilmoqda", channel="karta", is_card=True,
    from_user=user, from_user_id=1, to_user=boss_user, to_user_id=7,
    order=order, order_id=1, created_at=datetime.now(), confirmed_at=None,
)
office_deposit = SimpleNamespace(
    id=1, amount=Decimal("200000.00"), note="Kassa to'ldirish", source="Zoxidjon", channel="naqd", created_at=datetime.now(),
    creator=boss_user,
)
cash_expense = SimpleNamespace(
    id=1, date=TODAY, creator=xarajatchi_user, category="xomashyo",
    description="Qog'oz sotib olindi", supplier=None, order=None,
    amount=Decimal("50000.00"), payment_method="naqd",
)

# ---- HR va Manager xisoboti mocklari (2026-08-29, foydalanuvchi qarori) ----
manager_user = SimpleNamespace(id=5, username="komila", full_name="Komila Ahmedova",
                               display_name="Komila Ahmedova", role="menejer", is_active_user=True)
employee = SimpleNamespace(
    id=1, full_name="Sardor Aliyev", phone="+998901234567", birth_date=date(1995, 3, 14),
    user_id=None, user=None, passport_filename=None, passport_original_name=None,
    has_passport=False, is_active=True, note="Dizayner",
)
employee_linked = SimpleNamespace(
    id=2, full_name="Komila Ahmedova", phone="+998901112233", birth_date=date(1990, 11, 2),
    user_id=5, user=manager_user, passport_filename="passport_x.pdf",
    passport_original_name="pasport.pdf", has_passport=True, is_active=True, note="",
)
payment_oylik = SimpleNamespace(id=1, kind="oylik", kind_label="Oylik",
                                amount=Decimal("2000000.00"), paid_on=TODAY, note=None)
payment_avans = SimpleNamespace(id=2, kind="avans", kind_label="Avans",
                                amount=Decimal("500000.00"), paid_on=TODAY, note="Ehtiyoj")
payment_kpi = SimpleNamespace(id=3, kind="kpi", kind_label="KPI",
                              amount=Decimal("300000.00"), paid_on=TODAY, note=None)
hr_months = [
    {"month": m, "name": UZ_MONTHS[m - 1], "salary": Decimal("2000000.00"),
     "payments": [payment_oylik, payment_avans] if m == TODAY.month else [],
     "paid_oylik": Decimal("2000000.00") if m == TODAY.month else Decimal("0.00"),
     "paid_avans": Decimal("500000.00") if m == TODAY.month else Decimal("0.00"),
     "paid_kpi": Decimal("0.00"),
     "paid_total": Decimal("2500000.00") if m == TODAY.month else Decimal("0.00"),
     "remaining": Decimal("-500000.00") if m == TODAY.month else Decimal("2000000.00"),
     "kpi_calc": None, "kpi_remaining": None}
    for m in range(1, 13)
]

manager_client = SimpleNamespace(id=1, name="Test MChJ", company="Test Poligrafiya MChJ",
                                 phone="+998901234567")
manager_order = SimpleNamespace(id=1, order_number="B-2026-0001")

# ---- "Mijozlar bilan ishlash" Kanban pipeline mocklari (2026-08-29, to'rtinchi so'rov) ----
PIPELINE_STAGES_TEST = ["yangi", "aloqada", "taklif_yuborildi", "muvaffaqiyatli", "otkaz"]
PIPELINE_STAGE_LABELS_TEST = {
    "yangi": "Yangi", "aloqada": "Taklif yuborish kutilmoqda",
    "taklif_yuborildi": "Taklifni qabul qilish kutilmoqda",
    "muvaffaqiyatli": "Muvaffaqiyatli", "otkaz": "Bekor qilindi",
}
PIPELINE_STAGE_COLORS_TEST = {
    "yangi": "secondary", "aloqada": "info", "taklif_yuborildi": "primary",
    "muvaffaqiyatli": "success", "otkaz": "danger",
}
pipeline_client_new = SimpleNamespace(id=2, name="Aziz Karimov", company="Aziz Trade",
                                      phone="+998901112233")
pipeline_card_won = SimpleNamespace(
    id=1, stage="muvaffaqiyatli", stage_label="Muvaffaqiyatli", stage_color="success",
    client=manager_client, client_id=1, display_name="Test MChJ", has_proposal=False,
    proposal_original_name=None, order=manager_order, manager=manager_user,
    updated_at=datetime.now(),
)
pipeline_card_new = SimpleNamespace(
    id=2, stage="yangi", stage_label="Yangi", stage_color="secondary",
    client=pipeline_client_new, client_id=2, display_name="Aziz Karimov", has_proposal=True,
    proposal_original_name="taklif.pdf", order=None, manager=manager_user,
    updated_at=datetime.now(),
)
pipeline_card_lost = SimpleNamespace(
    id=3, stage="otkaz", stage_label="Bekor qilindi", stage_color="danger",
    client=manager_client, client_id=1, display_name="Test MChJ", has_proposal=False,
    proposal_original_name=None, order=None, manager=manager_user,
    updated_at=datetime.now(),
)
pipeline_event_open = SimpleNamespace(
    id=1, created_at=datetime.now(), creator=manager_user,
    from_stage=None, to_stage="yangi", is_stage_change=False, note="Birinchi aloqa",
)
pipeline_event_move = SimpleNamespace(
    id=2, created_at=datetime.now(), creator=manager_user,
    from_stage="yangi", to_stage="aloqada", is_stage_change=True, note=None,
)

CONTEXTS = {
    "login.html": {},
    "charts.html": {},
    "dashboard.html": dict(
        total_orders=12, active_orders=4, total_clients=5,
        month_income=Decimal("15000000.00"), month_expenses=Decimal("8000000.00"),
        month_profit=Decimal("7000000.00"), profit_change=12.5,
        overdue_orders=[overdue_order], soon_orders=[order], old_debts=[overdue_order],
        alerts_count=3, recent_orders=[order], overdue_debt_days=30,
        supplier_debt=Decimal("2500000.00"),
        # Xodimlar tug'ilgan kuni eslatmasi — faqat Boss ko'radi (2026-08-30).
        birthday_today=[employee], birthday_tomorrow=[employee_linked],
    ),
    "clients/list.html": dict(clients=[client], pagination=FakePagination([client], 42), q=""),
    "clients/detail.html": dict(
        client=client, orders=[order, overdue_order],
        total_ordered=Decimal("550000.00"), total_paid=Decimal("20000.00"),
        total_debt=Decimal("530000.00"),
        card=dict(first_date=NOW_DT, last_date=NOW_DT, avg_order=Decimal("250000.00"),
                  top_types=[("Vizitka", 2)], debts=[], payments=[],
                  aging={"0-30": Decimal("0"), "31-60": Decimal("0"), "60+": Decimal("0")}),
    ),
    "clients/form.html": dict(client=None, form=None, similar=None),
    "orders/list.html": dict(
        orders=[order, overdue_order], pagination=FakePagination([order], 120),
        statuses=["buyurtma yaratildi", "to'lov qilish jarayonida", "dizayn jarayonida",
                  "ishlab chiqarishda", "yetkazish uchun tayyor", "maxsulot yetkazildi",
                  "bekor qilindi"], status="", q="",
        managers=[], manager_id=None, month="", month_tabs=[(2026, 11, 2)],
        overdue_only=False, overdue_count=1,
    ),
    "orders/form.html": dict(order_types=[order_type], order=None,
                             prefill=None, form=None),
    "orders/detail.html": dict(order=order, payments=[payment],
                               statuses=["ishlab chiqarishda", "yetkazish uchun tayyor", "bekor qilindi"],
                               order_payment_methods=ORDER_PAYMENT_METHODS_TEST,
                               active_xarajatchi=[], active_boss=[], sms_available=True),
    "orders/invoice.html": dict(order=order, today=TODAY, company=company),
    "orders/production_sheet.html": dict(order=order, today=TODAY, company=company,
                                         qr="<svg></svg>", qr_url="http://x/1"),
    "settings/backups.html": dict(items=[dict(name="xisobot-1.db.gz", size=2048, mtime=NOW_DT)],
                                  keep=14, tg_ready=False),
    "finance/pnl.html": dict(
        year=2026, month=11, label="Noyabr 2026", prev_label="Oktabr 2026",
        cur=dict(sales=Decimal("500000"), income=Decimal("300000"), expense=Decimal("100000"),
                 cash_profit=Decimal("200000"), accrual_profit=Decimal("400000")),
        prev=dict(sales=Decimal("0"), income=Decimal("0"), expense=Decimal("0"),
                  cash_profit=Decimal("0"), accrual_profit=Decimal("0")),
        change=dict(sales=None, income=12.5, expense=-3.0, cash_profit=20.0, accrual_profit=None),
        cat_rows=[dict(name="ijara", amount=Decimal("100000"), prev=Decimal("0"), share=100.0, change=None)],
        cash_margin=66.7, accrual_margin=80.0,
        months=["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust",
                "Sentabr", "Oktabr", "Noyabr", "Dekabr"],
    ),
    "orders/deleted.html": dict(orders=[order]),
    "clients/deleted.html": dict(clients=[client]),
    "finance/expenses.html": dict(
        expenses=[expense, linked_expense, transfer_expense, debt_expense],
        pagination=FakePagination([expense], 33),
        categories=["ijara", "ish haqi", "ofis xarajatlari"], category="",
        total_all=Decimal("25000000.00"),
        transfer_totals=[{"company": "Marvel Creative MChJ", "total": Decimal("300000.00")},
                         {"company": "MyPrint MChJ", "total": Decimal("120000.00")}],
        transfer_total_all=Decimal("420000.00"),
    ),
    "finance/expense_form.html": dict(categories=["ijara", "ofis xarajatlari"],
                                      materials=[material],
                                      selected_order=None, expense=None, form=None,
                                      # tezkor kirim oynasi (2026-11-17) — stock.manage bo'lsa
                                      quick_receive=True, units=["dona", "list", "kg"],
                                      suppliers=[supplier, supplier_no_debt],
                                      payer_companies=["Marvel Creative MChJ", "MyPrint MChJ"]),
    "stock/list.html": dict(materials=[material], q="", show_all=False,
                            total_value=Decimal("108000.00"), low_count=0),
    "stock/material_form.html": dict(material=None, form=None,
                                     units=["dona", "list", "kg"]),
    "stock/receive.html": dict(materials=[material], suppliers=[supplier, supplier_no_debt],
                               preselected_id=None,
                               office_balance=Decimal("-25000.00"),
                               office_card_balance=Decimal("75000.00"),
                               today_date=TODAY, form=None,
                               units=["dona", "list", "kg"],
                               payer_companies=["Marvel Creative MChJ", "MyPrint MChJ"]),
    "stock/detail.html": dict(material=material, moves=[move_in, move_out],
                              received=Decimal("225000.00"), used=Decimal("117000.00")),
    "finance/stock_expense_form.html": dict(move=move_out, order=order,
                                            materials=[material]),
    "suppliers/list.html": dict(suppliers=[supplier, supplier_no_debt], q="", show_all=False,
                                total_debt=Decimal("420000.00"),
                                top=[{"supplier": supplier, "purchased": Decimal("620000.00"), "count": 4},
                                     {"supplier": supplier_no_debt, "purchased": Decimal("50000.00"), "count": 1}]),
    "suppliers/form.html": dict(supplier=None, form=None),
    "suppliers/detail.html": dict(supplier=supplier, purchases=[supplier_purchase],
                                  payments=[supplier_payment]),
    "suppliers/deleted.html": dict(suppliers=[supplier]),
    "finance/report.html": dict(
        year=2026, months=months_rows,
        total_income=Decimal("48000000.00"), total_expense=Decimal("31000000.00"),
        total_profit=Decimal("17000000.00"),
        income_totals=[
            {"method": "Naqd", "total": Decimal("18000000.00"), "is_company": False,
             "today_total": Decimal("500000.00")},
            {"method": "Dogovor Marvel", "total": Decimal("20000000.00"), "is_company": True,
             "today_total": Decimal("0.00")},
            {"method": "Dogovor MyPrint", "total": Decimal("10000000.00"), "is_company": True,
             "today_total": Decimal("0.00")},
        ],
        income_total_all=Decimal("48000000.00"),
        income_company_total=Decimal("30000000.00"),
        income_today_total_all=Decimal("500000.00"),
        income_month=0,
        category_rows=[{"name": "ijara", "amount": Decimal("12000000.00"), "count": 12},
                       {"name": "ish haqi", "amount": Decimal("19000000.00"), "count": 24}],
        linked=Decimal("800000.00"), general=Decimal("30200000.00"),
        stock_used=Decimal("117000.00"),
        order_rows=[{"order": order, "spent": Decimal("12000.00"),
                     "revenue": Decimal("50000.00"), "profit": Decimal("38000.00")}],
        product_rows=[{"name": "Vizitka", "spent": Decimal("12000.00"),
                       "revenue": Decimal("50000.00"), "profit": Decimal("38000.00"), "count": 3}],
        manager_rows=[{"manager": manager_user, "clients_count": 2, "total_sum": Decimal("32650500.00")}],
        supplier_debt_total=Decimal("2500000.00"),
    ),
    "finance/analytics.html": dict(
        year=2026,
        top_clients=[{"name": "Test MChJ", "total": Decimal("5000000.00")}],
        top_types=[{"name": "Vizitka", "count": 12, "total": Decimal("3000000.00")}],
        total_orders=50, cancelled=3, cancel_rate=6.0,
        avg_order=Decimal("450000.00"), revenue_sum=Decimal("22500000.00"),
        debtors=[{"client": client, "debt": Decimal("530000.00")}],
    ),
    "users.html": dict(users=[user]),
    "user_form.html": dict(roles=list(ROLE_LABELS), user=None, form=None),
    "change_password.html": {},
    "audit_log.html": dict(entries=[audit], pagination=FakePagination([audit], 200),
                           users=[user], entities=["order"], actions=["update"],
                           f={"user_id": "", "entity": "", "action": "", "q": "", "from": "", "to": ""}),
    "settings/order_types.html": dict(types=[order_type]),
    "settings/order_type_form.html": dict(order_type=None, form=None),
    "settings/company.html": dict(company=company, form=None),
    "settings/telegram.html": dict(settings=tg_settings, form=None),
    "finance/supplier_debts.html": dict(
        debtors=[supplier], total_debt=Decimal("420000.00"),
        total_credit=Decimal("0.00"), supplier_count=2,
    ),
    "hr/list.html": dict(
        rows=[
            {"employee": employee, "salary": Decimal("2000000.00"),
             "paid": {"oylik": Decimal("2000000.00"), "avans": Decimal("500000.00"),
                      "kpi": Decimal("0.00"), "jami": Decimal("2500000.00")},
             "remaining": Decimal("-500000.00")},
            {"employee": employee_linked, "salary": Decimal("2500000.00"),
             "paid": {"oylik": Decimal("0.00"), "avans": Decimal("0.00"),
                      "kpi": Decimal("0.00"), "jami": Decimal("0.00")},
             "remaining": Decimal("2500000.00")},
        ],
        year=2026, month=8, month_name="Avgust",
        total_salary=Decimal("4500000.00"), total_given=Decimal("2500000.00"),
        can_manage=True,
    ),
    "hr/form.html": dict(employee=None, managers=[manager_user], form=None),
    "hr/detail.html": dict(
        employee=employee, year=2026, months=hr_months, today=TODAY,
        total_salary_year=Decimal("24000000.00"), total_given_year=Decimal("2500000.00"),
        payment_kinds=["oylik", "avans", "kpi"],
        payment_kind_labels={"oylik": "Oylik", "avans": "Avans", "kpi": "KPI"},
        can_manage=True, can_pay=True,
        period_options=[{"value": "2026-11", "label": "Noyabr 2026"}],
        current_period="2026-11", uz_months=["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
                                             "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"],
    ),
    "managers/list.html": dict(
        rows=[{"manager": manager_user, "clients_count": 2, "total_clients": 5,
               "total_sum": Decimal("32650500.00"), "plan_amount": Decimal("100000000.00"),
               "remaining": Decimal("67349500.00"), "percent": 32.7}],
        year=2026, month=8, month_name="Avgust",
        grand_total=Decimal("40750500.00"), can_manage=True,
    ),
    "managers/detail.html": dict(
        manager=manager_user, year=2026, month=8, month_name="Avgust",
        summary={"clients_count": 2, "total_sum": Decimal("32650500.00")},
        plan_amount=Decimal("100000000.00"), remaining=Decimal("67349500.00"), percent=32.7,
        kpi_amount=Decimal("979515.00"), employee_salary=Decimal("2500000.00"),
        trend=[{"label": m, "total": Decimal("5000000.00")} for m in UZ_MONTHS[2:8]],
        orders=[order], can_manage=True, today=TODAY,
        active_card_count=2, today_event_count=1,
    ),
    "managers/pipeline.html": dict(
        columns={
            "yangi": [pipeline_card_new], "aloqada": [], "taklif_yuborildi": [],
            "muvaffaqiyatli": [pipeline_card_won], "otkaz": [pipeline_card_lost],
        },
        stages=PIPELINE_STAGES_TEST, stage_labels=PIPELINE_STAGE_LABELS_TEST,
        stage_colors=PIPELINE_STAGE_COLORS_TEST,
        all_managers=[manager_user], manager_filter_id=None, q="",
        can_add=True, show_manager_column=True,
    ),
    "managers/pipeline_card.html": dict(
        card=pipeline_card_new, events=[pipeline_event_open, pipeline_event_move],
        stages=PIPELINE_STAGES_TEST, stage_labels=PIPELINE_STAGE_LABELS_TEST,
        stage_colors=PIPELINE_STAGE_COLORS_TEST, can_manage=True,
    ),
    "managers/jurnal.html": dict(),
    "money/list.html": dict(
        pending=[handover_pending, card_handover_pending], confirmed=[handover_confirmed],
        office={
            "cash": {"cash_in": Decimal("150000.00"), "deposited": Decimal("200000.00"),
                     "spent": Decimal("400000.00"), "balance": Decimal("-50000.00")},
            "card": {"cash_in": Decimal("75000.00"), "deposited": Decimal("0.00"),
                     "spent": Decimal("25000.00"), "balance": Decimal("50000.00")},
            "total": {"cash_in": Decimal("225000.00"), "deposited": Decimal("200000.00"),
                      "spent": Decimal("425000.00"), "balance": Decimal("0.00")},
        },
        office_deposits=[office_deposit], deposit_sources=["Zoxidjon", "Karta"],
        now=datetime(2026, 11, 17, 13, 30),
        cash_expenses=[cash_expense],
        can_confirm=True,
    ),
    "xisoblovchi/backup.html": dict(count=12),
    "errors/error.html": dict(code=404, title="Topilmadi", message="Sahifa yo'q"),
}

# barcha shablonlar qamrab olinganini tekshiramiz
all_templates = {os.path.relpath(t, f"{APP}/templates").replace("\\", "/") for t in template_files}
uncovered = all_templates - set(CONTEXTS) - {"base.html"}
if uncovered:
    for u in uncovered:
        fails.append(f"TEST QILINMAGAN shablon: {u}")
        print(f"\n  FAIL test qilinmagan shablon: {u}")

def make_env(role, perms):
    env = Environment(loader=FileSystemLoader(f"{APP}/templates"), undefined=StrictUndefined)
    env.globals["url_for"] = fake_url_for
    env.globals["get_flashed_messages"] = lambda with_categories=False: (
        [("success", "test xabar")] if with_categories else []
    )
    env.globals["current_user"] = SimpleNamespace(
        is_authenticated=True, id=1, username="test", full_name="Test User",
        display_name="Test User", role=role,
    )
    env.globals["request"] = SimpleNamespace(endpoint="main.dashboard", args={})
    env.globals["csrf_token"] = lambda: "TEST-CSRF-TOKEN"
    env.globals["new_form_token"] = lambda: "0" * 32
    env.globals["has_perm"] = lambda p, _p=perms: p in _p
    env.globals["role_label"] = lambda r: ROLE_LABELS.get(r, r)
    env.globals["role_description"] = lambda r: "tavsif"
    env.globals["today"] = today_local
    env.filters["status_color"] = status_color
    env.filters["payment_color"] = payment_color
    env.filters["status_icon"] = status_icon
    env.filters["category_icon"] = category_icon
    env.filters["uzs"] = uzs
    env.filters["whole"] = whole
    env.filters["qty"] = qty
    env.filters["date_uz"] = date_uz
    env.filters["datetime_uz"] = datetime_uz
    return env


print(f"\n=== RENDER: {len(CONTEXTS)} shablon × 4 rol ===")
for role, perms in ROLE_PERMISSIONS.items():
    env = make_env(role, perms)

    errors = 0
    for tpl, ctx in CONTEXTS.items():
        try:
            env.get_template(tpl).render(**ctx)
        except Exception as e:
            errors += 1
            fails.append(f"[{role}] {tpl}: {type(e).__name__}: {e}")
            print(f"  FAIL [{role}] {tpl}: {type(e).__name__}: {e}")
    if errors == 0:
        print(f"  OK   {role:<12} — {len(CONTEXTS)} shablon xatosiz")

# ---------------------------------------------------------------- 3b. ortiqcha to'lov
# Mijoz qarzdan ko'p to'lasa "Avans (zapas)" tarmog'i ham render bo'lishi kerak.
print("\n=== ORTIQCHA TO'LOV (AVANS) SHABLONLARI ===")
prepaid_client = SimpleNamespace(
    id=2, name="Avansli MChJ", phone="+998901112233", address="Samarqand",
    notes=None, total_debt=Decimal("-30000.00"), orders_count=1,
    is_deleted=False, deleted_at=None, company=None,
)
prepaid_order = SimpleNamespace(
    id=3, order_number="B-2026-0003", client=prepaid_client, client_id=2,
    order_type="Banner", description="", quantity=1,
    unit_price=Decimal("70000.00"), total_price=Decimal("70000.00"),
    status="buyurtma yaratildi", payment_status="to'liq",
    paid_amount_calc=Decimal("100000.00"), remaining=Decimal("-30000.00"),
    debt=Decimal("0.00"), overpaid=Decimal("30000.00"),
    deadline=None, created_at=datetime.now(), creator=user,
    payments=[payment], is_overdue=False, days_left=None,
    version=1, is_deleted=False, deleted_at=None, files=[],
    items=[item_a], items_summary="Banner",
    expenses=[], expenses_total=Decimal("0.00"), expenses_complete=False,
    direct_expenses=Decimal("0.00"), stock_cost=Decimal("0.00"),
    materials_used=[], profit=Decimal("70000.00"), cancel_reason=None,
)
PREPAID_CONTEXTS = {
    "orders/detail.html": dict(order=prepaid_order, payments=[payment],
                               statuses=["buyurtma yaratildi", "to'lov qilish jarayonida",
                                         "bekor qilindi"],
                               order_payment_methods=ORDER_PAYMENT_METHODS_TEST,
                               active_xarajatchi=[], active_boss=[], sms_available=False),
    "orders/list.html": dict(orders=[prepaid_order],
                             pagination=FakePagination([prepaid_order], 1),
                             statuses=["buyurtma yaratildi", "to'lov qilish jarayonida",
                                       "dizayn jarayonida", "ishlab chiqarishda",
                                       "yetkazish uchun tayyor", "maxsulot yetkazildi",
                                       "bekor qilindi"],
                             status="", q="", managers=[], manager_id=None,
                             month="", month_tabs=[], overdue_only=False, overdue_count=0),
    "clients/list.html": dict(clients=[prepaid_client],
                              pagination=FakePagination([prepaid_client], 1), q=""),
    "clients/detail.html": dict(
        client=prepaid_client, orders=[prepaid_order],
        total_ordered=Decimal("70000.00"), total_paid=Decimal("100000.00"),
        total_debt=Decimal("-30000.00"),
        card=dict(first_date=NOW_DT, last_date=NOW_DT, avg_order=Decimal("250000.00"),
                  top_types=[("Vizitka", 2)], debts=[], payments=[],
                  aging={"0-30": Decimal("0"), "31-60": Decimal("0"), "60+": Decimal("0")}),
    ),
    "orders/invoice.html": dict(order=prepaid_order, today=TODAY, company=company),
}
for role, perms in ROLE_PERMISSIONS.items():
    env = make_env(role, perms)
    for tpl, ctx in PREPAID_CONTEXTS.items():
        try:
            html = env.get_template(tpl).render(**ctx)
        except Exception as e:
            fails.append(f"[avans/{role}] {tpl}: {type(e).__name__}: {e}")
            print(f"  FAIL [avans/{role}] {tpl}: {type(e).__name__}: {e}")
            continue
        if "Avans" not in html:
            fails.append(f"[avans/{role}] {tpl}: 'Avans' matni ko'rinmadi")
            print(f"  FAIL [avans/{role}] {tpl}: 'Avans' matni ko'rinmadi")
print(f"  OK   4 rol × {len(PREPAID_CONTEXTS)} shablon avans holatida")

# ---------------------------------------------------------------- 4. rol ajratish
print("\n=== ROLLAR BO'YICHA MENYU AJRATILISHI ===")
EXPECTED_MENU = {
    # "Bosh sahifa" endi barcha rollarga ko'rinadi (2026-08-29, uchinchi
    # so'rov) — reports.view bilan bog'liq emas. "Manager xisoboti"dan keyin
    # barcha rollarga (managers.view bo'lgani uchun) yangi alohida
    # "Mijozlar bilan ishlash" havolasi qo'shildi.
    # "Firma ma'lumotlari" hali ham vaqtincha yashirilgan (2026-08-29,
    # foydalanuvchi so'rovi bilan) — base.html'da Jinja izohiga olingan.
    # "Telegram" 2026-09-05'da foydalanuvchi so'rovi bilan qaytarildi.
    "admin": ["Bosh sahifa", "Buyurtmalar", "Mijozlar", "Ombor", "Taminotchilar", "Manager xisoboti",
              "Mijozlar bilan ishlash",
              "Pullar", "Xarajatlar", "Moliyaviy hisobot", "Foyda va zarar", "Tahlil", "Taminotchi qarzlari", "HR",
              "Buyurtma turlari", "Telegram", "Zaxira nusxa",
              "O'chirilgan buyurtmalar", "O'chirilgan mijozlar", "O'chirilgan taminotchilar",
              "Foydalanuvchilar", "Harakatlar jurnali", "Xisoblovchi"],
    "menejer": ["Bosh sahifa", "Buyurtmalar", "Mijozlar", "Manager xisoboti",
                "Mijozlar bilan ishlash", "Pullar", "Xisoblovchi"],
    "xarajatchi": ["Bosh sahifa", "Buyurtmalar", "Ombor", "Taminotchilar", "Manager xisoboti",
                   "Mijozlar bilan ishlash",
                   "Pullar", "Xarajatlar", "Moliyaviy hisobot", "Foyda va zarar", "Tahlil", "Taminotchi qarzlari", "HR",
                   "Xisoblovchi"],
    "boss": ["Bosh sahifa", "Manager xisoboti", "Mijozlar bilan ishlash", "Pullar", "Xarajatlar",
             "Moliyaviy hisobot", "Foyda va zarar", "Tahlil", "Taminotchi qarzlari", "HR", "Xisoblovchi"],
}
for role, perms in ROLE_PERMISSIONS.items():
    env = Environment(loader=FileSystemLoader(f"{APP}/templates"), undefined=StrictUndefined)
    env.globals.update({
        "url_for": fake_url_for,
        "get_flashed_messages": lambda with_categories=False: [],
        "current_user": SimpleNamespace(is_authenticated=True, id=1, username="t",
                                        full_name="T", display_name="T", role=role),
        "request": SimpleNamespace(endpoint="main.dashboard", args={}),
        "csrf_token": lambda: "T",
        "new_form_token": lambda: "0" * 32,
        "has_perm": lambda p, _p=perms: p in _p,
        "role_label": lambda r: r, "role_description": lambda r: "",
        "today": today_local,
    })
    for n, f in [("status_color", status_color), ("payment_color", payment_color),
                 ("status_icon", status_icon), ("category_icon", category_icon),
                 ("uzs", uzs), ("whole", whole), ("qty", qty), ("date_uz", date_uz), ("datetime_uz", datetime_uz)]:
        env.filters[n] = f

    out = env.get_template("dashboard.html").render(**CONTEXTS["dashboard.html"])
    nav = out[out.find("<nav"):out.find("</nav>")]
    links = [l.strip() for l in re.findall(r'bi-[\w-]+"></i>\s*([^<\n]+)', nav)]
    if links == EXPECTED_MENU[role]:
        print(f"  OK   {role:<12} -> {links}")
    else:
        fails.append(f"{role} menyusi: kutilgan {EXPECTED_MENU[role]}, olingan {links}")
        print(f"  FAIL {role:<12} -> {links}")
        print(f"       kutilgan: {EXPECTED_MENU[role]}")

# menejer buyurtma sahifasida "Excel" tugmasini ko'rmasligi kerak (reports.export yo'q)
print("\n=== TUGMALARNI YASHIRISH ===")
def render_for(role, tpl):
    perms = ROLE_PERMISSIONS[role]
    env = Environment(loader=FileSystemLoader(f"{APP}/templates"), undefined=StrictUndefined)
    env.globals.update({
        "url_for": fake_url_for,
        "get_flashed_messages": lambda with_categories=False: [],
        "current_user": SimpleNamespace(is_authenticated=True, id=1, username="t",
                                        full_name="T", display_name="T", role=role),
        "request": SimpleNamespace(endpoint="orders.list_orders", args={}),
        "csrf_token": lambda: "T",
        "new_form_token": lambda: "0" * 32,
        "has_perm": lambda p, _p=perms: p in _p,
        "role_label": lambda r: r, "role_description": lambda r: "",
        "today": today_local,
    })
    for n, f in [("status_color", status_color), ("payment_color", payment_color),
                 ("status_icon", status_icon), ("category_icon", category_icon),
                 ("uzs", uzs), ("whole", whole), ("qty", qty), ("date_uz", date_uz), ("datetime_uz", datetime_uz)]:
        env.filters[n] = f
    return env.get_template(tpl).render(**CONTEXTS[tpl])

checks = [
    ("boss", "orders/list.html", "Yangi buyurtma", False, "boss buyurtma yarata olmaydi"),
    ("boss", "orders/list.html", "Excel", True, "boss Excel eksport qila oladi"),
    ("boss", "orders/detail.html", "To'lov qo'shish", False, "boss to'lov qo'sha olmaydi"),
    ("boss", "finance/expenses.html", "Yangi xarajat", False, "boss xarajat kirita olmaydi"),
    ("boss", "clients/list.html", "Yangi mijoz", False, "boss mijoz qo'sha olmaydi"),
    ("boss", "stock/list.html", "Kirim", False, "boss omborga mahsulot qo'sha olmaydi"),
    ("xarajatchi", "stock/list.html", "Kirim", True, "xarajatchi omborni yuritadi"),
    ("menejer", "orders/list.html", "Yangi buyurtma", False,
     "buyurtma ro'yxatida 'Yangi buyurtma' tugmasi yo'q (endi faqat pipeline orqali)"),
    ("menejer", "orders/list.html", "Excel", False, "menejerda eksport huquqi yo'q"),
    ("menejer", "orders/detail.html", "To'lov qo'shish", True, "menejer to'lov qo'sha oladi"),
    ("menejer", "orders/detail.html", "Shu buyurtma xarajatlari", False,
     "menejerga buyurtma xarajati ko'rinmaydi"),
    ("menejer", "finance/expenses.html", "Yangi xarajat", False,
     "menejer xarajat kirita olmaydi"),
    ("xarajatchi", "orders/list.html", "Yangi buyurtma", False,
     "xarajatchi buyurtma yarata olmaydi"),
    ("xarajatchi", "clients/list.html", "Yangi mijoz", False, "xarajatchi mijoz qo'sha olmaydi"),
    ("xarajatchi", "finance/expenses.html", "Yangi xarajat", True, "xarajatchi xarajat kirita oladi"),
    ("boss", "suppliers/list.html", "Yangi taminotchi", False,
     "boss taminotchi qo'sha olmaydi"),
    ("boss", "suppliers/detail.html", "To'lov qilish", False,
     "boss taminotchiga to'lov qila olmaydi"),
    ("xarajatchi", "suppliers/list.html", "Yangi taminotchi", True,
     "xarajatchi taminotchi qo'sha oladi"),
    ("xarajatchi", "suppliers/detail.html", "To'lov qilish", True,
     "xarajatchi taminotchiga to'lov qila oladi"),
    ("admin", "suppliers/detail.html", "/_/suppliers.delete_supplier", True,
     "admin taminotchini o'chira oladi"),
    ("xarajatchi", "suppliers/detail.html", "/_/suppliers.delete_supplier", False,
     "xarajatchi taminotchini o'chira olmaydi (faqat admin)"),
    ("boss", "suppliers/detail.html", "/_/suppliers.delete_supplier", False,
     "boss taminotchini o'chira olmaydi"),
    ("admin", "stock/detail.html", "Qoldiq/narxni tuzatish", True,
     "admin ombordagi mahsulot qoldig'i/narxini tuzata oladi"),
    ("xarajatchi", "stock/detail.html", "Qoldiq/narxni tuzatish", False,
     "xarajatchi qoldiq/narxni tuzata olmaydi (faqat admin)"),
    ("menejer", "stock/detail.html", "Qoldiq/narxni tuzatish", False,
     "menejerda ombor huquqi yo'q"),
    # Mahsulotni butunlay o'chirish — faqat admin (2026-11-17)
    ("admin", "stock/detail.html", "/_/stock.delete_material", True,
     "admin mahsulotni o'chira oladi"),
    ("admin", "stock/detail.html", "tarixi bilan birga butunlay", True,
     "tarixi bor mahsulotda qayta tasdiqlash so'raladi"),
    ("xarajatchi", "stock/detail.html", "/_/stock.delete_material", False,
     "xarajatchi mahsulotni o'chira olmaydi (faqat admin)"),
    # Xarajat formasi: o'ng ustun, taksi qatori, tezkor kirim (2026-11-17)
    ("xarajatchi", "finance/expense_form.html", 'id="stockPanelCol"', True,
     "xarajat formasida ombor ustuni bor"),
    ("xarajatchi", "finance/expense_form.html", 'name="taxi_enabled"', True,
     "xarajat formasida taksi qatori bor"),
    ("xarajatchi", "finance/expense_form.html", "/_/stock.quick_receive", True,
     "xarajat formasida tezkor kirim oynasi bor"),
    ("xarajatchi", "orders/detail.html", "Holatni o'zgartirish", True,
     "xarajatchi holat blokini ko'radi (faqat ishlab chiqarish->tayyor uchun)"),
    ("boss", "orders/detail.html", "Holatni o'zgartirish", False,
     "bossda holat o'zgartirish huquqi yo'q"),
    ("admin", "orders/list.html", "kiritilgan", True,
     "adminga buyurtma xarajati kiritilgani ko'rinadi"),
    ("menejer", "orders/list.html", "Xarajat", False,
     "menejerga xarajat ustuni ko'rinmaydi"),
]
for role, tpl, needle, should_exist, desc in checks:
    out = render_for(role, tpl)
    found = needle in out
    if found == should_exist:
        print(f"  OK   {desc}")
    else:
        fails.append(f"{desc}: '{needle}' {'topilmadi' if should_exist else 'topildi (yashirilishi kerak edi)'}")
        print(f"  FAIL {desc}")

print()
if fails:
    print(f"XATOLAR ({len(fails)}):")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("BARCHA SHABLON VA ROL TESTLARI MUVAFFAQIYATLI")
