"""Exercise generator evaluation: validity and targeting with the real model.

validity  = share of requests that end in an exercise whose reference solution
            passes its own tests (proposal target: 90% or more)
targeting = share of those exercises whose skill matches the requested mistake
            category, judged by a second Gemini call (the same model, so treat
            it as a rough check, not ground truth)

    python benchmarks/exercise_eval.py --per-category 3
"""
import argparse

from common import ask, pct, save, use_gemini_key

from database.evaluation import evaluate
from database.taxonomy import CATEGORIES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-category", type=int, default=3)
    options = parser.parse_args()
    use_gemini_key()

    categories = [c for c in CATEGORIES if c != "other"]
    calls = {"n": 0}

    def generator(prompt):
        calls["n"] += 1
        return ask(prompt)

    result = evaluate(generator, lambda prompt: ask(prompt, json_reply=False),
                      categories, options.per_category)
    result["gemini_generation_calls"] = calls["n"]
    save("exercises.json", result)
    print(f"\n{result['requested']} requests over {len(categories)} categories")
    print("validity ", pct(result["verified"], result["requested"]))
    print("targeting", pct(round(result["targeting"] * result["verified"]), result["verified"]))
    print("generation calls (incl. retries):", calls["n"])
    for failure in result["failures"]:
        print("failed:", failure["category"], failure["error"][:100])


if __name__ == "__main__":
    main()
