# 0008 — Oracle retrieval does not read labels

An oracle that picked evidence because it knew the true class would leak the label into the investigation. VERITY's oracle instead fetches the full implemented neighborhood (subject to a recorded cap) and then uses the same stopping policy as the other investigation conditions, with further re-query disabled.

It is an upper bound on evidence completeness relative to the two-round policy. It is not an upper bound on classification accuracy. Reports should use those words.
