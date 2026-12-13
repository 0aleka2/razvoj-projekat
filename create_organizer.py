from getpass import getpass

from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from app import app, is_valid_email
from models import Korisnik, Uloga, db


def create_organizer(ime, prezime, email, lozinka):
    email = email.strip().lower()

    if not ime or not prezime or not email or not lozinka:
        raise ValueError("Sva polja su obavezna.")

    if not is_valid_email(email):
        raise ValueError("Email adresa nije ispravna.")

    with app.app_context():
        uloga = Uloga.query.filter_by(naziv_uloge="Organizator").first()

        if uloga is None:
            raise RuntimeError("Uloga Organizator nije dostupna.")

        if Korisnik.query.filter_by(email=email).first() is not None:
            raise ValueError("Email adresa je već registrovana.")

        korisnik = Korisnik(
            ime=ime,
            prezime=prezime,
            email=email,
            lozinka=generate_password_hash(lozinka),
            uloga=uloga,
        )
        db.session.add(korisnik)

        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            raise ValueError("Email adresa je već registrovana.") from error


def main():
    ime = input("Ime: ").strip()
    prezime = input("Prezime: ").strip()
    email = input("Email: ").strip()
    lozinka = getpass("Lozinka: ")

    try:
        create_organizer(ime, prezime, email, lozinka)
    except (ValueError, RuntimeError) as error:
        print(f"Greška: {error}")
    else:
        print("Organizatorski nalog je uspešno kreiran.")


if __name__ == "__main__":
    main()
