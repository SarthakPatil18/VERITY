# 0007 — Evidence relationships are CICFlowMeter fields

Retrieval is limited to relationships present in the flow export: same source IP, same destination IP, the pair of those IPs, and a time window on flows that already share an endpoint. The alert flow itself is the initial evidence.

No endpoint agent, user, or host log is synthesized. The ML-only CSV, which drops IP addresses, can train the baseline and cannot answer a retrieval question. That outcome is recorded instead of being filled with placeholder records.

The two re-query steps are source context and destination context. Conversation is redundant with those two. Temporal windows use a coarse capture clock, so they are available to the oracle and to direct queries, not as a third required gap that would exceed the two-round budget.
