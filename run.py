"""Punto de entrada del SGI.

Uso:  python run.py
La primera vez crea la base de datos con los datos de demostración.
Luego abra http://127.0.0.1:5000 en el navegador.
"""
from app import create_app
from app.extensions import db

app = create_app()


def prepararBaseDeDatos():
    """Si la base de datos está vacía, carga los parámetros y los datos de demostración."""
    from app.models import Rol
    from app.repositories.datos_iniciales import cargarDatosIniciales
    with app.app_context():
        if db.session.scalar(db.select(Rol).limit(1)) is None:
            print("Creando la base de datos con los datos de demostración...")
            cargarDatosIniciales(demo=app.config["MODO_DEMO"])
            print("Listo.")


if __name__ == "__main__":
    prepararBaseDeDatos()
    print("\n  SGI en marcha: abra http://127.0.0.1:5000 en el navegador")
    print("  Usuario: coordinador   Contraseña: Sgi2026*\n")
    app.run(debug=True)
