# CodeMentor AI

A Streamlit app that helps beginner Python programmers find and fix mistakes in their code. CodeMentor AI explains each problem in plain language, gives up to three hints from Gemini, which become more specific as they progress, stores and categorizes common mistakes made by the user, and creates practice exercises based on the user's past stored mistake patterns.

Built for CSC 603 (Generative AI) at San Francisco State University (SFSU) by Ayra Babar, Muhammad Ahmad and Divij Anand.

[Live Demo](https://your-demo-link.com)


## Tech Stack
* **Frontend:** Streamlit
* **Backend:** Python
* **Database:** SQLite, Supabase
* **AI Integration:** Google Gemini API (Google Gen AI SDK)
* **Static Code Analysis:** Python AST, Ruff
* **Testing:** pytest, unittest
* **Version Control:** Git, GitHub
* **Deployment:** Local Streamlit Server


## Features

- **Review code.** Write or paste a Python program and get its mistakes along with a plain-language explanation. Syntax and indentation errors are found with Python's own parser (using AST), with all other common issues caught with Ruff.
- **Check my logic.** When code passes those checks, the student can ask Gemini whether it has a logic or runtime bug, and get up to three hints. The tutor also proposes example calls, and the student's functions are run on them to check its claim (5 second limit; network and your files are blocked, but it is not a sandbox). A warning is loud only when an ordinary input fails. Gemini is called only on the click. If an ordinary input fails and the student agrees it is a bug, it joins their tracked mistakes (and so Practice). On resubmission the same call is run again, so a fix is proven without another AI call.
- **Hosted demo.** With `INVITE_CODE` set, visitors need the code, each gets a separate guest history and AI calls are capped. See `docs/hosting.md` and its warnings.
- **Sign-in.** With `SUPABASE_URL` and `SUPABASE_ANON_KEY` set, students sign in with email and password and their history is stored in Supabase, private by row level security. Without them, a name and password give a private history on this computer, stored with a salted hash. Without signing in, everyone shares a guest history.
- **Memory.** Reviews send Gemini a short summary of the student's top three past mistake types, never the full history.
- **Three tiered hints.** Each mistake offers a gentle nudge, then the likely cause, and finally specific steps to take. Hints can be requested one at a time.
- **Resubmit without double-counting.** Fixing and resubmitting the code updates the same session. A mistake that is still present is marked as "seen before" and is not counted again.
- **Practice.** Generates an exercise for the student's most frequent mistake type based on stored history. The exercise is only shown if its reference solution passes its own tests, and the student can check their own solution against those tests.
- **My mistakes.** A user has access to a dashboard of their total mistakes, percentage of mistakes resolved, average hint level, the most frequent mistake types, and new mistakes per day.

Without a Gemini API key, the app still reviews code and gives hints, using built-in feedback. 
However, the Practice tab requires a Gemini API key.


## Functionality

### AI-Powered Code Review and Progressive Hints

Submitted Python code is analyzed using static analysis tools to detect and categorize mistakes. Gemini then generates beginner-friendly explanations and progressive hints to guide students toward resolving their mistakes independently.

```text
Submitted Python code
        ↓
Python AST + Ruff
        ↓
Error detection and categorization
        ↓
Fingerprinted mistake tracker
        ↓
Gemini feedback generation and validation
        ├── Valid response → Explanation + three progressive hints
        └── Failed response → Built-in fallback feedback
```

Each detected mistake receives three progressive hint levels:

- **Level 1:** Gentle guidance that encourages independent thinking.
- **Level 2:** More specific guidance identifying the likely cause.
- **Level 3:** Actionable steps without revealing the complete solution.

### Personalized Practice Exercises

The Practice feature uses the student's mistake history to generate personalized Python exercises targeting their most frequent mistake category.

```text
Student mistake history
        ↓
Most frequent mistake category
        ↓
Personalized Gemini prompt
        ↓
Exercise, reference solution, and pytest tests
        ↓
Reference solution verification
        ↓
Student solution submission
        ↓
Solution evaluation and feedback
```

### Mistake Tracking and Progress Dashboard

Mistakes are identified by their category, rule, and associated symbol rather than their line number. This allows the system to recognize new, repeated, and resolved mistakes across multiple submissions.

The dashboard displays:

- Total detected mistakes
- Percentage of mistakes resolved
- Average hint level
- Most frequent mistake categories
- Number of new mistakes per day

### Repository Structure

| Directory | Description |
|-----------|-------------|
| `ai/` | Static code analysis, finding conversion, Gemini feedback generation, response validation, fallback feedback, and progressive hints. The `submission_service.py` module connects these components with mistake tracking. |
| `database/` | Mistake tracking, error taxonomy, personalized exercise generation, and database storage backends. |
| `app/` | Streamlit user interface, including code review, `practice.py`, and `dashboard.py`. |
| `benchmarks/` | Benchmark scripts and simulated student evaluation. |
| `evaluation/` | Static analysis accuracy benchmarks, Gemini feedback quality evaluation, testing results, and usability documentation. |
| `tests/` | Unit, integration, and end-to-end tests. |
| `docs/` | Project documentation, including evaluation results in `evaluation.md`. |

---


## Getting Started

Follow these steps to get a local copy of CodeMentor AI up and running.

### Prerequisites

Ensure you have the following installed on your machine:

- **Python** (v3.11 or higher)
- **pip** (Python package manager)
- **Git**
- **Gemini API key** (required for AI-generated feedback and personalized practice exercises)

### Installation

1. **Clone the repository**

   ```powershell
   git clone https://github.com/Divijanand/GENAI-603.git
   cd GENAI-603
   ```

2. **Install dependencies**

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. **Set up environment variables**

   Copy the example environment file:

   ```powershell
   copy .env.example .env
   ```

   Open `.env` and replace the placeholder with your Gemini API key:

   ```env
   GEMINI_API_KEY=your_api_key_here
   ```

   You can obtain an API key from [Google AI Studio](https://aistudio.google.com/apikey).

   To use the built-in feedback without Gemini, remove the `GEMINI_API_KEY` line.

   **Note:** If a `GOOGLE_API_KEY` environment variable is also configured, Google's library prioritizes it over `GEMINI_API_KEY`. Remove it if the incorrect key is being used.

   **Important:** Never commit your `.env` file. It is excluded from version control through `.gitignore`.

4. **Run the application**

   ```powershell
   python -m streamlit run app/main.py
   ```

   Open [http://localhost:8501](http://localhost:8501) in your browser, or use the local URL displayed in the terminal.

### Local Database

CodeMentor AI stores student mistake history and progress in a local SQLite database (`codementor.db`) for a single local student. This file is excluded from version control.

### Demo Data (Optional)

To populate the database with simulated student history for demonstration purposes, run:

```powershell
python benchmarks/simulated_learners.py --seed-demo codementor.db
```

This allows you to demonstrate mistake tracking and personalized practice using existing simulated history.

### Reset Student History

To start with a clean database, stop the application and delete the local `codementor.db` file.

**Warning:** Deleting this file permanently removes locally stored student history and progress.

---


## Tests

```powershell
python -m pytest
```

The tests do not call Gemini, with or without a key in `.env`.


## Evaluation

Results are in [docs/evaluation.md](docs/evaluation.md):

- **QuixBugs (40 programs, one real bug each):** Static analysis found almost none of them, since logic bugs need more than AST and Ruff. A Gemini hint baseline pointed at the bug by the second hint every time.
- **Check my logic on QuixBugs:** a loud warning for 32 of 40 bugs and a soft note for the other 8; a loud warning also appeared on 5 of 40 corrected programs. Treat warnings as leads, not verdicts.
- **Exercise generator:** Every generated exercise passed its own tests; about 7 in 10 were judged on target by a second Gemini call.
- **Simulated learners:** 30 simulated students check that the tracker never double-counts, escalates hints correctly and finds each student's main weakness. **These are simulated, not a user study.**


## Limitations

- Practice and Check my logic run code on your computer with a time limit, without your API keys, and with network, new programs and outside files blocked. The block runs inside the same Python, so it is **not a sandbox**. Use it for local demos only, and do not host it publicly without real isolation.
- The review finds syntax, indentation, name and unused-code problems, plus a few visible runtime mistakes (endless loop, loop past the end, text plus number, divide by zero, unused result, mutable default). Logic bugs are only covered by the optional **Check my logic** button, which is the model's opinion, can be wrong, needs a Gemini key and is limited to 4,000 characters.
- There is no password reset in the app. Guest history stays on the computer. Free Supabase projects pause when unused, so resume it before a demo (`docs/supabase_setup.md`). Without a connection, sign out and continue as guest.
- There is no security scanning: CodeMentor scores 0 on the OWASP Benchmark for Python.
- It is built for short beginner programs. On BugsInPy functions from large projects, the logic check named the real bug in 6 of 39 and also flagged 22 of 39 fixed versions. See `docs/evaluation.md`.
