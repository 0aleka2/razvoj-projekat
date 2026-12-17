import os
import re
import secrets
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import Flask, abort, render_template
from flask import flash, redirect, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event, func, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
    Izlet,
    Korisnik,
    Prijava,
    Status_izleta,
    Status_prijave,
    Status_ref,
    Status_uplate,
    Uloga,
    Uplata,
    Ucesnik,
    Vodic,
    Vodic_izlet,
    db,
)


# Povezivanje Flask aplikacije sa SQLite bazom i CSRF zaštitom
app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///planinarsko_drustvo.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

db.init_app(app)
# Zaštita zahteva koji šalju podatke preko obrazaca
csrf = CSRFProtect(app)

DEMO_ORGANIZER_EMAIL = "organizator@gmail.com"
DEMO_ORGANIZER_PASSWORD = "admin123"
DOZVOLJENE_TEZINE = ("Laka", "Umerena", "Teška")
DEMONSTRACIONI_VODICI = (
    ("Milan", "Jovanović", "milan.jovanovic@example.com"),
    ("Ana", "Nikolić", "ana.nikolic@example.com"),
    ("Marko", "Petrović", "marko.petrovic@example.com"),
    ("Jelena", "Pavlović", "jelena.pavlovic@example.com"),
    ("Stefan", "Ilić", "stefan.ilic@example.com"),
)


# Uključivanje provere stranih ključeva za svaku SQLite konekciju
def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    # SQLite ne proverava strane ključeve dok se ova opcija ne uključi
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Automatsko kreiranje početnih uloga i statusa
def seed_initial_data():
    # Uloge i statusi koji su potrebni za rad aplikacije
    initial_data = (
        (Uloga, "naziv_uloge", ("Član", "Organizator")),
        (
            Status_izleta,
            "naziv_statusa",
            ("U pripremi", "Objavljen", "Otkazan", "Realizovan"),
        ),
        (
            Status_prijave,
            "naziv_statusa",
            ("Na čekanju plaćanja", "Prijavljen", "Otkazan"),
        ),
        (
            Status_uplate,
            "naziv_statusa",
            ("Na čekanju", "Uspešna", "Neuspešna"),
        ),
        (
            Status_ref,
            "naziv_statusa",
            ("Nije zatražena", "Na čekanju", "Izvršena", "Neuspešna"),
        ),
    )

    # Dodavanje samo onih početnih vrednosti kojih još nema
    for model, column_name, names in initial_data:
        column = getattr(model, column_name)

        for name in names:
            existing = db.session.query(model).filter(column == name).first()
            if existing is None:
                db.session.add(model(**{column_name: name}))

    # Čuvanje početnih uloga i statusa
    db.session.commit()


# Kreiranje demonstracionog organizatora samo kada ga još nema
def seed_demo_organizer():
    # Ne pravimo nalog ako demonstracioni ili drugi organizator već postoji
    existing_demo_user = Korisnik.query.filter_by(
        email=DEMO_ORGANIZER_EMAIL
    ).first()

    if existing_demo_user is not None:
        return

    existing_organizer = (
        db.session.query(Korisnik)
        .join(Uloga)
        .filter(Uloga.naziv_uloge == "Organizator")
        .first()
    )

    if existing_organizer is not None:
        return

    organizer_role = Uloga.query.filter_by(naziv_uloge="Organizator").first()

    if organizer_role is None:
        raise RuntimeError("Uloga Organizator nije dostupna.")

    # Kreiranje demonstracionog naloga sa hashiranom lozinkom
    db.session.add(
        Korisnik(
            ime="Demonstracioni",
            prezime="Organizator",
            email=DEMO_ORGANIZER_EMAIL,
            lozinka=generate_password_hash(DEMO_ORGANIZER_PASSWORD),
            uloga=organizer_role,
        )
    )
    # Čuvanje početnog organizatora
    db.session.commit()


# Jednokratno idempotentno dodavanje pet demonstracionih vodiča
def seed_demo_vodici():
    # Provera po imenu i emailu sprečava dupliranje postojećih vodiča
    for ime, prezime, email in DEMONSTRACIONI_VODICI:
        existing = Vodic.query.filter(
            Vodic.ime == ime,
            Vodic.prezime == prezime,
            Vodic.email == email,
        ).first()
        if existing is None:
            db.session.add(
                Vodic(
                    ime=ime,
                    prezime=prezime,
                    email=email,
                )
            )

    # Čuvanje novih vodiča bez menjanja već postojećih zapisa
    db.session.commit()


# Provera osnovnog formata email adrese
def is_valid_email(email):
    # Email mora imati tekst pre i posle znaka @ i tačku u domenu
    pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    return re.match(pattern, email) is not None


# Preuzimanje postojećeg statusa po nazivu
def get_status(naziv_statusa):
    # Uzimanje statusa iz tabele statusa izleta
    statement = db.select(Status_izleta).where(
        Status_izleta.naziv_statusa == naziv_statusa
    )
    status = db.session.scalars(statement).first()

    if status is None:
        # Nedostajući obavezni status ukazuje na problem u podešavanju baze
        abort(500)

    return status


# Sabiranje učesnika samo iz potvrđenih prijava
def potvrden_broj_ucesnika(id_izleta):
    # Samo status „Prijavljen” zauzima kapacitet izleta
    statement = (
        db.select(func.coalesce(func.sum(Prijava.broj_ucesnika), 0))
        .join(Status_prijave)
        .where(
            Prijava.id_izleta == id_izleta,
            Status_prijave.naziv_statusa == "Prijavljen",
        )
    )
    return db.session.scalar(statement)


# Dinamičko izračunavanje broja slobodnih mesta
def slobodna_mesta(izlet):
    zauzeta_mesta = potvrden_broj_ucesnika(izlet.id_izleta)
    # Slobodna mesta se računaju, ne čuvaju kao posebno polje
    return max(0, izlet.kapacitet - zauzeta_mesta)


# Provera ispravnosti podataka iz forme izleta
def validate_izlet_form(form_data):
    # Uzimanje i uklanjanje suvišnih razmaka iz podataka forme
    fields = (
        "naziv",
        "opis",
        "tezina_rute",
        "lokacija",
        "cena",
        "datum_odrzavanja",
        "kapacitet",
    )
    values = {
        field: form_data.get(field, "").strip()
        for field in fields
    }
    errors = []

    # Obavezna polja proveravaju se pre parsiranja brojeva i datuma
    for field in fields:
        if not values[field]:
            errors.append("Sva polja su obavezna.")
            break

    parsed_date = None
    parsed_cena = None
    parsed_kapacitet = None

    # Težina rute mora biti jedna od tri unapred dozvoljene vrednosti
    if values["tezina_rute"] not in DOZVOLJENE_TEZINE:
        errors.append(
            "Težina rute mora biti Laka, Umerena ili Teška."
        )

    if values["datum_odrzavanja"]:
        # Datum mora imati ispravan format i ne sme biti u prošlosti
        try:
            parsed_date = date.fromisoformat(values["datum_odrzavanja"])
        except ValueError:
            errors.append("Datum održavanja nije ispravan.")
        else:
            if parsed_date < date.today():
                errors.append(
                    "Datum održavanja mora biti danas ili u budućnosti."
                )

    if values["cena"]:
        # Cena mora biti konačan decimalni broj od najmanje jednog dinara
        try:
            parsed_cena = Decimal(values["cena"])
        except (InvalidOperation, ValueError):
            errors.append("Cena mora biti broj.")
        else:
            if not parsed_cena.is_finite() or parsed_cena < Decimal("1"):
                errors.append("Cena mora biti najmanje 1 dinar.")

    if values["kapacitet"]:
        # Kapacitet mora biti pozitivan ceo broj
        try:
            parsed_kapacitet = int(values["kapacitet"])
        except ValueError:
            errors.append("Kapacitet mora biti pozitivan ceo broj.")
        else:
            if parsed_kapacitet <= 0:
                errors.append("Kapacitet mora biti pozitivan ceo broj.")

    return values, errors, parsed_date, parsed_cena, parsed_kapacitet


# Priprema postojećih vrednosti za formu izmene
def izlet_form_data(izlet):
    # Pretvaranje vrednosti modela u format koji HTML forma razume
    vodic = izlet_vodic(izlet)
    return {
        "naziv": izlet.naziv,
        "opis": izlet.opis,
        "tezina_rute": izlet.tezina_rute,
        "lokacija": izlet.lokacija,
        "cena": str(izlet.cena),
        "datum_odrzavanja": izlet.datum_odrzavanja.isoformat(),
        "kapacitet": str(izlet.kapacitet),
        "id_vodica": str(vodic.id_vodica) if vodic is not None else "",
    }


# Preuzimanje jednog trenutno dodeljenog vodiča iz spojne tabele
def izlet_vodic(izlet):
    if len(izlet.vodici) == 0:
        return None
    if len(izlet.vodici) > 1:
        # Pri održavanju podataka ne brišemo višak; prikazujemo prvog vodiča
        return izlet.vodici[0]
    return izlet.vodici[0]


# Provera da organizator nije ručno poslao nepostojeći vodič
def get_izabrani_vodic(form_data):
    id_vodica = form_data.get("id_vodica", "").strip()
    try:
        id_vodica = int(id_vodica)
    except ValueError:
        return None
    return db.session.get(Vodic, id_vodica)


# Promena statusa samo kada je dozvoljen prelaz
def change_izlet_status(id, target_status, allowed_status):
    try:
        # Zaključavanje SQLite pisanja usklađuje otkazivanje sa plaćanjem
        db.session.execute(text("BEGIN IMMEDIATE"))
        izlet = db.get_or_404(Izlet, id)
        current_status = izlet.status_izleta.naziv_statusa

        if current_status != allowed_status:
            db.session.rollback()
            flash("Promena statusa nije dozvoljena.", "error")
            return redirect(
                url_for("admin_izlet_detalji", id=id),
                code=303,
            )

        novi_status = get_status(target_status)

        if target_status == "Otkazan":
            status_prijave_otkazana = db.session.scalars(
                db.select(Status_prijave).where(
                    Status_prijave.naziv_statusa == "Otkazan"
                )
            ).first()
            status_prijave_aktivne = (
                "Na čekanju plaćanja",
                "Prijavljen",
            )

            if status_prijave_otkazana is None:
                db.session.rollback()
                abort(500)

            # Otkazivanje izleta obrađuje samo prijave koje su još aktivne
            prijave = db.session.scalars(
                db.select(Prijava).where(
                    Prijava.id_izleta == id,
                )
            ).all()

            status_uplate_uspesna = db.session.scalars(
                db.select(Status_uplate).where(
                    Status_uplate.naziv_statusa == "Uspešna"
                )
            ).first()
            status_ref_izvrsena = db.session.scalars(
                db.select(Status_ref).where(
                    Status_ref.naziv_statusa == "Izvršena"
                )
            ).first()

            if status_uplate_uspesna is None or status_ref_izvrsena is None:
                db.session.rollback()
                abort(500)

            for prijava in prijave:
                if (
                    prijava.status_prijave.naziv_statusa
                    not in status_prijave_aktivne
                ):
                    continue

                # Aktivne prijave menja status i datum otkazivanja
                prijava.status_prijave = status_prijave_otkazana
                prijava.datum_otkazivanja = date.today()

                # Sve uspešne uplate aktivnih prijava pri otkazivanju izleta
                # automatski dobijaju izvršenu refundaciju bez obzira na rok
                uplata = db.session.scalars(
                    db.select(Uplata).where(
                        Uplata.id_prijave == prijava.id_prijave,
                        Uplata.id_statusa_uplate
                        == status_uplate_uspesna.id_statusa_uplate,
                    )
                ).first()
                if (
                    uplata is not None
                    and uplata.status_ref.naziv_statusa != "Izvršena"
                ):
                    uplata.status_ref = status_ref_izvrsena

        izlet.status_izleta = novi_status
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    flash(f"Izlet je promenjen u status „{target_status}”.", "success")
    return redirect(url_for("admin_izlet_detalji", id=id), code=303)


# Provera identiteta u sesiji i dozvoljene korisničke uloge
def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            # Neprijavljeni korisnik ne može da otvori zaštićenu rutu
            if session.get("korisnik_id") is None:
                flash("Morate se prijaviti.", "error")
                return redirect(url_for("login"))

            # Uloga iz sesije mora odgovarati ulozi koju ruta zahteva
            if session.get("uloga") != role:
                return render_template("access_denied.html"), 403

            return view(*args, **kwargs)

        return wrapped

    return decorator


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/registracija", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        # Učitavanje podataka i validacija unosa za registraciju
        ime = request.form.get("ime", "").strip()
        prezime = request.form.get("prezime", "").strip()
        email = request.form.get("email", "").strip().lower()
        lozinka = request.form.get("lozinka", "")

        # Obavezni podaci proveravaju se pre upita ka bazi
        if not ime or not prezime or not email or not lozinka:
            flash("Sva polja su obavezna.", "error")
        elif not is_valid_email(email):
            flash("Unesite ispravnu email adresu.", "error")
        # Sprečavanje registracije duplog email naloga
        elif Korisnik.query.filter_by(email=email).first() is not None:
            flash("Email adresa je već registrovana.", "error")
        else:
            uloga_clan = Uloga.query.filter_by(naziv_uloge="Član").first()

            if uloga_clan is None:
                flash("Uloga Član nije dostupna.", "error")
            else:
                # Hashovanje lozinke pre upisa korisnika u bazu
                korisnik = Korisnik(
                    ime=ime,
                    prezime=prezime,
                    email=email,
                    lozinka=generate_password_hash(lozinka),
                    uloga=uloga_clan,
                )
                db.session.add(korisnik)

                try:
                    # Čuvanje novog člana; rollback uklanja nepotpun upis
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    flash("Email adresa je već registrovana.", "error")
                else:
                    flash("Registracija je uspešna. Sada se možete prijaviti.", "success")
                    return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/prijavljivanje", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        # Učitavanje i provera podataka pre kreiranja sesije
        email = request.form.get("email", "").strip().lower()
        lozinka = request.form.get("lozinka", "")

        if not email or not lozinka:
            flash("Unesite email adresu i lozinku.", "error")
        elif not is_valid_email(email):
            flash("Unesite ispravnu email adresu.", "error")
        else:
            # Preuzimanje naloga i poređenje unete lozinke sa hashom iz baze
            korisnik = Korisnik.query.filter_by(email=email).first()

            # Provera hashirane lozinke pre uspostavljanja sesije
            if (
                korisnik is None
                or not check_password_hash(korisnik.lozinka, lozinka)
            ):
                flash("Neispravna email adresa ili lozinka.", "error")
            else:
                # Uklanjanje stare sesije pa upis identiteta i uloge novog korisnika
                session.clear()
                session["korisnik_id"] = korisnik.id_korisnika
                session["ime"] = korisnik.ime
                session["uloga"] = korisnik.uloga.naziv_uloge

                # Odredišnu stranicu određuje uloga sačuvana u bazi
                if korisnik.uloga.naziv_uloge == "Član":
                    return redirect(url_for("clan"))

                if korisnik.uloga.naziv_uloge == "Organizator":
                    return redirect(url_for("organizator"))

                session.clear()
                flash("Korisnik nema podržanu ulogu.", "error")

    return render_template("login.html")


@app.route("/odjavljivanje")
def logout():
    # Uklanjanje podataka o korisniku iz sesije
    session.clear()
    flash("Uspešno ste se odjavili.", "success")
    return redirect(url_for("login"))


@app.route("/clan")
@role_required("Član")
def clan():
    return render_template("clan.html")


@app.route("/organizator")
@role_required("Organizator")
def organizator():
    return render_template("organizator.html")


@app.route("/organizator/izleti")
@role_required("Organizator")
def admin_izleti():
    # Kombinovanje pretrage, statusa i sortiranja u organizatorskom prikazu
    status_filter = request.args.get("status", "")
    sort = request.args.get("sort", "asc")
    search_query = request.args.get("naziv", "").strip()

    # Preuzimanje svih poznatih statusa radi provere filtera
    status_statement = db.select(Status_izleta).order_by(
        Status_izleta.naziv_statusa
    )
    statuses = db.session.scalars(status_statement).all()
    valid_status_names = [
        status.naziv_statusa for status in statuses
    ]

    if status_filter not in valid_status_names:
        status_filter = ""

    if sort not in ("asc", "desc"):
        sort = "asc"

    # Sastavljanje upita prema pretrazi, statusu i bezbednom redosledu
    statement = db.select(Izlet).join(Status_izleta)

    if search_query:
        statement = statement.where(
            func.lower(Izlet.naziv).contains(search_query.lower())
        )

    if status_filter:
        statement = statement.where(
            Status_izleta.naziv_statusa == status_filter
        )

    if sort == "desc":
        statement = statement.order_by(Izlet.datum_odrzavanja.desc())
    else:
        statement = statement.order_by(Izlet.datum_odrzavanja.asc())

    izleti = db.session.scalars(statement).all()

    return render_template(
        "izleti_lista.html",
        izleti=izleti,
        statuses=statuses,
        status_filter=status_filter,
        sort=sort,
        is_admin=True,
        search_query=search_query,
    )


@app.route("/organizator/izvestaji")
@role_required("Organizator")
def admin_izvestaji():
    # Broj svih izleta iz tabele Izlet
    ukupan_broj_izleta = db.session.scalar(
        db.select(func.count(Izlet.id_izleta))
    ) or 0

    # Broj objavljenih izleta dobija se po nazivu statusa
    broj_objavljenih = db.session.scalar(
        db.select(func.count(Izlet.id_izleta))
        .join(Status_izleta)
        .where(Status_izleta.naziv_statusa == "Objavljen")
    ) or 0

    # Aktivne prijave sadrže samo status „Prijavljen”
    broj_aktivnih_prijava = db.session.scalar(
        db.select(func.count(Prijava.id_prijave))
        .join(Status_prijave)
        .where(Status_prijave.naziv_statusa == "Prijavljen")
    ) or 0

    # Jedna prijava može obuhvatiti više aktivnih učesnika
    aktivni_ucesnici = db.session.scalar(
        db.select(
            func.coalesce(func.sum(Prijava.broj_ucesnika), 0)
        )
        .join(Status_prijave)
        .where(Status_prijave.naziv_statusa == "Prijavljen")
    ) or 0

    # Ukupno naplaćeno uključuje sve uspešne uplate, uključujući refundirane
    ukupno_naplaceno = db.session.scalar(
        db.select(func.coalesce(func.sum(Uplata.iznos), 0))
        .join(Status_uplate)
        .where(Status_uplate.naziv_statusa == "Uspešna")
    )
    ukupno_naplaceno = Decimal(str(ukupno_naplaceno or 0))

    # Refundirano su samo uspešne uplate sa statusom refundacije Izvršena
    ukupno_refundirano = db.session.scalar(
        db.select(func.coalesce(func.sum(Uplata.iznos), 0))
        .join(Status_uplate)
        .join(Status_ref)
        .where(
            Status_uplate.naziv_statusa == "Uspešna",
            Status_ref.naziv_statusa == "Izvršena",
        )
    )
    ukupno_refundirano = Decimal(str(ukupno_refundirano or 0))
    neto_naplaceno = ukupno_naplaceno - ukupno_refundirano

    # Podupit sabira potvrđene učesnike po izletu, bez obrade redova u Pythonu
    aktivni_po_izletu = (
        db.select(
            Prijava.id_izleta,
            func.sum(Prijava.broj_ucesnika).label("aktivni_ucesnici"),
        )
        .join(Status_prijave)
        .where(Status_prijave.naziv_statusa == "Prijavljen")
        .group_by(Prijava.id_izleta)
        .subquery()
    )

    # Outer join obuhvata i izlete koji nemaju nijednu prijavu
    izvestaj_statement = (
        db.select(
            Izlet.naziv,
            Status_izleta.naziv_statusa.label("status_izleta"),
            Izlet.kapacitet,
            func.coalesce(
                aktivni_po_izletu.c.aktivni_ucesnici,
                0,
            ).label("aktivni_ucesnici"),
        )
        .join(Status_izleta)
        .outerjoin(
            aktivni_po_izletu,
            aktivni_po_izletu.c.id_izleta == Izlet.id_izleta,
        )
        .order_by(Izlet.naziv.asc())
    )
    izvestaj_rows = db.session.execute(izvestaj_statement).all()

    izveštaji_po_izletima = []
    for row in izvestaj_rows:
        aktivni = int(row.aktivni_ucesnici or 0)
        kapacitet = int(row.kapacitet or 0)

        # Zaštita od deljenja nulom i prikaz procenata bez dugih decimala
        if kapacitet <= 0:
            popunjenost = "0%"
        else:
            procenat = (
                Decimal(aktivni) * Decimal(100) / Decimal(kapacitet)
            ).quantize(Decimal("0.1"))
            if procenat == procenat.to_integral():
                popunjenost = f"{int(procenat)}%"
            else:
                popunjenost = f"{procenat:.1f}%".replace(".0%", "%")

        izveštaji_po_izletima.append(
            {
                "naziv": row.naziv,
                "status": row.status_izleta,
                "aktivni_ucesnici": aktivni,
                "kapacitet": kapacitet,
                "popunjenost": popunjenost,
            }
        )

    return render_template(
        "izvestaji.html",
        ukupan_broj_izleta=ukupan_broj_izleta,
        broj_objavljenih=broj_objavljenih,
        broj_aktivnih_prijava=broj_aktivnih_prijava,
        aktivni_ucesnici=int(aktivni_ucesnici),
        ukupno_naplaceno=ukupno_naplaceno,
        ukupno_refundirano=ukupno_refundirano,
        neto_naplaceno=neto_naplaceno,
        izveštaji_po_izletima=izveštaji_po_izletima,
    )


@app.route("/organizator/izleti/novi", methods=["GET", "POST"])
@role_required("Organizator")
def admin_izlet_novi():
    form_data = {}
    errors = []
    vodici = db.session.scalars(db.select(Vodic).order_by(Vodic.prezime, Vodic.ime)).all()

    if request.method == "POST":
        # Validacija svih podataka pre pravljenja novog izleta
        form_data = request.form.to_dict()
        (
            values,
            errors,
            parsed_date,
            parsed_cena,
            parsed_kapacitet,
        ) = validate_izlet_form(form_data)

        # Vodič mora biti izabran i mora postojati u bazu
        izabrani_vodic = get_izabrani_vodic(form_data)
        if izabrani_vodic is None:
            errors.append("Izaberite postojećeg vodiča.")

        if not errors:
            # Novi izlet se uvek čuva sa statusom „U pripremi”
            izlet = Izlet(
                naziv=values["naziv"],
                opis=values["opis"],
                tezina_rute=values["tezina_rute"],
                lokacija=values["lokacija"],
                cena=parsed_cena,
                datum_odrzavanja=parsed_date,
                kapacitet=parsed_kapacitet,
                status_izleta=get_status("U pripremi"),
            )
            # Novi izlet se dodaje tek nakon uspešne validacije
            db.session.add(izlet)
            db.session.flush()

            # Povezivanje izleta i vodiča kroz postojeću spojnu tabelu
            db.session.add(
                Vodic_izlet(
                    id_vodica=izabrani_vodic.id_vodica,
                    id_izleta=izlet.id_izleta,
                )
            )

            try:
                # Čuvanje izleta; rollback vraća bazu u prethodno stanje
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                errors.append("Izlet nije sačuvan.")
            else:
                flash("Izlet je uspešno kreiran.", "success")
                return redirect(
                    url_for("admin_izlet_detalji", id=izlet.id_izleta),
                    code=303,
                )

    return render_template(
        "izlet_form.html",
        form_data=form_data,
        errors=errors,
        is_edit=False,
        action_url=url_for("admin_izlet_novi"),
        price_locked=False,
        vodici=vodici,
        dozvoljene_tezine=DOZVOLJENE_TEZINE,
    )


@app.route("/organizator/izleti/<int:id>")
@role_required("Organizator")
def admin_izlet_detalji(id):
    # Prikaz detalja izleta iz organizatorskog dela aplikacije
    izlet = db.get_or_404(Izlet, id)
    vodic = izlet_vodic(izlet)
    return render_template(
        "izlet_detalji.html",
        izlet=izlet,
        is_admin=True,
        vodic=vodic,
    )


@app.route(
    "/organizator/izleti/<int:id>/izmena",
    methods=["GET", "POST"],
)
@role_required("Organizator")
def admin_izlet_izmena(id):
    # Učitavanje izleta i utvrđivanje da li je cena već zaključana
    izlet = db.get_or_404(Izlet, id)
    current_status = izlet.status_izleta.naziv_statusa
    price_locked = current_status != "U pripremi"
    errors = []
    vodici = db.session.scalars(db.select(Vodic).order_by(Vodic.prezime, Vodic.ime)).all()

    if request.method == "POST":
        # Provera novih vrednosti pre izmene postojećeg zapisa
        form_data = request.form.to_dict()
        (
            values,
            errors,
            parsed_date,
            parsed_cena,
            parsed_kapacitet,
        ) = validate_izlet_form(form_data)

        # Provera da poslati vodič pripada jednom od dozvoljenih vodiča
        izabrani_vodic = get_izabrani_vodic(form_data)
        if izabrani_vodic is None:
            errors.append("Izaberite postojećeg vodiča.")

        # Ne uklanjamo više postojećih veza bez posebne potvrde
        if izabrani_vodic is not None and len(izlet.vodici) > 1:
            errors.append(
                "Izlet ima više dodeljenih vodiča. Promena vodiča nije izvršena."
            )

        # Cena ostaje nepromenjena nakon objavljivanja izleta
        if (
            not errors
            and price_locked
            and parsed_cena != izlet.cena
        ):
            errors.append(
                "Cena se ne može menjati nakon objavljivanja izleta."
            )

        # Kapacitet ne može pasti ispod broja potvrđenih učesnika
        if (
            not errors
            and parsed_kapacitet < potvrden_broj_ucesnika(izlet.id_izleta)
        ):
            errors.append(
                "Kapacitet ne može biti manji od broja učesnika "
                "sa potvrđenim prijavama."
            )

        if not errors:
            # Upis validiranih vrednosti u postojeći izlet
            izlet.naziv = values["naziv"]
            izlet.opis = values["opis"]
            izlet.tezina_rute = values["tezina_rute"]
            izlet.lokacija = values["lokacija"]
            izlet.cena = parsed_cena
            izlet.datum_odrzavanja = parsed_date
            izlet.kapacitet = parsed_kapacitet

            # Jedan izlet može imati najviše jednu aktivnu vezu vodiča
            existing_links = db.session.scalars(
                db.select(Vodic_izlet).where(
                    Vodic_izlet.id_izleta == izlet.id_izleta
                )
            ).all()
            if len(existing_links) == 0:
                db.session.add(
                    Vodic_izlet(
                        id_vodica=izabrani_vodic.id_vodica,
                        id_izleta=izlet.id_izleta,
                    )
                )
            elif len(existing_links) == 1:
                existing_links[0].id_vodica = izabrani_vodic.id_vodica

            try:
                # Potvrda svih izmena kao jedne promene
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                errors.append("Izlet nije izmenjen.")
            else:
                flash("Izlet je uspešno izmenjen.", "success")
                return redirect(
                    url_for("admin_izlet_detalji", id=id),
                    code=303,
                )
    else:
        form_data = izlet_form_data(izlet)

    return render_template(
        "izlet_form.html",
        form_data=form_data,
        errors=errors,
        is_edit=True,
        action_url=url_for("admin_izlet_izmena", id=id),
        price_locked=price_locked,
        vodici=vodici,
        dozvoljene_tezine=DOZVOLJENE_TEZINE,
    )


@app.route(
    "/organizator/izleti/<int:id>/brisanje",
    methods=["GET", "POST"],
)
@role_required("Organizator")
def admin_izlet_brisanje(id):
    # Brisanje je dozvoljeno samo za izlet u pripremi bez prijava
    izlet = db.get_or_404(Izlet, id)
    current_status = izlet.status_izleta.naziv_statusa

    if current_status != "U pripremi":
        flash(
            "Fizički se može obrisati samo izlet u statusu „U pripremi”.",
            "error",
        )
        return redirect(
            url_for("admin_izlet_detalji", id=id),
            code=303,
        )

    # Sprečavanje brisanja izleta koji je već povezan sa prijavom
    statement = db.select(Prijava).where(Prijava.id_izleta == id)
    linked_prijava = db.session.scalars(statement).first()

    if linked_prijava is not None:
        flash(
            "Izlet nije obrisan jer ima povezane prijave.",
            "error",
        )
        return redirect(
            url_for("admin_izlet_detalji", id=id),
            code=303,
        )

    if request.method == "POST":
        db.session.delete(izlet)

        try:
            # Potvrda brisanja uz vraćanje promena ako baza odbije upis
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Izlet nije obrisan.", "error")
            return redirect(
                url_for("admin_izlet_detalji", id=id),
                code=303,
            )

        flash("Izlet je fizički obrisan.", "success")
        return redirect(url_for("admin_izleti"), code=303)

    return render_template(
        "izlet_brisanje.html",
        izlet=izlet,
        action_url=url_for("admin_izlet_brisanje", id=id),
    )


@app.route(
    "/organizator/izleti/<int:id>/objavi",
    methods=["POST"],
)
@role_required("Organizator")
def admin_izlet_objavi(id):
    # Objavljivanje je dozvoljeno samo za izlet u pripremi
    return change_izlet_status(id, "Objavljen", "U pripremi")


@app.route(
    "/organizator/izleti/<int:id>/otkazi",
    methods=["POST"],
)
@role_required("Organizator")
def admin_izlet_otkazi(id):
    # Otkazivanje je dozvoljeno samo za objavljen izlet
    return change_izlet_status(id, "Otkazan", "Objavljen")


@app.route(
    "/organizator/izleti/<int:id>/realizuj",
    methods=["POST"],
)
@role_required("Organizator")
def admin_izlet_realizuj(id):
    # Realizacija je dozvoljena samo za objavljen izlet
    return change_izlet_status(id, "Realizovan", "Objavljen")


@app.route("/izleti")
@role_required("Član")
def clan_izleti():
    # Kombinovanje pretrage, težine i datuma samo za objavljene izlete
    search_query = request.args.get("naziv", "").strip()
    weight_filter = request.args.get("tezina", "")
    sort = request.args.get("sort", "asc")

    # Nevalidni parametri se vraćaju na podrazumevane vrednosti
    if weight_filter not in DOZVOLJENE_TEZINE:
        weight_filter = ""
    if sort not in ("asc", "desc"):
        sort = "asc"

    # Obavezni uslov statusa sprečava prikaz bilo kog drugog izleta
    statement = (
        db.select(Izlet)
        .join(Status_izleta)
        .where(Status_izleta.naziv_statusa == "Objavljen")
    )

    if search_query:
        statement = statement.where(
            func.lower(Izlet.naziv).contains(search_query.lower())
        )

    if weight_filter:
        statement = statement.where(Izlet.tezina_rute == weight_filter)

    if sort == "desc":
        statement = statement.order_by(Izlet.datum_odrzavanja.desc())
    else:
        statement = statement.order_by(Izlet.datum_odrzavanja.asc())

    izleti = db.session.scalars(statement).all()
    # Izračunavanje mesta za svaki izlet bez trajne izmene kapaciteta
    slobodna_mesta_po_izletu = {
        izlet.id_izleta: slobodna_mesta(izlet)
        for izlet in izleti
    }

    return render_template(
        "izleti_lista.html",
        izleti=izleti,
        slobodna_mesta_po_izletu=slobodna_mesta_po_izletu,
        is_admin=False,
        search_query=search_query,
        weight_filter=weight_filter,
        sort=sort,
        dozvoljene_tezine=DOZVOLJENE_TEZINE,
    )


@app.route("/izleti/<int:id>")
@role_required("Član")
def clan_izlet_detalji(id):
    # Članima su dostupni samo detalji objavljenih izleta
    izlet = db.get_or_404(Izlet, id)

    # Neobjavljeni izlet nije dostupan članskom prikazu
    if izlet.status_izleta.naziv_statusa != "Objavljen":
        abort(404)

    vodic = izlet_vodic(izlet)
    return render_template(
        "izlet_detalji.html",
        izlet=izlet,
        slobodna_mesta=slobodna_mesta(izlet),
        is_admin=False,
        vodic=vodic,
    )


@app.route(
    "/izleti/<int:id>/prijava",
    methods=["GET", "POST"],
)
@role_required("Član")
def clan_izlet_prijava(id):
    # Kreiranje grupne prijave uz proveru stanja i kapaciteta izleta
    izlet = db.get_or_404(Izlet, id)

    # Prijava je dozvoljena samo dok je izlet objavljen
    if izlet.status_izleta.naziv_statusa != "Objavljen":
        abort(404)

    trenutno_slobodna_mesta = slobodna_mesta(izlet)

    if trenutno_slobodna_mesta <= 0:
        flash("Izlet je popunjen i trenutno ne prima prijave.", "error")
        return redirect(
            url_for("clan_izlet_detalji", id=id),
            code=303,
        )

    participant_count = None
    participants = []
    errors = []

    if request.method == "POST":
        step = request.form.get("step", "")

        # Čitanje izabranog koraka forme i unetog broja učesnika
        try:
            participant_count = int(
                request.form.get("broj_ucesnika", "").strip()
            )
        except ValueError:
            participant_count = 0

        if step == "details":
            if participant_count < 1:
                errors.append("Unesite najmanje jednog učesnika.")
            elif participant_count > trenutno_slobodna_mesta:
                errors.append(
                    "Broj učesnika je veći od trenutno slobodnih mesta."
                )
            else:
                return render_template(
                    "prijava_form.html",
                    izlet=izlet,
                    slobodna_mesta=slobodna_mesta(izlet),
                    participant_count=participant_count,
                    participants=[
                        {"ime": "", "prezime": "", "email": ""}
                        for _ in range(participant_count)
                    ],
                    errors=errors,
                )
            participant_count = None
        elif step == "submit" and participant_count < 1:
            errors.append("Unesite najmanje jednog učesnika.")
            participant_count = None
        elif step == "submit":
            # Učitavanje podataka za sve učesnike iz grupne forme
            names = request.form.getlist("ime")
            surnames = request.form.getlist("prezime")
            emails = request.form.getlist("email")

            if participant_count > trenutno_slobodna_mesta:
                errors.append(
                    "Broj učesnika je veći od trenutno slobodnih mesta."
                )

            # Svaki učesnik mora imati sva tri podatka
            if not (
                len(names)
                == len(surnames)
                == len(emails)
                == participant_count
            ):
                errors.append("Podaci za učesnike nisu potpuni.")
            else:
                # Provera obaveznih polja i formata emaila za svaku osobu
                for index in range(participant_count):
                    ime = names[index].strip()
                    prezime = surnames[index].strip()
                    email = emails[index].strip().lower()
                    participants.append(
                        {
                            "ime": ime,
                            "prezime": prezime,
                            "email": email,
                        }
                    )

                    if not ime or not prezime or not email:
                        errors.append(
                            f"Unesite ime, prezime i email "
                            f"za učesnika {index + 1}."
                        )
                    elif not is_valid_email(email):
                        errors.append(
                            f"Email učesnika {index + 1} nije ispravan."
                        )

            if not errors:
                # Provera da je sesija i dalje vezana za člana iz baze
                korisnik = db.session.get(
                    Korisnik,
                    session.get("korisnik_id"),
                )
                uloga_clan = Uloga.query.filter_by(
                    naziv_uloge="Član"
                ).first()

                if korisnik is None or uloga_clan is None:
                    session.clear()
                    flash("Prijavite se ponovo kao član.", "error")
                    return redirect(url_for("login"), code=303)

                if korisnik.id_uloge != uloga_clan.id_uloge:
                    abort(403)

                # Ponovna provera mesta neposredno pre čuvanja prijave
                trenutno_slobodna_mesta = slobodna_mesta(izlet)
                if participant_count > trenutno_slobodna_mesta:
                    errors.append(
                        "Broj učesnika je veći od trenutno slobodnih mesta."
                    )
                else:
                    # Preuzimanje statusa koji prijava dobija pre plaćanja
                    status_prijave = db.session.scalars(
                        db.select(Status_prijave).where(
                            Status_prijave.naziv_statusa
                            == "Na čekanju plaćanja"
                        )
                    ).first()

                    if status_prijave is None:
                        abort(500)

                    # Kreiranje grupne prijave i povezivanje učesnika
                    prijava = Prijava(
                        korisnik=korisnik,
                        izlet=izlet,
                        datum_prijave=date.today(),
                        broj_ucesnika=participant_count,
                        status_prijave=status_prijave,
                        ucesnici=[
                            Ucesnik(
                                ime=participant["ime"],
                                prezime=participant["prezime"],
                                email=participant["email"],
                            )
                            for participant in participants
                        ],
                    )
                    # Čuvanje prijave, učesnika i njihovih veza u jednoj celini
                    db.session.add(prijava)

                    try:
                        # Potvrda transakcije ili rollback celog grupnog upisa
                        db.session.commit()
                    except SQLAlchemyError:
                        db.session.rollback()
                        raise

                    flash(
                        "Prijava je sačuvana i čeka uplatu.",
                        "success",
                    )
                    return redirect(
                        url_for("clan_moje_prijave"),
                        code=303,
                    )
        else:
            errors.append("Zahtev za prijavu nije ispravan.")
            participant_count = None

        if step == "submit" and participant_count is not None and not participants:
            names = request.form.getlist("ime")
            surnames = request.form.getlist("prezime")
            emails = request.form.getlist("email")
            participants = [
                {
                    "ime": names[index] if index < len(names) else "",
                    "prezime": (
                        surnames[index] if index < len(surnames) else ""
                    ),
                    "email": emails[index] if index < len(emails) else "",
                }
                for index in range(participant_count)
            ]

    return render_template(
        "prijava_form.html",
        izlet=izlet,
        slobodna_mesta=slobodna_mesta(izlet),
        participant_count=participant_count,
        participants=participants,
        errors=errors,
    )


@app.route("/moje-prijave")
@role_required("Član")
def clan_moje_prijave():
    # Član može da pregleda samo prijave koje je sam podneo
    korisnik_id = session.get("korisnik_id")
    # Upit ograničen je na prijave vlasnika i sortiranje po datumu izleta
    statement = (
        db.select(Prijava)
        .where(Prijava.id_korisnika == korisnik_id)
        .join(Izlet)
        .order_by(Izlet.datum_odrzavanja.asc(), Prijava.datum_prijave.desc())
    )
    prijave = db.session.scalars(statement).all()

    # Prikupljanje statusa uplate i refundacije za svaku prijavu
    uplata_statusi = {}
    moze_se_otkazati = set()
    for prijava in prijave:
        uplata = db.session.scalars(
            db.select(Uplata)
            .join(Status_uplate)
            .where(
                Uplata.id_prijave == prijava.id_prijave,
                Status_uplate.naziv_statusa == "Uspešna",
            )
        ).first()
        uplata_statusi[prijava.id_prijave] = uplata

        if (
            prijava.status_prijave.naziv_statusa
            in ("Na čekanju plaćanja", "Prijavljen")
            and prijava.izlet.status_izleta.naziv_statusa == "Objavljen"
            and prijava.izlet.datum_odrzavanja >= date.today()
        ):
            moze_se_otkazati.add(prijava.id_prijave)

    return render_template(
        "moje_prijave.html",
        prijave=prijave,
        uplata_statusi=uplata_statusi,
        moze_se_otkazati=moze_se_otkazati,
    )


# Provera da li je za prijavu već evidentirana uspešna uplata
def prijava_ima_uspesnu_uplatu(id_prijave):
    # Upit sprečava novu uplatu ako za prijavu već postoji uspešna
    statement = (
        db.select(Uplata.id_uplate)
        .join(Status_uplate)
        .where(
            Uplata.id_prijave == id_prijave,
            Status_uplate.naziv_statusa == "Uspešna",
        )
    )
    return db.session.scalar(statement) is not None


@app.route(
    "/moje-prijave/<int:id>/otkazivanje",
    methods=["GET", "POST"],
)
@role_required("Član")
def clan_prijava_otkazivanje(id):
    if request.method == "POST":
        try:
            # Zaključavanje transakcije sprečava trku sa otkazivanjem izleta
            db.session.execute(text("BEGIN IMMEDIATE"))

            # Član može otkazati isključivo prijavu koju je sam podneo
            prijava = db.session.scalars(
                db.select(Prijava).where(
                    Prijava.id_prijave == id,
                    Prijava.id_korisnika == session.get("korisnik_id"),
                )
            ).first()

            if prijava is None:
                db.session.rollback()
                abort(404)

            if prijava.status_prijave.naziv_statusa == "Otkazan":
                db.session.rollback()
                flash("Prijava je već otkazana.", "error")
                return redirect(url_for("clan_moje_prijave"), code=303)

            if (
                prijava.status_prijave.naziv_statusa
                not in ("Na čekanju plaćanja", "Prijavljen")
                or prijava.izlet.status_izleta.naziv_statusa != "Objavljen"
                or prijava.izlet.datum_odrzavanja < date.today()
            ):
                db.session.rollback()
                flash("Prijava se ne može otkazati.", "error")
                return redirect(url_for("clan_moje_prijave"), code=303)

            status_otkazana = db.session.scalars(
                db.select(Status_prijave).where(
                    Status_prijave.naziv_statusa == "Otkazan"
                )
            ).first()
            if status_otkazana is None:
                db.session.rollback()
                abort(500)

            # Računanje broja dana do održavanja izleta
            broj_dana = (
                prijava.izlet.datum_odrzavanja - date.today()
            ).days

            # Tačno 14 dana ili više ostavlja pravo na refundaciju
            ima_pravo_na_refundaciju = broj_dana >= 14

            uplata = db.session.scalars(
                db.select(Uplata)
                .join(Status_uplate)
                .where(
                    Uplata.id_prijave == prijava.id_prijave,
                    Status_uplate.naziv_statusa == "Uspešna",
                )
            ).first()

            if uplata is not None and ima_pravo_na_refundaciju:
                status_ref_izvrsena = db.session.scalars(
                    db.select(Status_ref).where(
                        Status_ref.naziv_statusa == "Izvršena"
                    )
                ).first()
                if status_ref_izvrsena is None:
                    db.session.rollback()
                    abort(500)

                # Uplata ostaje uspešna, a status refundacije postaje Izvršena
                if uplata.status_ref.naziv_statusa != "Izvršena":
                    uplata.status_ref = status_ref_izvrsena

            # Potvrđena ili neplaćena prijava prelazi u stanje otkazano
            prijava.status_prijave = status_otkazana
            prijava.datum_otkazivanja = date.today()

            # Čuvanje otkazivanja i eventualne refundacije zajedno
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise

        if uplata is not None and ima_pravo_na_refundaciju:
            flash(
                "Prijava je otkazana i celokupan iznos je refundiran.",
                "success",
            )
        elif uplata is not None:
            flash(
                "Prijava je otkazana bez prava na refundaciju.",
                "success",
            )
        else:
            flash("Prijava je otkazana.", "success")

        return redirect(url_for("clan_moje_prijave"), code=303)

    # Provera vlasnika i uslova aktivne prijave na stranici potvrde
    prijava = db.session.scalars(
        db.select(Prijava).where(
            Prijava.id_prijave == id,
            Prijava.id_korisnika == session.get("korisnik_id"),
        )
    ).first()
    if prijava is None:
        abort(404)

    if (
        prijava.status_prijave.naziv_statusa == "Otkazan"
        or prijava.status_prijave.naziv_statusa
        not in ("Na čekanju plaćanja", "Prijavljen")
        or prijava.izlet.status_izleta.naziv_statusa != "Objavljen"
        or prijava.izlet.datum_odrzavanja < date.today()
    ):
        flash("Prijava se ne može otkazati.", "error")
        return redirect(url_for("clan_moje_prijave"), code=303)

    uplata = db.session.scalars(
        db.select(Uplata)
        .join(Status_uplate)
        .where(
            Uplata.id_prijave == prijava.id_prijave,
            Status_uplate.naziv_statusa == "Uspešna",
        )
    ).first()
    broj_dana = (
        prijava.izlet.datum_odrzavanja - date.today()
    ).days
    ima_pravo_na_refundaciju = uplata is not None and broj_dana >= 14

    return render_template(
        "otkazivanje_prijave.html",
        prijava=prijava,
        uplata=uplata,
        ima_pravo_na_refundaciju=ima_pravo_na_refundaciju,
    )


@app.route(
    "/moje-prijave/<int:id>/placanje",
    methods=["GET", "POST"],
)
@role_required("Član")
def clan_prijava_placanje(id):
    if request.method == "POST":
        try:
            # Serijalizacija SQLite pisanja pre provere statusa i mesta
            db.session.execute(text("BEGIN IMMEDIATE"))

            # Prijava se preuzima samo ako pripada korisniku iz aktivne sesije
            statement = db.select(Prijava).where(
                Prijava.id_prijave == id,
                Prijava.id_korisnika == session.get("korisnik_id"),
            )
            prijava = db.session.scalars(statement).first()

            if prijava is None:
                db.session.rollback()
                abort(404)

            # Otkazan ili završen izlet ne može dobiti novu uplatu
            if prijava.izlet.status_izleta.naziv_statusa != "Objavljen":
                db.session.rollback()
                flash(
                    "Plaćanje je moguće samo za objavljen izlet.",
                    "error",
                )
                return redirect(url_for("clan_moje_prijave"), code=303)

            # Dozvoljeno je platiti samo prijavu na čekanju, i to jednom
            if (
                prijava.status_prijave.naziv_statusa
                != "Na čekanju plaćanja"
                or prijava_ima_uspesnu_uplatu(id)
            ):
                db.session.rollback()
                flash("Ova prijava više ne može da se plati.", "error")
                return redirect(url_for("clan_moje_prijave"), code=303)

            # Ponovna provera kapaciteta dok je transakcija zaključana
            mesta = slobodna_mesta(prijava.izlet)
            if prijava.broj_ucesnika > mesta:
                db.session.rollback()
                flash(
                    "Nema dovoljno slobodnih mesta za potvrdu ove prijave.",
                    "error",
                )
                return redirect(url_for("clan_moje_prijave"), code=303)

            # Preuzimanje postojećih statusa koji se koriste pri potvrdi
            status_uplate = db.session.scalars(
                db.select(Status_uplate).where(
                    Status_uplate.naziv_statusa == "Uspešna"
                )
            ).first()
            status_ref = db.session.scalars(
                db.select(Status_ref).where(
                    Status_ref.naziv_statusa == "Nije zatražena"
                )
            ).first()
            status_prijavljen = db.session.scalars(
                db.select(Status_prijave).where(
                    Status_prijave.naziv_statusa == "Prijavljen"
                )
            ).first()

            if (
                status_uplate is None
                or status_ref is None
                or status_prijavljen is None
            ):
                db.session.rollback()
                abort(500)

            # Iznos se računa na serveru, bez korišćenja podataka iz forme
            iznos = prijava.izlet.cena * prijava.broj_ucesnika
            uplata = Uplata(
                prijava=prijava,
                iznos=iznos,
                datum_uplate=date.today(),
                status_uplate=status_uplate,
                status_ref=status_ref,
            )
            # Promena statusa i nova uplata ulaze u istu transakciju
            prijava.status_prijave = status_prijavljen
            db.session.add(uplata)

            # Potvrda upisuje uplatu i status prijave kao jednu celinu
            db.session.commit()
        except SQLAlchemyError:
            # Vraćanje svih promena ako bilo koji upis ne uspe
            db.session.rollback()
            raise

        flash(
            "Simulirano plaćanje je uspešno. Prijava je potvrđena.",
            "success",
        )
        return redirect(url_for("clan_moje_prijave"), code=303)

    # GET takođe ograničava potvrdu na prijavu podnetu od strane člana
    statement = db.select(Prijava).where(
        Prijava.id_prijave == id,
        Prijava.id_korisnika == session.get("korisnik_id"),
    )
    prijava = db.session.scalars(statement).first()

    if prijava is None:
        abort(404)

    # Prikaz potvrde plaćanja dozvoljen je samo za objavljen izlet
    if prijava.izlet.status_izleta.naziv_statusa != "Objavljen":
        flash("Plaćanje je moguće samo za objavljen izlet.", "error")
        return redirect(url_for("clan_moje_prijave"), code=303)

    if (
        prijava.status_prijave.naziv_statusa != "Na čekanju plaćanja"
        or prijava_ima_uspesnu_uplatu(id)
    ):
        flash("Ova prijava više ne može da se plati.", "error")
        return redirect(url_for("clan_moje_prijave"), code=303)

    if prijava.broj_ucesnika > slobodna_mesta(prijava.izlet):
        flash(
            "Trenutno nema dovoljno slobodnih mesta za potvrdu prijave.",
            "error",
        )
        return redirect(url_for("clan_moje_prijave"), code=303)

    iznos = prijava.izlet.cena * prijava.broj_ucesnika
    return render_template(
        "placanje_potvrda.html",
        prijava=prijava,
        iznos=iznos,
    )


with app.app_context():
    # Priprema baze i početnih zapisa pri pokretanju aplikacije
    event.listen(db.engine, "connect", enable_sqlite_foreign_keys)
    db.create_all()
    seed_initial_data()
    seed_demo_organizer()
    seed_demo_vodici()


if __name__ == "__main__":
    app.run(debug=True)
