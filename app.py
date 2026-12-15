import os
import re
import secrets
from functools import wraps

from flask import Flask, render_template
from flask import flash, redirect, request, session, url_for
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
    Status_izleta,
    Status_prijave,
    Status_ref,
    Status_uplate,
    Korisnik,
    Uloga,
    db,
)


app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///planinarsko_drustvo.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

db.init_app(app)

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


with app.app_context():
    event.listen(db.engine, "connect", enable_sqlite_foreign_keys)
    db.create_all()
    seed_initial_data()
    seed_demo_organizer()


if __name__ == "__main__":
    app.run(debug=True)
