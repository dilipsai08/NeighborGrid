"""Physical LV network model and AC load-flow checker using pandapower."""

from __future__ import annotations

from typing import Any

import pandapower as pp
import pandapower.networks as pn

from graph.state import GridCheck


DEFAULT_V_MIN_PU = 0.95
DEFAULT_V_MAX_PU = 1.05
DEFAULT_MAX_LOADING_PERCENT = 100.0


def build_cigre_lv_network(
    households: list[dict[str, Any]],
) -> tuple[Any, dict[str, int], dict[str, int]]:
    """Build CIGRE LV network and map each household bus label to a distinct LV bus.

    Returns:
        (net, bus_map, load_idx_map) where bus_map maps household id -> pandapower bus idx,
        and load_idx_map maps household id -> pandapower load element idx.
    """
    net = pn.create_cigre_network_lv()
    # Zero out default benchmark loads so only the modeled community drives power flow.
    if len(net.load) > 0:
        net.load["p_mw"] = 0.0
        net.load["q_mvar"] = 0.0

    # Prefer residential feeder buses (excluding Bus R0/R1 near transformer) for realistic feeder drop/rise.
    residential_buses = [
        int(idx)
        for idx, row in net.bus.iterrows()
        if float(row["vn_kv"]) < 1.0
        and str(row["name"]).startswith("Bus R")
        and str(row["name"]) not in {"Bus R0", "Bus R1"}
    ]
    if len(residential_buses) < len(households):
        residential_buses = [
            int(idx)
            for idx, row in net.bus.iterrows()
            if float(row["vn_kv"]) < 1.0 and int(idx) != 1
        ]
    if len(residential_buses) < len(households):
        raise ValueError("Not enough LV buses in CIGRE network for all households")

    bus_map: dict[str, int] = {}
    load_idx_map: dict[str, int] = {}
    for pos, household in enumerate(households):
        hid = household["id"]
        bus_idx = residential_buses[pos]
        bus_map[hid] = bus_idx
        load_idx = pp.create_load(
            net,
            bus=bus_idx,
            p_mw=0.0,
            q_mvar=0.0,
            name=f"{hid}_{household['bus']}",
        )
        load_idx_map[hid] = int(load_idx)

    return net, bus_map, load_idx_map


def check_grid(
    net_load_kw: dict[str, float],
    households: list[dict[str, Any]],
    v_min_pu: float = DEFAULT_V_MIN_PU,
    v_max_pu: float = DEFAULT_V_MAX_PU,
    max_loading_percent: float = DEFAULT_MAX_LOADING_PERCENT,
    network_bundle: tuple[Any, dict[str, int], dict[str, int]] | None = None,
) -> GridCheck:
    """Run AC load flow for one 15-minute interval and return GridCheck.

    Args:
        net_load_kw: Mapping of household_id -> net load in kW (load_kw - pv_kw).
                     Positive means net import; negative means net solar export.
        households: Household definitions from scenario.yaml.
        network_bundle: Optional pre-built `(net, bus_map, load_idx_map)` to reuse across intervals.
    """
    if network_bundle is not None:
        net, bus_map, load_idx_map = network_bundle
    else:
        net, bus_map, load_idx_map = build_cigre_lv_network(households)
    bus_to_hid = {bus_idx: hid for hid, bus_idx in bus_map.items()}

    for hid, load_idx in load_idx_map.items():
        p_kw = float(net_load_kw.get(hid, 0.0))
        net.load.at[load_idx, "p_mw"] = p_kw / 1000.0
        net.load.at[load_idx, "q_mvar"] = 0.0

    try:
        pp.runpp(net, numba=False)
    except Exception as exc:
        return GridCheck(
            ok=False,
            violations=[f"AC load flow did not converge: {exc}"],
        )

    violations: list[str] = []

    for bus_idx, row in net.res_bus.iterrows():
        vm = float(row["vm_pu"])
        label = bus_to_hid.get(int(bus_idx), str(net.bus.at[bus_idx, "name"]))
        if vm < v_min_pu:
            violations.append(f"Undervoltage at {label}: {vm:.4f} pu < {v_min_pu:.2f} pu")
        elif vm > v_max_pu:
            violations.append(f"Overvoltage at {label}: {vm:.4f} pu > {v_max_pu:.2f} pu")

    line_max = 0.0
    if len(net.res_line) > 0:
        line_max = float(net.res_line["loading_percent"].max())
        for line_idx, row in net.res_line.iterrows():
            loading = float(row["loading_percent"])
            if loading > max_loading_percent:
                name = str(net.line.at[line_idx, "name"])
                violations.append(
                    f"Line overload on {name}: {loading:.1f}% > {max_loading_percent:.1f}%"
                )

    trafo_max = 0.0
    if len(net.res_trafo) > 0:
        trafo_max = float(net.res_trafo["loading_percent"].max())
        for trafo_idx, row in net.res_trafo.iterrows():
            loading = float(row["loading_percent"])
            if loading > max_loading_percent:
                name = str(net.trafo.at[trafo_idx, "name"])
                violations.append(
                    f"Transformer overload on {name}: {loading:.1f}% > {max_loading_percent:.1f}%"
                )

    max_v = round(float(net.res_bus["vm_pu"].max()), 5)
    max_load = round(max(line_max, trafo_max), 2)
    return GridCheck(
        ok=len(violations) == 0,
        violations=violations,
        max_voltage_pu=max_v,
        max_loading_percent=max_load,
    )
