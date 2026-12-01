from decimal import Decimal

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from sqlalchemy.dialects.mysql import LONGTEXT

from extensions import db, login_manager
from utils import now_local, today_local, to_money, to_qty, ZERO, QTY_ZERO

ROLES = ["admin", "menejer", "xarajatchi", "boss"]


# Buyurtma holati 6 bosqichli ishlab chiqarish jarayonini aks ettiradi
# (2026-08-27, foydalanuvchi qarori — "xolatni o'zgarishda ketma-ketlik
# bo'lishi muhim"). O'tish FAQAT OLDINGA, bosqich tashlab o'tib bo'lmaydi —
# yagona istisno "bekor qilindi" (istalgan bosqichdan, yetkazilgandan
# tashqari) va undan qayta "buyurtma yaratildi"ga tiklash.
STATUS_NEW = "buyurtma yaratildi"
STATUS_PAYMENT = "to'lov qilish jarayonida"
STATUS_DESIGN = "dizayn jarayonida"
STATUS_PRODUCTION = "ishlab chiqarishda"
STATUS_READY = "yetkazish uchun tayyor"
STATUS_DELIVERED = "maxsulot yetkazildi"
STATUS_CANCELLED = "bekor qilindi"

ORDER_STATUSES = [STATUS_NEW, STATUS_PAYMENT, STATUS_DESIGN, STATUS_PRODUCTION,
                  STATUS_READY, STATUS_DELIVERED, STATUS_CANCELLED]
# Bekor qilingan buyurtma moliyaviy hisob-kitobga kirmaydi. "Faol" — hali
# yetkazishga tayyor bo'lmagan, hamon jarayondagi buyurtmalar (bosh sahifa
# statistikasi uchun).
ACTIVE_STATUSES = [STATUS_NEW, STATUS_PAYMENT, STATUS_DESIGN, STATUS_PRODUCTION]
COUNTABLE_STATUSES = [s for s in ORDER_STATUSES if s != STATUS_CANCELLED]

# Ruxsat etilgan holat o'tishlari — qat'iy ketma-ket, orqaga qaytish yo'q.
# "Bekor qilindi" — istisno: yetkazilgandan tashqari istalgan bosqichdan
# bekor qilish mumkin; bekor qilingan buyurtma faqat qaytadan boshidan
# ("buyurtma yaratildi") tiklanadi.
ALLOWED_TRANSITIONS = {
    STATUS_NEW:        [STATUS_PAYMENT, STATUS_CANCELLED],
    STATUS_PAYMENT:    [STATUS_DESIGN, STATUS_CANCELLED],
    STATUS_DESIGN:     [STATUS_PRODUCTION, STATUS_CANCELLED],
    STATUS_PRODUCTION: [STATUS_READY, STATUS_CANCELLED],
    STATUS_READY:      [STATUS_DELIVERED, STATUS_CANCELLED],
    STATUS_DELIVERED:  [],                # yakuniy bosqich — bu yerdan chiqib bo'lmaydi
    STATUS_CANCELLED:  [STATUS_NEW],      # bekor qilinganini qaytadan boshidan tiklash
}


def can_transition(from_status, to_status):
    if from_status == to_status:
        return True
    return to_status in ALLOWED_TRANSITIONS.get(from_status, [])

PAYMENT_UNPAID = "to'lanmagan"
PAYMENT_PARTIAL = "qisman"
PAYMENT_FULL = "to'liq"
PAYMENT_STATUSES = [PAYMENT_UNPAID, PAYMENT_PARTIAL, PAYMENT_FULL]

# "buyurtma" — aniq buyurtmaga sarflangan xarajat. Uni foydalanuvchi qo'lda
# tanlamaydi: buyurtma tanlanganda tizim o'zi shu turkumni qo'yadi. Shu
# sababli u tanlov/filtr tugmalarida ko'rsatilmaydi (pastga qarang).
EXPENSE_ORDER_CATEGORY = "buyurtma"

# 2026-08-27: "boshqa" (noaniq umumiy turkum) "ofis xarajatlari"ga
# almashtirildi — foydalanuvchi qarori.
EXPENSE_CATEGORIES = ["ijara", "ish haqi", "kommunal", "transport", "xomashyo",
                      "jihoz", "soliq", EXPENSE_ORDER_CATEGORY, "ofis xarajatlari"]

# Xarajat formasidagi "Taksi" qatori shu turkumga yoziladi va pul OFIS
# kassasidan chiqadi (2026-11-17, foydalanuvchi qarori — alohida "taksi"
# turkumi emas, mavjud "transport" bilan birga ko'rinadi).
TAXI_EXPENSE_CATEGORY = "transport"

# Formada qo'lda tanlanadigan va filtrlanadigan turkumlar — "buyurtma"
# bundan mustasno: u avtomatik qo'yiladi, foydalanuvchi tanlamaydi/filtrlamaydi.
GENERAL_EXPENSE_CATEGORIES = [c for c in EXPENSE_CATEGORIES if c != EXPENSE_ORDER_CATEGORY]

# HR bo'limidagi avanslar shu turkumdagi xarajat sifatida yoziladi
# (2026-08-29, foydalanuvchi qarori).
SALARY_EXPENSE_CATEGORY = "ish haqi"

# "Ishchiga berilayotgan summa" turkumlari (2026-08-29, foydalanuvchi qarori) —
# EmployeeAdvance.kind shulardan biri bo'ladi.
PAYMENT_KIND_OYLIK = "oylik"
PAYMENT_KIND_AVANS = "avans"
PAYMENT_KIND_KPI = "kpi"
PAYMENT_KINDS = [PAYMENT_KIND_OYLIK, PAYMENT_KIND_AVANS, PAYMENT_KIND_KPI]
PAYMENT_KIND_LABELS = {
    PAYMENT_KIND_OYLIK: "Oylik",
    PAYMENT_KIND_AVANS: "Avans",
    PAYMENT_KIND_KPI: "KPI",
}

# Menejerlarning "Mijozlar bilan ishlash" pipeline (Kanban) taxtasi —
# bosqichlar. 2026-08-29 (to'rtinchi so'rov, foydalanuvchi qarori): eski
# "kunlik jurnal" (har kun uchun alohida yozuv, 3 holat) butunlay yangi
# yondashuvga almashtirildi — har mijoz uchun BITTA doimiy karta ochiladi,
# u kunlar osha bosqichdan bosqichga suriladi, ichida esa har bir aloqa
# (qo'ng'iroq/uchrashuv/izoh) xronologik "voqealar" sifatida saqlanadi.
# Oxirgi ikki bosqich nomi ("muvaffaqiyatli"/"otkaz") eski tizim bilan bir
# xil qoldirildi — shu qiymatlar bo'yicha eski ma'lumot ko'chiriladi
# (migrate_db.py -> migrate_client_pipeline()).
PIPELINE_STAGE_NEW = "yangi"
PIPELINE_STAGE_CONTACTED = "aloqada"
PIPELINE_STAGE_PROPOSAL = "taklif_yuborildi"
PIPELINE_STAGE_WON = "muvaffaqiyatli"
PIPELINE_STAGE_LOST = "otkaz"
PIPELINE_STAGES = [
    PIPELINE_STAGE_NEW, PIPELINE_STAGE_CONTACTED, PIPELINE_STAGE_PROPOSAL,
    PIPELINE_STAGE_WON, PIPELINE_STAGE_LOST,
]
PIPELINE_STAGE_LABELS = {
    PIPELINE_STAGE_NEW: "Yangi",
    PIPELINE_STAGE_CONTACTED: "Taklif yuborish kutilmoqda",
    PIPELINE_STAGE_PROPOSAL: "Taklifni qabul qilish kutilmoqda",
    PIPELINE_STAGE_WON: "Muvaffaqiyatli",
    PIPELINE_STAGE_LOST: "Bekor qilindi",
}
PIPELINE_STAGE_COLORS = {
    PIPELINE_STAGE_NEW: "secondary",
    PIPELINE_STAGE_CONTACTED: "info",
    PIPELINE_STAGE_PROPOSAL: "primary",
    PIPELINE_STAGE_WON: "success",
    PIPELINE_STAGE_LOST: "danger",
}

# ---------- ombor ----------

STOCK_IN = "kirim"
STOCK_OUT = "chiqim"
STOCK_KINDS = [STOCK_IN, STOCK_OUT]

STOCK_UNITS = ["dona", "list", "kg", "metr", "kv.metr", "litr", "rulon", "quti"]

# Ombor kirimi shu turkumdagi xarajat sifatida yoziladi
STOCK_EXPENSE_CATEGORY = "xomashyo"

# ---------- ombor kirimida to'lov usuli ----------

PAYMENT_CASH = "naqd"
PAYMENT_TRANSFER = "perechisleniye"
# OFIS kartasidan to'langan (2026-11-17, foydalanuvchi so'rovi) — OFIS
# kassasining "kartada" qismidan ayriladi.
PAYMENT_CARD = "karta"
# Faqat is_paid=True bo'lganda mantiqiy — qarzga olinganda bo'sh qoladi.
PAYMENT_METHODS = [PAYMENT_CASH, PAYMENT_CARD, PAYMENT_TRANSFER]

# OFIS kassasining ikki qismi: naqd va karta.
OFFICE_CHANNEL_CASH = "naqd"
OFFICE_CHANNEL_CARD = "karta"
OFFICE_CHANNELS = [OFFICE_CHANNEL_CASH, OFFICE_CHANNEL_CARD]

# Perechisleniye qilinganda pul shu tashkilotlardan birining hisobidan
# ketadi — hisobot/tahlilda qaysi tashkilot orqali qancha to'langani
# alohida ko'rinishi kerak.
PAYER_COMPANIES = ["Marvel Creative MChJ", "MyPrint MChJ"]

MONEY = db.Numeric(14, 2)
# kg va metr uchun kasr miqdor kerak
QTY = db.Numeric(14, 3)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120))
    role = db.Column(db.String(20), default="menejer", nullable=False)
    is_active_user = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=now_local)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):
        """Flask-Login shu xossaga qarab bloklangan foydalanuvchini kiritmaydi."""
        return bool(self.is_active_user)

    @property
    def display_name(self):
        return self.full_name or self.username


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, index=True)
    phone = db.Column(db.String(50))
    address = db.Column(db.String(255))
    # Mijoz qaysi korxona/tashkilotdan ekanligi — manager mijoz qo'shganda
    # kiritadi (2026-08-29, foydalanuvchi qarori).
    company = db.Column(db.String(150))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now_local)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False, index=True)
    deleted_at = db.Column(db.DateTime)
    # Mijozni kim bazaga qo'shgani — menejer qidiruvda ko'radi, bir xil
    # mijozni ikkinchi menejer ham qo'shib qo'ymasligi uchun (2026-09-03).
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    orders = db.relationship("Order", backref="client", lazy="select")
    creator = db.relationship("User", foreign_keys=[created_by])

    # Ro'yxatlarda statistika SQL agregat orqali oldindan hisoblanadi
    # (queries.clients_with_stats). Bo'lmasa — yozuvlar bo'ylab hisoblanadi.
    _stats = None

    def attach_stats(self, orders_count, total_ordered, total_paid):
        self._stats = {
            "orders_count": orders_count,
            "total_ordered": total_ordered,
            "total_paid": total_paid,
        }

    @property
    def total_debt(self):
        """Faqat bekor qilinmagan buyurtmalar bo'yicha qarz."""
        if self._stats is not None:
            return self._stats["total_ordered"] - self._stats["total_paid"]
        total = ZERO
        for o in self.orders:
            if o.status != STATUS_CANCELLED:
                total += o.remaining
        return total

    @property
    def orders_count(self):
        if self._stats is not None:
            return self._stats["orders_count"]
        return sum(1 for o in self.orders if o.status != STATUS_CANCELLED)

    @property
    def total_revenue(self):
        if self._stats is not None:
            return self._stats["total_paid"]
        total = ZERO
        for o in self.orders:
            if o.status != STATUS_CANCELLED:
                total += o.paid_amount_calc
        return total


class Supplier(db.Model):
    """Taminotchi — ombordagi mahsulotlarni kimdan olganimiz.

    Qarz balansi mijoz qarzdorligiga o'xshab hisoblanadi, faqat teskari
    yo'nalishda: BIZ taminotchiga qarzdormiz. "Qarzga olindi" deb belgilangan
    kirimlar (Expense.is_paid=False) yig'indisidan to'lovlar ayiriladi.
    """
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(50))
    address = db.Column(db.String(255))
    note = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=now_local)
    # Yumshoq o'chirish — Client bilan bir xil naqsh (2026-09-16, foydalanuvchi
    # so'rovi): ro'yxatlarda yashiriladi, lekin xarid/to'lov tarixi saqlanib
    # qoladi va keyin tiklash mumkin. is_active'dan mustaqil — u shunchaki
    # "hozir faol/arxiv" belgisi, bu esa "o'chirilgan/o'chirilmagan".
    is_deleted = db.Column(db.Boolean, default=False, nullable=False, index=True)
    deleted_at = db.Column(db.DateTime)

    # SQL agregat orqali oldindan hisoblangan (queries.suppliers_with_stats)
    _stats = None

    def attach_stats(self, purchase_count, purchased, unpaid, paid):
        self._stats = {
            "purchase_count": purchase_count,
            "purchased": purchased,
            "unpaid": unpaid,
            "paid": paid,
        }

    @property
    def purchase_count(self):
        if self._stats is not None:
            return self._stats["purchase_count"]
        return len(self.expenses)

    @property
    def total_purchased(self):
        """Jami xarid summasi — to'langan va qarzga olinganlar birga."""
        if self._stats is not None:
            return self._stats["purchased"]
        total = ZERO
        for e in self.expenses:
            total += to_money(e.amount)
        return total

    @property
    def total_paid(self):
        if self._stats is not None:
            return self._stats["paid"]
        total = ZERO
        for p in self.payments:
            total += to_money(p.amount)
        return total

    @property
    def balance(self):
        """Qarzga olingan xaridlar minus to'lovlar. Manfiy — ortiqcha to'langan."""
        if self._stats is not None:
            unpaid = self._stats["unpaid"]
        else:
            unpaid = ZERO
            for e in self.expenses:
                if not e.is_paid:
                    unpaid += to_money(e.amount)
        return unpaid - self.total_paid

    @property
    def debt(self):
        """Taminotchiga qolgan qarzimiz (manfiy bo'lmaydi)."""
        b = self.balance
        return b if b > ZERO else ZERO

    @property
    def credit(self):
        """Biz ortiqcha to'lagan summa."""
        b = self.balance
        return -b if b < ZERO else ZERO


class SupplierPayment(db.Model):
    """Taminotchiga qilingan to'lov — qarz balansini kamaytiradi."""
    id = db.Column(db.Integer, primary_key=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), nullable=False, index=True)
    amount = db.Column(MONEY, nullable=False)
    paid_on = db.Column(db.Date, default=today_local, nullable=False, index=True)
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    creator = db.relationship("User", foreign_keys=[created_by])
    supplier = db.relationship("Supplier", backref="payments", foreign_keys=[supplier_id])


class OrderType(db.Model):
    """Buyurtma turlari ma'lumotnomasi — narx avtomatik qo'yilishi uchun."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    unit = db.Column(db.String(20), default="dona")
    default_price = db.Column(MONEY, default=0)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=now_local)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(20), unique=True, nullable=False, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False, index=True)
    order_type = db.Column(db.String(100))
    description = db.Column(db.Text)
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(MONEY, default=0)
    total_price = db.Column(MONEY, default=0)
    status = db.Column(db.String(40), default=STATUS_NEW, nullable=False, index=True)
    deadline = db.Column(db.Date, index=True)
    created_at = db.Column(db.DateTime, default=now_local, index=True)
    updated_at = db.Column(db.DateTime, default=now_local, onupdate=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    # bir vaqtda tahrirlashni aniqlash uchun (optimistik qulflash)
    version = db.Column(db.Integer, default=1, nullable=False)
    # yumshoq o'chirish — yozuv yo'qolmaydi, faqat ro'yxatlarda ko'rinmaydi
    is_deleted = db.Column(db.Boolean, default=False, nullable=False, index=True)
    deleted_at = db.Column(db.DateTime)
    deleted_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    # Bekor qilish sababi — "bekor qilindi" holatiga o'tkazishda majburiy
    # (2026-09-07, foydalanuvchi qarori): barcha jarayonlar tasdiqlanib,
    # oxir-oqibat to'lovsiz atkaz bo'lib qolishi mumkin — shu holatlarda
    # sabab yozilishi shart bo'lsin.
    cancel_reason = db.Column(db.Text)
    # Xarajat formasi pastida "To'liq kiritildi" belgilansa True (2026-12-01,
    # foydalanuvchi qarori). Xarajat bor-u belgilanmagan bo'lsa ro'yxatda
    # "qisman kiritilgan" ko'rinadi.
    expenses_complete = db.Column(db.Boolean, default=False, nullable=False)

    creator = db.relationship("User", foreign_keys=[created_by])
    payments = db.relationship(
        "Payment", backref="order", lazy="select", cascade="all, delete-orphan"
    )
    files = db.relationship(
        "OrderFile", backref="order", lazy="select", cascade="all, delete-orphan"
    )
    items = db.relationship(
        "OrderItem", backref="order", lazy="select", cascade="all, delete-orphan",
        order_by="OrderItem.position",
    )

    # ---- hisoblanadigan qiymatlar (to'lovlar jadvalidan) ----

    # SQL agregat orqali oldindan hisoblangan qiymat (queries.py)
    _paid_cache = None

    def attach_paid(self, amount):
        self._paid_cache = to_money(amount)

    @property
    def paid_amount_calc(self):
        if self._paid_cache is not None:
            return self._paid_cache
        total = ZERO
        for p in self.payments:
            total += to_money(p.amount)
        return total

    @property
    def remaining(self):
        """Buyurtma bo'yicha soldo. Manfiy bo'lsa — mijoz ortiqcha to'lagan."""
        return to_money(self.total_price) - self.paid_amount_calc

    @property
    def debt(self):
        """Qolgan qarz. Ortiqcha to'langan bo'lsa nol (manfiy bo'lmaydi)."""
        rem = self.remaining
        return rem if rem > ZERO else ZERO

    @property
    def overpaid(self):
        """Ortiqcha to'langan summa — mijozning zapas puli (avansi)."""
        rem = self.remaining
        return -rem if rem < ZERO else ZERO

    @property
    def payment_status(self):
        paid = self.paid_amount_calc
        total = to_money(self.total_price)
        if paid <= ZERO:
            return PAYMENT_UNPAID
        if paid >= total and total > ZERO:
            return PAYMENT_FULL
        return PAYMENT_PARTIAL

    @property
    def is_overdue(self):
        if not self.deadline:
            return False
        if self.status in (STATUS_DELIVERED, STATUS_CANCELLED):
            return False
        return self.deadline < today_local()

    @property
    def days_left(self):
        if not self.deadline:
            return None
        return (self.deadline - today_local()).days

    def recalc_total(self):
        self.total_price = to_money(Decimal(self.quantity or 0) * to_money(self.unit_price))

    # ---- ko'p qatorli buyurtma ----

    @property
    def items_summary(self):
        """Ro'yxatlarda ko'rsatiladigan qisqa tavsif: "Vizitka" yoki "Vizitka +2 ta"."""
        items = self.items
        if not items:
            return self.order_type or "-"
        if len(items) == 1:
            return items[0].order_type
        return f"{items[0].order_type} +{len(items) - 1} ta"

    def recalc_from_items(self):
        """Jami summa va miqdorni qatorlardan qayta hisoblaydi.

        Buyurtmadagi `order_type`, `quantity`, `unit_price`, `total_price`
        ustunlari qatorlardan kelib chiqib to'ldiriladi — shu tufayli
        eski hisobotlar, Excel eksporti va Telegram xabarlari o'zgarishsiz
        ishlashda davom etadi.
        """
        total = ZERO
        quantity = 0
        for item in self.items:
            item.total_price = to_money(
                Decimal(item.quantity or 0) * to_money(item.unit_price)
            )
            total += item.total_price
            quantity += item.quantity or 0

        self.total_price = total
        self.quantity = quantity
        if self.items:
            self.order_type = self.items[0].order_type
            # birlik narxi faqat bitta qatorli buyurtmada ma'noga ega
            self.unit_price = self.items[0].unit_price if len(self.items) == 1 else ZERO


    # ---- buyurtma bo'yicha xarajat va foyda ----

    _expense_cache = None

    def attach_expenses(self, amount):
        self._expense_cache = to_money(amount)

    @property
    def direct_expenses(self):
        """To'g'ridan-to'g'ri yozilgan xarajatlar (ombordan tashqari)."""
        if self._expense_cache is not None:
            return self._expense_cache
        total = ZERO
        for e in self.expenses:
            total += to_money(e.amount)
        return total

    @property
    def stock_cost(self):
        """Shu buyurtmaga ombordan sarflangan mahsulotlar qiymati.

        Bu pul ombor kirimida allaqachon xarajat sifatida yozilgan —
        umumiy xarajat hisobiga ikkinchi marta qo'shilmaydi, faqat shu
        buyurtmaning tannarxini ko'rsatadi.
        """
        total = ZERO
        for m in self.stock_moves:
            if m.kind == STOCK_OUT:
                total += m.total
        return total

    @property
    def materials_used(self):
        """Buyurtmaga sarflangan ombor yozuvlari (eng yangisi birinchi)."""
        moves = [m for m in self.stock_moves if m.kind == STOCK_OUT]
        moves.sort(key=lambda m: (m.moved_on, m.id), reverse=True)
        return moves

    @property
    def expenses_total(self):
        """Buyurtma tannarxi: to'g'ridan-to'g'ri xarajat + ombordan sarf."""
        return self.direct_expenses + self.stock_cost

    @property
    def profit(self):
        """Buyurtma summasi minus shu buyurtmaning tannarxi."""
        return to_money(self.total_price) - self.expenses_total


class OrderItem(db.Model):
    """Buyurtma tarkibidagi bitta mahsulot qatori.

    Bir mijoz bir vaqtda bir nechta mahsulot buyurtma qilishi mumkin —
    ularning hammasi bitta buyurtma raqami va bitta hisob-faktura ostida turadi.
    """
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False, index=True)
    order_type = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(500))
    quantity = db.Column(db.Integer, default=1, nullable=False)
    unit_price = db.Column(MONEY, default=0, nullable=False)
    total_price = db.Column(MONEY, default=0, nullable=False)
    # formadagi tartibni saqlaydi
    position = db.Column(db.Integer, default=0, nullable=False)


# ---------- buyurtma to'lovida to'lov usuli (2026-08-30, foydalanuvchi qarori) ----------
# Mijoz to'lovni qaysi yo'l bilan amalga oshirgani — har bir to'lov yozuvida
# majburiy tanlanadi. "Dogovor ..." variantlari — shartnoma orqali shu
# tashkilot hisobiga tushgan tushum; moliyaviy hisobotda korxonalar
# kesimida (qaysi korxonaga qancha tushum) alohida ko'rsatiladi.
ORDER_PAYMENT_METHODS = [
    "Naqd", "Karta", "Terminal",
    "Dogovor Marvel", "Dogovor MyPrint", "Dogovor YaTT Nazarova", "Dogovor Yatt Ergashev",
    "Birja",
]
# Shu ro'yxatdagi qaysi qiymatlar aynan bir korxona/shartnoma hisobiga
# tushumni bildiradi — hisobotdagi "Korxonalar bo'yicha tushum" bloki
# faqat shularni jamlaydi (Naqd/Karta/Terminal/Birja umumiy usul, muayyan
# korxonaga bog'lanmagan).
ORDER_PAYMENT_COMPANY_METHODS = [
    "Dogovor Marvel", "Dogovor MyPrint", "Dogovor YaTT Nazarova", "Dogovor Yatt Ergashev",
]


class Payment(db.Model):
    """Har bir to'lov alohida yoziladi — tushum aynan to'lov sanasi bo'yicha
    hisoblanishi va to'lovlar tarixi ko'rinishi uchun."""
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False, index=True)
    amount = db.Column(MONEY, nullable=False)
    paid_on = db.Column(db.Date, default=today_local, nullable=False, index=True)
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    # Mijoz qaysi usul bilan to'lagani — majburiy (ORDER_PAYMENT_METHODS dan
    # biri). Eski yozuvlarda bo'sh bo'lishi mumkin (migratsiyadan oldin).
    payment_method = db.Column(db.String(40))

    creator = db.relationship("User", foreign_keys=[created_by])


# ---------- "Pullar" — naqd pul topshirish nazorati (2026-09-07) ----------
# Menejer naqd to'lov qabul qilganda, pul ish boshqaruvchiga (xarajatchi)
# jismonan topshiriladi. Shu topshiriqni tizimda kuzatish uchun: menejer
# to'lov kiritganda avtomatik yoziladi (kutilmoqda), ish boshqaruvchi
# qabul qilganini tasdiqlaydi — shundan keyingina o'sha pulni xarajatga
# (asosan ombor to'ldirishga) sarflay boshlaydi. Bu — sof QO'SHIMCHA
# kuzatuv qatlami: to'lov kiritilgan zahoti (hozirgidek) moliyaviy
# hisob-kitobga kiraveradi, shu jadval hech narsani o'zgartirmaydi.
HANDOVER_PENDING = "kutilmoqda"
HANDOVER_CONFIRMED = "qabul qilindi"
HANDOVER_STATUSES = [HANDOVER_PENDING, HANDOVER_CONFIRMED]

# Shu ikki to'lov usulida kelgan pul jismonan/hisobga "topshirilishi" kerak
# va "Pullar" bo'limida tasdiqlash talab qiladi — qolganlari (Terminal,
# Dogovor ..., Birja) bevosita bank/shartnoma hisobiga tushadi.
# NAQD — menejer qabul qilgach, ish boshqaruvchiga (xarajatchi) jismonan
# topshiradi. KARTA — mijoz boshliqning shaxsiy kartasiga o'tkazadi, boss
# "qabul qildim" deb tasdiqlaydi (2026-09-08, foydalanuvchi qarori).
CASH_PAYMENT_METHOD = "Naqd"
CARD_PAYMENT_METHOD = "Karta"

# CashHandover qaysi kanal orqali kelgani — kimga topshirilishi/tasdiqlanishi
# shunga qarab farqlanadi (naqd -> xarajatchi, karta -> boss).
HANDOVER_CHANNEL_CASH = "naqd"
HANDOVER_CHANNEL_CARD = "karta"
HANDOVER_CHANNELS = [HANDOVER_CHANNEL_CASH, HANDOVER_CHANNEL_CARD]

# Naqd xarajat qayerdan qoplangani. 2026-11-17 dan (foydalanuvchi qarori)
# BARCHA naqd xarajat OFIS kassasidan chiqadi — manba tanlanmaydi.
# OFIS kassasi: ish boshqaruvchi qabul qilgan naqd to'lovlar (CashHandover)
# + qo'lda to'ldirishlar (CashDeposit) − barcha naqd xarajatlar
# (queries.office_balance). Eski yozuvlarda "zoxidjon" yoki source_order_id
# qolgan — ular ham OFISdan chiqqan deb hisoblanadi (foydalanuvchi qarori).
CASH_SOURCE_OFFICE = "ofis"
CASH_SOURCE_OWNER = "zoxidjon"   # faqat eski yozuvlar uchun, yangisi yozilmaydi
CASH_SOURCE_LABELS = {
    CASH_SOURCE_OFFICE: "OFIS xisobidan",
}


class CashHandover(db.Model):
    """Menejerdan boshqasiga o'tkazilayotgan (yoki o'tkazilgan) bitta pul
    topshirig'i — har bir naqd/karta to'lov uchun alohida yoziladi.

    `channel` NAQD bo'lsa — `to_user_id` ish boshqaruvchi (xarajatchi),
    KARTA bo'lsa — `to_user_id` boshliq (boss). Ikkalasida ham xuddi shu
    "kutilmoqda -> qabul qildim" oqimi ishlaydi (2026-09-08, foydalanuvchi
    qarori — avval faqat naqd uchun bo'lgan, endi karta ham qo'shildi)."""
    __tablename__ = "cash_handover"

    id = db.Column(db.Integer, primary_key=True)
    payment_id = db.Column(db.Integer, db.ForeignKey("payment.id"),
                           nullable=False, unique=True, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False, index=True)
    amount = db.Column(MONEY, nullable=False)
    from_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)   # menejer
    to_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)     # xarajatchi yoki boss
    status = db.Column(db.String(20), default=HANDOVER_PENDING, nullable=False, index=True)
    # Eski (2026-09-07 dan oldingi) yozuvlarda bo'sh bo'lishi mumkin —
    # migratsiya ularni "naqd" deb belgilaydi (shu paytgacha faqat naqd bor edi).
    channel = db.Column(db.String(10), default=HANDOVER_CHANNEL_CASH, nullable=False, index=True)
    confirmed_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    confirmed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now_local)

    payment = db.relationship("Payment", backref=db.backref(
        "handover", uselist=False, cascade="all, delete-orphan"
    ))
    order = db.relationship("Order", foreign_keys=[order_id])
    from_user = db.relationship("User", foreign_keys=[from_user_id])
    to_user = db.relationship("User", foreign_keys=[to_user_id])
    confirmer = db.relationship("User", foreign_keys=[confirmed_by])

    @property
    def is_confirmed(self):
        return self.status == HANDOVER_CONFIRMED

    @property
    def is_card(self):
        return self.channel == HANDOVER_CHANNEL_CARD


class CashDeposit(db.Model):
    """OFIS kassasini qo'lda to'ldirish (2026-09-08; 2026-11-17 dan manba
    bilan). Buyurtmalardan kelgan naqd pul (ish boshqaruvchi "qabul qildim"
    deganda) OFIS kassasiga o'zi tushadi; u yetmay qolganda shu yerda
    qo'shimcha pul kiritiladi. Sana-vaqt avtomatik (`created_at`), manba
    (`source`, masalan "Zoxidjon", "Karta", "Bank") majburiy."""
    __tablename__ = "cash_deposit"

    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(MONEY, nullable=False)
    # Pul qayerdan keldi — eski yozuvlarda bo'sh bo'lishi mumkin
    source = db.Column(db.String(100))
    # Kassaning qaysi qismiga tushdi: "naqd" yoki "karta" (2026-11-17).
    # Eski yozuvlar migratsiyada "naqd" bo'ladi.
    channel = db.Column(db.String(10), nullable=False, default="naqd",
                        server_default="naqd")
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    creator = db.relationship("User", foreign_keys=[created_by])


class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), default="ofis xarajatlari", nullable=False, index=True)
    amount = db.Column(MONEY, nullable=False)
    description = db.Column(db.String(255))
    date = db.Column(db.Date, default=today_local, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    # Xarajat aniq bir buyurtmaga tegishli bo'lishi mumkin (qog'oz, bo'yoq,
    # pechat) yoki umumiy bo'lishi mumkin (ijara, ish haqi) — o'shanda bo'sh.
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), index=True)
    # Ombor kirimi qaysi taminotchidan olinganini bildiradi (faqat "xomashyo").
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), index=True)
    # False — qarzga olindi, hali to'lanmagan (taminotchi balansiga qo'shiladi).
    # Boshqa (taminotchisiz) xarajatlar uchun har doim True.
    is_paid = db.Column(db.Boolean, default=True, nullable=False)
    # To'lov usuli — faqat is_paid=True bo'lganda to'ldiriladi (PAYMENT_METHODS
    # dan biri). Qarzga olinganda va taminotchisiz umumiy xarajatlarda bo'sh.
    payment_method = db.Column(db.String(20))
    # payment_method="perechisleniye" bo'lganda — qaysi tashkilot hisobidan
    # to'langani (PAYER_COMPANIES dan biri).
    paid_via = db.Column(db.String(150))
    # Bu xarajat qaysi mijoz buyurtmasining (naqd) to'lovi hisobidan
    # qilingani — "Pullar" bo'limidagi izlanish uchun, ixtiyoriy, hisob-
    # kitobga ta'sir qilmaydi (2026-09-07, foydalanuvchi qarori).
    source_order_id = db.Column(db.Integer, db.ForeignKey("order.id"), index=True)
    # "Naqd to'landi" xarajat source_order_id orqali emas, OFIS yoki
    # Zoxidjon (rahbar) zaxirasidan qoplangan bo'lsa — shu yerda
    # CASH_SOURCE_OFFICE/CASH_SOURCE_OWNER yoziladi. Ikkalasi bir vaqtda
    # to'lmaydi. Naqd bo'lmagan xarajatlarda bo'sh (2026-09-07).
    cash_source = db.Column(db.String(20))

    creator = db.relationship("User", foreign_keys=[created_by])
    order = db.relationship("Order", backref="expenses", foreign_keys=[order_id])
    supplier = db.relationship("Supplier", backref="expenses", foreign_keys=[supplier_id])
    source_order = db.relationship("Order", foreign_keys=[source_order_id])


class Material(db.Model):
    """Ombordagi mahsulot: qog'oz, bo'yoq, plyonka va hokazo.

    Qoldiq alohida ustunda saqlanmaydi — kirim va chiqim yozuvlaridan
    hisoblanadi (to'lovlar `payment` jadvalidan hisoblangani kabi).
    """
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False, index=True)
    unit = db.Column(db.String(20), default="dona", nullable=False)
    # oxirgi kirim narxi — xarajat formasida avtomatik taklif qilinadi
    last_price = db.Column(MONEY, default=0, nullable=False)
    # qoldiq shu chegaradan tushsa ro'yxatda ogohlantiriladi
    min_qty = db.Column(QTY, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    note = db.Column(db.String(255))
    # Ombordagi joylashuvi — mahsulotni tezroq topish uchun
    # (2026-08-29, foydalanuvchi qarori).
    location = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=now_local)

    moves = db.relationship(
        "StockMove", backref="material", lazy="select", cascade="all, delete-orphan"
    )

    # SQL agregat orqali oldindan hisoblangan qoldiq (queries.py)
    _qty_cache = None

    def attach_quantity(self, amount):
        self._qty_cache = to_qty(amount)

    @property
    def quantity(self):
        """Joriy qoldiq — kirimlar minus chiqimlar."""
        if self._qty_cache is not None:
            return self._qty_cache
        total = QTY_ZERO
        for m in self.moves:
            if m.kind == STOCK_IN:
                total += to_qty(m.quantity)
            else:
                total -= to_qty(m.quantity)
        return total

    @property
    def stock_value(self):
        """Qoldiqning oxirgi narxdagi qiymati."""
        return to_money(self.quantity * to_money(self.last_price))

    @property
    def is_low(self):
        return self.quantity <= to_qty(self.min_qty)


class StockMove(db.Model):
    """Ombor harakati: kirim (sotib olindi) yoki chiqim (buyurtmaga sarflandi).

    Kirim har doim `Expense` bilan juftlanadi — pul o'sha kuni chiqadi.
    Chiqimda yangi xarajat yozilmaydi, faqat buyurtma tannarxiga qo'shiladi.
    """
    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(db.Integer, db.ForeignKey("material.id"),
                            nullable=False, index=True)
    kind = db.Column(db.String(10), default=STOCK_IN, nullable=False, index=True)
    quantity = db.Column(QTY, nullable=False)
    unit_price = db.Column(MONEY, default=0, nullable=False)
    moved_on = db.Column(db.Date, default=today_local, nullable=False, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), index=True)
    expense_id = db.Column(db.Integer, db.ForeignKey("expense.id"), index=True)
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    creator = db.relationship("User", foreign_keys=[created_by])
    order = db.relationship("Order", backref="stock_moves", foreign_keys=[order_id])
    expense = db.relationship("Expense", backref="stock_moves", foreign_keys=[expense_id])

    @property
    def total(self):
        return to_money(to_qty(self.quantity) * to_money(self.unit_price))

    @property
    def signed_quantity(self):
        q = to_qty(self.quantity)
        return q if self.kind == STOCK_IN else -q


class CompanySettings(db.Model):
    """Firma rekvizitlari — hisob-fakturada ko'rsatiladi. Bitta yozuv (id=1)."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), default="Poligrafiya xizmati")
    address = db.Column(db.String(255))
    phone = db.Column(db.String(100))
    email = db.Column(db.String(120))
    tax_id = db.Column(db.String(50))          # STIR
    bank_name = db.Column(db.String(200))
    bank_account = db.Column(db.String(50))    # hisob raqam
    bank_mfo = db.Column(db.String(20))
    invoice_note = db.Column(db.String(500))   # hisob-faktura pastidagi matn
    updated_at = db.Column(db.DateTime, default=now_local, onupdate=now_local)

    @staticmethod
    def get():
        settings = db.session.get(CompanySettings, 1)
        if not settings:
            settings = CompanySettings(id=1)
            db.session.add(settings)
            db.session.commit()
        return settings


class TelegramSettings(db.Model):
    """Telegram bot sozlamalari. Bitta yozuv (id=1).

    `is_enabled` ustuni eski qatlam sifatida bazada qoladi (migratsiyasiz),
    lekin 2026-08-27'dan boshlab HECH QAYERDA o'qilmaydi — avval alohida
    "yoqish" katakchasi bo'lgan, u token/chat ID kiritilgan bo'lsa ham
    belgilanmay qolib, xabarlarning jimgina yuborilmasligiga sabab bo'lardi
    (foydalanuvchi buni sinov xabari orqali payqamasdi, chunki sinov shu
    katakchaga bog'liq emas edi). Endi ulanganlik FAQAT token+chat ID
    borligiga qarab aniqlanadi — qaysi xabarlar kelishi esa pastdagi uchta
    alohida katakcha (notify_new_order/notify_payment/notify_daily) bilan
    boshqariladi.
    """
    id = db.Column(db.Integer, primary_key=True)
    is_enabled = db.Column(db.Boolean, default=False, nullable=False)
    bot_token = db.Column(db.String(200))
    manager_chat_id = db.Column(db.String(50))    # rahbar / guruh chat ID
    notify_new_order = db.Column(db.Boolean, default=True, nullable=False)
    notify_payment = db.Column(db.Boolean, default=False, nullable=False)
    notify_daily = db.Column(db.Boolean, default=True, nullable=False)
    last_daily_sent = db.Column(db.Date)
    updated_at = db.Column(db.DateTime, default=now_local, onupdate=now_local)

    @staticmethod
    def get():
        s = db.session.get(TelegramSettings, 1)
        if not s:
            s = TelegramSettings(id=1)
            db.session.add(s)
            db.session.commit()
        return s

    @property
    def is_ready(self):
        return bool(self.bot_token and self.manager_chat_id)


class OrderFile(db.Model):
    """Buyurtmaga biriktirilgan maket fayllari."""
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)      # diskdagi nomi
    original_name = db.Column(db.String(255), nullable=False)  # foydalanuvchi ko'radigan nom
    size_bytes = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    creator = db.relationship("User", foreign_keys=[created_by])

    @property
    def size_human(self):
        size = self.size_bytes or 0
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024:
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


class LoginAttempt(db.Model):
    """Muvaffaqiyatsiz kirish urinishlari — parolni terib topishdan himoya."""
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), index=True)
    ip_address = db.Column(db.String(45), index=True)
    created_at = db.Column(db.DateTime, default=now_local, index=True)


class SubmitToken(db.Model):
    """Formaning bir martalik kaliti — bitta forma ikki marta yuborilsa,
    ikkinchi nusxa yaratilmasligi uchun (2026-11-17, foydalanuvchi so'rovi:
    bir xil buyurtma 2-3 marta yaratilib qolardi).

    Forma ochilganda tasodifiy `token` beriladi. Saqlashda shu kalit avval
    bazaga yoziladi — `token` unique bo'lgani uchun bir vaqtda kelgan ikkinchi
    so'rov ham o'tolmaydi. Yaratilgan yozuv `object_id` da saqlanadi va
    takror yuborilganda foydalanuvchi o'sha yozuvga yo'naltiriladi.
    Yangi jadval — `db.create_all()` o'zi yaratadi, migratsiya shart emas.
    """
    __tablename__ = "submit_token"

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    object_id = db.Column(db.Integer)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=now_local, index=True)


class AuditLog(db.Model):
    """Muhim harakatlar izi — kim, qachon, nima qilgani."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    action = db.Column(db.String(50), nullable=False)
    entity = db.Column(db.String(50))
    entity_id = db.Column(db.Integer)
    # Eski/yangi qiymatlar ham shu yerga yoziladi (2026-11-17) — shuning uchun Text
    detail = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now_local, index=True)

    user = db.relationship("User", foreign_keys=[user_id])


class ManagerPlan(db.Model):
    """Menejerga oy uchun qo'yilgan savdo plani (admin kiritadi).

    Bitta menejer uchun bitta oyda faqat bitta yozuv bo'ladi — qayta
    kiritilsa yangilanadi (managers.set_plan shu tartibda ishlaydi).
    """
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    year = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer, nullable=False)
    amount = db.Column(MONEY, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=now_local)
    updated_at = db.Column(db.DateTime, default=now_local, onupdate=now_local)

    manager = db.relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        db.UniqueConstraint("user_id", "year", "month", name="uq_manager_plan_period"),
    )


class ClientPipelineCard(db.Model):
    """Menejerning "Mijozlar bilan ishlash" Kanban taxtasidagi karta.

    2026-08-29 (to'rtinchi so'rov, foydalanuvchi qarori — tubdan yangi
    yondashuv): eski "kunlik jurnal" (har kun uchun alohida, sana bilan
    bog'langan yozuv) o'rniga — har bir (menejer, mijoz) juftligi uchun
    BITTA doimiy karta ochiladi. Karta kunlar osha davom etadi, faqat
    bosqichi (`stage`) o'zgaradi: YANGI -> ALOQADA -> TAKLIF_YUBORILDI ->
    MUVAFFAQIYATLI / OTKAZ. Har bir aloqa (qo'ng'iroq, uchrashuv, izoh,
    bosqich o'zgarishi) `ClientPipelineEvent` sifatida xronologik tartibda
    saqlanadi — karta shu "voqealar" tarixini o'zida jamlaydi.

    Manager — o'z kartalarini boshqaradi (admin ham har bir menejer nomidan
    qo'sha oladi). Boss va Ish boshqaruvchi (xarajatchi) — faqat kuzatib
    boradi (managers.view orqali ko'radi).
    """
    __tablename__ = "client_pipeline_card"

    id = db.Column(db.Integer, primary_key=True)
    manager_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False, index=True)
    stage = db.Column(db.String(30), default=PIPELINE_STAGE_NEW, nullable=False, index=True)

    proposal_filename = db.Column(db.String(255))
    proposal_original_name = db.Column(db.String(255))

    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), index=True)

    created_at = db.Column(db.DateTime, default=now_local)
    updated_at = db.Column(db.DateTime, default=now_local, onupdate=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    manager = db.relationship("User", foreign_keys=[manager_id])
    client = db.relationship("Client", foreign_keys=[client_id])
    order = db.relationship("Order", foreign_keys=[order_id])
    creator = db.relationship("User", foreign_keys=[created_by])
    events = db.relationship(
        "ClientPipelineEvent", backref="card", cascade="all, delete-orphan",
        order_by="ClientPipelineEvent.created_at",
    )

    @property
    def stage_label(self):
        return PIPELINE_STAGE_LABELS.get(self.stage, self.stage)

    @property
    def stage_color(self):
        return PIPELINE_STAGE_COLORS.get(self.stage, "secondary")

    @property
    def display_name(self):
        return self.client.name if self.client else "—"

    @property
    def has_proposal(self):
        return bool(self.proposal_filename)

    @property
    def is_closed(self):
        return self.stage in (PIPELINE_STAGE_WON, PIPELINE_STAGE_LOST)


class ClientPipelineEvent(db.Model):
    """Bitta karta ichidagi bitta "voqea" — qo'ng'iroq, uchrashuv, izoh yoki
    bosqich o'zgarishi. `from_stage`/`to_stage` faqat bosqich o'zgarganda
    to'ldiriladi (oddiy izoh qo'shilganda ikkalasi ham joriy bosqichga teng).
    """
    __tablename__ = "client_pipeline_event"

    id = db.Column(db.Integer, primary_key=True)
    card_id = db.Column(db.Integer, db.ForeignKey("client_pipeline_card.id"), nullable=False, index=True)
    note = db.Column(db.String(255))
    from_stage = db.Column(db.String(30))
    to_stage = db.Column(db.String(30))
    created_at = db.Column(db.DateTime, default=now_local, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    creator = db.relationship("User", foreign_keys=[created_by])

    @property
    def is_stage_change(self):
        return self.from_stage is not None and self.from_stage != self.to_stage


class Employee(db.Model):
    """HR kartochkasi — har bir xodim uchun (2026-08-29, foydalanuvchi qarori).

    `user_id` ixtiyoriy: agar xodim menejer bo'lsa, uning tizim hisobiga
    bog'lanadi — shu orqali KPI (managers.manager_kpi) va oylik hisobot
    avtomatik ko'rinadi. Bog'lanmagan xodimlar (dizayner, haydovchi va h.k.)
    ham shu jadvalda, faqat KPI ustuni bo'sh qoladi.
    """
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False, index=True)
    phone = db.Column(db.String(50))
    # "Manzil" o'rniga "Tug'ilgan sana" kiritiladi (2026-08-30, foydalanuvchi
    # qarori). Eski `address` ustuni bazada saqlanib qoladi (eski yozuvlar
    # uchun), lekin forma va kartochkada endi ko'rsatilmaydi/so'ralmaydi.
    address = db.Column(db.String(255))
    birth_date = db.Column(db.Date)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    # pasport nusxasi — faqat admin yuklaydi (hr.manage), qolganlari ko'radi
    passport_filename = db.Column(db.String(255))        # diskdagi nomi
    passport_original_name = db.Column(db.String(255))   # foydalanuvchi ko'radigan nom
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    user = db.relationship("User", foreign_keys=[user_id])
    creator = db.relationship("User", foreign_keys=[created_by])

    salaries = db.relationship(
        "EmployeeSalary", backref="employee", lazy="select", cascade="all, delete-orphan"
    )
    advances = db.relationship(
        "EmployeeAdvance", backref="employee", lazy="select", cascade="all, delete-orphan"
    )

    @property
    def has_passport(self):
        return bool(self.passport_filename)


class EmployeeSalary(db.Model):
    """Xodimga oy uchun belgilangan oylik (admin kiritadi).

    `ManagerPlan` bilan bir xil naqsh — bitta xodim uchun bitta oyda
    faqat bitta yozuv bo'ladi (qayta kiritilsa yangilanadi).
    """
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False, index=True)
    year = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer, nullable=False)
    amount = db.Column(MONEY, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=now_local)
    updated_at = db.Column(db.DateTime, default=now_local, onupdate=now_local)

    __table_args__ = (
        db.UniqueConstraint("employee_id", "year", "month", name="uq_employee_salary_period"),
    )


class EmployeeAdvance(db.Model):
    """Xodimga berilgan avans — bir oyda bir necha marta bo'lishi mumkin.

    Har bir avans shu payt `Expense` (turkum "ish haqi") sifatida ham
    yoziladi — pul chiqqani umumiy xarajat hisobotida ko'rinishi uchun
    (ombor kirimi `Expense` bilan juftlangani kabi mantiq).
    """
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False, index=True)
    kind = db.Column(db.String(20), default=PAYMENT_KIND_AVANS, nullable=False, index=True)
    amount = db.Column(MONEY, nullable=False)
    paid_on = db.Column(db.Date, default=today_local, nullable=False, index=True)
    # Qaysi oy uchun berilgani (oldingi oy puli keyingi oyda to'lanishi mumkin) —
    # hisob-kitob paid_on emas, shu davr bo'yicha yuritiladi.
    period_year = db.Column(db.Integer, index=True)
    period_month = db.Column(db.Integer, index=True)
    note = db.Column(db.String(255))
    expense_id = db.Column(db.Integer, db.ForeignKey("expense.id"), index=True)
    created_at = db.Column(db.DateTime, default=now_local)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    creator = db.relationship("User", foreign_keys=[created_by])
    expense = db.relationship("Expense", foreign_keys=[expense_id])

    @property
    def period_label(self):
        if not self.period_year or not self.period_month:
            return ""
        return f"{self.period_month:02d}.{self.period_year}"

    @property
    def kind_label(self):
        return PAYMENT_KIND_LABELS.get(self.kind, self.kind)


class XisKV(db.Model):
    """Xisoblovchi (narx hisoblagich) sozlamalari — avval brauzer localStorage'ida
    turgan `erp_*` kalitlar endi shu jadvalda, hamma qurilmada bir xil.

    scope: "shared" — hamma uchun umumiy (narxlar, mahsulotlar, taklif arxivi);
           "u<id>" — foydalanuvchining shaxsiy kaliti (savatcha, oxirgi tanlovlar).
    version har yozuvda oshadi — ikki admin bir vaqtda tahrirlasa, ikkinchisining
    eskirgan nusxasi jimgina ustidan yozib yubormasligi uchun (409).
    """
    __tablename__ = "xis_kv"
    __table_args__ = (db.UniqueConstraint("scope", "key", name="uq_xis_kv_scope_key"),)

    id = db.Column(db.Integer, primary_key=True)
    scope = db.Column(db.String(32), nullable=False, index=True)
    key = db.Column(db.String(120), nullable=False)
    value = db.Column(db.Text().with_variant(LONGTEXT(), "mysql"), nullable=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    updated_at = db.Column(db.DateTime, default=now_local, onupdate=now_local)
    updated_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))


def log_action(user, action, entity=None, entity_id=None, detail=None):
    entry = AuditLog(
        user_id=getattr(user, "id", None),
        action=action,
        entity=entity,
        entity_id=entity_id,
        detail=(detail or "")[:2000],
    )
    db.session.add(entry)
    return entry


def snap(obj, fields):
    """Obyektning tanlangan maydonlari nusxasi — o'zgarishdan OLDIN olinadi."""
    return {f: getattr(obj, f, None) for f in fields}


def _fmt(v):
    if v is None or v == "":
        return "—"
    return str(v)


def changes_text(before, after, labels=None):
    """Eski va yangi qiymatlarni solishtirib "Maydon: eski → yangi" matnini qaytaradi.

    O'zgarish bo'lmasa bo'sh satr qaytadi. labels — {maydon: ko'rinadigan nom}.
    """
    labels = labels or {}
    parts = []
    for key, old in before.items():
        new = after.get(key)
        if _fmt(old) != _fmt(new):
            parts.append(f"{labels.get(key, key)}: {_fmt(old)} → {_fmt(new)}")
    return "; ".join(parts)
