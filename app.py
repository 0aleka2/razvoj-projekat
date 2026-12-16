import os
import re
import secrets
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import Flask, abort, render_template
from flask import flash, redirect, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event, func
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
    Ucesnik,
    db,
)


app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///planinarsko_drustvo.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

db.init_app(app)
csrf = CSRFProtect(app)

DEMO_ORGANIZER_EMAIL = "organizator@gmail.com"
DEMO_ORGANIZER_PASSWORD = "admin123"


def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def seed_initial_data():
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

    for model, column_name, names in initial_data:
        column = getattr(model, column_name)

        for name in names:
            existing = db.session.query(model).filter(column == name).first()
            if existing is None:
                db.session.add(model(**{column_name: name}))

    db.session.commit()


def seed_demo_organizer():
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

    db.session.add(
        Korisnik(
            ime="Demonstracioni",
            prezime="Organizator",
            email=DEMO_ORGANIZER_EMAIL,
            lozinka=generate_password_hash(DEMO_ORGANIZER_PASSWORD),
            uloga=organizer_role,
        )
    )
    db.session.commit()


def is_valid_email(email):
    pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    return re.match(pattern, email) is not None


def get_status(naziv_statusa):
    statement = db.select(Status_izleta).where(
        Status_izleta.naziv_statusa == naziv_statusa
    )
    status = db.session.scalars(statement).first()

    if status is None:
        abort(500)

    return status


def potvrden_broj_ucesnika(id_izleta):
    statement = (
        db.select(func.coalesce(func.sum(Prijava.broj_ucesnika), 0))
        .join(Status_prijave)
        .where(
            Prijava.id_izleta == id_izleta,
            Status_prijave.naziv_statusa == "Prijavljen",
        )
    )
    return db.session.scalar(statement)


def slobodna_mesta(izlet):
    zauzeta_mesta = potvrden_broj_ucesnika(izlet.id_izleta)
    return max(0, izlet.kapacitet - zauzeta_mesta)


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

    for field in fields:
        if not values[field]:
            errors.append("Sva polja su obavezna.")
            break

    parsed_date = None
    parsed_cena = None
    parsed_kapacitet = None

    if values["datum_odrzavanja"]:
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


def izlet_form_data(izlet):
    return {
        "naziv": izlet.naziv,
        "opis": izlet.opis,
        "tezina_rute": izlet.tezina_rute,
        "lokacija": izlet.lokacija,
        "cena": str(izlet.cena),
        "datum_odrzavanja": izlet.datum_odrzavanja.isoformat(),
        "kapacitet": str(izlet.kapacitet),
    }


def change_izlet_status(id, target_status, allowed_status):
    izlet = db.get_or_404(Izlet, id)
    current_status = izlet.status_izleta.naziv_statusa

    if current_status != allowed_status:
        flash("Promena statusa nije dozvoljena.", "error")
        return redirect(
            url_for("admin_izlet_detalji", id=id),
            code=303,
        )

    izlet.status_izleta = get_status(target_status)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Status izleta nije promenjen.", "error")
    else:
        flash(f"Izlet je promenjen u status „{target_status}”.", "success")

    return redirect(url_for("admin_izlet_detalji", id=id), code=303)


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if session.get("korisnik_id") is None:
                flash("Morate se prijaviti.", "error")
                return redirect(url_for("login"))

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
        ime = request.form.get("ime", "").strip()
        prezime = request.form.get("prezime", "").strip()
        email = request.form.get("email", "").strip().lower()
        lozinka = request.form.get("lozinka", "")

        if not ime or not prezime or not email or not lozinka:
            flash("Sva polja su obavezna.", "error")
        elif not is_valid_email(email):
            flash("Unesite ispravnu email adresu.", "error")
        elif Korisnik.query.filter_by(email=email).first() is not None:
            flash("Email adresa je već registrovana.", "error")
        else:
            uloga_clan = Uloga.query.filter_by(naziv_uloge="Član").first()

            if uloga_clan is None:
                flash("Uloga Član nije dostupna.", "error")
            else:
                korisnik = Korisnik(
                    ime=ime,
                    prezime=prezime,
                    email=email,
                    lozinka=generate_password_hash(lozinka),
                    uloga=uloga_clan,
                )
                db.session.add(korisnik)

                try:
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
        email = request.form.get("email", "").strip().lower()
        lozinka = request.form.get("lozinka", "")

        if not email or not lozinka:
            flash("Unesite email adresu i lozinku.", "error")
        elif not is_valid_email(email):
            flash("Unesite ispravnu email adresu.", "error")
        else:
            korisnik = Korisnik.query.filter_by(email=email).first()

            if (
                korisnik is None
                or not check_password_hash(korisnik.lozinka, lozinka)
            ):
                flash("Neispravna email adresa ili lozinka.", "error")
            else:
                session.clear()
                session["korisnik_id"] = korisnik.id_korisnika
                session["ime"] = korisnik.ime
                session["uloga"] = korisnik.uloga.naziv_uloge

                if korisnik.uloga.naziv_uloge == "Član":
                    return redirect(url_for("clan"))

                if korisnik.uloga.naziv_uloge == "Organizator":
                    return redirect(url_for("organizator"))

                session.clear()
                flash("Korisnik nema podržanu ulogu.", "error")

    return render_template("login.html")


@app.route("/odjavljivanje")
def logout():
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
    status_filter = request.args.get("status", "")
    sort = request.args.get("sort", "asc")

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

    statement = db.select(Izlet).join(Status_izleta)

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
    )


@app.route("/organizator/izleti/novi", methods=["GET", "POST"])
@role_required("Organizator")
def admin_izlet_novi():
    form_data = {}
    errors = []

    if request.method == "POST":
        form_data = request.form.to_dict()
        (
            values,
            errors,
            parsed_date,
            parsed_cena,
            parsed_kapacitet,
        ) = validate_izlet_form(form_data)

        if not errors:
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
            db.session.add(izlet)

            try:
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
    )


@app.route("/organizator/izleti/<int:id>")
@role_required("Organizator")
def admin_izlet_detalji(id):
    izlet = db.get_or_404(Izlet, id)
    return render_template(
        "izlet_detalji.html",
        izlet=izlet,
        is_admin=True,
    )


@app.route(
    "/organizator/izleti/<int:id>/izmena",
    methods=["GET", "POST"],
)
@role_required("Organizator")
def admin_izlet_izmena(id):
    izlet = db.get_or_404(Izlet, id)
    current_status = izlet.status_izleta.naziv_statusa
    price_locked = current_status != "U pripremi"
    errors = []

    if request.method == "POST":
        form_data = request.form.to_dict()
        (
            values,
            errors,
            parsed_date,
            parsed_cena,
            parsed_kapacitet,
        ) = validate_izlet_form(form_data)

        if (
            not errors
            and price_locked
            and parsed_cena != izlet.cena
        ):
            errors.append(
                "Cena se ne može menjati nakon objavljivanja izleta."
            )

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

            try:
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
    )


@app.route(
    "/organizator/izleti/<int:id>/brisanje",
    methods=["GET", "POST"],
)
@role_required("Organizator")
def admin_izlet_brisanje(id):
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
    return change_izlet_status(id, "Objavljen", "U pripremi")


@app.route(
    "/organizator/izleti/<int:id>/otkazi",
    methods=["POST"],
)
@role_required("Organizator")
def admin_izlet_otkazi(id):
    return change_izlet_status(id, "Otkazan", "Objavljen")


@app.route(
    "/organizator/izleti/<int:id>/realizuj",
    methods=["POST"],
)
@role_required("Organizator")
def admin_izlet_realizuj(id):
    return change_izlet_status(id, "Realizovan", "Objavljen")


@app.route("/izleti")
@role_required("Član")
def clan_izleti():
    statement = (
        db.select(Izlet)
        .join(Status_izleta)
        .where(Status_izleta.naziv_statusa == "Objavljen")
        .order_by(Izlet.datum_odrzavanja.asc())
    )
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
    )


@app.route("/izleti/<int:id>")
@role_required("Član")
def clan_izlet_detalji(id):
    izlet = db.get_or_404(Izlet, id)

    if izlet.status_izleta.naziv_statusa != "Objavljen":
        abort(404)

    return render_template(
        "izlet_detalji.html",
        izlet=izlet,
        slobodna_mesta=slobodna_mesta(izlet),
        is_admin=False,
    )


@app.route(
    "/izleti/<int:id>/prijava",
    methods=["GET", "POST"],
)
@role_required("Član")
def clan_izlet_prijava(id):
    izlet = db.get_or_404(Izlet, id)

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
            names = request.form.getlist("ime")
            surnames = request.form.getlist("prezime")
            emails = request.form.getlist("email")

            if participant_count > trenutno_slobodna_mesta:
                errors.append(
                    "Broj učesnika je veći od trenutno slobodnih mesta."
                )

            if not (
                len(names)
                == len(surnames)
                == len(emails)
                == participant_count
            ):
                errors.append("Podaci za učesnike nisu potpuni.")
            else:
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

                # Check once more before adding the pending reservation.
                trenutno_slobodna_mesta = slobodna_mesta(izlet)
                if participant_count > trenutno_slobodna_mesta:
                    errors.append(
                        "Broj učesnika je veći od trenutno slobodnih mesta."
                    )
                else:
                    status_prijave = db.session.scalars(
                        db.select(Status_prijave).where(
                            Status_prijave.naziv_statusa
                            == "Na čekanju plaćanja"
                        )
                    ).first()

                    if status_prijave is None:
                        abort(500)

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
                    db.session.add(prijava)

                    try:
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
    korisnik_id = session.get("korisnik_id")
    statement = (
        db.select(Prijava)
        .where(Prijava.id_korisnika == korisnik_id)
        .join(Izlet)
        .order_by(Izlet.datum_odrzavanja.asc(), Prijava.datum_prijave.desc())
    )
    prijave = db.session.scalars(statement).all()

    return render_template("moje_prijave.html", prijave=prijave)


with app.app_context():
    event.listen(db.engine, "connect", enable_sqlite_foreign_keys)
    db.create_all()
    seed_initial_data()
    seed_demo_organizer()


if __name__ == "__main__":
    app.run(debug=True)
