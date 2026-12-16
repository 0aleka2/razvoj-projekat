# AGENTS.md — Informacioni sistem planinarskog društva

## 1. Opis projekta

Razvijamo veb aplikaciju za upravljanje izletima planinarskog društva u okviru studentskog projekta iz predmeta Razvoj softvera.

Pre početka rada pročitaj:
- `docs/opis-projekta.md`
- `docs/poslovna-pravila.md`
- ER model i DFD dijagrame, kada budu dodati u `docs/`.

Poštuj definisane poslovne procese, pravila i model podataka.

## 2. Tehnologije

Koristi sledeće tehnologije:
- Python — programski jezik.
- Flask — serverska logika i rute.
- HTML i Jinja2 — korisnički interfejs.
- SQLAlchemy — rad sa bazom podataka.
- SQLite — relaciona baza podataka.

Koristi jednostavnu i preglednu strukturu projekta: `app.py`, `models.py`, `templates/` i `static/`.

## 3. Pravila razvoja

- Ne dodaj nove entitete, atribute ili poslovna pravila bez prethodnog obrazloženja i odobrenja.
- Ne menjaj postojeći ER model bez dogovora.
- Implementiraj funkcionalnosti postepeno, jednu po jednu.
- Pre pisanja koda ukratko objasni plan implementacije.
- Piši jednostavan, razumljiv i pregledan kod, prilagođen studentima koji uče Flask.
- Iznad važnih logičkih blokova, uključujući blokove unutar funkcija, dodaj kratke, smislene komentare na srpskom jeziku, latinicom.
- Izbegavaj nepotrebne biblioteke i komplikovana rešenja.
- Nakon svake izmene objasni šta je urađeno i zašto.

## 4. Funkcionalnosti

Osnovni tok obuhvata:
1. Registraciju i prijavljivanje korisnika.
2. Kreiranje i upravljanje izletima.
3. Pregled i pretragu izleta.
4. Prijavljivanje članova na izlete.
5. Simulaciju kartičnog plaćanja.
6. Potvrđivanje prijave nakon uspešne uplate.

Naprednije funkcionalnosti implementiraju se tek nakon dogovora.

## 5. Provera ispravnosti

- Proveravaj ispravnost unosa u Flask obradi.
- Poštuj poslovna pravila iz dokumentacije.
- Obradi neuspešne i granične slučajeve.
- Proveri da neispravni zahtevi ne ostavljaju pogrešne podatke u bazi.
- Za testiranje koristi probne podatke.
- Navedi šta je zaista testirano, a šta nije.

## 6. Saradnja i Git

- Pre izmene postojećeg koda proveri njegovu strukturu.
- Ne briši postojeći kod ili podatke bez odobrenja.
- Ne izvršavaj Git commit ili push bez izričitog zahteva.
- Nakon završene funkcionalnosti navedi izmenjene fajlove i rezultate provera.
- Objasni kod tako da oba člana tima mogu da ga razumeju i odbrane.

## 7. Glavno pravilo

Cilj nije što složenija aplikacija, već funkcionalan, razumljiv i proverljiv informacioni sistem koji je usklađen sa našim ER modelom i poslovnim pravilima.