"""Qué dicen los datos reales sobre si contactar reduce la inasistencia, y en qué pacientes.

El dataset registra una intervención que sí ocurrió (el SMS) y su resultado. Aquí se compara, entre las citas que podían
recibirlo (3 o más días de anticipación), la inasistencia con y sin SMS:
  1. dentro de cada grupo de riesgo que el modelo asigna SIN haber visto el periodo (predicciones fuera de tiempo),
     con dos ajustes: ponderación por puntaje de propensión y comparación entre citas con los mismos días de anticipación;
  2. comprobando si los grupos comparados se parecen tras el ajuste (diferencias estandarizadas);
  3. con una prueba de falsificación: el SMS no debería "explicar" las inasistencias anteriores a él;
  4. con el valor E: cuán fuerte tendría que ser un factor no medido para anular el efecto (VanderWeele y Ding, 2017).
Sigue siendo evidencia observacional: no sustituye a un ensayo en el establecimiento.
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import SplineTransformer, StandardScaler

from noshow.modelo import candidatos
from noshow.variables import CodificadorZona, matriz

CONTINUAS = ["dias_anticipacion", "edad", "faltas_previas", "tasa_zona"]
BINARIAS = ["dia_semana", "subsidio", "hipertension", "diabetes"]
NOMBRES = {"dias_anticipacion": "Días de anticipación", "edad": "Edad", "faltas_previas": "Inasistencias previas",
           "tasa_zona": "Tasa de la zona", "dia_semana": "Día de la semana", "subsidio": "Seguro subsidiado",
           "hipertension": "Hipertensión", "diabetes": "Diabetes"}


def r(v, n=4):
    return round(float(v), n)


def fuera_de_tiempo(df, variables, e, pliegues=5):
    """Puntaje de cada cita calculado por un modelo entrenado solo con citas anteriores."""
    fechas = np.sort(df["fecha_cita"].unique())
    acum = (df.groupby("fecha_cita").size().reindex(fechas).cumsum() / len(df)).to_numpy()
    cortes = [int(np.searchsorted(acum, f)) for f in np.linspace(0.40, 1.0, pliegues + 1)]
    cortes[-1] = len(fechas)
    partes = []
    for a, b in zip(cortes[:-1], cortes[1:]):
        ent = df[df["fecha_cita"] < fechas[a]]
        pru = df[df["fecha_cita"].isin(fechas[a:b])]
        cod = CodificadorZona(e["suavizado_zona"]).ajustar(ent["zona"], ent["falto"])
        m = candidatos(e["semilla"])["Gradient Boosting"].fit(matriz(ent, cod, variables), ent["falto"])
        q = pru.assign(puntaje=m.predict_proba(matriz(pru, cod, variables))[:, 1], tasa_zona=cod.transformar(pru["zona"]),
                       pliegue=len(partes))
        partes.append(q)
    return pd.concat(partes)


def propension(d, continuas, binarias):
    pre = ColumnTransformer([("s", SplineTransformer(n_knots=5), continuas), ("b", StandardScaler(), binarias)])
    m = make_pipeline(pre, LogisticRegression(max_iter=3000)).fit(d[continuas + binarias], d["recordatorio"])
    return np.clip(m.predict_proba(d[continuas + binarias])[:, 1], 0.02, 0.98)


def tasas_ipw(y, t, e, i):
    """(inasistencia sin SMS, con SMS) ponderadas por el inverso de la propensión, en la muestra `i`."""
    y, t, e = y[i], t[i], e[i]
    w1, w0 = t / e, (1 - t) / (1 - e)
    return (w0 * y).sum() / w0.sum(), (w1 * y).sum() / w1.sum()


def por_dias(y, t, dias, i):
    """Diferencia (sin − con) promediando la diferencia de cada día exacto de anticipación (pesos de Mantel-Haenszel)."""
    y, t, dias = y[i], t[i], dias[i]
    k = int(dias.max()) + 1
    n1, n0 = np.bincount(dias, t, k), np.bincount(dias, 1 - t, k)
    y1, y0 = np.bincount(dias, t * y, k), np.bincount(dias, (1 - t) * y, k)
    ok = (n1 > 0) & (n0 > 0)
    w = n1[ok] * n0[ok] / (n1[ok] + n0[ok])
    return (w * (y0[ok] / n0[ok] - y1[ok] / n1[ok])).sum() / w.sum()


def comparar(g, y, e, B, rng, diferencias=None):
    t, dias = g["recordatorio"].to_numpy(float), g["dias_anticipacion"].to_numpy(int)
    todo = np.arange(len(g))
    sin, con = tasas_ipw(y, t, e, todo)
    muestras = [rng.integers(0, len(g), len(g)) for _ in range(B)]
    boot = np.array([tasas_ipw(y, t, e, i) for i in muestras])
    dif, rel = boot[:, 0] - boot[:, 1], 1 - boot[:, 1] / boot[:, 0]
    pd_boot = [por_dias(y, t, dias, i) for i in muestras]
    ic = lambda v: [r(x) for x in np.percentile(v, [2.5, 97.5])]
    if diferencias is not None:
        diferencias.append(dif)
    return {"citas": int(len(g)), "con_sms": int(t.sum()), "sin_sms": int((1 - t).sum()), "tasa_sin": r(sin), "tasa_con": r(con),
            "diferencia": r(sin - con), "diferencia_ic95": ic(dif), "reduccion_relativa": r(1 - con / sin),
            "reduccion_relativa_ic95": ic(rel), "diferencia_por_dias": r(por_dias(y, t, dias, todo)),
            "diferencia_por_dias_ic95": ic(pd_boot)}


def balance(d, e):
    t = d["recordatorio"].to_numpy(float)
    w1, w0 = t / e, (1 - t) / (1 - e)
    filas = []
    for v in CONTINUAS + BINARIAS:
        x = d[v].to_numpy(float)
        s = np.sqrt((x[t == 1].var() + x[t == 0].var()) / 2)
        filas.append({"variable": NOMBRES[v], "antes": r(abs(x[t == 1].mean() - x[t == 0].mean()) / s),
                      "despues": r(abs((w1 * x).sum() / w1.sum() - (w0 * x).sum() / w0.sum()) / s)})
    return filas


def valor_e(rr):
    """Para una razón de riesgos protectora se usa su inversa."""
    x = 1 / rr if rr < 1 else rr
    return r(x + np.sqrt(x * (x - 1)), 2)


def calcular(df, variables, e, B=1000):
    rng = np.random.default_rng(21)
    q = fuera_de_tiempo(df, variables, e)
    q = q[q["dias_anticipacion"] >= 3].reset_index(drop=True)
    # grupos de riesgo por tercios dentro de cada periodo
    orden = q.groupby("pliegue")["puntaje"].rank(pct=True, method="first")
    q["grupo"] = np.where(orden > 2 / 3, "Alto", np.where(orden > 1 / 3, "Medio", "Bajo"))
    grupos, boot = [], []
    for nombre in ("Alto", "Medio", "Bajo", "Todas"):
        g = q if nombre == "Todas" else q[q["grupo"] == nombre]
        g = g.reset_index(drop=True)
        ps = propension(g, CONTINUAS, BINARIAS)
        fila = {"grupo": nombre, **comparar(g, g["falto"].to_numpy(float), ps, B, rng, boot)}
        fila["contactos_por_asistencia"] = r(1 / fila["diferencia"], 1) if fila["diferencia"] > 0 else None
        grupos.append(fila)
    entre = boot[0] - boot[2]                          # alto − bajo: ¿rinde más el contacto donde el modelo ve más riesgo?
    ps = propension(q, CONTINUAS, BINARIAS)
    # falsificación: haber faltado ANTES no puede ser efecto del SMS de esta cita
    previas = [v for v in CONTINUAS if v != "faltas_previas"]
    falso = comparar(q, (q["faltas_previas"] > 0).to_numpy(float), propension(q, previas, BINARIAS), B, rng)
    total = grupos[-1]
    rr = total["tasa_con"] / total["tasa_sin"]
    cercano = 1 - total["reduccion_relativa_ic95"][0]          # límite del intervalo más próximo a "sin efecto"
    return {"citas": int(len(q)), "desde": str(q["fecha_cita"].min().date()), "grupos": grupos, "balance": balance(q, ps),
            "falsificacion": {k: falso[k] for k in ("tasa_sin", "tasa_con", "diferencia", "diferencia_ic95")},
            "alto_menos_bajo": {"diferencia": r(grupos[0]["diferencia"] - grupos[2]["diferencia"]),
                                "ic95": [r(x) for x in np.percentile(entre, [2.5, 97.5])]},
            "valor_e": {"estimacion": valor_e(rr), "limite": valor_e(cercano)}}
