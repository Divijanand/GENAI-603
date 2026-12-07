# Hosting a short demo for invited people

For a few classmates with a slip, for a day or two. Not for a public or lasting
service: Check my logic and Practice run visitors' code, and the guard around that is
**not a sandbox**. These steps have not yet been tried on a real host.

## Before you start
- Make a **new Gemini key** just for this, in a project with no billing. Delete it afterwards.
- Pick an invite code that is not easy to guess. Do not commit it.
- Leave the Supabase settings out. Visitors then get a throwaway history on the server,
  which disappears when the app restarts.

## Streamlit Community Cloud
1. Sign in at https://share.streamlit.io with GitHub and choose to create an app.
2. Repository `Divijanand/GENAI-603`, branch `main`, main file `app/main.py`.
3. In the advanced settings choose Python 3.11 and paste into **Secrets**:

   ```toml
   GEMINI_API_KEY = "the new demo key"
   INVITE_CODE = "your code"
   AI_CALLS_PER_VISITOR = "25"
   AI_CALLS_PER_DAY = "200"
   ```
4. Deploy.

## Check it before handing out slips
Open the link on your phone and:
- a wrong code is refused, the right one gets in
- Load example, then Review Code, gives an explanation
- the factorial example: Check my logic, track it, resubmit the fix
- Practice: one exercise generates and your answer is checked

The code guard has only been tested on Windows, and the host runs Linux, so do not skip
the last two.

## On the slip
The link (or its QR code), the invite code, and: "Class demo. No real passwords or
private code."

## Afterwards
Delete the app, then delete the demo Gemini key.

## What the limits mean
A visit gets 25 AI calls and the server 200 a day. Reloading the page starts a new visit,
so 200 is the real ceiling. A review with mistakes, a logic check and each try at making
an exercise use one call or more. The counts reset if the app restarts.
