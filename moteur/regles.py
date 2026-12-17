import operator

OPERATEURS = {"<=": operator.le, ">=": operator.ge, "=": operator.eq,
              "<": operator.lt, ">": operator.gt}


def evaluer_regle(critere, operateur, seuil, faits):
    valeur = faits.get(critere)
    if valeur is None or seuil is None:
        return "non_evaluable", valeur
    ok = OPERATEURS[operateur](valeur, seuil)
    return ("satisfaite" if ok else "non_satisfaite"), valeur