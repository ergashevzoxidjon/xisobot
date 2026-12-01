"""Maxsus tekshiruv (2026-12-01): buyurtma xarajati "to'liq" yoki "qisman" kiritilgani.

Buyurtmalar ro'yxatidagi "Xarajat" ustuni avval xarajat bor-yo'qligini
ko'rsatardi. Endi xarajat formasi pastida "to'liq kiritildi" belgisi bor:
  - xarajat yo'q            -> "kiritilmagan"
  - xarajat bor, belgisiz   -> "qisman kiritilgan"
  - xarajat bor, belgili    -> "kiritilgan"
"""
import html
import os
import sys
import tempfile
from decimal import Decimal

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
os.environ["SECRET_KEY"] = "test-secret"

fails = []


def check(label, cond):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}")
    if not cond:
        fails.append(label)


db_fd, db_path = tempfile.mkstemp(suffix=".sqlite")
os.close(db_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"

from app import create_app
from extensions import db
from models import User, Client, Order, OrderItem, CashDeposit

app = create_app()
app.config["WTF_CSRF_ENABLED"] = False
app.config["TESTING"] = True

with app.app_context():
    db.create_all()
    admin = User(username="admin1", full_name="Admin", role="admin", is_active_user=True)
    admin.set_password("parol123")
    db.session.add(admin)
    db.session.flush()
    client = Client(name="Test mijoz")
    db.session.add(client)
    db.session.flush()
    db.session.add(CashDeposit(amount=Decimal("1000000.00"), note="test", created_by=admin.id))
    ids = []
    for n in ("B-2026-8001", "B-2026-8002", "B-2026-8003"):
        o = Order(order_number=n, client_id=client.id, created_by=admin.id)
        o.items.append(OrderItem(order_type="Vizitka", quantity=1, unit_price=Decimal("500000.00"),
                                 total_price=Decimal("500000.00"), position=0))
        o.recalc_from_items()
        db.session.add(o)
        db.session.flush()
        ids.append(o.id)
    db.session.commit()
    o_none, o_partial, o_full = ids


def text(r):
    return html.unescape(r.data.decode())


def taxi(c, order_id, complete):
    data = {"order_id": str(order_id), "taxi_enabled": "1", "taxi_count": "1", "taxi_price": "20000",
            "expense_material": "", "expense_description": "", "expense_quantity": "1",
            "expense_unit_price": ""}
    if complete:
        data["expenses_complete"] = "1"
    return c.post("/moliya/xarajatlar/yangi", data=data, follow_redirects=True)


def status_in_list(body, number):
    """Ro'yxatdagi shu buyurtma qatoridagi xarajat belgisi."""
    row = body.split(number, 1)[1].split("</tr>", 1)[0]
    if "qisman kiritilgan" in row:
        return "qisman"
    if "kiritilmagan" in row:
        return "yo'q"
    if "kiritilgan" in row:
        return "to'liq"
    return "?"


print("\n=== XARAJAT: TO'LIQ / QISMAN / KIRITILMAGAN ===")
with app.test_client() as c:
    c.post("/login", data={"username": "admin1", "password": "parol123"}, follow_redirects=True)

    r = c.get(f"/moliya/xarajatlar/yangi?order_id={o_none}")
    body = text(r)
    check("Formada pastdagi 'to'liq kiritildi' belgisi bor", 'name="expenses_complete"' in body)
    check("Boshida belgilanmagan", "checked" not in body.split('id="expensesComplete"', 1)[1][:40])

    taxi(c, o_partial, complete=False)
    taxi(c, o_full, complete=True)

    with app.app_context():
        check("Belgisiz saqlanganda expenses_complete=False",
              db.session.get(Order, o_partial).expenses_complete is False)
        check("Belgili saqlanganda expenses_complete=True",
              db.session.get(Order, o_full).expenses_complete is True)

    body = text(c.get("/buyurtmalar/"))
    check("Xarajatsiz buyurtma: kiritilmagan", status_in_list(body, "B-2026-8001") == "yo'q")
    check("Belgisiz xarajat: qisman kiritilgan", status_in_list(body, "B-2026-8002") == "qisman")
    check("Belgili xarajat: kiritilgan", status_in_list(body, "B-2026-8003") == "to'liq")

    # qayta ochilganda hozirgi holat ko'rinadi
    body = text(c.get(f"/moliya/xarajatlar/yangi?order_id={o_full}"))
    check("To'liq buyurtmada belgi oldindan qo'yilgan", "checked" in body.split('id="expensesComplete"', 1)[1][:40])
    body = text(c.get(f"/moliya/xarajatlar/yangi?order_id={o_partial}"))
    check("Qisman buyurtmada belgi qo'yilmagan", "checked" not in body.split('id="expensesComplete"', 1)[1][:40])

    # keyingi xarajatda belgini olib tashlasa — yana qisman
    taxi(c, o_full, complete=False)
    body = text(c.get("/buyurtmalar/"))
    check("Belgi olib tashlansa — yana qisman", status_in_list(body, "B-2026-8003") == "qisman")

    # qidiruv JSON'ida ham belgi bor (formada buyurtma tanlanganda kerak)
    data = c.get("/buyurtmalar/qidiruv?q=B-2026-8002").get_json()
    check("Qidiruv javobida expenses_complete bor", bool(data) and "expenses_complete" in data[0])

try:
    os.unlink(db_path)
except OSError:
    pass   # Windows: fayl hali band bo'lishi mumkin

print()
if fails:
    print(f"XATOLAR ({len(fails)}):")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("BARCHA TEKSHIRUVLAR MUVAFFAQIYATLI")
