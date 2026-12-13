from flask import Flask, render_template
from sqlalchemy import event

from models import (
    Status_izleta,
    Status_prijave,
    Status_ref,
    Status_uplate,
    Uloga,
    db,
)


app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///planinarsko_drustvo.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)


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


@app.route("/")
def index():
    return render_template("index.html")


with app.app_context():
    event.listen(db.engine, "connect", enable_sqlite_foreign_keys)
    db.create_all()
    seed_initial_data()


if __name__ == "__main__":
    app.run(debug=True)
