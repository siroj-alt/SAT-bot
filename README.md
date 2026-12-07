# SAT ustoz boti (Telegram)

Ustoz test yuklaydi, materiallarni beradi; o'quvchilar test yechadi, natijasini va xatolarini ko'radi. Botdan foydalanish uchun admin belgilagan kanallarga obuna bo'lish shart.

## Imkoniyatlar

**O'quvchi uchun**
- 📝 Testlar: Reading & Writing / Math / To'liq testlar, taymer, savolni o'tkazib yuborish, erta yakunlash
- 🔑 **Kod kiritish**: ustoz bergan kodni (masalan `SF-7K2M9`) yozsa, o'sha test yoki material ochiladi
- 📤 **Testni ulashish**: test kartasidagi «Ulashish» tugmasi do'stlarga havola beradi
- 📎 **Fayl + javoblar**: PDF testda fayl yuboriladi, o'quvchi javoblarini tugmalar yoki matn bilan (`1A 2B 3C...` yoki `ABCDA...`) yuboradi, bot tekshiradi
- Natija: to'g'ri javoblar, foiz, taxminiy SAT bali, xatolar tahlili (izoh bilan)
- ❌ Xatolar daftari: xato qilingan savollar yig'iladi, ularni qayta mashq qilish (to'g'ri yechilsa daftardan chiqadi)
- 🎯 Kunlik savol va streak (ketma-ket kunlar)
- 📚 Materiallar: kategoriyalar, qidiruv, vaqtli ochilish, forward/saqlashdan himoya
- 📊 Natijalar, 🏆 reyting (haftalik/oylik/umumiy), 📄 haftalik hisobot (ota-onaga forward qilish mumkin)
- 🗓 Imtihon sanasi, maqsadli ball, kunlik eslatma (yoqish/o'chirish)
- ✉️ Ustozga savol (matn/rasm/ovoz), 📅 dars jadvali (onlayn dars havolalari bilan), ℹ️ ma'lumot

**Admin uchun** (`/admin` yoki «👑 Admin panel»)
- 📢 **Majburiy obuna**: kanal qo'shish / yoqish-o'chirish / olib tashlash / havolani o'zgartirish / bot holatini tekshirish
- 📝 Testlar: yaratish, savol qo'shish (matn, .txt fayl, rasmli savol), nashr qilish, kunlik savol manbai, tahrirlash, o'chirish, statistika, foydalanuvchilarga e'lon
- 📚 Materiallar: kategoriya, fayl/video/audio/rasm/matn/havola, ochilish sanasi, himoya, kirish kodi
- 🔑 **Kodlar**: test va materiallarga avto yoki o'z kodingizni berish, kod havolasi (`t.me/<bot>?start=c_KOD`), o'chirish
- 📎 **PDF test**: testga fayl biriktirish + 🧮 javoblar kaliti (`1A 2B 3C...`) yuborish — savollar avtomatik yaratiladi
- 👁 Testni ro'yxatdan yashirish (faqat kodi borlar ocha oladi)
- 📊 Statistika (faol foydalanuvchilar, eng ko'p yechilgan testlar, eng qiyin mavzular)
- 📨 Hammaga e'lon yuborish (har qanday turdagi xabar)
- 📤 Eksport (foydalanuvchilar va natijalar, CSV)
- 👥 Qo'shimcha adminlar, ⚙️ sozlamalar (salomlashuv, jadval, ma'lumot, global himoya)
- Foydalanuvchi savollariga bot ichidan javob berish

## Ishga tushirish

1. @BotFather'da bot yarating va tokenni oling.
2. `.env.example` ni `.env` ga nusxalab, `BOT_TOKEN` va `ADMIN_IDS` (o'z Telegram ID ingiz, @userinfobot orqali bilasiz) ni yozing.
3. ```bash
   pip install -r requirements.txt
   python bot.py
   ```
4. Adminlar botga bir marta `/start` bosishi kerak (aks holda bot ularga savol yubora olmaydi).

## Majburiy obunani sozlash

1. Botni kerakli kanalga **administrator** qilib qo'shing (a'zolarni ko'rish uchun shart; boshqa huquqlar kerak emas).
2. Botda: `/admin` → **📢 Majburiy obuna** → **➕ Kanal qo'shish** → `@username`, kanal ID si yoki kanaldan forward qilingan xabarni yuboring.
3. Yopiq kanal bo'lsa, bot taklif havolasini o'zi yaratadi (yaratolmasa, so'raydi).

Bot kanalda admin bo'lmasa, tekshiruv ishlamaydi va foydalanuvchilar bloklanmaydi (kanal ro'yxatida «🔍 Bot holatini tekshirish» tugmasi bor). Kanalni vaqtincha o'chirib qo'yish uchun «⏸ O'chirish» tugmasi bor.

## Kod, ulashish va PDF test

**PDF + kalit bilan test (eng oson yo'l)**
1. `/admin` → 📝 Testlar → ➕ Yangi test (nom, bo'lim, vaqt).
2. Test kartasida **📎 Fayl** → PDF yoki rasm yuboring.
3. **🧮 Javoblar kaliti** → to'g'ri javoblarni yuboring: `1A 2B 3C 4D` yoki `ABCDABCD` (5-variant uchun E ham bo'ladi).
   - **Son javobli savol** (variantsiz, SAT «grid-in»): `raqam=javob`, masalan `1A 2B 3=12 4=3/4 5=-0.5`.
   - **Bir javobning bir necha shakli**: `|` bilan, masalan `6=1/3|0.333|0.3333`. `1/2` deb yozsangiz `0.5`, `.5`, `2/4` ham avtomatik to'g'ri hisoblanadi (bot sonning qiymatini solishtiradi).
4. **🔑 Kod** → 🎲 Avto kod (yoki o'zingiz yozing) → **✅ Nashr qilish**.
5. Kodni o'quvchilarga bering: ular botga kodni yozadi (yoki «🔑 Kod kiritish») — test kartasi chiqadi.

Son javobli savolda o'quvchi tugma o'rniga javobning o'zini yozadi (`12`, `3/4`, `0.75`) yoki hamma javobni bitta xabarda: `1A 2=12 3=3/4`. O'nlik vergul ham bo'ladi (`0,5`).

O'quvchi testni boshlaganda fayl yuboriladi; javobni har savol ostidagi tugmalar bilan yoki bir xabarda matn bilan yuboradi (`1A 2B 3C...`). Javoblar to'liq bo'lmasa, bot tasdiq so'raydi (javobsiz savollar xato hisoblanadi). Kalitli testlar xatolar daftariga va kunlik savolga qo'shilmaydi.

**Materialga kod**: material qo'shishda oxirgi qadamda kod so'raladi; keyin kategoriyadagi 🔑 tugmasi orqali o'zgartirish mumkin.

**Ulashish**: nashr qilingan test kartasida «📤 Ulashish» — `t.me/<bot>?start=test_<id>` havola. Havola ochilganda foydalanuvchi majburiy obunadan o'tgach to'g'ri testga keladi. Yashirin testlar ulashilmaydi, ularni faqat kod ochadi.

Noto'g'ri kod ko'p kiritilsa (5 daqiqada 10 marta), bot vaqtincha kutishni so'raydi.

## Savol formati

```
1. Savol matni
A) birinchi variant
B) ikkinchi variant
C) uchinchi variant
D) to'rtinchi variant
Javob: B
Izoh: nega B to'g'ri (ixtiyoriy)
Mavzu: Algebra (ixtiyoriy, statistikada qiyin mavzularni topish uchun)
---
Keyingi savol...
```

- Savollar `---` yoki bo'sh qator bilan ajratiladi, variantlar 2 tadan 5 tagacha (A–E).
- **Rasmli savol:** rasm yuboring, matnni shu formatda izoh (caption) qilib yozing.
- **Ko'p savol:** hammasini bitta `.txt` faylga yozib yuboring (Telegram uzun xabarni bo'lib yuboradi, shuning uchun fayl ishonchliroq).

## Joylashtirish (Docker / Northflank / VPS)

- Bot **long polling** bilan ishlaydi, bir vaqtda faqat **bitta nusxa** ishlashi kerak.
- Ma'lumotlar `DB_PATH` dagi SQLite faylda saqlanadi. Platformada `/app/data` papkasini **doimiy disk (volume)** qiling, aks holda qayta ishga tushganda hammasi o'chadi.
- Muhit o'zgaruvchilari: `BOT_TOKEN`, `ADMIN_IDS`, ixtiyoriy: `TIMEZONE`, `DAILY_REMINDER_HOUR`, `WEEKLY_REPORT_HOUR`.

```bash
docker build -t sat-bot .
docker run -d --env-file .env -v sat-data:/app/data sat-bot
```

## Bilish kerak bo'lgan narsalar

- **SAT bali taxminiy**: haqiqiy Digital SAT adaptiv, shuning uchun bot to'g'ri javoblar ulushini 200–800 (bo'lim) yoki 400–1600 (to'liq) shkalaga o'tkazadi.
- Admin panelda yarim qolgan amallar (masalan, savol qo'shish jarayoni) bot qayta ishga tushsa bekor bo'ladi; test urinishlari esa bazada saqlanadi va davom etadi.
- Reyting balli: har bir testdagi eng yaxshi urinishdagi to'g'ri javoblar yig'indisi (bir testni ko'p marta yechib ball yig'ib bo'lmaydi).
- Testni o'chirsangiz, uning natijalari ham o'chadi.

## Testlar

```bash
python -m pytest tests
```
