"""Intervalos declarados, duración observada y selección de actividades."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from math import ceil
from statistics import median, quantiles


def _minute(value):
    return value.hour * 60 + value.minute


def _local_minute(instant, zone):
    # La aritmética UTC también admite las fechas anteriores a 1970 en Windows.
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (epoch + timedelta(minutes=instant)).astimezone(zone)


def free_intervals(available, occupied):
    """Complemento de las ocupaciones dentro de la unión de franjas [inicio, fin)."""
    events = defaultdict(lambda: [0, 0])
    for index, intervals in enumerate((available, occupied)):
        for start, end in intervals:
            if start < end:
                events[start][index] += 1
                events[end][index] -= 1

    # Agrupar extremos iguales evita huecos de cero minutos entre dos compromisos.
    # Para n intervalos, ordenar cuesta O(n log n) y el barrido ocupa O(n).
    declared = busy = 0
    start = None
    result = []
    for point in sorted(events):
        delta_declared, delta_busy = events[point]
        declared += delta_declared
        busy += delta_busy
        if declared and not busy:
            if start is None:
                start = point
        elif start is not None:
            result.append((start, point))
            start = None
    return result


def _civil_segments(day, zone):
    """Tramos (minuto UTC, fin UTC, minuto local inicial) de desplazamiento constante."""
    def midnight(d):
        return int(datetime.combine(d, time.min, zone).timestamp() // 60)

    def local(instant):
        return _local_minute(instant, zone)

    start, end = midnight(day), midnight(day + timedelta(days=1))
    if start >= end:
        return []
    offset = local(start).utcoffset()
    if offset == local(end - 1).utcoffset():
        return [(start, end, _minute(local(start)))]
    # El día que cambia la hora, divide en el primer minuto del nuevo huso.
    # Una hora repetida existe dos veces, una hora omitida no aporta minutos.
    lo, hi = start + 1, end - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if local(mid).utcoffset() == offset:
            lo = mid + 1
        else:
            hi = mid
    return [(start, lo, _minute(local(start))), (lo, end, _minute(local(lo)))]


def detect_slots(day, routine, now, blocks):
    available = []
    occupied = []
    if (routine and routine.availability_confirmed and routine.available_start
            and routine.available_end and str(day.weekday()) in routine.weekdays.split(",")):
        available.append((_minute(routine.available_start), _minute(routine.available_end)))
    for block in blocks:
        if block.day == day:
            target = available if block.kind == "available" else occupied
            target.append((_minute(block.start_time), _minute(block.end_time)))

    intervals = free_intervals(available, occupied)
    if not intervals or day < now.date():
        return bool(available), []
    segments = _civil_segments(day, now.tzinfo)
    floor = ceil(now.timestamp() / 60)
    remaining = []
    for utc_start, utc_end, wall_start in segments:
        for start, end in intervals:
            first = max(utc_start, utc_start + start - wall_start, floor)
            last = min(utc_end, utc_start + end - wall_start)
            if first < last:
                if remaining and remaining[-1][1] == first:
                    remaining[-1] = (remaining[-1][0], last)
                else:
                    remaining.append((first, last))

    fmt = "%H:%M %Z" if len(segments) > 1 else "%H:%M"
    return bool(available), [{
        "start": _local_minute(first, now.tzinfo).strftime(fmt),
        "end": _local_minute(last, now.tzinfo).strftime(fmt),
        "minutes": last - first, "suggestion": None,
    } for first, last in remaining]


def history_signals(records, day):
    """Las filas recibidas son la última revisión de cada actividad y fecha."""
    durations = defaultdict(list)
    minutes = Counter()
    outside_days = set()
    counted = 0
    for row in records:
        if row.status != "performed":
            continue
        if row.outside_schedule:
            outside_days.add(row.day)
        if row.actual_minutes is not None:
            counted += 1
            minutes[row.kind] += row.actual_minutes
            if row.actual_minutes > 0:
                key = (row.kind, row.source_id, row.source_created_at)
                durations[key].append((row.day, row.actual_minutes, row.title))

    insights = []
    if counted:
        insights.append(
            f"En los últimos 28 días registraste {minutes['task']} min de tareas y "
            f"{minutes['habit']} min de hábitos en {counted} revisiones con duración."
        )
    if len(outside_days) >= 3:
        insights.append(
            f"Registraste actividades fuera de horario en {len(outside_days)} días "
            "durante las últimas cuatro semanas."
        )

    estimates = {}
    deviations = []
    for key, observations in durations.items():
        # Tres días distintos evitan tomar una sola ejecución como duración habitual.
        values = [minutes for _, minutes, _ in observations]
        if len(values) >= 3:
            estimates[key] = (ceil(median(values)), len(values))
        if len(values) < 6:
            continue
        rows = sorted(observations)
        last_day, last, title = rows[-1]
        if (day - last_day).days >= 7:
            continue
        baseline = [value for _, value, _ in rows[:-1]]
        q1, _, q3 = quantiles(baseline, n=4, method="inclusive")
        # Cercas de Tukey con cinco días previos como mínimo. Con duraciones
        # redondeadas e IQR nulo, exigimos además cinco minutos de diferencia.
        fence = 1.5 * (q3 - q1)
        typical = median(baseline)
        if (last < q1 - fence or last > q3 + fence) and abs(last - typical) >= 5:
            deviations.append((last_day, title, last, typical, len(baseline)))
    if deviations:
        last_day, title, last, typical, count = max(deviations)
        insights.append(
            f"El {last_day:%d/%m}, «{title}» duró {last} min, fuera de su rango habitual. "
            f"La mediana de sus {count} registros anteriores fue de {typical:g} min."
        )
    return estimates, insights


@dataclass(frozen=True)
class Candidate:
    kind: str
    source_id: int
    title: str
    minutes: int
    basis: str
    due: date | None
    priority: str | None


def recommend(slots, candidates, day, focus=None, rest=0):
    # Primero asignamos los huecos más cortos: tienen menos opciones viables.
    # Una propuesta por franja, O(franjas × candidatos), sin repetir actividades.
    slots = [dict(slot) for slot in slots]
    remaining = list(candidates)
    for slot in sorted(slots, key=lambda s: s["minutes"]):
        capacity = slot["minutes"] - rest
        if capacity <= 0:
            continue

        def rank(candidate):
            # Cada criterio va de 0 a 1. Solo normalizamos por pesos aplicables:
            # fecha (3), prioridad explícita (2), enfoque elegido (3), encaje (1).
            urgency = 1 if candidate.due and candidate.due < day else (
                0.8 if candidate.due == day else 0
            )
            score, weights = 3 * urgency + candidate.minutes / capacity, 4
            if candidate.priority:
                score += 2 * {"low": 0, "medium": 0.5, "high": 1}[candidate.priority]
                weights += 2
            if focus:
                score += 3 * (candidate.kind == focus)
                weights += 3
            return score / weights, -candidate.source_id, candidate.kind

        best = max((c for c in remaining if c.minutes <= capacity), key=rank, default=None)
        if best is None:
            continue
        remaining.remove(best)
        reasons = [best.basis]
        if best.due and best.due < day:
            reasons.append("vencida")
        elif best.due == day:
            reasons.append("prevista para hoy")
        if best.priority == "high":
            reasons.append("prioridad alta")
        if focus == best.kind:
            reasons.append("coincide con tu enfoque")
        slot["suggestion"] = {
            "title": best.title, "kind": best.kind, "source_id": best.source_id,
            "minutes": best.minutes, "reason": " · ".join(reasons),
        }
    return slots
