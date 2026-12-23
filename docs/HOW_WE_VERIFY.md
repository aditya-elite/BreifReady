# How BriefReady verifies a requirement

1. The model proposes a classification and supporting quotations. The backend validates the structured response against its schema.
2. Python checks that evidence exists in the original request. Normalized matching locates spans, and the UI uses UTF-16 offsets to highlight the original wording. Unsupported quotes are discarded. A proposed confirmation without verified support is demoted.
3. A conservative semantic check can downgrade a quote even if its words exist. For example, “Maybe add checkout” supports a question about checkout. It does not authorize checkout. Conflicts retain both sides for review.
4. Python builds the brief. Only Confirmed requirements enter committed scope. The other sections identify open decisions. Editing a draft changes the proposal and leaves the underlying evidence and statuses intact. Copying a message never sends it.

## Limitations

Semantic checks are heuristic. Exact wording alone cannot prove intent. Clause boundaries, dates and feature lists can be misread. New hedge rules focus on English. Hindi and Tamil equivalents have not been validated here. Prompt injection is mitigated and remains possible. Review provider retention policies before using real client data even though the application handles requests statelessly.

The 30 hand-labelled cases form a small development set with scripted proposals. The templated 200-case and 40-case sets are correlated regressions. None estimates independent live-model accuracy.
