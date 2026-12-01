"""Resultados completos del modelo en el 20 % de prueba, para el informe y para la pantalla "El modelo".

Uso:
    python -m herramientas.resultados_ml                 # calcula y guarda modelos/resultados_ml.json
    python -m herramientas.resultados_ml --figuras DIR   # además dibuja las figuras (necesita matplotlib)

No modifica el modelo guardado. Calcula:
  1. Comparación de los tres algoritmos (ROC, precisión-recall, Brier) con intervalos bootstrap pareados.
  2. Calibración, matriz de confusión, ganancia acumulada y desempeño según cuántas citas se marcan.
  3. Validación temporal en ventanas sucesivas.
  4. Prueba de transferencia interna: zonas que el modelo no vio al entrenar.
  5. Aporte de cada variable (reentrenando sin ella), curva de aprendizaje y desempeño por grupo de pacientes.
  6. Reducción esperada de la inasistencia en varios escenarios, con intervalos y análisis de sensibilidad.
  7. Evidencia observada: inasistencia real con y sin SMS por grupo de riesgo, con pruebas de robustez (evidencia.py).
"""
import argparse
import json
import time

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import (average_precision_score, brier_score_loss, precision_recall_curve, roc_auc_score,
                             roc_curve)

from noshow import NOMBRES_LEGIBLES
from noshow.config import RAIZ, cargar_config
from noshow.datos import cargar
from noshow.modelo import Calibrador, SistemaRiesgo, candidatos, particion_temporal
from noshow.recomendacion import recomendar, simular_canales
from noshow.variables import CodificadorZona, agregar_historial, matriz

from . import evidencia
from .evaluar import efecto_sms

SALIDA = RAIZ / "modelos" / "resultados_ml.json"
GB = "Gradient Boosting"
B = 1000                      # remuestreos bootstrap


def r(v, n=4):
    return round(float(v), n)


def ic(valores):
    return [r(v) for v in np.percentile(valores, [2.5, 97.5])]


def adelgazar(x, y, puntos=120):
    """Reduce una curva a unos `puntos` valores para guardarla y dibujarla."""
    idx = np.unique(np.linspace(0, len(x) - 1, min(puntos, len(x))).astype(int))
    return np.asarray(x)[idx].round(4).tolist(), np.asarray(y)[idx].round(4).tolist()


def entrenar_con(ent, variables, e, nombre=GB):
    """Ajusta un algoritmo con las citas `ent` y devuelve la función que puntúa otras citas."""
    cod = CodificadorZona(e["suavizado_zona"]).ajustar(ent["zona"], ent["falto"])
    m = clone(candidatos(e["semilla"])[nombre]).fit(matriz(ent, cod, variables), ent["falto"])
    return lambda d: m.predict_proba(matriz(d, cod, variables))[:, 1]


def captura(y, p, frac):
    k = max(1, int(round(len(y) * frac)))
    top = np.argsort(-p, kind="stable")[:k]
    return y[top].sum() / max(1, y.sum()), y[top].mean()


# ------------------------------------------------------------------ 1 y 2: comparación y calibración
def comparar_modelos(sistema, e80, pru, variables, e):
    y = pru["falto"].to_numpy()
    probs, detalle = {}, {}
    for nombre in candidatos(e["semilla"]):
        t = time.perf_counter()
        if nombre == sistema.nombre_modelo:
            entrenar_con(e80, variables, e, nombre)            # solo para medir el tiempo
            ajuste = time.perf_counter() - t
            t = time.perf_counter()
            probs[nombre] = sistema.probabilidad(pru)           # el modelo publicado, ya calibrado
        else:
            puntuar = entrenar_con(e80, variables, e, nombre)
            ajuste = time.perf_counter() - t
            t = time.perf_counter()
            probs[nombre] = puntuar(pru)
        detalle[nombre] = {"segundos_entrenamiento": r(ajuste, 1), "segundos_prediccion": r(time.perf_counter() - t, 2)}

    rng = np.random.default_rng(11)
    muestras = [rng.integers(0, len(y), len(y)) for _ in range(B)]
    aucs = {n: np.array([roc_auc_score(y[i], p[i]) for i in muestras]) for n, p in probs.items()}
    prs = {n: np.array([average_precision_score(y[i], p[i]) for i in muestras[:300]]) for n, p in probs.items()}
    modelos, curvas_roc, curvas_pr = {}, {}, {}
    for n, p in probs.items():
        cap, prec = captura(y, p, 0.20)
        modelos[n] = {"auc": r(roc_auc_score(y, p)), "auc_ic95": ic(aucs[n]),
                      "pr_auc": r(average_precision_score(y, p)), "pr_auc_ic95": ic(prs[n]),
                      "captura_20": r(cap), "precision_20": r(prec), **detalle[n]}
        fpr, tpr, _ = roc_curve(y, p)
        curvas_roc[n] = dict(zip(("x", "y"), adelgazar(fpr, tpr)))
        prec_c, rec_c, _ = precision_recall_curve(y, p)
        curvas_pr[n] = dict(zip(("x", "y"), adelgazar(rec_c[::-1], prec_c[::-1])))
    diferencias = [{"comparacion": f"{GB} − {o}", "diferencia_auc": r(modelos[GB]["auc"] - modelos[o]["auc"]),
                    "ic95": ic(aucs[GB] - aucs[o]), "diferencia_pr_auc": r(modelos[GB]["pr_auc"] - modelos[o]["pr_auc"]),
                    "ic95_pr_auc": ic(prs[GB] - prs[o])} for o in probs if o != GB]
    return probs, modelos, diferencias, curvas_roc, curvas_pr


def calibracion(sistema, pru, p):
    y = pru["falto"].to_numpy()
    crudo = sistema.estimador.predict_proba(sistema.matriz(pru))[:, 1]
    salida = {}
    for nombre, q in (("sin_calibrar", crudo), ("calibrado", p)):
        grupos = pd.qcut(pd.Series(q).rank(method="first"), 10, labels=False)
        t = pd.DataFrame({"g": grupos, "p": q, "y": y}).groupby("g").agg(p=("p", "mean"), y=("y", "mean"), n=("y", "size"))
        salida[nombre] = {"brier": r(brier_score_loss(y, q)),
                          "error_calibracion": r((t["n"] * (t["p"] - t["y"]).abs()).sum() / t["n"].sum()),
                          "tramos": [{"predicha": r(f.p), "observada": r(f.y), "citas": int(f.n)} for f in t.itertuples()]}
    salida["brier_referencia"] = r(brier_score_loss(y, np.full(len(y), y.mean())))
    return salida


def confusion(y, p, umbral):
    m = p >= umbral
    vp, fp = int((m & (y == 1)).sum()), int((m & (y == 0)).sum())
    fn, vn = int((~m & (y == 1)).sum()), int((~m & (y == 0)).sum())
    return {"umbral": r(umbral), "vp": vp, "fp": fp, "fn": fn, "vn": vn, "marcadas": r(m.mean()),
            "recall": r(vp / (vp + fn)), "precision": r(vp / max(1, vp + fp)), "especificidad": r(vn / (vn + fp)),
            "exactitud": r((vp + vn) / len(y))}


def ganancia(pru, p):
    y = pru["falto"].to_numpy()
    dias = pru["dias_anticipacion"].to_numpy(float)
    fracciones = np.linspace(0, 1, 21)
    curva = [{"fraccion": r(f, 2), "modelo": r(captura(y, p, f)[0]) if f else 0.0,
              "regla": r(captura(y, dias, f)[0]) if f else 0.0, "azar": r(f, 2)} for f in fracciones]
    capacidades = []
    for f in (0.10, 0.20, 0.30, 0.40, 0.50):
        cap, prec = captura(y, p, f)
        capacidades.append({"marcadas": f, "capturadas": r(cap), "precision": r(prec), "veces_azar": r(cap / f, 2)})
    return curva, capacidades


# ------------------------------------------------------------------ 3: validación temporal
def validacion_temporal(df, variables, e, pliegues=5):
    fechas = np.sort(df["fecha_cita"].unique())
    acum = (df.groupby("fecha_cita").size().reindex(fechas).cumsum() / len(df)).to_numpy()
    cortes = [int(np.searchsorted(acum, f)) for f in np.linspace(0.40, 1.0, pliegues + 1)]
    cortes[-1] = len(fechas)
    filas = []
    for a, b in zip(cortes[:-1], cortes[1:]):
        ent = df[df["fecha_cita"] < fechas[a]]
        pru = df[df["fecha_cita"].isin(fechas[a:b])]
        if not len(pru) or not len(ent):
            continue
        fila = {"pliegue": len(filas) + 1, "entrenamiento": int(len(ent)), "prueba": int(len(pru)),
                "desde": str(pd.Timestamp(fechas[a]).date()), "hasta": str(pd.Timestamp(fechas[b - 1]).date()),
                "inasistencia": r(pru["falto"].mean()), "auc": {}}
        for nombre in candidatos(e["semilla"]):
            q = entrenar_con(ent, variables, e, nombre)(pru)
            fila["auc"][nombre] = r(roc_auc_score(pru["falto"], q))
            if nombre == GB:
                fila["captura_20"] = r(captura(pru["falto"].to_numpy(), q, 0.20)[0])
        filas.append(fila)
    resumen = {n: {"media": r(np.mean([f["auc"][n] for f in filas])), "desviacion": r(np.std([f["auc"][n] for f in filas], ddof=1))}
               for n in filas[0]["auc"]}
    return {"pliegues": filas, "resumen": resumen}


# ------------------------------------------------------------------ 4: transferencia a zonas no vistas
def zonas_no_vistas(e80, pru, p, variables, e, grupos=5):
    """Se oculta un quinto de las zonas al entrenar y se evalúa solo en ellas (en el periodo de prueba)."""
    conteo = pd.concat([e80["zona"], pru["zona"]]).value_counts()
    carga, asignacion = np.zeros(grupos), {}
    for zona, n in conteo.items():                       # grupos de tamaño parecido
        g = int(carga.argmin()); asignacion[zona] = g; carga[g] += n
    q = np.full(len(pru), np.nan)
    por_grupo = []
    for g in range(grupos):
        zonas = {z for z, k in asignacion.items() if k == g}
        ent = e80[~e80["zona"].isin(zonas)]
        mascara = pru["zona"].isin(zonas).to_numpy()
        q[mascara] = entrenar_con(ent, variables, e)(pru[mascara])
        y = pru["falto"].to_numpy()[mascara]
        por_grupo.append({"grupo": g + 1, "zonas": len(zonas), "citas": int(mascara.sum()),
                          "auc_no_vista": r(roc_auc_score(y, q[mascara])), "auc_vista": r(roc_auc_score(y, p[mascara]))})
    y = pru["falto"].to_numpy()
    return {"auc_zonas_no_vistas": r(roc_auc_score(y, q)), "auc_zonas_vistas": r(roc_auc_score(y, p)),
            "captura_20_no_vistas": r(captura(y, q, 0.20)[0]), "captura_20_vistas": r(captura(y, p, 0.20)[0]),
            "citas": int(len(y)), "zonas": int(len(conteo)), "grupos": por_grupo}


# ------------------------------------------------------------------ 5: variables, tamaño de muestra y equidad
def ablacion(e80, pru, variables, e):
    y = pru["falto"].to_numpy()
    base = roc_auc_score(y, entrenar_con(e80, variables, e)(pru))
    filas = [{"variable": v, "nombre": NOMBRES_LEGIBLES[v],
              "auc_sin": r(roc_auc_score(y, entrenar_con(e80, [x for x in variables if x != v], e)(pru)))} for v in variables]
    for f in filas:
        f["caida"] = r(base - f["auc_sin"])
    conjuntos = [("Solo días de anticipación", ["dias_anticipacion"]),
                 ("Anticipación y edad", ["dias_anticipacion", "edad"]),
                 ("Anticipación, edad e historial", ["dias_anticipacion", "edad", "faltas_previas"]),
                 ("Todas las variables", variables)]
    acumulado = [{"conjunto": n, "variables": len(v), "auc": r(roc_auc_score(y, entrenar_con(e80, v, e)(pru)))}
                 for n, v in conjuntos]
    return {"auc_completo": r(base), "sin_variable": sorted(filas, key=lambda f: -f["caida"]), "acumulado": acumulado}


def curva_aprendizaje(e80, pru, variables, e):
    y = pru["falto"].to_numpy()
    filas = []
    for n in (200, 500, 1000, 2000, 5000, 10000, 20000, 40000, len(e80)):
        semillas = range(1) if n == len(e80) else range(10 if n <= 2000 else 5)
        aucs = [roc_auc_score(y, entrenar_con(e80.sample(n, random_state=s), variables, e)(pru)) for s in semillas]
        filas.append({"citas": int(n), "auc": r(np.mean(aucs)), "minimo": r(np.min(aucs)), "maximo": r(np.max(aucs))})
    return filas


def equidad(pru, p, umbral):
    y = pru["falto"].to_numpy()
    edad = pru["edad"]
    cronico = (pru["hipertension"] == 1) | (pru["diabetes"] == 1)
    grupos = [("Edad", "Menores de 18", edad < 18), ("Edad", "18 a 39", edad.between(18, 39)),
              ("Edad", "40 a 59", edad.between(40, 59)), ("Edad", "60 o más", edad >= 60),
              ("Seguro subsidiado", "Sí", pru["subsidio"] == 1), ("Seguro subsidiado", "No", pru["subsidio"] == 0),
              ("Sexo (no es variable)", "Mujer", pru["sexo_f"] == 1), ("Sexo (no es variable)", "Hombre", pru["sexo_f"] == 0),
              ("Enfermedad crónica", "Sí", cronico), ("Enfermedad crónica", "No", ~cronico)]
    filas = []
    for dim, nombre, m in grupos:
        m = m.to_numpy()
        c = confusion(y[m], p[m], umbral)
        filas.append({"dimension": dim, "grupo": nombre, "citas": int(m.sum()), "inasistencia": r(y[m].mean()),
                      "riesgo_medio": r(p[m].mean()), "auc": r(roc_auc_score(y[m], p[m])), "marcadas_alto": c["marcadas"],
                      "recall": c["recall"], "precision": c["precision"]})
    return filas


# ------------------------------------------------------------------ 6: reducción de la inasistencia
def efectos(rec, info, cfg, llamada=None, factor_sms=1.0, contestan=1.0, descontar=False):
    """Probabilidad de evitar cada inasistencia real, para el sistema y para "SMS a todos".

    llamada:    efecto relativo de la llamada (por defecto el de la literatura, 39 %).
    factor_sms: multiplica el efecto del SMS medido en los datos.
    contestan:  fracción de llamadas que el paciente atiende (las otras valen lo que un SMS).
    descontar:  no vuelve a sumar el SMS en las citas que ya lo recibieron (ya está reflejado en lo observado).
    """
    llamada = cfg["efecto_canal"]["llamada"] if llamada is None else llamada
    tel = rec["canal_disponible"].isin(["whatsapp", "sms_voz"]).to_numpy()
    sms = efecto_sms(rec, info) * factor_sms * tel
    canal = rec["canal_accion"].to_numpy()
    llam = np.maximum(llamada, sms) * (rec["dias_anticipacion"].to_numpy() > 0) * tel
    llam = contestan * llam + (1 - contestan) * sms
    ya = (rec["recordatorio"].to_numpy() == 1) if descontar else np.zeros(len(rec), bool)
    base = np.where(ya, sms, 0.0)                                   # lo que ya actuaba en la cita
    adicional = lambda total: np.clip((total - base) / (1 - base), 0, 1)
    sistema = np.where(np.isin(canal, ["whatsapp", "sms"]), sms, np.where(canal == "llamada", llam, 0.0))
    return adicional(sistema), adicional(sms)


def reduccion(rec, info, cfg):
    y = rec["falto"].to_numpy()
    n, faltas = len(y), int(y.sum())
    rng = np.random.default_rng(5)
    muestras = [rng.integers(0, n, n) for _ in range(B)]

    def medir(nombre, supuesto, **kw):
        es, em = efectos(rec, info, cfg, **kw)
        fila = {"escenario": nombre, "supuesto": supuesto}
        for clave, e in (("sistema", es), ("sms_todos", em)):
            evit = y * e
            boot = [evit[i].sum() / y[i].sum() for i in muestras]
            fila[clave] = {"evitadas": r(evit.sum(), 0), "reduccion": r(evit.sum() / faltas), "ic95": ic(boot),
                           "tasa": r((faltas - evit.sum()) / n)}
        dif = [(y[i] * (es[i] - em[i])).sum() / y[i].sum() for i in muestras]
        fila["ventaja_sobre_sms"] = {"puntos": r((y * (es - em)).sum() / faltas), "ic95": ic(dif)}
        return fila

    escenarios = [
        medir("Referencia", "SMS medido en los datos; llamada 39 % (literatura); todas las llamadas atendidas"),
        medir("Prudente", "Se atiende el 70 % de las llamadas y se descuenta el SMS que ya recibieron algunas citas",
              contestan=0.7, descontar=True),
        medir("Conservador", "Además, la llamada reduce solo 20 % y el SMS rinde la mitad de lo medido",
              contestan=0.7, descontar=True, llamada=0.20, factor_sms=0.5),
        medir("Optimista", "Llamada 50 % y todas atendidas", llamada=0.50),
    ]
    rejilla = []
    for factor in (0.0, 0.5, 1.0):
        for llamada in (0.0, 0.10, 0.20, 0.30, 0.39, 0.50):
            es, _ = efectos(rec, info, cfg, llamada=llamada, factor_sms=factor, contestan=0.7, descontar=True)
            rejilla.append({"factor_sms": factor, "efecto_llamada": llamada, "reduccion": r((y * es).sum() / faltas)})
    return {"citas": n, "inasistencias": faltas, "tasa_observada": r(y.mean()), "escenarios": escenarios,
            "sensibilidad": rejilla, "contestan_en_sensibilidad": 0.7}


# ------------------------------------------------------------------ principal
def calcular(log=print):
    cfg = cargar_config("config/kaggle_brasil.yaml")
    sistema = SistemaRiesgo.cargar(RAIZ / "modelos" / "sistema.joblib")
    info, e, variables = sistema.info, cfg["entrenamiento"], sistema.variables
    df, limpieza = cargar(cfg)
    df = agregar_historial(df)
    ent, val, pru = particion_temporal(df, e["proporcion_validacion"], e["proporcion_prueba"])
    e80 = pd.concat([ent, val])

    log("1-2. Comparación de algoritmos y calibración")
    probs, modelos, diferencias, roc, pr = comparar_modelos(sistema, e80, pru, variables, e)
    p, y = probs[GB], pru["falto"].to_numpy()
    curva, capacidades = ganancia(pru, p)
    salida = {
        "datos": {"nombre": info["datos"], "citas": int(len(df)), "pacientes": int(df["id_paciente"].nunique()),
                  "zonas": int(df["zona"].nunique()), "inasistencia": r(df["falto"].mean()), "limpieza": limpieza,
                  "entrenamiento": int(len(ent)), "validacion": int(len(val)), "prueba": int(len(pru)),
                  "inasistencia_prueba": r(y.mean()), "inicio": str(df["fecha_cita"].min().date()),
                  "fin": str(df["fecha_cita"].max().date()), "inicio_prueba": str(pru["fecha_cita"].min().date())},
        "modelo": {"algoritmo": sistema.nombre_modelo, "variables": [NOMBRES_LEGIBLES[v] for v in variables],
                   "importancia": [{"nombre": NOMBRES_LEGIBLES[k], "valor": v} for k, v in info["importancia"].items()]},
        "comparacion": modelos, "diferencias": diferencias, "roc": roc, "precision_recall": pr,
        "calibracion": calibracion(sistema, pru, p),
        "confusion": confusion(y, p, sistema.cortes["alto"]),
        "ganancia": curva, "capacidades": capacidades,
    }
    log("3. Validación temporal")
    salida["validacion_temporal"] = validacion_temporal(df, variables, e)
    log("4. Zonas no vistas")
    salida["zonas_no_vistas"] = zonas_no_vistas(e80, pru, p, variables, e)
    log("5. Variables, curva de aprendizaje y equidad")
    salida["ablacion"] = ablacion(e80, pru, variables, e)
    salida["curva_aprendizaje"] = curva_aprendizaje(e80, pru, variables, e)
    salida["equidad"] = equidad(pru, p, sistema.cortes["alto"])
    log("6. Escenarios de reducción")
    rec = simular_canales(pru, cfg)
    rec = recomendar(rec, p, sistema.nivel(p), cfg, info)
    salida["reduccion"] = reduccion(rec, info, cfg)
    log("7. Evidencia observada del recordatorio")
    salida["evidencia"] = evidencia.calcular(df, variables, e)
    return salida


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--figuras", help="carpeta donde dibujar las figuras del informe")
    ap.add_argument("--solo-figuras", action="store_true", help="dibuja a partir del JSON ya calculado")
    args = ap.parse_args()
    if not args.solo_figuras:
        salida = calcular()
        SALIDA.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("Guardado:", SALIDA)
    if args.figuras:
        from . import figuras_ml
        figuras_ml.dibujar(json.loads(SALIDA.read_text(encoding="utf-8")), args.figuras)


if __name__ == "__main__":
    main()
