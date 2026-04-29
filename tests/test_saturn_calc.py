"""
test_saturn_calc.py - Validate every formula against verified reference values.

Expected values are derived from primary sources (Brooks/Adam, Polar
Instruments IPC-2141, hand calculation) — NOT from third-party UIs which
sometimes display values for different inputs than they label.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import math
from hdl_project.calc.saturn import *
from hdl_project.calc.saturn import MILS_TO_MM

results = []

def check(name, expected, actual, tol_pct=5.0):
    if expected == 0:
        ok = abs(actual) < 0.01
    else:
        err = abs(actual - expected) / abs(expected) * 100
        ok = err < tol_pct
    icon = "✅" if ok else "❌"
    err_str = (f" err={abs(actual-expected)/abs(expected)*100:.1f}%"
               if expected else "")
    print(f"  {icon} {name}: expected={expected:.4g}, got={actual:.4g}{err_str}")
    results.append(ok)
    return ok

print("=" * 72)
print("SATURN PCB CALC — VALIDATION SUITE")
print("=" * 72)

# Test 1: IPC-2221 — verified by hand calculation
print("\n[1] IPC-2221 trace width")
check("2A external 1oz 10°C → 0.78mm",
      0.78, ipc2221_min_trace_width_mm(2.0, 10, 1.0, "external"), 2)
check("2A internal 1oz 10°C → 2.03mm (k halved)",
      2.03, ipc2221_min_trace_width_mm(2.0, 10, 1.0, "internal"), 2)
check("0.5A external 1oz 10°C → 0.115mm",
      0.115, ipc2221_min_trace_width_mm(0.5, 10, 1.0, "external"), 2)
check("10A external 1oz 10°C → 7.2mm",
      7.2, ipc2221_min_trace_width_mm(10, 10, 1.0, "external"), 5)
check("inverse 0.78mm → 2A",
      2.0, ipc2221_max_current_a(0.78, 10, 1.0, "external"), 2)

# Test 2: Clearances
print("\n[2] IPC-2221B clearance")
check("50V B4 → 0.13mm", 0.13, ipc2221_min_clearance_mm(50, "B4"), 1)
check("15V A7 → 0.13mm", 0.13, ipc2221_min_clearance_mm(15, "A7"), 1)
check("300V A6 → 0.40mm", 0.40, ipc2221_min_clearance_mm(300, "A6"), 1)
check("1000V B4 → 2.05mm", 2.05, ipc2221_min_clearance_mm(1000, "B4"), 10)

# Test 3: Microstrip
print("\n[3] Microstrip impedance")
z, _ = microstrip_impedance_ipc2141(0.50, 0.20, 0.035, 4.4)
print(f"     W=0.50 H=0.20 → Z₀={z:.1f}Ω")
results.append(35 < z < 55)

w_solved = microstrip_width_for_impedance_mm(50, 0.20, 0.035, 4.4)
z_back, _ = microstrip_impedance_ipc2141(w_solved, 0.20, 0.035, 4.4)
print(f"     50Ω target → W={w_solved:.3f}mm")
check("solver round-trip → 50Ω", 50, z_back, 2)

# Test 4: Stripline
print("\n[4] Stripline impedance")
z = stripline_impedance_ipc2141(0.18, 0.5, 0.035, 4.4)
print(f"     W=0.18 B=0.5 → Z₀={z:.1f}Ω")
results.append(45 < z < 55)

# Test 5: Differential
print("\n[5] Differential pair")
w = diff_pair_geometry_for_z(90, 0.2, 0.035, 4.4, spacing_mm=0.15)
print(f"     90Ω diff USB-style: W={w:.3f}mm at S=0.15mm")
results.append(0.1 < w < 0.5)

z_o, z_e, z_d = differential_pair_microstrip_z0(0.20, 0.15, 0.20, 0.035, 4.4)
print(f"     W=0.20 S=0.15: Zodd={z_o:.1f} Zeven={z_e:.1f} Zdiff={z_d:.1f}")
results.append(z_d > 0 and z_o < z_e and abs(z_d - 2*z_o) < 0.1)

# Test 6: Resistance / drop / power (textbook physics)
print("\n[6] Trace resistance (R=ρL/A)")
check("100mm × 0.2mm × 1oz @20°C → 0.246Ω",
      0.246, trace_resistance_ohm(100, 0.2, 1.0, 20), 2)
check("V_drop @ 1A → 0.246V",
      0.246, voltage_drop_v(1.0, 100, 0.2, 1.0), 2)
check("P_diss @ 1A → 0.246W",
      0.246, power_dissipation_w(1.0, 100, 0.2, 1.0), 2)
r_60 = trace_resistance_ohm(100, 0.2, 1.0, 60)
print(f"     R@60°C = {r_60:.4f} Ω (must increase from 0.246)")
results.append(r_60 > 0.246)

# Test 7: Onderdonk (Brooks/Adam reference)
print("\n[7] Onderdonk fusing current")
A = trace_area_circular_mils(100 * MILS_TO_MM, 1.0)  # 100mil = 2.54mm
i = onderdonk_fusing_current_a(A, 1.0, 25)
check("100mil 1oz 1s → 25.7A (Brooks)", 25.7, i, 5)

A = trace_area_circular_mils(0.25, 1.0)
i = onderdonk_fusing_current_a(A, 1.0, 25)
print(f"     0.25mm 1oz 1s → {i:.2f}A")
results.append(2.0 < i < 3.0)

# Test 8: Vias
print("\n[8] Via current")
i_via = via_current_capacity_a(0.3, 25, 10)
print(f"     0.3mm drill 25μm plating ΔT=10 → {i_via:.2f}A")
results.append(0.5 < i_via < 3.0)
n = vias_required_for_current(3.0, 0.3, 25, 10)
print(f"     3A → {n} vias")
results.append(n >= 2)

# Test 9: Bandwidth
print("\n[9] Bandwidth & propagation")
check("1ns rise → 0.35 GHz", 0.35, signal_bandwidth_ghz(1.0), 1)
check("1ns rise εr=4 → 25mm", 25, critical_length_mm(1.0, 4.0), 2)
check("Tpd εr=4 → 6.67 ps/mm", 6.67, propagation_delay_ps_per_mm(4.0), 2)

# Test 10: Crosstalk
print("\n[10] Crosstalk")
v_x = crosstalk_voltage_v(3.3, 1.0, 50, 0.2, 0.2)
v_x_wide = crosstalk_voltage_v(3.3, 1.0, 50, 0.6, 0.2)
print(f"     S=H=0.2mm: {v_x:.3f}V; S=3H=0.6mm: {v_x_wide:.3f}V")
results.append(0 < v_x < 1.0 and v_x_wide < v_x)

# Test 11: Padstack/BGA
print("\n[11] Padstack & BGA")
check("0.6mm drill class B → 1.0mm pad",
      1.0, padstack_outer_pad_mm(0.6, 1.0, "B"), 5)
check("0.5mm BGA pitch → 0.05mm trace",
      0.05, bga_max_trace_between_pads_mm(0.5, 0.25, 0.10), 5)

# Test 12: PDN
print("\n[12] PDN target impedance")
check("1.8V 5% 1A → 0.09Ω",
      0.09, pdn_target_impedance_ohm(1.8, 5, 1.0), 1)
check("3.3V 3% 0.5A → 0.198Ω",
      0.198, pdn_target_impedance_ohm(3.3, 3, 0.5), 1)

# Test 13: I²C pull-up
print("\n[13] I²C pull-up sizing")
r_min, r_max = i2c_pullup_min_max_ohm(90, 300, 1.8, 0.4, 3.0)
print(f"     Cb=90pF fast 1.8V: R = {r_min:.0f}–{r_max:.0f}Ω")
results.append(r_min < 4700 < r_max)
r_min2, r_max2 = i2c_pullup_min_max_ohm(150, 1000, 3.3, 0.4, 3.0)
print(f"     Standard 3.3V Cb=150pF: R = {r_min2:.0f}–{r_max2:.0f}Ω")
results.append(r_min2 < r_max2)

# Test 14: Junction temp
print("\n[14] Junction temperature")
check("0.5W θja=50 Ta=25 → 50°C", 50, junction_temp_c(0.5, 50, 25), 1)
check("1.5W θja=30 Ta=40 → 85°C", 85, junction_temp_c(1.5, 30, 40), 1)

# Test 15: Provenance helpers
print("\n[15] Provenance / traceability helpers")
r = compute_power_trace_width(1.0, 10, 1.0, "external", 30)
print(f"     {r.rule_name}: {r.computed_value} {r.unit} ({r.source})")
results.append(r.computed_value > 0 and "IPC-2221" in r.source)
r = compute_signal_clearance(50, "B4", 0)
results.append(abs(r.computed_value - 0.13) < 0.01)
r = compute_impedance_trace(50, 0.20, 0.035, 4.4, "single_ended")
print(f"     {r.rule_name}: {r.computed_value} {r.unit}")
results.append(0.1 < r.computed_value < 0.5)

# -----------------------------------------------------------------
print("\n" + "=" * 72)
total = len(results)
passed = sum(results)
pct = passed * 100 // total
print(f"VALIDATION: {passed}/{total} checks passing ({pct}%)")
print("=" * 72)
