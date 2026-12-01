"""
Mavjud bazani yangi tuzilmaga xavfsiz o'tkazadi.

Nima qiladi:
  1. Bazadan zaxira nusxa oladi (SQLite bo'lsa)
  2. Yangi jadvallarni yaratadi (payment, order_type, audit_log,
     company_settings, telegram_settings, order_file, login_attempt)
  3. Yangi ustunlarni qo'shadi (is_active_user, created_by, version,
     is_deleted va boshqalar)
  4. Eski `order.paid_amount` qiymatlarini `payment` jadvaliga ko'chiradi
  5. Ombordan qolgan `material` va `material_transaction` jadvallarini o'chiradi
  6. Fayllar uchun papka yaratadi

Ishga tushirish:  python migrate_db.py
Bir necha marta ishga tushirish xavfsiz — bajarilgan qadamlar takrorlanmaydi.
"""

import os
import shutil
from datetime import datetime

from sqlalchemy import inspect, text

from app import create_app
from extensions import db


def backup_sqlite(app):
    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    if not uri.startswith("sqlite:///"):
        print("• PostgreSQL/boshqa baza — zaxira nusxa qo'lda olinishi kerak.")
        return
    path = uri.replace("sqlite:///", "")
    if not os.path.isabs(path):
        path = os.path.join(app.instance_path, path)
    if not os.path.exists(path):
        print("• Baza fayli topilmadi — yangi baza yaratiladi.")
        return
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = f"{path}.backup_{stamp}"
    shutil.copy2(path, dest)
    print(f"✓ Zaxira nusxa: {dest}")


def existing_tables():
    return set(inspect(db.engine).get_table_names())


def columns_of(table):
    try:
        return {c["name"] for c in inspect(db.engine).get_columns(table)}
    except Exception:
        return set()


def quote_ident(name):
    """Jadval nomini bazaga mos belgilar bilan o'raydi.

    SQLite va PostgreSQL qo'sh tirnoq ishlatadi, MySQL esa teskari tirnoq (`).
    Qo'sh tirnoqni MySQL matn deb tushunadi va ALTER TABLE xato beradi —
    shuning uchun nomni drayverning o'zi o'rashi kerak.
    """
    return db.engine.dialect.identifier_preparer.quote(name)


def add_column(table, column_ddl, column_name):
    if table not in existing_tables():
        return
    if column_name in columns_of(table):
        print(f"  · {table}.{column_name} allaqachon mavjud")
        return
    db.session.execute(text(f"ALTER TABLE {quote_ident(table)} ADD COLUMN {column_ddl}"))
    db.session.commit()
    print(f"✓ {table}.{column_name} ustuni qo'shildi")


def migrate_role_rename():
    """'buxgalter' roli 'boss' deb qayta nomlandi (2026-08-26).

    Boss — korxona rahbari, admin bilan teng huquqli. Eski bazadagi
    foydalanuvchilarning roli yangi nomga o'tkaziladi.
    """
    if "user" not in existing_tables():
        return
    if "role" not in columns_of("user"):
        return

    result = db.session.execute(text(
        f"UPDATE {quote_ident('user')} SET role = 'boss' WHERE role = 'buxgalter'"
    ))
    db.session.commit()
    if result.rowcount:
        print(f"✓ {result.rowcount} ta foydalanuvchining roli 'buxgalter' → 'boss'")
    else:
        print("  · 'buxgalter' rolidagi foydalanuvchi yo'q")


def migrate_paid_amount():
    """Eski order.paid_amount -> payment jadvaliga bitta yozuv sifatida."""
    if "order" not in existing_tables():
        return
    if "paid_amount" not in columns_of("order"):
        print("  · paid_amount ustuni yo'q — ko'chirish shart emas")
        return

    already = db.session.execute(text("SELECT COUNT(*) FROM payment")).scalar()
    if already:
        print(f"  · payment jadvalida allaqachon {already} ta yozuv bor — ko'chirish o'tkazib yuborildi")
        return

    rows = db.session.execute(text(
        'SELECT id, paid_amount, created_at FROM "order" WHERE paid_amount IS NOT NULL AND paid_amount > 0'
    )).fetchall()

    moved = 0
    for row in rows:
        order_id, amount, created_at = row[0], row[1], row[2]
        paid_on = str(created_at)[:10] if created_at else datetime.now().strftime("%Y-%m-%d")
        db.session.execute(
            text("""INSERT INTO payment (order_id, amount, paid_on, note, created_at)
                    VALUES (:oid, :amt, :pon, :note, :cat)"""),
            {
                "oid": order_id, "amt": amount, "pon": paid_on,
                "note": "Eski tizimdan ko'chirildi",
                "cat": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
        )
        moved += 1
    db.session.commit()
    print(f"✓ {moved} ta eski to'lov payment jadvaliga ko'chirildi")


def migrate_advance_period():
    """Davri belgilanmagan employee_advance yozuvlariga paid_on oyini qo'yadi."""
    if "employee_advance" not in existing_tables():
        return
    rows = db.session.execute(text(
        "SELECT id, paid_on FROM employee_advance WHERE period_year IS NULL OR period_month IS NULL"
    )).fetchall()
    for adv_id, paid_on in rows:
        year, month = int(str(paid_on)[:4]), int(str(paid_on)[5:7])
        db.session.execute(
            text("UPDATE employee_advance SET period_year = :y, period_month = :m WHERE id = :id"),
            {"y": year, "m": month, "id": adv_id},
        )
    db.session.commit()
    if rows:
        print(f"✓ {len(rows)} ta xodim to'lovi uchun davr (oy) to'ldirildi")


def drop_legacy_material():
    """Eski (olib tashlangan) ombor modulidan qolgan jadvallarni tozalaydi.

    2026-08-26 dan yangi ombor ham `material` jadvalidan foydalanadi, lekin
    ustunlari boshqacha. Shuning uchun eski jadval — `last_price` ustuni
    yo'q bo'lganidan bilinadi — o'chiriladi va `db.create_all()` yangisini
    quradi. Bu funksiya create_all dan OLDIN chaqirilishi shart.
    """
    tables = existing_tables()

    if "material_transaction" in tables:
        db.session.execute(text(f"DROP TABLE IF EXISTS {quote_ident('material_transaction')}"))
        db.session.commit()
        print("✓ Eski 'material_transaction' jadvali o'chirildi")

    if "material" in tables and "last_price" not in columns_of("material"):
        db.session.execute(text(f"DROP TABLE IF EXISTS {quote_ident('material')}"))
        db.session.commit()
        print("✓ Eski 'material' jadvali o'chirildi — yangi ombor uchun qayta quriladi")


def migrate_order_items():
    """Eski bir mahsulotli buyurtmalarni `order_item` qatorlariga ko'chiradi.

    Ilgari har bir buyurtmada bitta mahsulot bo'lardi (order.order_type,
    quantity, unit_price). Endi mahsulotlar alohida jadvalda turadi.
    Qatori yo'q har bir buyurtma uchun bitta qator yaratamiz.
    """
    from models import Order, OrderItem

    orders = (
        Order.query.outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .filter(OrderItem.id.is_(None))
        .all()
    )
    if not orders:
        print("  · barcha buyurtmalarda mahsulot qatori bor — ko'chirish shart emas")
        return

    for o in orders:
        db.session.add(OrderItem(
            order_id=o.id,
            order_type=(o.order_type or "Mahsulot")[:100],
            description=(o.description or "")[:500] or None,
            quantity=o.quantity or 1,
            unit_price=o.unit_price or 0,
            total_price=o.total_price or 0,
            position=0,
        ))
    db.session.commit()
    print(f"✓ {len(orders)} ta buyurtma mahsulot qatoriga ko'chirildi")


def widen_order_status_column():
    """order.status endi uzunroq nomlar saqlaydi (masalan "to'lov qilish
    jarayonida" — 24 belgi), eski ustun esa VARCHAR(20) edi. MySQL bunday
    uzunlikni QATTIQ bajaradi va qisqartirib tashlaydi — shuning uchun
    ustun kengaytiriladi. SQLite VARCHAR uzunligini umuman bajarmaydi,
    shuning uchun u yerda hech narsa qilish shart emas.
    """
    if "order" not in existing_tables():
        return
    if db.engine.dialect.name != "mysql":
        print("  · order.status uzunligi (SQLite uzunlikni bajarmaydi) — o'tkazib yuborildi")
        return
    db.session.execute(text(
        f"ALTER TABLE {quote_ident('order')} MODIFY COLUMN status VARCHAR(40) NOT NULL"
    ))
    db.session.commit()
    print("✓ order.status ustuni VARCHAR(40) gacha kengaytirildi")


def migrate_order_status_rename():
    """Buyurtma holati 5 bosqichdan 6 bosqichli jarayonga o'tkazildi
    (2026-08-27). Eski qiymatlar yangilariga avtomatik ko'chiriladi —
    foydalanuvchi qarori bilan har biri eng yaqin mos bosqichga tushadi.
    "bekor qilindi" o'zgarmaydi.
    """
    if "order" not in existing_tables():
        return

    RENAME_MAP = {
        "yangi": "buyurtma yaratildi",
        "jarayonda": "ishlab chiqarishda",
        "tayyor": "yetkazish uchun tayyor",
        "yetkazildi": "maxsulot yetkazildi",
    }
    total = 0
    for old, new in RENAME_MAP.items():
        result = db.session.execute(
            text(f'UPDATE {quote_ident("order")} SET status = :new WHERE status = :old'),
            {"new": new, "old": old},
        )
        total += result.rowcount
    db.session.commit()
    if total:
        print(f"✓ {total} ta buyurtma holati yangi 6 bosqichli nomlarga ko'chirildi")
    else:
        print("  · eski nomdagi buyurtma holati topilmadi — ko'chirish shart emas")


def migrate_client_pipeline():
    """Eski "kunlik jurnal" (manager_client_log) ma'lumotlarini yangi
    Kanban pipeline (client_pipeline_card + client_pipeline_event) ga
    ko'chiradi (2026-08-29, to'rtinchi so'rov — foydalanuvchi qarori bilan
    tubdan yangi yondashuv: har mijoz uchun bitta doimiy karta, sana bilan
    bog'langan alohida yozuvlar emas).

    Har (menejer, mijoz) juftligi uchun BITTA karta ochiladi — eng so'nggi
    eski yozuvning holati kartaning joriy bosqichiga aylanadi. Eski
    "tasdiqlash_jarayonida" holati "aloqada" bosqichiga tushadi (chunki
    yozuv borligi aloqa allaqachon bo'lganini bildiradi — "yangi" unga mos
    kelmaydi). Har bir eski yozuv kartaning tarixida bitta voqea bo'lib
    qoladi. Eski `manager_client_log` jadvali TEGILMAYDI — faqat o'qiladi,
    zaxira sifatida bazada qoladi.
    """
    if "manager_client_log" not in existing_tables():
        return
    if "client_pipeline_card" not in existing_tables():
        print("  · client_pipeline_card jadvali hali yaratilmagan — o'tkazib yuborildi")
        return

    from models import (
        ClientPipelineCard, ClientPipelineEvent,
        PIPELINE_STAGE_WON, PIPELINE_STAGE_CONTACTED, PIPELINE_STAGE_LOST,
    )

    def _to_datetime(value):
        """Raw SQL orqali o'qilgan sana/vaqt qiymatini datetime obyektiga
        aylantiradi. SQLite matn (str) qaytaradi, MySQL/PostgreSQL esa
        odatda datetime obyektining o'zini beradi — ikkalasini ham qo'llab
        quvvatlaydi."""
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        text_value = str(value)
        try:
            return datetime.fromisoformat(text_value)
        except ValueError:
            try:
                return datetime.strptime(text_value[:10], "%Y-%m-%d")
            except ValueError:
                return datetime.now()

    already = ClientPipelineCard.query.count()
    if already:
        print(f"  · client_pipeline_card jadvalida allaqachon {already} ta karta bor — ko'chirish o'tkazib yuborildi")
        return

    rows = db.session.execute(text(
        """SELECT id, manager_id, log_date, status, client_id, client_name,
                  proposal_filename, proposal_original_name, order_id, note,
                  created_at, created_by
           FROM manager_client_log
           ORDER BY manager_id, client_id, created_at"""
    )).fetchall()

    if not rows:
        print("  · manager_client_log bo'sh — ko'chirish shart emas")
        return

    STAGE_MAP = {
        "muvaffaqiyatli": PIPELINE_STAGE_WON,
        "tasdiqlash_jarayonida": PIPELINE_STAGE_CONTACTED,
        "otkaz": PIPELINE_STAGE_LOST,
    }

    cards = {}
    created_cards = 0
    created_events = 0
    skipped_no_client = 0

    for row in rows:
        (_id, manager_id, _log_date, status, client_id, _client_name,
         proposal_filename, proposal_original_name, order_id, note,
         created_at, created_by) = row
        created_at = _to_datetime(created_at)

        if not client_id:
            # Eski tizimda nazariy jihatdan mijozsiz yozuv mumkin edi (amalda
            # add_client_log doim mijoz yaratardi/topardi) — qoldiq bo'lsa
            # xavfsiz tashlab ketiladi.
            skipped_no_client += 1
            continue

        key = (manager_id, client_id)
        stage = STAGE_MAP.get(status, PIPELINE_STAGE_CONTACTED)

        card = cards.get(key)
        if card is None:
            card = ClientPipelineCard(
                manager_id=manager_id, client_id=client_id, stage=stage,
                proposal_filename=proposal_filename,
                proposal_original_name=proposal_original_name,
                order_id=order_id, created_at=created_at,
                updated_at=created_at, created_by=created_by,
            )
            db.session.add(card)
            db.session.flush()
            cards[key] = card
            created_cards += 1
        else:
            # Yozuvlar sana bo'yicha tartiblangan — oxirgisi eng yangisi,
            # kartaning joriy bosqichini shu belgilaydi.
            card.stage = stage
            card.updated_at = created_at
            if proposal_filename:
                card.proposal_filename = proposal_filename
                card.proposal_original_name = proposal_original_name
            if order_id:
                card.order_id = order_id

        db.session.add(ClientPipelineEvent(
            card_id=card.id, note=note, from_stage=None, to_stage=stage,
            created_at=created_at, created_by=created_by,
        ))
        created_events += 1

    db.session.commit()
    print(f"✓ {created_cards} ta pipeline karta, {created_events} ta voqea "
          f"eski jurnaldan ko'chirildi (manager_client_log jadvali tegilmadi)")
    if skipped_no_client:
        print(f"  · {skipped_no_client} ta mijozsiz eski yozuv o'tkazib yuborildi")


def ensure_upload_folder(app):
    folder = app.config.get("UPLOAD_FOLDER")
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
        print(f"✓ Fayllar papkasi yaratildi: {folder}")


def widen_audit_detail():
    """audit_log.detail VARCHAR(255) -> TEXT (eski/yangi qiymatlar sig'ishi uchun).
    SQLite matn uzunligini tekshirmaydi, shuning uchun faqat MySQL/PostgreSQL'da kerak."""
    if "audit_log" not in existing_tables():
        return
    dialect = db.engine.dialect.name
    if dialect == "mysql":
        db.session.execute(text("ALTER TABLE audit_log MODIFY detail TEXT"))
    elif dialect == "postgresql":
        db.session.execute(text("ALTER TABLE audit_log ALTER COLUMN detail TYPE TEXT"))
    else:
        return
    db.session.commit()
    print("✓ audit_log.detail TEXT ga kengaytirildi")


def main():
    app = create_app()
    with app.app_context():
        print("=== Migratsiya boshlandi ===")
        backup_sqlite(app)

        # eski ombor jadvallari yangisi qurilishidan OLDIN tozalanadi
        drop_legacy_material()

        # create_all yangi jadvallarni (payment, order_type, audit_log,
        # material, stock_move) yaratadi
        db.create_all()
        print("✓ Yangi jadvallar tekshirildi/yaratildi")

        # --- v2 ustunlari ---
        add_column("user", "is_active_user BOOLEAN DEFAULT 1 NOT NULL", "is_active_user")
        add_column("expense", "created_by INTEGER", "created_by")
        add_column("order", "updated_at DATETIME", "updated_at")

        # --- v3 ustunlari (optimistik qulflash va yumshoq o'chirish) ---
        add_column("order", "version INTEGER DEFAULT 1 NOT NULL", "version")
        add_column("order", "is_deleted BOOLEAN DEFAULT 0 NOT NULL", "is_deleted")
        add_column("order", "deleted_at DATETIME", "deleted_at")
        add_column("order", "deleted_by INTEGER", "deleted_by")
        add_column("client", "is_deleted BOOLEAN DEFAULT 0 NOT NULL", "is_deleted")
        add_column("client", "deleted_at DATETIME", "deleted_at")

        # --- v16'dan oldinga ko'chirildi: "order.cancel_reason" ustuni shu
        # yerda, ERTAROQ qo'shilishi SHART — pastdagi migrate_order_items()
        # Order modelini ORM orqali (barcha ustunlari bilan) o'qiydi, va agar
        # bu ustun bazada hali yo'q bo'lsa, "no such column" xatosi beradi. ---
        add_column("order", "cancel_reason TEXT", "cancel_reason")

        # --- v4: ko'p qatorli buyurtma va buyurtmaga bog'langan xarajat ---
        add_column("expense", "order_id INTEGER", "order_id")
        migrate_order_items()

        # --- v5: 'buxgalter' roli 'boss' deb qayta nomlandi ---
        migrate_role_rename()

        # --- v6: taminotchilar (supplier, supplier_payment yangi jadvallar
        # create_all bilan yaratiladi; expense'ga bog'lovchi ustunlar) ---
        add_column("expense", "supplier_id INTEGER", "supplier_id")
        add_column("expense", "is_paid BOOLEAN DEFAULT 1 NOT NULL", "is_paid")

        # --- v7: ombor kirimida to'lov usuli (naqd / perechisleniye) va
        # perechisleniye bo'lganda qaysi tashkilot orqali to'langani ---
        add_column("expense", "payment_method VARCHAR(20)", "payment_method")
        add_column("expense", "paid_via VARCHAR(150)", "paid_via")

        # --- v8: buyurtma holati 6 bosqichli jarayonga o'tkazildi ---
        # avval ustun kengaytiriladi, SO'NG eski qiymatlar ko'chiriladi —
        # aks holda MySQL yangi (uzunroq) nomlarni kesib tashlaydi.
        widen_order_status_column()
        migrate_order_status_rename()

        # --- v9: mijoz qaysi korxonadan ekanligi; menejer plani
        # (manager_plan jadvali create_all bilan yaratiladi) ---
        add_column("client", "company VARCHAR(150)", "company")

        # --- v10: ombordagi mahsulot joylashuvi; HR bo'limi (employee,
        # employee_salary, employee_advance jadvallari create_all bilan
        # yaratiladi) ---
        add_column("material", "location VARCHAR(120)", "location")

        # --- v11: "Ishchiga berilayotgan summa" turkumlari (Oylik/Avans/KPI)
        # va manager kunlik mijozlar bilan ishlash jurnali
        # (manager_client_log jadvali create_all bilan yaratiladi) —
        # 2026-08-29, foydalanuvchi qarori. ---
        add_column("employee_advance", "kind VARCHAR(20) DEFAULT 'avans' NOT NULL", "kind")

        # --- v12: "Mijozlar bilan ishlash" endi Kanban pipeline (doimiy
        # karta + voqealar tarixi) — eski kunlik jurnal shu tuzilmaga
        # ko'chiriladi (client_pipeline_card/client_pipeline_event
        # jadvallari create_all bilan yaratiladi). 2026-08-29, to'rtinchi
        # so'rov, foydalanuvchi qarori. ---
        migrate_client_pipeline()

        # --- v13: buyurtma to'lovida to'lov usuli majburiy bo'ldi (Naqd,
        # Karta, Terminal, Dogovor Marvel/MyPrint/YaTT Nazarova/Yatt
        # Ergashev, Birja) — korxonalar bo'yicha tushumni hisobotda
        # ko'rsatish uchun. Eski to'lovlarda bo'sh qoladi.
        # 2026-08-30, foydalanuvchi qarori. ---
        add_column("payment", "payment_method VARCHAR(40)", "payment_method")

        # --- v14: HR kartochkasida "Manzil" o'rniga "Tug'ilgan sana"
        # kiritiladi, Shaxsiy ma'lumotlar bo'limi (ism, telefon, tug'ilgan
        # sana) endi majburiy. Eski 'address' ustuni bazada qoladi (eski
        # yozuvlar uchun), faqat forma/kartochkada ko'rsatilmaydi.
        # 2026-08-30, foydalanuvchi qarori. ---
        add_column("employee", "birth_date DATE", "birth_date")

        # --- v15: mijozni kim qo'shgani — menejer qidiruv natijasida
        # ko'radi (2026-09-03, foydalanuvchi qarori). Eski mijozlarda
        # bo'sh qoladi (kim qo'shgani noma'lum). ---
        add_column("client", "created_by INTEGER", "created_by")

        # --- v16: "Pullar" — naqd pul topshirish nazorati (cash_handover
        # jadvali create_all bilan yaratiladi) va buyurtmani bekor
        # qilishda majburiy sabab (2026-09-07, foydalanuvchi qarori).
        # ("order.cancel_reason" yuqorida, migrate_order_items()'dan OLDIN
        # qo'shiladi — sabab yuqoridagi izohda.) ---
        add_column("expense", "source_order_id INTEGER", "source_order_id")

        # --- v17: naqd xarajat OFIS yoki Zoxidjon (rahbar) zaxirasidan
        # qoplangan bo'lsa shu yerda belgilanadi — "Pullar" bo'limida
        # manba bo'yicha jami sarf ko'rsatiladi (2026-09-07). ---
        add_column("expense", "cash_source VARCHAR(20)", "cash_source")

        # --- v18: Karta to'lovlari ham "Pullar" bo'limida boshliq tomonidan
        # tasdiqlanadi (naqd — xarajatchi kabi). Eski yozuvlar (shu ustun
        # qo'shilishidan oldingi) hammasi naqd edi — standart qiymat shuni
        # ta'minlaydi. Boshliq OFIS zaxirasini to'ldirishi uchun yangi
        # cash_deposit jadvali create_all bilan yaratiladi (2026-09-08). ---
        add_column("cash_handover", "channel VARCHAR(10) DEFAULT 'naqd' NOT NULL", "channel")

        # --- v19: taminotchini yumshoq o'chirish — client.is_deleted bilan
        # bir xil naqsh (2026-09-16, foydalanuvchi so'rovi): ro'yxatlarda
        # yashiriladi, xarid/to'lov tarixi saqlanib qoladi, keyin tiklash
        # mumkin. Qarzdorlik bo'lsa ham o'chirishga ruxsat beriladi (admin
        # avval alohida tasdiqlaydi) — client'dan farqli, bloklanmaydi. ---
        add_column("supplier", "is_deleted BOOLEAN DEFAULT 0 NOT NULL", "is_deleted")
        add_column("supplier", "deleted_at DATETIME", "deleted_at")

        # --- v20: xodimga berilgan summa qaysi oy uchun ekanini tanlash
        # (oldingi oy puli keyingi oyda to'lanishi mumkin). Eski yozuvlar
        # to'lov sanasi oyiga o'tkaziladi. ---
        add_column("employee_advance", "period_year INTEGER", "period_year")
        add_column("employee_advance", "period_month INTEGER", "period_month")
        migrate_advance_period()

        # --- v21: OFIS kassasini to'ldirishda manba (Zoxidjon, Karta, Bank...)
        # ko'rsatiladi (2026-11-17, foydalanuvchi so'rovi). Eski kiritmalarda
        # bo'sh qoladi. ---
        add_column("cash_deposit", "source VARCHAR(100)", "source")

        # --- v22: OFIS kassasi naqd va karta qismlarga bo'linadi
        # (2026-11-17). Eski to'ldirishlar naqd deb belgilanadi. ---
        add_column("cash_deposit", "channel VARCHAR(10) DEFAULT 'naqd' NOT NULL", "channel")

        # --- v23: harakatlar jurnalida eski/yangi qiymatlar (2026-11-17) ---
        widen_audit_detail()

        # --- v24: buyurtma xarajati "to'liq" yoki "qisman" kiritilgani belgisi
        # (2026-12-01). Eski buyurtmalarda False — ya'ni xarajati bor bo'lsa
        # "qisman kiritilgan" ko'rinadi, kerak bo'lsa xarajat formasida
        # "to'liq" deb belgilanadi. ---
        add_column("order", "expenses_complete BOOLEAN DEFAULT 0 NOT NULL", "expenses_complete")

        migrate_paid_amount()
        ensure_upload_folder(app)

        print("=== Migratsiya muvaffaqiyatli tugadi ===")
        print("\nEslatma: eski 'order.paid_amount' ustuni tegilmadi (zarar qilmaydi).")
        print("Endi to'lovlar 'payment' jadvalidan hisoblanadi.")


if __name__ == "__main__":
    main()
