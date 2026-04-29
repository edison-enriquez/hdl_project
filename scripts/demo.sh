#!/usr/bin/env bash
# demo.sh — quick walkthrough of the hdl_project pipeline
set -e

echo "============================================================"
echo "hdl_project — Quick demo"
echo "============================================================"
echo

echo "[1] Compiling the example design..."
python -m hdl_project hdl_project/examples/sunrise_afe_i2c.yaml ./build
echo

echo "[2] Running Saturn formula validation suite..."
python tests/test_saturn_calc.py | tail -3
echo

echo "[3] Running artifact format validation..."
python tests/test_artifacts.py ./build | tail -3
echo

echo "[4] Inspecting auto-derived rules..."
echo "    First 3 derived rules from sunrise_afe_i2c_rules.json:"
python -c "
import json
rules = json.load(open('build/sunrise_afe_i2c_rules.json'))
for r in rules[:3]:
    print(f\"  - {r['rule_id']:30s} = {r['value_mm']:>8.3f} {r['unit']}\")
    print(f\"    standard: {r['standard']}\")
    print(f\"    derived from: {', '.join(r['derived_from'])}\")
    print()
"

echo "============================================================"
echo "Done. Outputs in ./build/"
echo "============================================================"
ls -la build/
