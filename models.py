from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()


# Uloge korisnika i podaci za prijavljivanje
class Uloga(db.Model):
    __tablename__ = "Uloga"

    id_uloge = db.Column(db.Integer, primary_key=True)
    naziv_uloge = db.Column(db.String, unique=True, nullable=False)

    korisnici = db.relationship("Korisnik", back_populates="uloga")


class Korisnik(db.Model):
    __tablename__ = "Korisnik"

    id_korisnika = db.Column(db.Integer, primary_key=True)
    ime = db.Column(db.String, nullable=False)
    prezime = db.Column(db.String, nullable=False)
    email = db.Column(db.String, unique=True, nullable=False)
    lozinka = db.Column(db.String, nullable=False)
    id_uloge = db.Column(
        db.Integer,
        db.ForeignKey("Uloga.id_uloge"),
        nullable=False,
    )

    uloga = db.relationship("Uloga", back_populates="korisnici")
    prijave = db.relationship("Prijava", back_populates="korisnik")


# Statusi izleta i podaci o planiranim izletima
class Status_izleta(db.Model):
    __tablename__ = "Status_izleta"

    id_statusa_izleta = db.Column(db.Integer, primary_key=True)
    naziv_statusa = db.Column(db.String, unique=True, nullable=False)

    izleti = db.relationship("Izlet", back_populates="status_izleta")


class Izlet(db.Model):
    __tablename__ = "Izlet"

    id_izleta = db.Column(db.Integer, primary_key=True)
    naziv = db.Column(db.String, nullable=False)
    opis = db.Column(db.String, nullable=False)
    tezina_rute = db.Column(db.String, nullable=False)
    lokacija = db.Column(db.String, nullable=False)
    datum_odrzavanja = db.Column(db.Date, nullable=False)
    kapacitet = db.Column(db.Integer, nullable=False)
    id_statusa_izleta = db.Column(
        db.Integer,
        db.ForeignKey("Status_izleta.id_statusa_izleta"),
        nullable=False,
    )
    cena = db.Column(db.Numeric(10, 2), nullable=False)

    status_izleta = db.relationship(
        "Status_izleta",
        back_populates="izleti",
    )
    vodici = db.relationship(
        "Vodic",
        secondary="Vodic_izlet",
        back_populates="izleti",
    )
    prijave = db.relationship("Prijava", back_populates="izlet")


class Vodic(db.Model):
    __tablename__ = "Vodic"

    id_vodica = db.Column(db.Integer, primary_key=True)
    ime = db.Column(db.String, nullable=False)
    prezime = db.Column(db.String, nullable=False)
    email = db.Column(db.String, nullable=False)

    izleti = db.relationship(
        "Izlet",
        secondary="Vodic_izlet",
        back_populates="vodici",
    )


class Vodic_izlet(db.Model):
    __tablename__ = "Vodic_izlet"

    id_vodica = db.Column(
        db.Integer,
        db.ForeignKey("Vodic.id_vodica"),
        primary_key=True,
    )
    id_izleta = db.Column(
        db.Integer,
        db.ForeignKey("Izlet.id_izleta"),
        primary_key=True,
    )


# Status prijave i veza prijave sa podnosiocem, izletom i učesnicima
class Status_prijave(db.Model):
    __tablename__ = "Status_prijave"

    id_statusa_prijave = db.Column(db.Integer, primary_key=True)
    naziv_statusa = db.Column(db.String, unique=True, nullable=False)

    prijave = db.relationship("Prijava", back_populates="status_prijave")


class Prijava(db.Model):
    __tablename__ = "Prijava"

    id_prijave = db.Column(db.Integer, primary_key=True)
    id_korisnika = db.Column(
        db.Integer,
        db.ForeignKey("Korisnik.id_korisnika"),
        nullable=False,
    )
    id_izleta = db.Column(
        db.Integer,
        db.ForeignKey("Izlet.id_izleta"),
        nullable=False,
    )
    datum_prijave = db.Column(db.Date, nullable=False)
    datum_otkazivanja = db.Column(db.Date, nullable=True)
    broj_ucesnika = db.Column(db.Integer, nullable=False)
    id_statusa_prijave = db.Column(
        db.Integer,
        db.ForeignKey("Status_prijave.id_statusa_prijave"),
        nullable=False,
    )

    korisnik = db.relationship("Korisnik", back_populates="prijave")
    izlet = db.relationship("Izlet", back_populates="prijave")
    status_prijave = db.relationship(
        "Status_prijave",
        back_populates="prijave",
    )
    ucesnici = db.relationship(
        "Ucesnik",
        secondary="Prijava_ucesnik",
        back_populates="prijave",
    )
    uplata = db.relationship("Uplata", back_populates="prijava")


class Ucesnik(db.Model):
    __tablename__ = "Ucesnik"

    id_ucesnika = db.Column(db.Integer, primary_key=True)
    ime = db.Column(db.String, nullable=False)
    prezime = db.Column(db.String, nullable=False)
    email = db.Column(db.String, nullable=False)

    prijave = db.relationship(
        "Prijava",
        secondary="Prijava_ucesnik",
        back_populates="ucesnici",
    )


class Prijava_ucesnik(db.Model):
    __tablename__ = "Prijava_ucesnik"

    id_prijave = db.Column(
        db.Integer,
        db.ForeignKey("Prijava.id_prijave"),
        primary_key=True,
    )
    id_ucesnika = db.Column(
        db.Integer,
        db.ForeignKey("Ucesnik.id_ucesnika"),
        primary_key=True,
    )


# Statusi uplate i evidencija simuliranih uplata
class Status_uplate(db.Model):
    __tablename__ = "Status_uplate"

    id_statusa_uplate = db.Column(db.Integer, primary_key=True)
    naziv_statusa = db.Column(db.String, unique=True, nullable=False)

    uplata = db.relationship("Uplata", back_populates="status_uplate")


class Status_ref(db.Model):
    __tablename__ = "Status_ref"

    id_statusa_ref = db.Column(db.Integer, primary_key=True)
    naziv_statusa = db.Column(db.String, unique=True, nullable=False)

    uplata = db.relationship("Uplata", back_populates="status_ref")


class Uplata(db.Model):
    __tablename__ = "Uplata"

    id_uplate = db.Column(db.Integer, primary_key=True)
    id_prijave = db.Column(
        db.Integer,
        db.ForeignKey("Prijava.id_prijave"),
        nullable=False,
    )
    iznos = db.Column(db.Numeric(10, 2), nullable=False)
    datum_uplate = db.Column(db.Date, nullable=False)
    id_statusa_uplate = db.Column(
        db.Integer,
        db.ForeignKey("Status_uplate.id_statusa_uplate"),
        nullable=False,
    )
    id_statusa_ref = db.Column(
        db.Integer,
        db.ForeignKey("Status_ref.id_statusa_ref"),
        nullable=False,
    )

    prijava = db.relationship("Prijava", back_populates="uplata")
    status_uplate = db.relationship(
        "Status_uplate",
        back_populates="uplata",
    )
    status_ref = db.relationship("Status_ref", back_populates="uplata")
