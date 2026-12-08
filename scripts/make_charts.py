#!/usr/bin/env python3
"""Render README charts (PNG, 1200x600) into charts/ from data/processed and model/out.

Colours match the interactive site (light theme). A chart whose input is missing is skipped.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

warnings.filterwarnings("ignore", category=UserWarning)
ROOT = Path(__file__).resolve().parent.parent
P, M, OUT = ROOT / "data/processed", ROOT / "model/out", ROOT / "charts"
OUT.mkdir(exist_ok=True)
TZ = "Europe/Berlin"

# Site colours (light theme).
C_BIO, C_LIG, C_COAL, C_GAS = "#1f9e7a", "#9a5b22", "#5a5fc0", "#e8731c"
C_WOFF, C_WON, C_SOL, C_IMP = "#1c5fa8", "#58a9e6", "#e0a800", "#c0569a"
LOAD = "#0e1113"
RED, DARK, LIGHT = "#e8251a", "#4b555d", "#c4ccd2"
NEUTRAL = "#aab3ba"
GREY_TXT = "#6b747b"

plt.rcParams.update({
    "figure.figsize": (12, 6), "figure.dpi": 100, "savefig.dpi": 100, "figure.facecolor": "white",
    "font.size": 11, "axes.labelsize": 11, "xtick.labelsize": 10.5, "ytick.labelsize": 10.5,
    "axes.titlesize": 15.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.titlepad": 12, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": "#e8ebed", "grid.linewidth": 0.8, "axes.edgecolor": "#8a949b",
    "legend.frameon": False, "legend.fontsize": 10.5, "axes.axisbelow": True,
})


def fig_ax(left=0.07, right=0.97, bottom=0.14, top=0.80):
    fig = plt.figure()
    ax = fig.add_axes([left, bottom, right - left, top - bottom])
    return fig, ax


def title(fig, text, sub=None):
    fig.text(0.07, 0.955, text, fontsize=15.5, fontweight="bold", ha="left", va="top")
    if sub:
        fig.text(0.07, 0.905, sub, fontsize=11, color=GREY_TXT, ha="left", va="top")


def save(fig, name, note):
    fig.text(0.015, 0.02, note, fontsize=9, color=GREY_TXT, ha="left", va="bottom")
    fig.savefig(OUT / name)  # fixed canvas, no bbox trimming: exactly 1200x600
    plt.close(fig)
    print("wrote", OUT / name)


def need(*paths):
    miss = [str(p.relative_to(ROOT)) for p in paths if not p.exists()]
    if miss:
        raise FileNotFoundError(", ".join(miss))


def ts(series):
    return pd.to_datetime(series, utc=True).dt.tz_convert(TZ)


# 1. power mix -----------------------------------------------------------------------------------
def chart_power():
    need(P / "ec_power_15min.csv")
    d = pd.read_csv(P / "ec_power_15min.csv")
    d["t"] = ts(d.timestamp)
    d = d.set_index("t").drop(columns="timestamp")
    d = d[d.index >= d.index.max() - pd.Timedelta(days=14)]
    h = d.resample("h").mean()
    other = ["biomass_mw", "waste_mw", "geothermal_mw", "hydro_run_of_river_mw", "hydro_water_reservoir_mw",
             "hydro_pumped_storage_mw", "others_mw"]
    g = pd.DataFrame({
        "Biomass, hydro, other": h[other].clip(lower=0).sum(axis=1),
        "Lignite": h.fossil_brown_coal_lignite_mw,
        "Hard coal (+oil)": h.fossil_hard_coal_mw + h.fossil_oil_mw + h.fossil_coal_derived_gas_mw,
        "Natural gas": h.fossil_gas_mw,
        "Wind offshore": h.wind_offshore_mw,
        "Wind onshore": h.wind_onshore_mw,
        "Solar": h.solar_mw,
    }).clip(lower=0).fillna(0) / 1000
    imp = h.cross_border_electricity_trading_mw.fillna(0) / 1000
    cols = [C_BIO, C_LIG, C_COAL, C_GAS, C_WOFF, C_WON, C_SOL]
    x = h.index

    fig, ax = fig_ax(bottom=0.20, top=0.77)
    # positive stack: sources, then net imports on top; exports (negative) go below zero
    pos = np.vstack([g.T.values, imp.clip(lower=0).values])
    labels = list(g.columns) + ["Net imports"]
    ax.stackplot(x, pos, colors=cols + [C_IMP], edgecolor="white", linewidth=0.5)
    ax.fill_between(x, 0, imp.clip(upper=0).values, color=C_IMP, edgecolor="white", linewidth=0.5)
    ax.plot(x, h.load_mw / 1000, color=LOAD, lw=1.8)
    ax.axhline(0, color="#8a949b", lw=0.8)
    ax.set_ylabel("GW (hourly mean)")
    lo = min(imp.min(), 0)
    ax.set_ylim(lo * 1.15 - 0.5 if lo < 0 else 0, None)
    ax.set_xlim(x.min(), x.max())
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=2, tz=TZ))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b", tz=TZ))

    # marker bar: hours with wind + solar below 10 GW
    low = ((h.wind_onshore_mw + h.wind_offshore_mw + h.solar_mw) < 10000).astype(float).values
    bx = fig.add_axes([0.07, 0.785, 0.90, 0.028], sharex=ax)
    bx.fill_between(x, 0, low, step="post", color=LOAD, lw=0)
    bx.set_ylim(0, 1); bx.axis("off")

    fig.text(0.07, 0.955, "German power generation by source and load", fontsize=15.5, fontweight="bold", va="top")
    fig.text(0.07, 0.905, f"Hourly means, {x.min():%d %b} to {x.max():%d %b %Y}, GW", fontsize=11, color=GREY_TXT, va="top")
    handles = [Patch(facecolor=c, edgecolor="white", label=l) for c, l in zip(cols + [C_IMP], labels)]
    handles += [Line2D([], [], color=LOAD, lw=1.8, label="Load"),
                Patch(facecolor=LOAD, label="Bar on top: wind + solar below 10 GW")]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.06, 0.045), ncol=5, fontsize=10.5,
               columnspacing=1.4, handletextpad=0.5)
    save(fig, "power_mix.png", "Source: Energy-Charts, Fraunhofer ISE (CC BY 4.0). Net imports negative = exports.")


# 2. gas storage ---------------------------------------------------------------------------------
def chart_storage():
    need(P / "gas_storage_history_by_winter.csv", M / "gas_fan.csv")
    h = pd.read_csv(P / "gas_storage_history_by_winter.csv")
    fan = pd.read_csv(M / "gas_fan.csv", parse_dates=["date"])
    fan = fan[(fan.set == "full_detrended") & (fan.supply_case == "zentral")].sort_values("date")
    ref = pd.Timestamp("2026-10-01")  # all winters drawn on the 2026/27 calendar
    dates = ref + pd.to_timedelta(h.day_index_from_oct1, unit="D")
    end = pd.Timestamp("2027-04-30")
    fig, ax = fig_ax(right=0.93, top=0.80)
    wcols = [c for c in h.columns if c.endswith("_fill_pct")]
    earlier = [c for c in wcols if c not in ("winter_2025_26_fill_pct", "winter_2026_27_fill_pct")]
    for c in earlier:
        ax.plot(dates, h[c], color=LIGHT, lw=1.0, zorder=1)
    ax.plot(dates, h["winter_2025_26_fill_pct"], color=DARK, lw=2.0, zorder=3)
    ax.fill_between(fan.date, fan.p5, fan.p95, color=RED, alpha=0.12, lw=0, zorder=2)
    ax.fill_between(fan.date, fan.p25, fan.p75, color=RED, alpha=0.24, lw=0, zorder=2)
    ax.plot(fan.date, fan.p50, color=RED, lw=1.6, ls="--", zorder=4)
    cur = h["winter_2026_27_fill_pct"]
    ax.plot(dates, cur, color=RED, lw=3.0, zorder=5)
    last = cur.last_valid_index()
    ax.annotate(f"{cur[last]:.0f} %", (dates[last], cur[last]), xytext=(-6, -16), textcoords="offset points",
                color=RED, fontweight="bold", fontsize=11, ha="right")
    ax.axhline(10, color="#333333", lw=0.9, ls=":", zorder=1)
    ax.text(ref + pd.Timedelta(days=3), 11.5, "10 % fill", fontsize=10, color="#333333")
    t = pd.Timestamp("2027-02-01")
    ax.plot([t - pd.Timedelta(days=5), t + pd.Timedelta(days=5)], [30, 30], color="#111111", lw=2.6, zorder=6, solid_capstyle="butt")
    ax.annotate("1 Feb target: 30 %", (t, 31), xytext=(0, 14), textcoords="offset points", ha="center", va="bottom",
                fontsize=10, color="#111111", fontweight="bold", zorder=7,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.9),
                arrowprops=dict(arrowstyle="-", color="#111111", lw=0.8))
    ax.set_xlim(ref, end); ax.set_ylim(0, 100)
    ax.xaxis.set_major_locator(mdates.MonthLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_ylabel("Storage fill level (%)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}"))
    title(fig, "German gas storage: this winter against past winters",
          "Fill level in %, Oct 2026 to 30 Apr 2027; red band: central scenario (25-75 % and 5-95 % range)")
    first = earlier[0].split("_")[1] + "/" + earlier[0].split("_")[2]
    handles = [Line2D([], [], color=RED, lw=3, label="Winter 2026/27 (actual)"),
               Line2D([], [], color=RED, lw=1.6, ls="--", label="Central scenario median"),
               Patch(facecolor=RED, alpha=0.24, label="25-75 % range"),
               Patch(facecolor=RED, alpha=0.12, label="5-95 % range"),
               Line2D([], [], color=DARK, lw=2, label="Winter 2025/26"),
               Line2D([], [], color=LIGHT, lw=1.2, label=f"Earlier winters ({first} onward)")]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.06, 0.045), ncol=3, fontsize=10.5, columnspacing=1.6)
    fig.subplots_adjust()
    ax.set_position([0.07, 0.22, 0.89, 0.58])
    save(fig, "gas_storage.png", "Source: GIE AGSI+; own model")


# 3. scenario outcomes ---------------------------------------------------------------------------
def chart_scenarios():
    need(M / "gas_replay_summary.csv")
    r = pd.read_csv(M / "gas_replay_summary.csv")
    r = r[r.variant == "detrended"]
    order = ["optimistisch", "demand_response", "zentral", "norway_outage", "lng_squeeze", "pessimistisch"]
    labels = {"optimistisch": "Optimistic", "demand_response": "Demand\nresponse", "zentral": "Central",
              "norway_outage": "Norway\noutage", "lng_squeeze": "LNG squeeze", "pessimistisch": "Pessimistic"}
    k, n = [], 0
    cnt = None
    try:
        cnt = json.load(open(M / "gas_summary.json")).get("counts")
    except Exception:
        pass
    for c in order:
        if cnt and c in cnt and "full_detrended" in cnt[c]:
            k.append(int(cnt[c]["full_detrended"]["n_unmet_1twh"])); n = int(cnt[c]["full_detrended"]["n_winters"])
        else:
            s = r[r.supply_case == c]
            k.append(int((s.unmet_twh > 1).sum())); n = int(s.winter.nunique())
    wn = r.winter.astype(str)
    first, last = wn.min(), wn.max()
    fig, ax = fig_ax(bottom=0.20, top=0.80)
    bars = ax.bar(range(len(order)), k, color=[RED if c == "zentral" else NEUTRAL for c in order], width=0.6, zorder=3)
    ax.set_xticks(range(len(order))); ax.set_xticklabels([labels[c] for c in order], fontsize=11)
    for b, v in zip(bars, k):
        ax.text(b.get_x() + b.get_width() / 2, v + max(k) * 0.02 + 0.2, f"{v} of {n}", ha="center", va="bottom",
                fontweight="bold", fontsize=12)
    ax.set_ylim(0, max(k) * 1.18 + 1)
    ax.set_ylabel(f"Past winters with a supply gap (of {n})")
    ax.grid(axis="x", visible=False)
    ax.tick_params(axis="x", length=0)
    title(fig, "In how many past winters would gas have run short this winter?",
          "Number of replayed winters with a supply gap, by supply scenario")
    fig.text(0.07, 0.085, f"Gap = more than 1 TWh of demand unmet before 30 April, before any market response; weather of {n} past "
             f"winters ({first} to {last}) shifted to today's climate.", fontsize=9.5, color="#444444", va="top")
    save(fig, "scenario_outcomes.png", "Source: own gas model (model/gas_model.py)")


# 4. day-ahead price -----------------------------------------------------------------------------
def chart_price():
    need(P / "ec_price_dayahead.csv")
    d = pd.read_csv(P / "ec_price_dayahead.csv")
    d["t"] = ts(d.timestamp)
    s = d.set_index("t").price_dayahead_eur_mwh
    s = s[s.index >= s.index.max().normalize() - pd.Timedelta(days=30)]
    hourly, daily = s.resample("h").mean(), s.resample("D").mean()
    ndays = len(daily)
    fig, ax = fig_ax(top=0.80)
    ax.plot(hourly.index, hourly, color=C_WOFF, lw=1.0, label="Hourly price")
    xd = daily.index + pd.Timedelta(hours=12)
    ax.plot(xd, daily, color=LOAD, lw=1.8, marker="o", ms=3.5, label="Daily mean")
    ax.set_ylabel("EUR/MWh")
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=4, tz=TZ))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b", tz=TZ))
    pk = hourly.idxmax()
    ax.annotate(f"max {hourly.max():.0f}", (pk, hourly.max()), xytext=(-8, -2), textcoords="offset points",
                ha="right", va="top", fontsize=10, color=C_WOFF, fontweight="bold")
    ax.set_ylim(min(0, hourly.min() * 1.1), hourly.max() * 1.12)
    title(fig, f"Day-ahead electricity price, Germany/Luxembourg, last {ndays} days",
          f"{hourly.index.min():%d %b} to {hourly.index.max():%d %b %Y}; last day is the published day-ahead auction")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    save(fig, "power_price.png", "Source: Energy-Charts, Fraunhofer ISE / EPEX Spot (CC BY 4.0)")


# 5. LNG send-out ---------------------------------------------------------------------------------
def chart_lng():
    need(P / "alsi_de_facility_daily.csv")
    a = pd.read_csv(P / "alsi_de_facility_daily.csv", parse_dates=["date"])
    terms = [("Wilhelmshaven LNG Terminal 1", "Wilhelmshaven 1", C_WOFF), ("Wilhelmshaven LNG Terminal 2", "Wilhelmshaven 2", C_WON),
             ("Brunsbuettel", "Brunsbüttel", C_SOL), ("Stade", "Stade", C_IMP), ("Mukran", "Mukran", C_COAL)]
    send, cap, names, cols = {}, {}, [], []
    for key, nm, col in terms:
        s = a[a.facility.str.contains(key, regex=False)].groupby("date")[["sendout_gwh_d", "dtrs_gwh_d"]].sum(min_count=1)
        if s.empty:
            continue
        send[nm], cap[nm] = s.sendout_gwh_d, s.dtrs_gwh_d
        names.append(nm); cols.append(col)
    lub = a[a.facility.str.contains("Lubmin")]
    if lub[lub.date >= a.date.max() - pd.Timedelta(days=190)].sendout_gwh_d.fillna(0).sum() > 0:  # skip Lubmin when idle in the window
        s = lub.groupby("date")[["sendout_gwh_d", "dtrs_gwh_d"]].sum(min_count=1)
        send["Lubmin"], cap["Lubmin"] = s.sendout_gwh_d, s.dtrs_gwh_d; names.append("Lubmin"); cols.append("#9a5b22")
    S = pd.DataFrame(send)
    S = S[S.index <= S[names].dropna(how="all").index.max()]
    S = S.iloc[-(180 + 6):]
    roll = S.fillna(0).rolling(7, min_periods=4).mean().iloc[-180:]
    capt = pd.DataFrame(cap).reindex(roll.index).sum(axis=1, min_count=1)
    fig, ax = fig_ax(bottom=0.20, top=0.80)
    ax.stackplot(roll.index, roll[names].T.values, colors=cols, edgecolor="white", linewidth=0.4)
    ax.step(roll.index, capt, where="post", color="#555555", lw=1.8, ls="--", zorder=5)
    ax.set_ylim(0, max(capt.max(), roll.sum(axis=1).max()) * 1.12); ax.set_xlim(roll.index.min(), roll.index.max())
    ax.set_ylabel("GWh per day (7-day mean)")
    ax.xaxis.set_major_locator(mdates.MonthLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    title(fig, "German LNG terminals: send-out by terminal, last 180 days",
          f"7-day mean send-out into the grid, {roll.index.min():%d %b %Y} to {roll.index.max():%d %b %Y}")
    handles = [Patch(facecolor=c, edgecolor="white", label=n) for n, c in zip(names, cols)]
    handles.append(Line2D([], [], color="#555555", lw=1.8, ls="--", label="Declared capacity (all terminals)"))
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.06, 0.045), ncol=6, fontsize=10.5, columnspacing=1.2)
    save(fig, "lng_sendout.png", "Source: GIE ALSI")


if __name__ == "__main__":
    for fn in (chart_storage, chart_scenarios, chart_power, chart_price, chart_lng):
        try:
            fn()
        except FileNotFoundError as e:
            print(f"SKIPPED {fn.__name__}: missing input {e}")
        except Exception as e:  # one broken chart must not block the others
            print(f"WARNING: {fn.__name__} failed: {e!r}")
