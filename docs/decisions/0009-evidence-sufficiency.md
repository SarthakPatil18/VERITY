# 0009 — Missing endpoints and mismatched records are not resolved context

The first sufficiency check treated a gap as resolved when the store reported no candidates. That also covered an alert with no source or destination IP: the candidate list is empty because the index key is missing, so a borderline case could finalize without the context the policy asked for.

A missing IP is now `missing_endpoint` and the outcome is `NEEDS_REVIEW`. An IP that is present, with no other flows, stays `unavailable` and can finalize. A returned record that does not share the requested IP is contradictory. It is kept in the history and left out of the evidence count. Repeating an evidence id does not increase that count.

The controller, not the policy, increments rounds and refuses a third round. Confidence band, gap status, and outcome remain separate fields on the decision.
