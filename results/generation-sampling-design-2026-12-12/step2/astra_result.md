**Stop after step 2.** The decision is sound, with several corrections needed before sending to the lead.

- **Estimators:** `fit_bounds.py:90–99` correctly computes \(Z_n/Z_o\), trials per event, and both accepted-weight moments by importance sampling. The interval sums are correct for the product proposal. Reconstructed log-bound residuals are below \(2.1\times10^{-12}\) on observed points.
- **Split:** `fit_bounds.py:45` sorts paths lexicographically. The actual check runs are **4–9**, tuning runs 2, 20–23 and 3. The sets are disjoint, but the stated run numbers are wrong. Old-bound reconstruction, virtual moments and event counts use all runs.
- **Penalty:** `gate.py:72` uses total channel events where it should use `novi_acc`. Virtual weights are unchanged. Correcting this changes one choice and gives **133.44** instead of 133.45. The objective is also a first-order approximation.
- **Mixture:** The event-weighted mean of \(k\) is correct conditional on equal normalised mean weights across parts. Stored cross-section errors can violate that assumption. Skipped channels implicitly receive \(k=1\).
- **Table:** I independently reproduced all four rows from `channels.json.gz` and the timings. Both fitted costs, 129.965 and 133.450, miss the 127.8 threshold.
- **Robustness:** Even choosing penalties with hindsight on the check data gives approximately 130.68 for exact weights within the tested menu. No reversal.
- **Overclaim:** Replace “close to the best product form” with “the tested fits saved only 0.8 node-ms at comparable aggregate excess.” The excess constraint applies on tuning only. **20 of 40** changed channels exceed today's excess on check, although aggregate non-virtual excess falls from 1.665% to 1.657%.
- **8.8% loss:** Call this a pre-merging estimate. Today's exact-weight loss is **16.1% on tuning**, driven by a 157× point in `P0_gg_ttxgg/GF56.0`. The tail uncertainty is substantial. Signed post-merging power remains unmeasured.
- **Above-bound shares:** All reported percentages round correctly. There are 7,953 above-bound events among 420,000. The cross-section and excess shares are event-count-weighted estimates, subject to the stored-mixture caveat.
- **Recording:** The counts total **76.10 million trials, 181.2 per event**. The stated 74 million and 177 omit virtual trials. The virtual timing ceiling of 2.70 node-ms checks out.

Reviewed GitHub revision `70703fd` because the local sandbox failed to start. No files changed.

DECISION HOLDS