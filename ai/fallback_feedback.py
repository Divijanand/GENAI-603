"""
Filename: fallback_feedback.py
Author: Ayra Babar
Date: 2026-11-30
Version: 1.0

Description:
    Generates predefined beginner-friendly explanations and progressive
    hints for AST and Ruff findings when Gemini feedback is unavailable.
"""

from ai.finding_adapter import extract_symbol

FALLBACK_TEMPLATES = {
    "F821": {
        "explanation": "Python cannot find a definition for the name being used.",
        "hints": {
            "1": "Look carefully at the names used in your code.",
            "2": "Check whether the name was defined before being used.",
            "3": "Locate the undefined name, check its spelling, and make sure it is defined and accessible before use.",
        },
    },
    "F401": {
        "explanation": "An imported module or object is not being used in your code.",
        "hints": {
            "1": "Look carefully at the imports in your code.",
            "2": "Check whether the imported module or object is referenced anywhere.",
            "3": "Locate the unused import and determine whether to remove it or use it where intended.",
        },
    },
    "F841": {
        "explanation": "A local variable has been assigned a value but is never used.",
        "hints": {
            "1": "Look at the variables created inside your function.",
            "2": "Check whether each assigned variable is used later in the function.",
            "3": "Locate the unused variable and determine whether it should be used or whether its assignment is unnecessary.",
        },
    },
    "syntax": {
        "explanation": "Python cannot understand part of your code because it does not follow Python's grammar rules.",
        "hints": {
            "1": "Look closely at the reported line and the lines around it.",
            "2": "Check for missing colons, quotes, parentheses, or other punctuation.",
            "3": "Use the reported error message to identify the incorrect syntax and correct the affected statement.",
        },
    },
    "indentation": {
        "explanation": "The spacing at the beginning of your lines does not follow Python's indentation rules.",
        "hints": {
            "1": "Look at the spacing at the beginning of each line.",
            "2": "Check whether statements belonging to the same code block have consistent indentation.",
            "3": "Locate the affected block and align its statements correctly, using consistent spaces instead of mixing tabs and spaces.",
        },
    },
    "invalid-syntax": {
        "explanation": "The code contains syntax that does not follow Python's grammar rules.",
        "hints": {
            "1": "Review the reported line and the surrounding code.",
            "2": "Check whether the statement is complete and its punctuation is correct.",
            "3": "Use the diagnostic message to identify missing or incorrect syntax and repair the affected statement.",
        },
    },
}


DEFAULT_TEMPLATE = {
    "explanation": "The static analyzer detected a potential problem in your code.",
    "hints": {
        "1": "Read the reported diagnostic message carefully.",
        "2": "Examine the reported line and surrounding statements to understand the problem.",
        "3": "Identify the part of the code described by the diagnostic, make an appropriate correction, and submit your code again.",
    },
}


def generate_fallback_feedback(analysis_results):
    """
    Generate predefined explanations and progressive hints
    when Gemini feedback is unavailable.

    Args:
        analysis_results (dict): Verified static analysis findings.

    Returns:
        dict: Structured fallback feedback compatible with
        the Gemini feedback format.
    """

    feedback = []

    for issue in analysis_results["issues"]:
        rule = issue["type"]
        symbol = extract_symbol(issue)
        template = FALLBACK_TEMPLATES.get(rule, DEFAULT_TEMPLATE)

        feedback_entry = {
            "rule": rule,
            "symbol": symbol,
            "explanation": (
                f"{template['explanation']} "
                f"Reported diagnostic on line {issue['line']}: {issue['message']}"
            ),
            "hints": template["hints"].copy(),
        }

        feedback.append(feedback_entry)

    return {"feedback": feedback}
