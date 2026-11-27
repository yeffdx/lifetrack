from datetime import datetime

import pandas as pd

from app.analytics.rules import Rule, at_least, build_facts, infer, recommendations


def test_rule_holds_only_when_all_conditions_hold():
    rule = Rule("activo", (at_least("dias", 3), at_least("tareas", 1)))
    assert rule.holds({"dias": 4, "tareas": 2})
    assert not rule.holds({"dias": 4})


def test_infer_chains_conclusions_into_new_rules():
    facts = {
        "semanas_con_actividad": 2, "semana_anterior": 5, "ultima_semana": 2,
        "dias_programados": 14, "promedio_habitos": 30.0,
    }
    known = infer(facts)
    assert known["semana_baja"] and known["habitos_bajos"] and known["sobrecarga"]
    assert "habitos_constantes" not in known
    assert len(recommendations(facts)) == 3


def test_no_recommendation_without_enough_habit_days():
    facts = {"dias_programados": 3, "promedio_habitos": 0.0}
    assert recommendations(facts) == []


def test_consistent_habits_get_positive_message():
    facts = {"dias_programados": 10, "promedio_habitos": 90.0}
    assert infer(facts).get("habitos_constantes") is True


def test_build_facts_counts_completed_tasks_by_week():
    frame = pd.DataFrame({"completed_at": pd.to_datetime([
        datetime(2026, 11, 3), datetime(2026, 11, 4), datetime(2026, 11, 11), None,
    ])})
    summaries = [{"scheduled": 6, "percent": 50.0}, {"scheduled": 4, "percent": 100.0}]
    facts = build_facts(frame, summaries)
    assert facts["semanas_con_actividad"] == 2
    assert (facts["semana_anterior"], facts["ultima_semana"]) == (2, 1)
    assert facts["dias_programados"] == 10
    assert facts["promedio_habitos"] == 75.0
