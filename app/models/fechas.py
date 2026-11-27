"""Cálculos de fechas usados por el modelo y los servicios."""
import calendar
from datetime import date, timedelta


def sumarMeses(fecha: date, meses: int) -> date:
    mes = fecha.month - 1 + meses
    anio = fecha.year + mes // 12
    mes = mes % 12 + 1
    dia = min(fecha.day, calendar.monthrange(anio, mes)[1])
    return date(anio, mes, dia)


def sumarPlazo(fecha: date, valor: int, unidad: str) -> date:
    if unidad == "DIAS":
        return fecha + timedelta(days=valor)
    if unidad == "MESES":
        return sumarMeses(fecha, valor)
    if unidad == "ANIOS":
        return sumarMeses(fecha, valor * 12)
    raise ValueError(f"Unidad de plazo desconocida: {unidad}")


def sumarDiasHabiles(fecha: date, dias: int) -> date:
    """Suma días hábiles (lunes a viernes). No descuenta festivos."""
    resultado = fecha
    while dias > 0:
        resultado += timedelta(days=1)
        if resultado.weekday() < 5:
            dias -= 1
    return resultado


def diasHabilesEntre(desde: date, hasta: date) -> int:
    """Días hábiles transcurridos después de 'desde' hasta 'hasta' (incluido)."""
    if hasta <= desde:
        return 0
    total, actual = 0, desde
    while actual < hasta:
        actual += timedelta(days=1)
        if actual.weekday() < 5:
            total += 1
    return total
