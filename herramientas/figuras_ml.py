"""Figuras del informe (una columna IEEE, 300 ppp) a partir de modelos/resultados_ml.json."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

GB, RF, RL = "Gradient Boosting", "Random Forest", "Regresión logística"
ESTILO = {GB: ("#1f4e79", "-"), RF: ("#d1793b", "--"), RL: ("#6a7f8f", ":")}
ANCHO = 3.45


def _coma(v, d=3):
    return f"{v:.{d}f}".replace(".", ",")


def _guardar(fig, carpeta, nombre):
    fig.tight_layout(pad=0.4, h_pad=1.1)
    fig.savefig(Path(carpeta) / nombre, dpi=300)
    plt.close(fig)


def _ejes(ax, titulo, x, y):
    ax.set_title(titulo, loc="left")
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.grid(color="#dde3e8", linewidth=0.5)
    ax.set_axisbelow(True)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)


def _decimales(ax, x=None, y=None):
    if x is not None:
        ax.xaxis.set_major_formatter(lambda v, _: _coma(v, x))
    if y is not None:
        ax.yaxis.set_major_formatter(lambda v, _: _coma(v, y))


def modelos(d, carpeta):
    fig, (a, b) = plt.subplots(2, 1, figsize=(ANCHO, 4.9))
    for n in (GB, RF, RL):
        c, l = ESTILO[n]
        a.plot(d["roc"][n]["x"], d["roc"][n]["y"], l, color=c, lw=1.3, label=f"{n} ({_coma(d['comparacion'][n]['auc'])})")
        b.plot(d["precision_recall"][n]["x"], d["precision_recall"][n]["y"], l, color=c, lw=1.3,
               label=f"{n} ({_coma(d['comparacion'][n]['pr_auc'])})")
    a.plot([0, 1], [0, 1], color="#aab4bd", lw=0.8, label="Azar (0,500)")
    base = d["datos"]["inasistencia_prueba"]
    b.axhline(base, color="#aab4bd", lw=0.8, label=f"Azar ({_coma(base)})")
    _ejes(a, "a) Curva ROC (AUC)", "Tasa de falsos positivos", "Tasa de verdaderos positivos")
    _ejes(b, "b) Precisión–recall (PR-AUC)", "Recall", "Precisión")
    b.set_ylim(0, 0.65)
    for ax in (a, b):
        _decimales(ax, 1, 1)
    a.legend(loc="lower right", frameon=False)
    b.legend(loc="upper right", frameon=False)
    _guardar(fig, carpeta, "ml_modelos.png")


def calibracion(d, carpeta):
    fig, (a, b) = plt.subplots(2, 1, figsize=(ANCHO, 4.9))
    for clave, nombre, c, m in (("sin_calibrar", "Sin calibrar", "#d1793b", "s"), ("calibrado", "Calibrado (Platt)", "#1f4e79", "o")):
        t = d["calibracion"][clave]
        a.plot([f["predicha"] for f in t["tramos"]], [f["observada"] for f in t["tramos"]], marker=m, ms=3.5, color=c, lw=1.2,
               label=f"{nombre}: Brier {_coma(t['brier'])}")
    a.plot([0, 0.75], [0, 0.75], color="#aab4bd", lw=0.8, label="Ideal")
    _ejes(a, "a) Calibración por deciles", "Probabilidad predicha", "Inasistencia observada")
    a.legend(loc="upper left", frameon=False)
    _decimales(a, 1, 1)
    g = d["ganancia"]
    x = [f["fraccion"] * 100 for f in g]
    for clave, nombre, c, l in (("modelo", "Modelo", "#1f4e79", "-"), ("regla", "Regla de anticipación", "#d1793b", "--"),
                                ("azar", "Azar", "#aab4bd", "-")):
        b.plot(x, [f[clave] * 100 for f in g], l, color=c, lw=1.3, label=nombre)
    cap = next(c for c in d["capacidades"] if c["marcadas"] == 0.2)
    b.plot([20], [cap["capturadas"] * 100], "o", color="#1f4e79", ms=4)
    b.annotate(f"20 % de citas → {_coma(cap['capturadas'] * 100, 1)} %", (20, cap["capturadas"] * 100), (30, 22),
               arrowprops={"arrowstyle": "-", "color": "#55636f", "lw": 0.7})
    _ejes(b, "b) Ganancia acumulada (todas las citas)", "Citas marcadas (%)", "Inasistencias captadas (%)")
    b.legend(loc="lower right", frameon=False)
    _guardar(fig, carpeta, "ml_calibracion.png")


def validacion(d, carpeta):
    fig, (a, b) = plt.subplots(2, 1, figsize=(ANCHO, 4.7))
    pl = d["validacion_temporal"]["pliegues"]
    x = np.arange(len(pl))
    for n, m in ((GB, "o"), (RF, "s"), (RL, "^")):
        c, l = ESTILO[n]
        r = d["validacion_temporal"]["resumen"][n]
        a.plot(x, [f["auc"][n] for f in pl], l, marker=m, ms=3.5, color=c, lw=1.2, label=f"{n}: {_coma(r['media'])}")
    a.set_xticks(x, [f"{f['desde'][8:]}/{f['desde'][5:7]}" for f in pl])
    a.set_ylim(0.58, 0.78)
    _ejes(a, "a) Validación en ventanas temporales", "Inicio del periodo evaluado (2016)", "AUC")
    a.legend(loc="lower left", frameon=False, ncols=2)
    _decimales(a, y=2)
    c = d["curva_aprendizaje"]
    n = [f["citas"] for f in c]
    b.fill_between(n, [f["minimo"] for f in c], [f["maximo"] for f in c], color="#c9d9e8", label="Mínimo–máximo")
    b.plot(n, [f["auc"] for f in c], marker="o", ms=3.5, color="#1f4e79", lw=1.3, label="AUC medio")
    b.axhline(0.70, color="#b42318", lw=0.8, ls="--", label="Meta 0,70")
    b.set_xscale("log")
    b.set_xticks([200, 1000, 5000, 20000, 84067], ["200", "1 000", "5 000", "20 000", "84 067"])
    b.minorticks_off()
    b.set_ylim(0.45, 0.76)
    _ejes(b, "b) Curva de aprendizaje", "Citas de entrenamiento (escala logarítmica)", "AUC en prueba")
    b.legend(loc="lower right", frameon=False)
    _decimales(b, y=2)
    _guardar(fig, carpeta, "ml_validacion.png")


def variables(d, carpeta):
    fig, (a, b) = plt.subplots(2, 1, figsize=(ANCHO, 4.6))
    f = d["ablacion"]["sin_variable"]
    y = np.arange(len(f))
    corto = {"Programa social / seguro subsidiado": "Seguro subsidiado", "Tasa histórica de la zona": "Tasa de la zona"}
    a.barh(y, [x["caida"] for x in f], color="#1f4e79", height=0.65)
    for i, x in enumerate(f):
        a.text(max(x["caida"], 0) + 0.002, i, _coma(x["caida"], 4), va="center", fontsize=6.5)
    a.set_yticks(y, [corto.get(x["nombre"], x["nombre"]) for x in f])
    a.invert_yaxis()
    a.set_xlim(-0.002, 0.175)
    a.set_xticks([0, 0.05, 0.10, 0.15])
    _ejes(a, "a) Caída del AUC al quitar cada variable", "Caída del AUC (reentrenando)", "")
    _decimales(a, x=2)
    z = d["zonas_no_vistas"]
    g = z["grupos"]
    x = np.arange(len(g) + 1)
    vista = [q["auc_vista"] for q in g] + [z["auc_zonas_vistas"]]
    oculta = [q["auc_no_vista"] for q in g] + [z["auc_zonas_no_vistas"]]
    b.bar(x - 0.19, vista, 0.37, color="#1f4e79", label="Zona vista al entrenar")
    b.bar(x + 0.19, oculta, 0.37, color="#d1793b", label="Zona no vista")
    b.set_xticks(x, [f"G{q['grupo']}" for q in g] + ["Todas"])
    b.set_ylim(0.5, 0.82)
    _ejes(b, "b) Transferencia a zonas no vistas", "Grupo de zonas ocultado", "AUC en prueba")
    b.legend(loc="upper right", frameon=False, ncols=2)
    _decimales(b, y=2)
    _guardar(fig, carpeta, "ml_variables.png")


def reduccion(d, carpeta):
    fig, (a, b) = plt.subplots(2, 1, figsize=(ANCHO, 4.8))
    r = d["reduccion"]
    orden = ["Conservador", "Prudente", "Referencia", "Optimista"]
    esc = {e["escenario"]: e for e in r["escenarios"]}
    x = np.arange(len(orden))
    for despl, clave, nombre, c in ((-0.19, "sms_todos", "SMS a todos", "#9fb2c2"), (0.19, "sistema", "Sistema propuesto", "#1f4e79")):
        v = [esc[o][clave]["reduccion"] * 100 for o in orden]
        err = [[v[i] - esc[o][clave]["ic95"][0] * 100 for i, o in enumerate(orden)],
               [esc[o][clave]["ic95"][1] * 100 - v[i] for i, o in enumerate(orden)]]
        a.bar(x + despl, v, 0.37, yerr=err, capsize=2, color=c, label=nombre, error_kw={"lw": 0.8})
        for i, valor in enumerate(v):
            a.text(x[i] + despl, valor + 0.9, _coma(valor, 1), ha="center", fontsize=6.5)
    a.set_xticks(x, orden)
    a.set_ylim(0, 30)
    _ejes(a, "a) Reducción de inasistencias por escenario", "", "Reducción (%)")
    a.legend(loc="upper left", frameon=False)
    for factor, nombre, c, l, m in ((1.0, "SMS: 100 % de lo medido", "#1f4e79", "-", "o"), (0.5, "SMS: 50 %", "#d1793b", "--", "s"),
                                    (0.0, "SMS: sin efecto", "#6a7f8f", ":", "^")):
        s = [q for q in r["sensibilidad"] if q["factor_sms"] == factor]
        b.plot([q["efecto_llamada"] * 100 for q in s], [q["reduccion"] * 100 for q in s], l, marker=m, ms=3.5, color=c, lw=1.2,
               label=nombre)
    _ejes(b, "b) Sensibilidad (se atiende el 70 % de las llamadas)", "Efecto supuesto de la llamada (%)", "Reducción (%)")
    b.legend(loc="upper left", frameon=False)
    _guardar(fig, carpeta, "ml_reduccion.png")


def dibujar(datos, carpeta):
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
                         "font.size": 7.5, "axes.titlesize": 8, "axes.titleweight": "bold", "legend.fontsize": 6.5,
                         "xtick.labelsize": 7, "ytick.labelsize": 7})
    for f in (modelos, calibracion, validacion, variables, reduccion):
        f(datos, carpeta)
    print("Figuras en", carpeta)
