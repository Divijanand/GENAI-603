"""Small synthetic feedback-evaluation dataset.

This dataset is separate from the 30-program static accuracy benchmark.
It provides one or more independently defined feedback entries for live evaluation.
"""

FEEDBACK_BENCHMARKS = [
    {"id": "FB-001", "category": "name", "description": "Undefined variable score.", "code": "print(score)\n"},
    {"id": "FB-002", "category": "name", "description": "Undefined variable total.", "code": "print(total)\n"},
    {"id": "FB-003", "category": "name", "description": "Undefined function calculate.", "code": "answer = calculate(10)\n"},
    {"id": "FB-004", "category": "name", "description": "Misspelled variable name.", "code": "count = 3\nprint(coutn)\n"},
    {"id": "FB-005", "category": "style", "description": "Unused import math.", "code": "import math\n"},
    {"id": "FB-006", "category": "style", "description": "Unused import os.", "code": "import os\n"},
    {"id": "FB-007", "category": "style", "description": "Unused local variable.", "code": "def run():\n    unused = 10\n    return 5\n"},
    {"id": "FB-008", "category": "syntax", "description": "Missing if colon.", "code": "if True\n    print('yes')\n"},
    {"id": "FB-009", "category": "indentation", "description": "Unexpected indentation.", "code": "  print('hello')\n"},
    {"id": "FB-010", "category": "name", "description": "Two undefined names.", "code": "print(first_name)\nprint(last_name)\n"},
    {"id": "FB-011", "category": "name", "description": "Undefined value in assignment.", "code": "area = length * width\n"},
    {"id": "FB-012", "category": "name", "description": "Undefined function in return.", "code": "def run():\n    return lookup_value()\n"},
    {"id": "FB-013", "category": "style", "description": "Unused loop variable.", "code": "def run():\n    for index in range(3):\n        print('hello')\n"},
    {"id": "FB-014", "category": "name", "description": "Undefined result variable.", "code": "print(result)\n"},
    {"id": "FB-015", "category": "name", "description": "Undefined balance variable.", "code": "print(balance)\n"},
    {"id": "FB-016", "category": "name", "description": "Undefined amount variable.", "code": "print(amount)\n"},
    {"id": "FB-017", "category": "syntax", "description": "Missing function colon.", "code": "def greet(name)\n    print(name)\n"},
    {"id": "FB-018", "category": "syntax", "description": "Unmatched closing parenthesis.", "code": "print('done'))\n"},
    {"id": "FB-019", "category": "name", "description": "Undefined helper function.", "code": "value = helper()\n"},
    {"id": "FB-020", "category": "name", "description": "Undefined temperature variable.", "code": "print(temperature)\n"},
    {"id": "FB-021", "category": "style", "description": "Unused import random.", "code": "import random\n"},
    {"id": "FB-022", "category": "style", "description": "Unused local value.", "code": "def calculate():\n    value = 42\n    return 10\n"},
    {"id": "FB-023", "category": "name", "description": "Undefined customer variable.", "code": "print(customer_name)\n"},
    {"id": "FB-024", "category": "name", "description": "Undefined tax variable.", "code": "tax = subtotal * tax_rate\n"},
    {"id": "FB-025", "category": "syntax", "description": "Missing while colon.", "code": "while ready\n    print('waiting')\n"},
    {"id": "FB-026", "category": "indentation", "description": "Missing indented def body.", "code": "def greet():\nprint('hello')\n"},
    {"id": "FB-027", "category": "name", "description": "Undefined account variable.", "code": "print(account_balance)\n"},
    {"id": "FB-028", "category": "name", "description": "Undefined username variable.", "code": "print(username)\n"},
    {"id": "FB-029", "category": "style", "description": "Unused import sys.", "code": "import sys\n"},
    {"id": "FB-030", "category": "name", "description": "Undefined answer variable.", "code": "print(answer)\n"},
]
