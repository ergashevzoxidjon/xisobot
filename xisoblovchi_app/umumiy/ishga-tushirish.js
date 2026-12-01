// ====================== ISHGA TUSHIRISH ======================
// Bu fayl ENG OXIRIDA yuklanadi — barcha bo'lim fayllari (muvaffaqiyatli yoki xato bilan)
// yuklanib bo'lgandan keyin tizimni ishga tushiradi. Qaysi bo'lim ro'yxatdan o'tmagan bo'lsa,
// init() uni o'tkazib yuboradi va bosh sahifada ogohlantirish ko'rsatadi.
//
// Avval saqlangan katta (siqilmagan) rasmlar bo'lsa, ular init() dan OLDIN siqiladi —
// aks holda bo'limlar eski katta rasmlarni xotiraga yuklab, keyingi saqlashda yana
// "exceeded the quota" xatosiga uchraydi. Siqadigan narsa bo'lmasa init() darhol ishlaydi.
(function () {
    let siqish = null;
    try { siqish = saqlanganRasmlarniSiqish(); } catch (e) { siqish = null; }
    if (siqish) {
        siqish.catch(e => console.error('[Xotira] Rasmlarni siqishda xato:', e)).then(() => init());
    } else {
        init();
    }
})();

// Brauzer parol menejeri saqlangan login nomini (masalan "manager5") qidiruv maydoniga o'zi yozib qo'yishi mumkin —
// shunda hamma mahsulot yashirinib, "Hech narsa topilmadi" chiqadi. Foydalanuvchi o'zi yozmagan matnni tozalaymiz.
// Brauzer buni sahifa ochilganda ham, mahsulotdan bosh ekranga QAYTGANDA ham qilishi mumkin (ekran yashirilib-ko'rsatilganda
// maydon qayta to'ldiriladi) — shuning uchun: (1) maydon bosilmaguncha readonly (autofill readonly maydonga yozmaydi),
// (2) klaviaturadan yozilmagan har qanday matn input hodisasida, ekran almashganda va sahifa qaytganda tozalanadi.
(function () {
    const q = document.getElementById('searchInput');
    if (!q) return;
    let yozilgan = '';        // foydalanuvchining o'zi yozgan oxirgi matn
    let yozmoqda = false;     // klaviatura/qo'yish hodisasi hozirgina bo'ldimi
    const yangila = () => { if (typeof filterProducts === 'function') filterProducts(); };

    const tozala = () => {
        if (q.value && q.value !== yozilgan) { q.value = ''; yozilgan = ''; yangila(); }
    };
    const himoya = () => { if (document.activeElement !== q) q.readOnly = true; };

    q.readOnly = true;
    ['focus', 'pointerdown', 'touchstart'].forEach(h => q.addEventListener(h, () => { q.readOnly = false; }, { passive: true }));
    q.addEventListener('blur', himoya);
    ['keydown', 'beforeinput', 'paste', 'cut', 'drop'].forEach(h => q.addEventListener(h, () => { yozmoqda = true; }));
    q.addEventListener('input', () => {
        if (yozmoqda || !q.value) { yozilgan = q.value; yozmoqda = false; }   // bo'sh qiymat (✕ tugmasi) — doim to'g'ri
        else tozala();                                                         // klaviaturasiz o'zgargan — autofill
    });

    const keyin = () => { himoya(); [0, 150, 600, 1500].forEach(ms => setTimeout(tozala, ms)); };
    keyin();
    [1000, 2500].forEach(ms => setTimeout(tozala, ms));
    window.addEventListener('pageshow', keyin);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) keyin(); });

    // bosh ekran yashirilib/ko'rsatilsa (mahsulotga kirib, qaytganda) — qayta tekshiramiz
    const ekran = document.getElementById('selectionScreen');
    if (ekran && window.MutationObserver) {
        new MutationObserver(keyin).observe(ekran, { attributes: true, attributeFilter: ['style', 'class'] });
    }
})();

// ====================== PWA: oflayn ishlash va telefonga o'rnatish ======================
// sw.js saytning ildizida turadi (butun sayt uchun amal qiladi). Brauzer qo'llab-quvvatlamasa, file:// da yoki
// sinov oynasida (srcdoc) ochilgan bo'lsa — jimgina o'tkazib yuboriladi, ilovaning o'zi bundan mustaqil ishlaydi.
(function () {
    try {
        // Xisobot ichida (window.XIS) oflayn kesh kerak emas: ma'lumot serverdan keladi va kirish sessiya bilan
        if (window.XIS || !('serviceWorker' in navigator) || !/^https?:$/.test(location.protocol)) return;
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('sw.js').catch(e => console.warn("[PWA] Service worker ro'yxatdan o'tmadi:", e && e.message));
        });
    } catch (e) { /* PWA ixtiyoriy */ }
})();
