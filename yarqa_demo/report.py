"""Print the metrics table from a receipt bundle."""
import json
import sys

b = json.load(open(sys.argv[1]))
d = b["deterministic"]
t = d["admission_totals"]
print(f"admission: {t['levels']} levels inspected, {t['admitted']} admitted, {t['rejected']} rejected")
print(f"kernel/NumPy cross-check: {d['crosscheck']['comparisons']} comparisons, max |diff| = {d['crosscheck']['max_abs_error']:.3e}, all within atol/rtol 1e-5 and identical rankings: {d['crosscheck']['all_within_tolerance']}")
print(f"{'lane':<20}{'R@1':>6}{'R@5':>6}{'MRR':>7}{'correct':>9}{'pos.abst':>9}{'neg.FA':>8}")
for lane, m in d["metrics"].items():
    print(f"{lane:<20}{m['recall_at_1']:>6.3f}{m['recall_at_5']:>6.3f}{m['mrr']:>7.3f}{m['answered_correctly']:>6}/{m['positive_queries']}{m['abstained_on_positive']:>9}{m['negative_false_accepts']:>6}/{m['negative_queries']}")
print("deterministic_sha256:", b["deterministic_sha256"])
