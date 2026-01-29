import json
import collections
import glob
import os

LOGS_DIR = "tests/execution_logs"

def analyze():
    total = 0
    passed = 0
    failed = 0
    crashed = 0
    
    error_counts = collections.Counter()
    slowest_tests = []

    print(f"🔍 Analyzing logs in {LOGS_DIR}/*.json ...\n")

    files = glob.glob(os.path.join(LOGS_DIR, "*.json"))
    if not files:
        print(f"❌ No log files found in {LOGS_DIR}")
        return

    for file_path in files:
        try:
            with open(file_path, 'r') as f:
                record = json.load(f) # json.load reads whole file, handling pretty print
                total += 1
                
                # Track Outcome
                outcome = record.get("outcome", "UNKNOWN")
                if outcome == "PASSED":
                    passed += 1
                elif "FAILED" in outcome:
                    failed += 1
                    # Group errors for summary
                    error_msg = record.get("error", "Unknown Error")
                    # Simplify error for grouping (remove timestamps/IDs)
                    clean_error = str(error_msg).split(":")[0] if ":" in str(error_msg) else str(error_msg)[:50]
                    error_counts[clean_error] += 1
                else:
                    crashed += 1
                
                # Track Latency
                duration = record.get("duration_seconds", 0)
                slowest_tests.append((duration, record.get("id")))

        except json.JSONDecodeError:
            print(f"⚠️ Skipped malformed JSON file: {file_path}")
        except Exception as e:
            print(f"⚠️ Error reading {file_path}: {e}")

    # Sort slowest
    slowest_tests.sort(key=lambda x: x[0], reverse=True)

    # --- REPORT ---
    print(f"📊 SUMMARY")
    print(f"=============================")
    print(f"Total Tests:   {total}")
    if total > 0:
        print(f"✅ PASSED:     {passed} ({(passed/total)*100:.1f}%)")
    else:
        print(f"✅ PASSED:     0 (0.0%)")
    print(f"❌ FAILED:     {failed}")
    print(f"🔥 CRASHED:    {crashed}")
    print(f"=============================\n")

    if failed > 0:
        print(f"🛑 TOP FAILURE CAUSES")
        for err, count in error_counts.most_common(5):
            print(f"   {count}x {err}")
        print("\n")

    print(f"🐢 SLOWEST SCENARIOS")
    for duration, test_id in slowest_tests[:5]:
        print(f"   {duration:.1f}s - {test_id}")

if __name__ == "__main__":
    analyze()
