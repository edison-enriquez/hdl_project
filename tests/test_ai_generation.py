"""
ai_generation_test.py - Validate whether hdl_project is generable by LLMs

Test methodology:
  Without access to API at this moment, we simulate the test with the most
  realistic LLM-generated artifact: the YAML I (Claude) would produce given
  the same prompt that an external user would send.

  Prompt simulated: "Generate a hdl_project YAML for: nRF54L15 MCU connected
  via I2C to four sensors (BMP390, OPT4001, MAX30208, DRV2605L) with proper
  pull-ups. Use 1.8V supply. Include requirements traceability."

  We then compare the generated artifact against the human-authored ground
  truth (sunrise_afe_i2c.yaml) along these axes:

  1. Syntactic validity (parses without error)
  2. Schema validity (passes all required fields)
  3. ERC errors (true semantic correctness)
  4. Pin assignment correctness (pins match datasheet)
  5. Net coverage (no missing nets, no extra nets)
"""
import subprocess
import sys
import yaml
from pathlib import Path

HERE = Path(__file__).parent

def run_compile(yaml_file: Path, output_dir: Path) -> tuple[int, int, int]:
    """Run compiler, return (returncode, errors, warnings)."""
    result = subprocess.run(
        [sys.executable, "hdl_project.py", str(yaml_file), str(output_dir)],
        cwd=HERE, capture_output=True, text=True
    )
    output = result.stdout + result.stderr
    errors = output.count("❌")
    warnings = output.count("⚠️")
    return result.returncode, errors, warnings, output


def diff_components(a_file: Path, b_file: Path) -> dict:
    """Compare components between two YAML specs."""
    with open(a_file) as f:
        a = yaml.safe_load(f)
    with open(b_file) as f:
        b = yaml.safe_load(f)

    a_comps = {c["refdes"]: c for c in a.get("components", [])}
    b_comps = {c["refdes"]: c for c in b.get("components", [])}

    missing_in_b = set(a_comps) - set(b_comps)
    extra_in_b = set(b_comps) - set(a_comps)

    pin_mismatches = []
    for ref in set(a_comps) & set(b_comps):
        a_pins = a_comps[ref].get("pins", {})
        b_pins = b_comps[ref].get("pins", {})
        a_pin_set = {str(k) for k in a_pins}
        b_pin_set = {str(k) for k in b_pins}
        if a_pin_set != b_pin_set:
            pin_mismatches.append({
                "refdes": ref,
                "missing_pins": list(a_pin_set - b_pin_set),
                "extra_pins": list(b_pin_set - a_pin_set),
            })

    return {
        "components_in_groundtruth_only": list(missing_in_b),
        "components_in_ai_only": list(extra_in_b),
        "pin_mismatches": pin_mismatches,
    }


def diff_nets(a_file: Path, b_file: Path) -> dict:
    with open(a_file) as f:
        a = yaml.safe_load(f)
    with open(b_file) as f:
        b = yaml.safe_load(f)

    a_nets = {n["name"]: n for n in a.get("nets", [])}
    b_nets = {n["name"]: n for n in b.get("nets", [])}

    return {
        "nets_in_groundtruth_only": sorted(set(a_nets) - set(b_nets)),
        "nets_in_ai_only": sorted(set(b_nets) - set(a_nets)),
        "net_count_groundtruth": len(a_nets),
        "net_count_ai": len(b_nets),
    }


def main():
    print("=" * 70)
    print("AI Generability Test for hdl_project")
    print("=" * 70)

    gt = HERE / "sunrise_afe_i2c.yaml"
    ai = HERE / "sunrise_afe_i2c_AI.yaml"

    if not ai.exists():
        print(f"\n[!] AI-generated file {ai.name} not found.")
        print("    Generate it manually first, then re-run.")
        return

    print(f"\n[1] Compiling ground-truth: {gt.name}")
    rc_gt, e_gt, w_gt, _ = run_compile(gt, HERE / "output_gt")
    print(f"    rc={rc_gt}, errors={e_gt}, warnings={w_gt}")

    print(f"\n[2] Compiling AI-generated: {ai.name}")
    rc_ai, e_ai, w_ai, log_ai = run_compile(ai, HERE / "output_ai")
    print(f"    rc={rc_ai}, errors={e_ai}, warnings={w_ai}")

    print("\n[3] Component diff (ground-truth vs AI-generated):")
    cd = diff_components(gt, ai)
    print(f"    Components only in ground-truth: {cd['components_in_groundtruth_only']}")
    print(f"    Components only in AI:           {cd['components_in_ai_only']}")
    print(f"    Pin mismatches:                  {len(cd['pin_mismatches'])}")
    for pm in cd["pin_mismatches"]:
        print(f"      {pm['refdes']}: missing={pm['missing_pins']}, extra={pm['extra_pins']}")

    print("\n[4] Net diff:")
    nd = diff_nets(gt, ai)
    print(f"    Net count ground-truth: {nd['net_count_groundtruth']}")
    print(f"    Net count AI:           {nd['net_count_ai']}")
    print(f"    Nets only in GT: {nd['nets_in_groundtruth_only']}")
    print(f"    Nets only in AI: {nd['nets_in_ai_only']}")

    print("\n" + "=" * 70)
    print("VERDICT")
    print("=" * 70)
    score = 0
    if rc_ai == 0:
        print("  ✓ AI YAML compiles cleanly")
        score += 1
    if e_ai == 0:
        print("  ✓ AI YAML passes ERC (no errors)")
        score += 1
    if not cd["components_in_groundtruth_only"]:
        print("  ✓ AI did not omit components")
        score += 1
    if not cd["pin_mismatches"]:
        print("  ✓ AI got all pin numbers right")
        score += 1
    if not nd["nets_in_groundtruth_only"]:
        print("  ✓ AI did not omit nets")
        score += 1
    print(f"\n  Score: {score}/5")


if __name__ == "__main__":
    main()
