import os
import secrets
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
    Izlet,
    Korisnik,
    Prijava,
    Status_izleta,
    Ucesnik,
    Uplata,
    Vodic,
    db,
)


# Povezivanje Flask aplikacije sa SQLite bazom i CSRF zaštitom
app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///planinarsko_drustvo.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

db.init_app(app)
csrf = CSRFProtect(app)

DOZVOLJENE_TEZINE = ("Laka", "Umerena", "Teška")


# Uključivanje stranih ključeva u svakoj SQLite vezi
def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Dinamičko računanje broja potvrđenih učesnika za izlet
def potvrden_broj_ucesnika(id_izleta):
    return (
        db.session.scalar(
            db.select(func.coalesce(func.sum(Prijava.broj_ucesnika), 0))
            .where(
                Prijava.id_izleta == id_izleta,
                Prijava.id_statusa_prijave == 2,
            )
        )
        or 0
    )


# Računanje slobodnih mesta bez menjanja kapaciteta izleta
def slobodna_mesta(izlet):
    zauzeta = potvrden_broj_ucesnika(izlet.id_izleta)
    return max(0, izlet.kapacitet - zauzeta)


# Validacija obaveznih i numeričkih podataka iz forme izleta
def validate_izlet_form(form_data):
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

    # Obavezna polja moraju biti popunjena
    for field in fields:
        if not values[field]:
            errors.append("Sva polja su obavezna.")
            break

    parsed_date = None
    parsed_cena = None
    parsed_kapacitet = None

    # Dozvoljene su samo tri unapred definisane težine
    if values["tezina_rute"] not in DOZVOLJENE_TEZINE:
        errors.append("Težina rute mora biti Laka, Umerena ili Teška.")

    if values["datum_odrzavanja"]:
        try:
            parsed_date = date.fromisoformat(values["datum_odrzavanja"])
        except ValueError:
            errors.append("Datum održavanja nije ispravan.")
        else:
            if parsed_date < date.today():
                errors.append("Izaberite datum koji nije u prošlosti.")

    if values["cena"]:
        try:
            parsed_cena = Decimal(values["cena"])
        except (InvalidOperation, ValueError):
            errors.append("Cena mora biti broj.")
        else:
            if not parsed_cena.is_finite() or parsed_cena < Decimal("1"):
                errors.append("Cena mora biti najmanje 1 dinar.")

    if values["kapacitet"]:
        try:
            parsed_kapacitet = int(values["kapacitet"])
        except ValueError:
            errors.append("Kapacitet mora biti pozitivan ceo broj.")
        else:
            if parsed_kapacitet <= 0:
                errors.append("Kapacitet mora biti pozitivan ceo broj.")

    return values, errors, parsed_date, parsed_cena, parsed_kapacitet


# Preuzimanje prvog vodiča iz veze izleta
def izlet_vodic(izlet):
    if izlet.vodici:
        return izlet.vodici[0]
    return None


# Čitanje postojeće vrednosti izleta u formu za izmenu
def izlet_form_data(izlet):
    vodic = izlet_vodic(izlet)
    return {
        "naziv": izlet.naziv,
        "opis": izlet.opis,
        "tezina_rute": izlet.tezina_rute,
        "lokacija": izlet.lokacija,
        "cena": str(izlet.cena),
        "datum_odrzavanja": izlet.datum_odrzavanja.isoformat(),
        "kapacitet": str(izlet.kapacitet),
        "id_vodica": str(vodic.id_vodica) if vodic else "",
    }


# Promena statusa izleta bez pretrage statusne tabele
def change_izlet_status(id, novi_status_id, dozvoljeni_status_id):
    izlet = db.get_or_404(Izlet, id)

    if izlet.id_statusa_izleta != dozvoljeni_status_id:
        flash("Izlet se ne može promeniti u ovaj status.", "error")
        return redirect(url_for("admin_izlet_detalji", id=id), code=303)

    try:
        izlet.id_statusa_izleta = novi_status_id

        # Otkazivanje izleta obrađuje sve prijave koje su još aktivne
        if novi_status_id == 3:
            prijave = db.session.scalars(
                db.select(Prijava).where(
                    Prijava.id_izleta == id,
                    Prijava.id_statusa_prijave.in_((1, 2)),
                )
            ).all()
            for prijava in prijave:
                prijava.id_statusa_prijave = 3
                prijava.datum_otkazivanja = date.today()

                # Uspešna uplata aktivne prijave dobija izvršenu refundaciju
                uplata = db.session.scalars(
                    db.select(Uplata).where(
                        Uplata.id_prijave == prijava.id_prijave,
                        Uplata.id_statusa_uplate == 2,
                    )
                ).first()
                if uplata is not None:
                    uplata.id_statusa_ref = 3

        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    nazivi = {
        2: "Objavljen",
        3: "Otkazan",
        4: "Realizovan",
    }
    flash(
        f"Izlet je sada „{nazivi[novi_status_id]}”.",
        "success",
    )
    return redirect(url_for("admin_izlet_detalji", id=id), code=303)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/registracija", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        # Čitanje obaveznih podataka sa forme registracije
        ime = request.form.get("ime", "").strip()
        prezime = request.form.get("prezime", "").strip()
        email = request.form.get("email", "").strip().lower()
        lozinka = request.form.get("lozinka", "")

        if not ime or not prezime or not email or not lozinka:
            flash("Popunite sva obavezna polja.", "error")
        else:
            # Registracija se proverava prema e-mail adresi u bazi
            postoji = db.session.scalar(
                db.select(Korisnik).where(Korisnik.email == email)
            )
            if postoji is not None:
                flash("Email adresa je već registrovana.", "error")
            else:
                # Novi korisnik se uvek kreira kao član sa ulogom ID 1
                korisnik = Korisnik(
                    ime=ime,
                    prezime=prezime,
                    email=email,
                    lozinka=generate_password_hash(lozinka),
                    id_uloge=1,
                )
                db.session.add(korisnik)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    flash("Email adresa je već registrovana.", "error")
                else:
                    flash("Nalog je kreiran. Možete se prijaviti.", "success")
                    return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/prijavljivanje", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        lozinka = request.form.get("lozinka", "")

        if not email or not lozinka:
            flash("Unesite email adresu i lozinku.", "error")
        else:
            korisnik = db.session.scalar(
                db.select(Korisnik).where(Korisnik.email == email)
            )
            if (
                korisnik is None
                or not check_password_hash(korisnik.lozinka, lozinka)
            ):
                flash("Email adresa ili lozinka nisu ispravni.", "error")
            else:
                # U sesiju se čuvaju identitet i identifikator uloge
                session.clear()
                session["korisnik_id"] = korisnik.id_korisnika
                session["ime"] = korisnik.ime
                session["id_uloge"] = korisnik.id_uloge
                if korisnik.id_uloge == 1:
                    return redirect(url_for("clan"))
                if korisnik.id_uloge == 2:
                    return redirect(url_for("organizator"))

    return render_template("login.html")


@app.route("/odjavljivanje")
def logout():
    session.clear()
    flash("Uspešno ste se odjavili.", "success")
    return redirect(url_for("login"))


@app.route("/clan")
def clan():
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 1:
        abort(403)
    return render_template("clan.html")


@app.route("/organizator")
def organizator():
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)
    return render_template("organizator.html")


@app.route("/organizator/izleti")
def admin_izleti():
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)

    status_filter = request.args.get("status", "")
    sort = request.args.get("sort", "asc")
    search_query = request.args.get("naziv", "").strip()

    statuses = db.session.scalars(
        db.select(Status_izleta).order_by(Status_izleta.naziv_statusa)
    ).all()
    valid_status_names = [status.naziv_statusa for status in statuses]
    if status_filter not in valid_status_names:
        status_filter = ""
    if sort not in ("asc", "desc"):
        sort = "asc"

    statement = db.select(Izlet).join(Status_izleta)
    if search_query:
        statement = statement.where(
            func.lower(Izlet.naziv).contains(search_query.lower())
        )
    if status_filter:
        statement = statement.where(Status_izleta.naziv_statusa == status_filter)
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
def admin_izvestaji():
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)

    ukupan_broj_izleta = db.session.scalar(
        db.select(func.count(Izlet.id_izleta))
    ) or 0
    broj_objavljenih = db.session.scalar(
        db.select(func.count(Izlet.id_izleta)).where(
            Izlet.id_statusa_izleta == 2
        )
    ) or 0
    broj_aktivnih_prijava = db.session.scalar(
        db.select(func.count(Prijava.id_prijave)).where(
            Prijava.id_statusa_prijave == 2
        )
    ) or 0
    aktivni_ucesnici = db.session.scalar(
        db.select(func.coalesce(func.sum(Prijava.broj_ucesnika), 0)).where(
            Prijava.id_statusa_prijave == 2
        )
    ) or 0

    ukupno_naplaceno = db.session.scalar(
        db.select(func.coalesce(func.sum(Uplata.iznos), 0)).where(
            Uplata.id_statusa_uplate == 2
        )
    )
    ukupno_naplaceno = Decimal(str(ukupno_naplaceno or 0))

    ukupno_refundirano = db.session.scalar(
        db.select(func.coalesce(func.sum(Uplata.iznos), 0)).where(
            Uplata.id_statusa_uplate == 2,
            Uplata.id_statusa_ref == 3,
        )
    )
    ukupno_refundirano = Decimal(str(ukupno_refundirano or 0))
    neto_naplaceno = ukupno_naplaceno - ukupno_refundirano

    izleti = db.session.scalars(
        db.select(Izlet).join(Status_izleta).order_by(Izlet.naziv.asc())
    ).all()
    izvestaj_redovi = []
    for izlet in izleti:
        aktivni = potvrden_broj_ucesnika(izlet.id_izleta)
        if izlet.kapacitet <= 0:
            popunjenost = "0%"
        else:
            procenat = Decimal(aktivni) * 100 / Decimal(izlet.kapacitet)
            procenat = procenat.quantize(Decimal("0.1"))
            if procenat == procenat.to_integral():
                popunjenost = f"{int(procenat)}%"
            else:
                popunjenost = f"{procenat:.1f}%".replace(".0%", "%")
        izvestaj_redovi.append({
            "naziv": izlet.naziv,
            "status": izlet.status_izleta.naziv_statusa,
            "aktivni_ucesnici": aktivni,
            "kapacitet": izlet.kapacitet,
            "popunjenost": popunjenost,
        })

    return render_template(
        "izvestaji.html",
        ukupan_broj_izleta=ukupan_broj_izleta,
        broj_objavljenih=broj_objavljenih,
        broj_aktivnih_prijava=broj_aktivnih_prijava,
        aktivni_ucesnici=aktivni_ucesnici,
        ukupno_naplaceno=ukupno_naplaceno,
        ukupno_refundirano=ukupno_refundirano,
        neto_naplaceno=neto_naplaceno,
        izveštaji_po_izletima=izvestaj_redovi,
    )


@app.route("/organizator/izleti/novi", methods=["GET", "POST"])
def admin_izlet_novi():
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)

    form_data = {}
    errors = []
    vodici = db.session.scalars(
        db.select(Vodic).order_by(Vodic.prezime, Vodic.ime)
    ).all()

    if request.method == "POST":
        form_data = request.form.to_dict()
        values, errors, parsed_date, parsed_cena, parsed_kapacitet = (
            validate_izlet_form(form_data)
        )

        id_vodica = form_data.get("id_vodica", "").strip()
        izabrani_vodic = db.session.get(Vodic, int(id_vodica)) if id_vodica.isdigit() else None
        if izabrani_vodic is None:
            errors.append("Izaberite postojećeg vodiča.")

        if not errors:
            izlet = Izlet(
                naziv=values["naziv"],
                opis=values["opis"],
                tezina_rute=values["tezina_rute"],
                lokacija=values["lokacija"],
                cena=parsed_cena,
                datum_odrzavanja=parsed_date,
                kapacitet=parsed_kapacitet,
                id_statusa_izleta=1,
            )
            # Jedan vodič se povezuje kroz postojeći ORM relationship
            izlet.vodici.append(izabrani_vodic)
            db.session.add(izlet)
            try:
                db.session.commit()
            except SQLAlchemyError:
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
def admin_izlet_detalji(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)
    izlet = db.get_or_404(Izlet, id)
    return render_template(
        "izlet_detalji.html",
        izlet=izlet,
        is_admin=True,
        vodic=izlet_vodic(izlet),
    )


@app.route("/organizator/izleti/<int:id>/izmena", methods=["GET", "POST"])
def admin_izlet_izmena(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)

    izlet = db.get_or_404(Izlet, id)
    price_locked = izlet.id_statusa_izleta != 1
    errors = []
    vodici = db.session.scalars(
        db.select(Vodic).order_by(Vodic.prezime, Vodic.ime)
    ).all()

    if request.method == "POST":
        form_data = request.form.to_dict()
        values, errors, parsed_date, parsed_cena, parsed_kapacitet = (
            validate_izlet_form(form_data)
        )

        id_vodica = form_data.get("id_vodica", "").strip()
        izabrani_vodic = db.session.get(Vodic, int(id_vodica)) if id_vodica.isdigit() else None
        if izabrani_vodic is None:
            errors.append("Izaberite postojećeg vodiča.")

        if not errors and price_locked and parsed_cena != izlet.cena:
            errors.append("Cena se ne može menjati nakon objavljivanja izleta.")

        if (
            not errors
            and parsed_kapacitet < potvrden_broj_ucesnika(izlet.id_izleta)
        ):
            errors.append(
                "Kapacitet ne može biti manji od broja učesnika "
                "sa potvrđenim prijavama."
            )

        if not errors:
            izlet.naziv = values["naziv"]
            izlet.opis = values["opis"]
            izlet.tezina_rute = values["tezina_rute"]
            izlet.lokacija = values["lokacija"]
            izlet.cena = parsed_cena
            izlet.datum_odrzavanja = parsed_date
            izlet.kapacitet = parsed_kapacitet
            izlet.vodici = [izabrani_vodic]
            try:
                db.session.commit()
            except SQLAlchemyError:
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


@app.route("/organizator/izleti/<int:id>/brisanje", methods=["GET", "POST"])
def admin_izlet_brisanje(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)

    izlet = db.get_or_404(Izlet, id)
    if izlet.id_statusa_izleta != 1:
        flash("Obrisati se može samo izlet koji još uvek nije objavljen.", "error")
        return redirect(url_for("admin_izlet_detalji", id=id), code=303)

    linked_prijava = db.session.scalars(
        db.select(Prijava).where(Prijava.id_izleta == id)
    ).first()
    if linked_prijava is not None:
        flash("Izlet ima prijave, pa se ne može obrisati.", "error")
        return redirect(url_for("admin_izlet_detalji", id=id), code=303)

    if request.method == "POST":
        db.session.delete(izlet)
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            flash("Izlet nije obrisan. Pokušajte ponovo.", "error")
        else:
            flash("Izlet je obrisan.", "success")
            return redirect(url_for("admin_izleti"), code=303)

    return render_template(
        "izlet_brisanje.html",
        izlet=izlet,
        action_url=url_for("admin_izlet_brisanje", id=id),
    )


@app.route("/organizator/izleti/<int:id>/objavi", methods=["POST"])
def admin_izlet_objavi(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)
    return change_izlet_status(id, 2, 1)


@app.route("/organizator/izleti/<int:id>/otkazi", methods=["POST"])
def admin_izlet_otkazi(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)
    return change_izlet_status(id, 3, 2)


@app.route("/organizator/izleti/<int:id>/realizuj", methods=["POST"])
def admin_izlet_realizuj(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 2:
        abort(403)
    return change_izlet_status(id, 4, 2)


@app.route("/izleti")
def clan_izleti():
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 1:
        abort(403)

    search_query = request.args.get("naziv", "").strip()
    weight_filter = request.args.get("tezina", "")
    sort = request.args.get("sort", "asc")
    if weight_filter not in DOZVOLJENE_TEZINE:
        weight_filter = ""
    if sort not in ("asc", "desc"):
        sort = "asc"

    statement = db.select(Izlet).where(Izlet.id_statusa_izleta == 2)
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
def clan_izlet_detalji(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 1:
        abort(403)

    izlet = db.get_or_404(Izlet, id)
    if izlet.id_statusa_izleta != 2:
        abort(404)
    return render_template(
        "izlet_detalji.html",
        izlet=izlet,
        slobodna_mesta=slobodna_mesta(izlet),
        is_admin=False,
        vodic=izlet_vodic(izlet),
    )


@app.route("/izleti/<int:id>/prijava", methods=["GET", "POST"])
def clan_izlet_prijava(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 1:
        abort(403)

    izlet = db.get_or_404(Izlet, id)
    if izlet.id_statusa_izleta != 2:
        abort(404)

    slobodna = slobodna_mesta(izlet)
    if slobodna <= 0:
        flash("Na ovom izletu nema više slobodnih mesta.", "error")
        return redirect(url_for("clan_izlet_detalji", id=id), code=303)

    participant_count = None
    participants = []
    errors = []

    if request.method == "POST":
        step = request.form.get("step", "")
        try:
            participant_count = int(
                request.form.get("broj_ucesnika", "").strip()
            )
        except ValueError:
            participant_count = 0

        if step == "details":
            if participant_count < 1:
                errors.append("Unesite najmanje jednog učesnika.")
                participant_count = None
            elif participant_count > slobodna:
                errors.append(
                    "Izabrali ste više učesnika nego što ima slobodnih mesta."
                )
                participant_count = None
            else:
                participants = [
                    {"ime": "", "prezime": "", "email": ""}
                    for _ in range(participant_count)
                ]

        elif step == "submit":
            names = request.form.getlist("ime")
            surnames = request.form.getlist("prezime")
            emails = request.form.getlist("email")

            if participant_count < 1:
                errors.append("Unesite najmanje jednog učesnika.")
                participant_count = None
            elif participant_count > slobodna:
                errors.append(
                    "Izabrali ste više učesnika nego što ima slobodnih mesta."
                )
                participant_count = None
            elif not (
                len(names) == len(surnames)
                == len(emails) == participant_count
            ):
                # Neispravan broj podataka vraća formu na prvi korak
                errors.append("Nisu popunjeni podaci za sve učesnike.")
                participant_count = None
            else:
                for index in range(participant_count):
                    participants.append({
                        "ime": names[index].strip(),
                        "prezime": surnames[index].strip(),
                        "email": emails[index].strip().lower(),
                    })

                # Provera obaveznih polja svih učesnika
                for index, participant in enumerate(participants):
                    if (
                        not participant["ime"]
                        or not participant["prezime"]
                        or not participant["email"]
                    ):
                        errors.append(
                            f"Popunite ime, prezime i email za učesnika "
                            f"{index + 1}."
                        )

            if participant_count is not None and not errors:
                korisnik = db.session.get(
                    Korisnik,
                    session.get("korisnik_id"),
                )
                if korisnik is None:
                    session.clear()
                    flash("Prijavite se ponovo da nastavite.", "error")
                    return redirect(url_for("login"), code=303)

                prijava = Prijava(
                    korisnik=korisnik,
                    izlet=izlet,
                    datum_prijave=date.today(),
                    broj_ucesnika=participant_count,
                    id_statusa_prijave=1,
                    ucesnici=[
                        Ucesnik(
                            ime=participant["ime"],
                            prezime=participant["prezime"],
                            email=participant["email"],
                        )
                        for participant in participants
                    ],
                )
                db.session.add(prijava)
                try:
                    db.session.commit()
                except SQLAlchemyError:
                    db.session.rollback()
                    raise
                flash("Prijava je poslata i čeka uplatu.", "success")
                return redirect(url_for("clan_moje_prijave"), code=303)
        else:
            errors.append("Zahtev za prijavu nije ispravan.")
            participant_count = None

    return render_template(
        "prijava_form.html",
        izlet=izlet,
        slobodna_mesta=slobodna,
        participant_count=participant_count,
        participants=participants,
        errors=errors,
    )


@app.route("/moje-prijave")
def clan_moje_prijave():
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 1:
        abort(403)

    # Čitanje i proveravanje kriterijuma pretrage prijava
    search_query = request.args.get("naziv", "").strip()
    status_filter = request.args.get("status", "")
    sort = request.args.get("sort", "asc")

    if status_filter not in ("", "1", "2", "3"):
        status_filter = ""
    if sort not in ("asc", "desc"):
        sort = "asc"

    statement = (
        db.select(Prijava)
        .where(Prijava.id_korisnika == session.get("korisnik_id"))
        .join(Izlet)
    )

    if search_query:
        statement = statement.where(
            func.lower(Izlet.naziv).contains(search_query.lower())
        )

    if status_filter:
        statement = statement.where(
            Prijava.id_statusa_prijave == int(status_filter)
        )

    if sort == "desc":
        statement = statement.order_by(
            Izlet.datum_odrzavanja.desc(),
            Prijava.datum_prijave.desc(),
        )
    else:
        statement = statement.order_by(
            Izlet.datum_odrzavanja.asc(),
            Prijava.datum_prijave.desc(),
        )

    prijave = db.session.scalars(statement).all()

    uplata_statusi = {}
    moze_se_otkazati = set()
    for prijava in prijave:
        uplata = db.session.scalars(
            db.select(Uplata).where(
                Uplata.id_prijave == prijava.id_prijave,
                Uplata.id_statusa_uplate == 2,
            )
        ).first()
        uplata_statusi[prijava.id_prijave] = uplata
        if (
            prijava.id_statusa_prijave in (1, 2)
            and prijava.izlet.id_statusa_izleta == 2
            and prijava.izlet.datum_odrzavanja >= date.today()
        ):
            moze_se_otkazati.add(prijava.id_prijave)

    return render_template(
        "moje_prijave.html",
        prijave=prijave,
        uplata_statusi=uplata_statusi,
        moze_se_otkazati=moze_se_otkazati,
        search_query=search_query,
        status_filter=status_filter,
        sort=sort,
    )


@app.route("/moje-prijave/<int:id>/otkazivanje", methods=["GET", "POST"])
def clan_prijava_otkazivanje(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 1:
        abort(403)

    prijava = db.session.scalars(
        db.select(Prijava).where(
            Prijava.id_prijave == id,
            Prijava.id_korisnika == session.get("korisnik_id"),
        )
    ).first()
    if prijava is None:
        abort(404)

    uplata = db.session.scalars(
        db.select(Uplata).where(
            Uplata.id_prijave == id,
            Uplata.id_statusa_uplate == 2,
        )
    ).first()
    broj_dana = (
        prijava.izlet.datum_odrzavanja - date.today()
    ).days
    ima_pravo = uplata is not None and broj_dana >= 14

    if (
        prijava.id_statusa_prijave == 3
        or prijava.id_statusa_prijave not in (1, 2)
        or prijava.izlet.id_statusa_izleta != 2
        or prijava.izlet.datum_odrzavanja < date.today()
    ):
        if request.method == "POST":
            flash("Ovu prijavu trenutno ne možete otkazati.", "error")
        else:
            flash("Ovu prijavu trenutno ne možete otkazati.", "error")
        return redirect(url_for("clan_moje_prijave"), code=303)

    if request.method == "POST":
        try:
            # Otkazivanje članova menja status prijave i eventualnu refundaciju
            if uplata is not None and ima_pravo:
                uplata.id_statusa_ref = 3
            prijava.id_statusa_prijave = 3
            prijava.datum_otkazivanja = date.today()
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise

        if ima_pravo:
            flash(
                "Prijava je otkazana. Celokupan iznos je vraćen.",
                "success",
            )
        elif uplata is not None:
            flash(
                "Prijava je otkazana bez povraćaja novca.",
                "success",
            )
        else:
            flash("Prijava je otkazana.", "success")
        return redirect(url_for("clan_moje_prijave"), code=303)

    return render_template(
        "otkazivanje_prijave.html",
        prijava=prijava,
        uplata=uplata,
        ima_pravo_na_refundaciju=ima_pravo,
    )


@app.route("/moje-prijave/<int:id>/placanje", methods=["GET", "POST"])
def clan_prijava_placanje(id):
    if session.get("korisnik_id") is None:
        return redirect(url_for("login"))
    if session.get("id_uloge") != 1:
        abort(403)

    prijava = db.session.scalars(
        db.select(Prijava).where(
            Prijava.id_prijave == id,
            Prijava.id_korisnika == session.get("korisnik_id"),
        )
    ).first()
    if prijava is None:
        abort(404)

    if prijava.izlet.id_statusa_izleta != 2:
        flash("Možete platiti samo prijavu za objavljen izlet.", "error")
        return redirect(url_for("clan_moje_prijave"), code=303)

    if prijava.id_statusa_prijave != 1:
        flash("Ova prijava je već plaćena ili otkazana.", "error")
        return redirect(url_for("clan_moje_prijave"), code=303)

    iznos = prijava.izlet.cena * prijava.broj_ucesnika

    if request.method == "POST":
        mesta = slobodna_mesta(prijava.izlet)
        if prijava.broj_ucesnika > mesta:
            flash("Izlet nema dovoljno slobodnih mesta za ovu prijavu.", "error")
            return redirect(url_for("clan_moje_prijave"), code=303)

        try:
            uplata = Uplata(
                prijava=prijava,
                iznos=iznos,
                datum_uplate=date.today(),
                id_statusa_uplate=2,
                id_statusa_ref=1,
            )
            prijava.id_statusa_prijave = 2
            db.session.add(uplata)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise

        flash(
            "Plaćanje je uspelo. Vaša prijava je sada potvrđena.",
            "success",
        )
        return redirect(url_for("clan_moje_prijave"), code=303)

    return render_template(
        "placanje_potvrda.html",
        prijava=prijava,
        iznos=iznos,
    )


with app.app_context():
    # Postojeća baza se koristi bez automatskog kreiranja probnih podataka
    event.listen(db.engine, "connect", enable_sqlite_foreign_keys)
    db.create_all()


if __name__ == "__main__":
    app.run(debug=True)
