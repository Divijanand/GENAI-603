"""Dashboard tab: what the tracker knows about this student's mistakes.

Counts are distinct mistakes, so resubmitting the same one does not inflate them.
"""
from collections import Counter

import streamlit as st


def show_dashboard(tracker, user_id):
    stats = tracker.dashboard(user_id)
    if not stats["total_mistakes"]:
        st.write("Nothing tracked yet. Review some code to start your history.")
        return

    total, fixed, hints = st.columns(3)
    total.metric("Mistakes tracked", stats["total_mistakes"])
    fixed.metric("Fixed", f"{stats['resolve_rate']:.0%}")
    hints.metric("Average hint level", f"{stats['avg_hint_level']:.1f} of 3")

    st.subheader("Most frequent mistake types")
    st.bar_chart(stats["top"], x="category", y="mistakes", horizontal=True,
                 sort="-mistakes", x_label="Mistake type", y_label="Mistakes", height=200)
    st.dataframe(
        stats["top"], hide_index=True,
        column_config={"category": "Mistake type", "mistakes": "Mistakes",
                       "attempts": "Submissions containing them"},
    )

    per_day = Counter()
    for row in stats["timeline"]:
        per_day[row["day"]] += row["mistakes"]
    st.subheader("New mistakes per day (UTC)")
    st.bar_chart([{"day": day, "mistakes": n} for day, n in sorted(per_day.items())],
                 x="day", y="mistakes", x_label="Day", y_label="New mistakes", height=200)
    with st.expander("Show by mistake type"):
        st.dataframe(
            stats["timeline"], hide_index=True,
            column_config={"day": "Day", "category": "Mistake type",
                           "mistakes": "New mistakes"},
        )
