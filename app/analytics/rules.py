from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

MIN_HABIT_DAYS = 7

Facts = dict[str, object]
Condition = Callable[[Facts], bool]


@dataclass(frozen=True)
class Rule:
    name: str
    conditions: tuple[Condition, ...]
    message: str = ""

    def holds(self, facts: Facts) -> bool:
        return all(condition(facts) for condition in self.conditions)


def is_true(name: str) -> Condition:
    return lambda facts: facts.get(name) is True


def at_least(name: str, value: float) -> Condition:
    return lambda facts: facts.get(name) is not None and facts[name] >= value


def below(name: str, value: float) -> Condition:
    return lambda facts: facts.get(name) is not None and facts[name] < value


def lower_than(left: str, right: str) -> Condition:
    return lambda facts: facts[left] < facts[right]


RULES = (
    Rule(
        "semana_baja",
        (at_least("semanas_con_actividad", 2), lower_than("ultima_semana", "semana_anterior")),
        "La última semana registrada tiene menos tareas finalizadas que la anterior; "
        "revisa la planificación próxima.",
    ),
    Rule(
        "habitos_bajos",
        (at_least("dias_programados", MIN_HABIT_DAYS), below("promedio_habitos", 50)),
        "El cumplimiento promedio de hábitos está por debajo de 50 % en sus días "
        "programados; considera reducir temporalmente la carga o ajustar la frecuencia.",
    ),
    Rule(
        "habitos_constantes",
        (at_least("dias_programados", MIN_HABIT_DAYS), at_least("promedio_habitos", 80)),
        "Tus hábitos superan el 80 % de cumplimiento; puedes mantener la frecuencia actual.",
    ),
    Rule(
        "sobrecarga",
        (is_true("semana_baja"), is_true("habitos_bajos")),
        "Bajaron a la vez las tareas finalizadas y el cumplimiento de hábitos; "
        "conviene planificar una semana más liviana.",
    ),
)


def build_facts(task_frame: pd.DataFrame, habit_summaries: list[dict]) -> Facts:
    facts: Facts = {}
    completed = task_frame.dropna(subset=["completed_at"])
    if not completed.empty:
        weekly = completed.groupby(completed["completed_at"].dt.to_period("W")).size()
        facts["semanas_con_actividad"] = len(weekly)
        if len(weekly) >= 2:
            facts["semana_anterior"] = int(weekly.iloc[-2])
            facts["ultima_semana"] = int(weekly.iloc[-1])
    if habit_summaries:
        facts["dias_programados"] = sum(item["scheduled"] for item in habit_summaries)
        facts["promedio_habitos"] = float(np.mean([item["percent"] for item in habit_summaries]))
    return facts


def infer(facts: Facts, rules: tuple[Rule, ...] = RULES) -> Facts:
    known = dict(facts)
    while fired := [rule.name for rule in rules if rule.name not in known and rule.holds(known)]:
        known.update(dict.fromkeys(fired, True))
    return known


def recommendations(facts: Facts, rules: tuple[Rule, ...] = RULES) -> list[str]:
    known = infer(facts, rules)
    return [rule.message for rule in rules if known.get(rule.name) is True and rule.message]
