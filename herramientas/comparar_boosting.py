"""Compara el modelo publicado con otras bibliotecas de boosting, con la misma partición y las mismas variables.

Uso (requiere además: pip install lightgbm xgboost catboost):
    python -m herramientas.comparar_boosting

Cada biblioteca elige su configuración por AUC de validación y se evalúa una sola vez en el 20 % de prueba.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from noshow import VARIABLES_MODELO
from noshow.config import cargar_config
from noshow.datos import cargar
from noshow.modelo import candidatos, particion_temporal
from noshow.variables import CodificadorZona, agregar_historial, matriz


def modelos(semilla):
    from catboost import CatBoostClassifier
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier
    yield "HistGradientBoosting (publicado)", [candidatos(semilla)["Gradient Boosting"]]
    yield "LightGBM", [LGBMClassifier(n_estimators=n, learning_rate=0.03, num_leaves=h, min_child_samples=100, reg_lambda=1,
                                      verbose=-1, random_state=semilla) for n in (200, 400, 800) for h in (7, 15, 31)]
    yield "XGBoost", [XGBClassifier(n_estimators=n, learning_rate=0.03, max_depth=h, min_child_weight=20, reg_lambda=1,
                                    random_state=semilla, n_jobs=-1) for n in (200, 400, 800) for h in (3, 4, 6)]
    yield "CatBoost", [CatBoostClassifier(iterations=n, learning_rate=0.03, depth=h, verbose=0, random_seed=semilla,
                                          allow_writing_files=False) for n in (300, 600, 1000) for h in (4, 6)]


def main():
    cfg = cargar_config("config/kaggle_brasil.yaml")
    e = cfg["entrenamiento"]
    df = agregar_historial(cargar(cfg)[0])
    ent, val, pru = particion_temporal(df, e["proporcion_validacion"], e["proporcion_prueba"])

    def preparar(base, otro):
        cod = CodificadorZona(e["suavizado_zona"]).ajustar(base["zona"], base["falto"])
        return matriz(base, cod, VARIABLES_MODELO), matriz(otro, cod, VARIABLES_MODELO)

    e80 = pd.concat([ent, val])
    (xe, xv), (x80, xp) = preparar(ent, val), preparar(e80, pru)
    for nombre, lista in modelos(e["semilla"]):
        notas = [roc_auc_score(val["falto"], m.fit(xe, ent["falto"]).predict_proba(xv)[:, 1]) for m in lista]
        p = lista[int(np.argmax(notas))].fit(x80, e80["falto"]).predict_proba(xp)[:, 1]
        print(f"{nombre:34} configuraciones={len(lista):2}  AUC validación {max(notas):.4f}  "
              f"AUC prueba {roc_auc_score(pru['falto'], p):.4f}  PR-AUC {average_precision_score(pru['falto'], p):.4f}")


if __name__ == "__main__":
    main()
