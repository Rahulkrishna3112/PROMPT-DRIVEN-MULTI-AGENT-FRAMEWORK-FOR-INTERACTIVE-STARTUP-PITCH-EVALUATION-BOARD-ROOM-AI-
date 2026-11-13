"""
Boardroom AI and DIALECTIC — Comparative Evaluation Metrics

Recorded cases: PayFlow and MediAssist AI.
This script reports descriptive score summaries and decision agreement.
Because the systems emit different score types, it keeps their score summaries
separate rather than treating argument-quality scores as startup-score labels.
"""

from statistics import mean, pstdev

# Boardroom AI overall startup-evaluation scores (out of 100)
boardroom_scores = {
    "PayFlow": 63.0,
    "MediAssist AI": 62.0,
}

# DIALECTIC argument-quality scores from final arguments
dialectic_argument_scores = {
    "PayFlow": [72.0, 72.0],
    "MediAssist AI": [63.0, 72.0],
}

# Final decisions recorded for the same cases
boardroom_decisions = {
    "PayFlow": "NOT INVEST",
    "MediAssist AI": "NOT INVEST",
}
dialectic_decisions = {
    "PayFlow": "NOT INVEST",
    "MediAssist AI": "NOT INVEST",
}


def calculate_decision_agreement(decisions_a, decisions_b):
    cases = sorted(set(decisions_a) & set(decisions_b))
    if not cases:
        return 0, 0, 0.0
    matches = sum(
        decisions_a[case].strip().upper() == decisions_b[case].strip().upper()
        for case in cases
    )
    return matches, len(cases), matches / len(cases) * 100


def main():
    print("=" * 58)
    print("COMPARATIVE EVALUATION METRICS")
    print("=" * 58)

    # Boardroom AI descriptive metrics
    b_values = list(boardroom_scores.values())
    print("\n1. BOARDROOM AI — STARTUP EVALUATION")
    for case, score in boardroom_scores.items():
        print(f"   {case}: {score:.2f}/100")
    print(f"   Mean score: {mean(b_values):.2f}/100")
    print(f"   Score range: {min(b_values):.2f}–{max(b_values):.2f}")
    print(f"   Population standard deviation: {pstdev(b_values):.2f}")

    # DIALECTIC descriptive metrics
    d_values = [
        score
        for scores in dialectic_argument_scores.values()
        for score in scores
    ]
    print("\n2. DIALECTIC — ARGUMENT-QUALITY EVALUATION")
    for case, scores in dialectic_argument_scores.items():
        print(
            f"   {case}: argument scores={scores}; "
            f"case mean={mean(scores):.2f}"
        )
    print(f"   Total final arguments: {len(d_values)}")
    print(f"   Mean argument-quality score: {mean(d_values):.2f}")
    print(f"   Score range: {min(d_values):.2f}–{max(d_values):.2f}")
    print(f"   Population standard deviation: {pstdev(d_values):.2f}")

    # Decision-level comparison
    matches, total, agreement = calculate_decision_agreement(
        boardroom_decisions, dialectic_decisions
    )
    print("\n3. DECISION-LEVEL COMPARISON")
    print(f"   Matching decisions: {matches}/{total}")
    print(f"   Decision agreement: {agreement:.2f}%")
    print("   PayFlow: Boardroom AI=NOT INVEST | DIALECTIC=NOT INVEST")
    print("   MediAssist AI: Boardroom AI=NOT INVEST | DIALECTIC=NOT INVEST")

    print("\n4. SUMMARY")
    print(f"   Boardroom AI mean startup score: {mean(b_values):.2f}/100")
    print(f"   DIALECTIC mean argument-quality score: {mean(d_values):.2f}")
    print(f"   Decision agreement across recorded cases: {agreement:.2f}%")
    print("=" * 58)


if __name__ == "__main__":
    main()
