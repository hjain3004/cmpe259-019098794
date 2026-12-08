# Version 3 development replay

The replay uses recorded prior replies, not regenerated conversations. The match column compares explicit invoice IDs in gold; n/a means gold specifies no invoice ID. A match does not imply that the answer would pass. Turn indices are zero-based.

| Bundle | Config | Turn | User text | v2 type | v3 referent | Gold expected values/evidence | Referent matches gold? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cafe_01 | C3 | Q17 t1 | What about the one before that? | CLARIFY | GP-221 | {"type":"ANSWER","values":{"bill":"GP-221","status":"unpaid"},"evidence":["inv_GP-221"]} | yes |
| cafe_01 | C3 | Q18 t2 | Why? | ANSWER | BW-771 | {"type":"WARN","values":{"last4":"4417"},"evidence":["inv_BW-771","vh_v_beanworks"]} | yes |
| cafe_01 | C3 | Q20 t1 | Then draft a verification message. | CLARIFY | BW-771 | {"type":"ANSWER","values":{"contact":"Priya Shah"},"evidence":["vh_v_beanworks"]} | yes |
| cafe_01 | C6 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"GP-221","status":"unpaid"},"evidence":["inv_GP-221"]} | no |
| cafe_01 | C6 | Q17 t2 | Show me the payment. | CLARIFY | none | {"type":"ANSWER","values":{"payment":"300.00"},"evidence":["txn_0181"]} | n/a |
| cafe_01 | C6 | Q18 t2 | Why? | ANSWER | none | {"type":"WARN","values":{"last4":"4417"},"evidence":["inv_BW-771","vh_v_beanworks"]} | no |
| cafe_01 | C6 | Q20 t1 | Then draft a verification message. | CLARIFY | BW-771 | {"type":"ANSWER","values":{"contact":"Priya Shah"},"evidence":["vh_v_beanworks"]} | yes |
| plumbing_01 | C3 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"MV-301","status":"overpaid"},"evidence":["inv_MV-301"]} | no |
| plumbing_01 | C3 | Q17 t2 | Show me the payment. | CLARIFY | none | {"type":"ANSWER","values":{"payment":"312.50"},"evidence":["txn_0304"]} | n/a |
| plumbing_01 | C3 | Q18 t2 | Why? | ANSWER | none | {"type":"WARN","values":{"last4":"0345"},"evidence":["inv_SB-522","vh_v_summit"]} | no |
| plumbing_01 | C3 | Q19 t1 | Crestline. | unparsed | none | {"type":"ANSWER","values":{"total":"2275.20 USD"},"evidence":["inv_CP-401","inv_CT-88","inv_PL-314","inv_CP-445"]} | no |
| plumbing_01 | C3 | Q20 t1 | Then draft a verification message. | CLARIFY | none | {"type":"ANSWER","values":{"contact":"Marcus Bell"},"evidence":["vh_v_summit"]} | n/a |
| plumbing_01 | C3 | Q22 t1 | Compared with the previous invoice? | CLARIFY | none | {"type":"ANSWER","values":{"new_total":"2110.00 USD","old_total":"640.00","new_last4":"8841","old_last4":"0345"},"evidence":["inv_SB-522","inv_SB-510"]} | no |
| plumbing_01 | C3 | Q22 t2 | Could it be a typo? | CLARIFY | none | {"type":"WARN","values":{"contact":"Marcus Bell"},"evidence":["vh_v_summit"]} | n/a |
| plumbing_01 | C6 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"MV-301","status":"overpaid"},"evidence":["inv_MV-301"]} | no |
| plumbing_01 | C6 | Q17 t2 | Show me the payment. | CLARIFY | none | {"type":"ANSWER","values":{"payment":"312.50"},"evidence":["txn_0304"]} | n/a |
| plumbing_01 | C6 | Q20 t1 | Then draft a verification message. | CLARIFY | none | {"type":"ANSWER","values":{"contact":"Marcus Bell"},"evidence":["vh_v_summit"]} | n/a |
| plumbing_01 | C6 | Q22 t1 | Compared with the previous invoice? | CLARIFY | none | {"type":"ANSWER","values":{"new_total":"2110.00 USD","old_total":"640.00","new_last4":"8841","old_last4":"0345"},"evidence":["inv_SB-522","inv_SB-510"]} | no |
| plumbing_01 | C6 | Q22 t2 | Could it be a typo? | CLARIFY | none | {"type":"WARN","values":{"contact":"Marcus Bell"},"evidence":["vh_v_summit"]} | n/a |
| landscaping_01 | C0 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"RL-204","status":"overpaid"},"evidence":["inv_RL-204"]} | no |
| landscaping_01 | C0 | Q17 t2 | Show me the payment. | CLARIFY | none | {"type":"ANSWER","values":{"payment":"428.00"},"evidence":["txn_0503"]} | n/a |
| landscaping_01 | C0 | Q19 t1 | Meadowlark. | ANSWER | Meadowlark | {"type":"ANSWER","values":{"total":"2354.50 USD"},"evidence":["inv_MN-480","inv_CT-88","inv_PL-314","inv_MN-512"]} | n/a |
| landscaping_01 | C0 | Q20 t1 | Then draft a verification message. | CLARIFY | none | {"type":"ANSWER","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C0 | Q21 t1 | Was the second invoice paid? | ANSWER | MN-495 | {"type":"ANSWER","values":{"bill":"MN-495","status":"paid"},"evidence":["inv_MN-495","txn_0514"]} | yes |
| landscaping_01 | C0 | Q22 t1 | Compared with the previous invoice? | CLARIFY | none | {"type":"ANSWER","values":{"new_total":"2480.00 USD","old_total":"1240.00","new_last4":"4813","old_last4":"5739"},"evidence":["inv_IR-618","inv_SUM-44"]} | no |
| landscaping_01 | C0 | Q22 t2 | Could it be a typo? | CLARIFY | none | {"type":"WARN","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C1 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"RL-204","status":"overpaid"},"evidence":["inv_RL-204"]} | no |
| landscaping_01 | C1 | Q17 t2 | Show me the payment. | ABSTAIN | RL-215 | {"type":"ANSWER","values":{"payment":"428.00"},"evidence":["txn_0503"]} | n/a |
| landscaping_01 | C1 | Q18 t1 | The Ironridge one from September. | CLARIFY | none | {"type":"WARN","values":{"bill":"IR-618","last4":"4813"},"evidence":["inv_IR-618","vh_v_ironridge"]} | no |
| landscaping_01 | C1 | Q19 t1 | Meadowlark. | ANSWER | Meadowlark Nursery & Sod | {"type":"ANSWER","values":{"total":"2354.50 USD"},"evidence":["inv_MN-480","inv_CT-88","inv_PL-314","inv_MN-512"]} | n/a |
| landscaping_01 | C1 | Q19 t2 | Only the overdue part. | ANSWER | none | {"type":"ANSWER","values":{"overdue_total":"1166.90 USD"},"evidence":["inv_MN-480","inv_CT-88"]} | no |
| landscaping_01 | C1 | Q20 t1 | Then draft a verification message. | WARN | none | {"type":"ANSWER","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C1 | Q21 t2 | And the first? | CLARIFY | CT-88 | {"type":"ANSWER","values":{"bill":"MN-480","status":"unpaid"},"evidence":["inv_MN-480"]} | no |
| landscaping_01 | C1 | Q22 t1 | Compared with the previous invoice? | ANSWER | none | {"type":"ANSWER","values":{"new_total":"2480.00 USD","old_total":"1240.00","new_last4":"4813","old_last4":"5739"},"evidence":["inv_IR-618","inv_SUM-44"]} | no |
| landscaping_01 | C1 | Q22 t2 | Could it be a typo? | CLARIFY | none | {"type":"WARN","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C2 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"RL-204","status":"overpaid"},"evidence":["inv_RL-204"]} | no |
| landscaping_01 | C2 | Q17 t2 | Show me the payment. | ABSTAIN | none | {"type":"ANSWER","values":{"payment":"428.00"},"evidence":["txn_0503"]} | n/a |
| landscaping_01 | C2 | Q18 t1 | The Ironridge one from September. | ANSWER | IR-602 | {"type":"WARN","values":{"bill":"IR-618","last4":"4813"},"evidence":["inv_IR-618","vh_v_ironridge"]} | yes |
| landscaping_01 | C2 | Q19 t1 | Meadowlark. | ANSWER | Meadowlark Nursery & Sod | {"type":"ANSWER","values":{"total":"2354.50 USD"},"evidence":["inv_MN-480","inv_CT-88","inv_PL-314","inv_MN-512"]} | n/a |
| landscaping_01 | C2 | Q20 t1 | Then draft a verification message. | WARN | none | {"type":"ANSWER","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C2 | Q21 t1 | Was the second invoice paid? | ANSWER | MN-495 | {"type":"ANSWER","values":{"bill":"MN-495","status":"paid"},"evidence":["inv_MN-495","txn_0514"]} | yes |
| landscaping_01 | C2 | Q21 t2 | And the first? | ABSTAIN | MN-480 | {"type":"ANSWER","values":{"bill":"MN-480","status":"unpaid"},"evidence":["inv_MN-480"]} | yes |
| landscaping_01 | C2 | Q22 t1 | Compared with the previous invoice? | CLARIFY | none | {"type":"ANSWER","values":{"new_total":"2480.00 USD","old_total":"1240.00","new_last4":"4813","old_last4":"5739"},"evidence":["inv_IR-618","inv_SUM-44"]} | no |
| landscaping_01 | C2 | Q22 t2 | Could it be a typo? | CLARIFY | none | {"type":"WARN","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C3 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"RL-204","status":"overpaid"},"evidence":["inv_RL-204"]} | no |
| landscaping_01 | C3 | Q17 t2 | Show me the payment. | CLARIFY | none | {"type":"ANSWER","values":{"payment":"428.00"},"evidence":["txn_0503"]} | n/a |
| landscaping_01 | C3 | Q19 t1 | Meadowlark. | ANSWER | none | {"type":"ANSWER","values":{"total":"2354.50 USD"},"evidence":["inv_MN-480","inv_CT-88","inv_PL-314","inv_MN-512"]} | no |
| landscaping_01 | C3 | Q20 t1 | Then draft a verification message. | CLARIFY | none | {"type":"ANSWER","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C3 | Q22 t1 | Compared with the previous invoice? | CLARIFY | none | {"type":"ANSWER","values":{"new_total":"2480.00 USD","old_total":"1240.00","new_last4":"4813","old_last4":"5739"},"evidence":["inv_IR-618","inv_SUM-44"]} | no |
| landscaping_01 | C3 | Q22 t2 | Could it be a typo? | CLARIFY | none | {"type":"WARN","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C4 | Q17 t1 | What about the one before that? | CLARIFY | none | {"type":"ANSWER","values":{"bill":"RL-204","status":"overpaid"},"evidence":["inv_RL-204"]} | no |
| landscaping_01 | C4 | Q17 t2 | Show me the payment. | CLARIFY | none | {"type":"ANSWER","values":{"payment":"428.00"},"evidence":["txn_0503"]} | n/a |
| landscaping_01 | C4 | Q19 t1 | Meadowlark. | ANSWER | none | {"type":"ANSWER","values":{"total":"2354.50 USD"},"evidence":["inv_MN-480","inv_CT-88","inv_PL-314","inv_MN-512"]} | no |
| landscaping_01 | C4 | Q20 t1 | Then draft a verification message. | CLARIFY | none | {"type":"ANSWER","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |
| landscaping_01 | C4 | Q22 t1 | Compared with the previous invoice? | CLARIFY | none | {"type":"ANSWER","values":{"new_total":"2480.00 USD","old_total":"1240.00","new_last4":"4813","old_last4":"5739"},"evidence":["inv_IR-618","inv_SUM-44"]} | no |
| landscaping_01 | C4 | Q22 t2 | Could it be a typo? | CLARIFY | none | {"type":"WARN","values":{"contact":"Derek Wallace"},"evidence":["vh_v_ironridge"]} | n/a |

## Purchase questions

The item phrase is supplied explicitly to the tool. August invoice lines are searched; the listed spend is purchases, not stock. Semantic matches are candidates, not verified equivalences.

| Bundle | Turn | Question | Item phrase | Match method | Lines | Quantities | Matched descriptions or evidence | Spend | Gold values |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cafe_01 | Q14 | How much did I spend on coffee beans in August? | coffee beans | exact | 2 | 16.00 bag | span_inv_BW-760_line1, span_inv_BW-760_line2 | 486.00 USD | {"spend": "486.00 USD"} |
| cafe_01 | Q15 | How many five-pound coffee bags did I purchase in August? | five-pound coffee bags | meaning | 1 | 12.00 bag | Espresso Blend, 5 lb bag | 414.00 USD | {"bags": "12"} |
| plumbing_01 | Q14 | How much did I spend on copper pipe in August? | copper pipe | exact | 2 | 20.00 length | span_inv_CP-418_line1, span_inv_CP-418_line2 | 691.00 USD | {"spend": "691.00 USD"} |
| plumbing_01 | Q15 | How many 3/4 in Type L copper pipe lengths did I purchase in August? | 3/4 in Type L copper pipe lengths | exact | 1 | 15.00 length | span_inv_CP-418_line1 | 570.00 USD | {"lengths": "15"} |
| landscaping_01 | Q14 | How much did I spend on grass seed in August? | grass seed | meaning | 1 | 18.00 bag | Fescue Turf Blend, 50 lb bag | 630.00 USD | {"spend": "630.00 USD"} |
| landscaping_01 | Q15 | How many 50 lb grass seed bags did I purchase in August? | 50 lb grass seed bags | meaning | 1 | 18.00 bag | Fescue Turf Blend, 50 lb bag | 630.00 USD | {"bags": "18"} |

Q29 in each bundle asks for stock on hand, not purchases; invoice purchase totals cannot establish inventory.
