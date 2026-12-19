import operator

OPERATEURS = {"<=": operator.le, ">=": operator.ge, "=": operator.eq,
              "<": operator.lt, ">": operator.gt}


def evaluer_regle(critere, operateur, seuil, faits):
    valeur = faits.get(critere)
    if valeur is None or seuil is None:
        return "non_evaluable", valeur
    ok = OPERATEURS[operateur](valeur, seuil)
    return ("satisfaite" if ok else "non_satisfaite"), valeur


def quotite(salaire, bareme):
    """Part maximale du salaire (FCFA) consacrée aux remboursements : chaque tranche
    du salaire est multipliée par le taux de sa tranche (barème lu dans l'ontologie)."""
    total = 0
    for bas, haut, taux in bareme:
        plafond = salaire if haut is None else min(salaire, haut)
        total += taux * max(0, plafond - bas)
    return round(total)
