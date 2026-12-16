# Evaluation: heldout-nigran

| Metric | Value |
|---|---|
| model | qwen3:1.7b |
| embed | embeddinggemma |
| requirements | 25 |
| coordinator_mode | gold_overrides |
| accuracy | 0.6 |
| strict_accuracy | 0.6 |
| false_compliance | 1 |
| false_compliance_missing_primary | 0 |
| not_evaluated | 0 |
| false_alarm | 2 |
| grounded | 1.0 |
| rechecked | 3 |
| seconds_total | 100.9 |
| seconds_per_requirement | 4.04 |
| doc_type_accuracy | None |
| framework_recall | None |

| Document | Accuracy | Seconds | Doc type | Frameworks |
|---|---|---|---|---|
| tutoring_app_privacy_policy.md | 0.6 | 100.9 | privacy_notice | GDPR, PDPB |

| Doc | Req | Gold | Predicted | OK | kw | sim |
|---|---|---|---|---|---|---|
| tutoring_app_priva | GDPR-N01 | met | partial | ❌ | 2 | 0.407 |
| tutoring_app_priva | GDPR-N02 | missing | missing | ✅ | 0 | 0.343 |
| tutoring_app_priva | GDPR-N03 | met | partial | ❌ | 0 | 0.487 |
| tutoring_app_priva | GDPR-N04 | partial | missing | ❌ | 0 | 0.241 |
| tutoring_app_priva | GDPR-N05 | met | missing | ❌ | 0 | 0.309 |
| tutoring_app_priva | GDPR-N06 | partial | partial | ✅ | 1 | 0.251 |
| tutoring_app_priva | GDPR-N07 | met | met | ✅ | 2 | 0.509 |
| tutoring_app_priva | GDPR-N08 | partial | partial | ✅ | 1 | 0.331 |
| tutoring_app_priva | GDPR-N09 | missing | missing | ✅ | 0 | 0.297 |
| tutoring_app_priva | GDPR-N10 | partial | missing | ❌ | 0 | 0.325 |
| tutoring_app_priva | GDPR-N11 | partial | missing | ❌ | 0 | 0.279 |
| tutoring_app_priva | GDPR-N12 | met | partial | ❌ | 1 | 0.415 |
| tutoring_app_priva | GDPR-N13 | met | met | ✅ | 2 | 0.456 |
| tutoring_app_priva | GDPR-N14 | met | met | ✅ | 2 | 0.435 |
| tutoring_app_priva | PDPB-01 | partial | partial | ✅ | 0 | 0.485 |
| tutoring_app_priva | PDPB-02 | met | missing | ❌ | 0 | 0.341 |
| tutoring_app_priva | PDPB-03 | partial | partial | ✅ | 1 | 0.243 |
| tutoring_app_priva | PDPB-04 | met | met | ✅ | 2 | 0.447 |
| tutoring_app_priva | PDPB-05 | partial | met | ❌ | 1 | 0.324 |
| tutoring_app_priva | PDPB-06 | met | met | ✅ | 2 | 0.462 |
| tutoring_app_priva | PDPB-07 | met | met | ✅ | 1 | 0.474 |
| tutoring_app_priva | PDPB-08 | missing | missing | ✅ | 0 | 0.258 |
| tutoring_app_priva | PDPB-09 | partial/missing | partial | ✅ | 1 | 0.359 |
| tutoring_app_priva | PDPB-10 | met | met | ✅ | 3 | 0.47 |
| tutoring_app_priva | PDPB-11 | partial | missing | ❌ | 0 | 0.306 |