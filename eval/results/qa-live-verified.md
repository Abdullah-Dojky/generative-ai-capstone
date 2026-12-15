# Evaluation: qa-live-verified

| Metric | Value |
|---|---|
| model | qwen3:1.7b |
| embed | embeddinggemma |
| requirements | 66 |
| coordinator_mode | gold_overrides |
| accuracy | 0.803 |
| strict_accuracy | 0.697 |
| false_compliance | 5 |
| false_compliance_missing_primary | 1 |
| not_evaluated | 0 |
| false_alarm | 0 |
| grounded | 0.868 |
| rechecked | 14 |
| seconds_total | 996.0 |
| seconds_per_requirement | 15.09 |
| doc_type_accuracy | None |
| framework_recall | None |

| Document | Accuracy | Seconds | Doc type | Frameworks |
|---|---|---|---|---|
| fintech_privacy_policy.md | 0.808 | 292.0 | privacy_notice | GDPR, PDPB |
| clinic_intake_form.md | 0.778 | 124.0 | consent_form | HIPAA, PDPB |
| saas_data_processing_agreement.md | 0.833 | 209.6 | contract | GDPR, PDPB |
| hipaa_notice_of_privacy_practices.md | 0.875 | 127.3 | privacy_notice | HIPAA |
| urdu_privacy_notice.md | 0.727 | 243.1 | privacy_notice | PDPB |

| Doc | Req | Gold | Predicted | OK | kw | sim |
|---|---|---|---|---|---|---|
| fintech_privacy_po | GDPR-N01 | met | partial | ❌ | 4 | 0.407 |
| fintech_privacy_po | GDPR-N02 | missing | missing | ✅ | 0 | 0.25 |
| fintech_privacy_po | GDPR-N03 | met/partial | partial | ✅ | 3 | 0.434 |
| fintech_privacy_po | GDPR-N04 | missing/partial | missing | ✅ | 0 | 0.238 |
| fintech_privacy_po | GDPR-N05 | met | met | ✅ | 2 | 0.535 |
| fintech_privacy_po | GDPR-N06 | partial | partial | ✅ | 3 | 0.395 |
| fintech_privacy_po | GDPR-N07 | partial | partial | ✅ | 1 | 0.506 |
| fintech_privacy_po | GDPR-N08 | partial | partial | ✅ | 1 | 0.283 |
| fintech_privacy_po | GDPR-N09 | partial | met | ❌ | 1 | 0.385 |
| fintech_privacy_po | GDPR-N10 | missing | met | ❌ | 1 | 0.224 |
| fintech_privacy_po | GDPR-N11 | missing | missing | ✅ | 0 | 0.236 |
| fintech_privacy_po | GDPR-N12 | met | met | ✅ | 2 | 0.491 |
| fintech_privacy_po | GDPR-N13 | partial | partial | ✅ | 2 | 0.398 |
| fintech_privacy_po | GDPR-N14 | met/partial | partial | ✅ | 1 | 0.41 |
| fintech_privacy_po | GDPR-C02 | missing/partial | missing | ✅ | 0 | 0.293 |
| fintech_privacy_po | PDPB-01 | partial | partial | ✅ | 1 | 0.519 |
| fintech_privacy_po | PDPB-02 | met | met | ✅ | 2 | 0.466 |
| fintech_privacy_po | PDPB-03 | missing/partial | missing | ✅ | 0 | 0.265 |
| fintech_privacy_po | PDPB-04 | partial | met | ❌ | 1 | 0.393 |
| fintech_privacy_po | PDPB-05 | partial | partial | ✅ | 3 | 0.658 |
| fintech_privacy_po | PDPB-06 | partial | partial | ✅ | 2 | 0.424 |
| fintech_privacy_po | PDPB-07 | partial/missing | partial | ✅ | 1 | 0.484 |
| fintech_privacy_po | PDPB-08 | missing | missing | ✅ | 0 | 0.284 |
| fintech_privacy_po | PDPB-09 | missing | partial | ❌ | 1 | 0.455 |
| fintech_privacy_po | PDPB-10 | met/partial | partial | ✅ | 2 | 0.339 |
| fintech_privacy_po | PDPB-11 | missing/partial | partial | ✅ | 1 | 0.203 |
| clinic_intake_form | HIPAA-A01 | met/partial | met | ✅ | 3 | 0.389 |
| clinic_intake_form | HIPAA-A02 | partial | partial | ✅ | 3 | 0.465 |
| clinic_intake_form | HIPAA-A03 | missing | partial | ❌ | 1 | 0.272 |
| clinic_intake_form | HIPAA-A04 | missing | missing | ✅ | 0 | 0.335 |
| clinic_intake_form | PDPB-01 | partial/missing | missing | ✅ | 0 | 0.305 |
| clinic_intake_form | PDPB-03 | partial/missing | partial | ✅ | 1 | 0.35 |
| clinic_intake_form | PDPB-07 | missing | missing | ✅ | 0 | 0.271 |
| clinic_intake_form | PDPB-09 | partial/missing | partial | ✅ | 2 | 0.407 |
| clinic_intake_form | PDPB-10 | partial/missing | met | ❌ | 1 | 0.352 |
| saas_data_processi | GDPR-N13 | met | met | ✅ | 3 | 0.616 |
| saas_data_processi | GDPR-P01 | met | partial | ❌ | 4 | 0.597 |
| saas_data_processi | GDPR-P02 | met | met | ✅ | 2 | 0.768 |
| saas_data_processi | GDPR-P03 | met | met | ✅ | 2 | 0.649 |
| saas_data_processi | GDPR-P04 | partial | partial | ✅ | 2 | 0.502 |
| saas_data_processi | GDPR-P05 | met | met | ✅ | 5 | 0.738 |
| saas_data_processi | GDPR-P06 | met | met | ✅ | 3 | 0.734 |
| saas_data_processi | GDPR-P07 | missing | partial | ❌ | 0 | 0.457 |
| saas_data_processi | PDPB-05 | met/partial | partial | ✅ | 1 | 0.588 |
| saas_data_processi | PDPB-06 | met | met | ✅ | 2 | 0.489 |
| saas_data_processi | PDPB-07 | met/partial | met | ✅ | 1 | 0.536 |
| saas_data_processi | PDPB-08 | partial/missing | partial | ✅ | 2 | 0.579 |
| hipaa_notice_of_pr | HIPAA-N01 | met | met | ✅ | 2 | 0.591 |
| hipaa_notice_of_pr | HIPAA-N02 | met | partial | ❌ | 3 | 0.623 |
| hipaa_notice_of_pr | HIPAA-N03 | met | met | ✅ | 4 | 0.689 |
| hipaa_notice_of_pr | HIPAA-N04 | met | met | ✅ | 4 | 0.591 |
| hipaa_notice_of_pr | HIPAA-N05 | met | met | ✅ | 4 | 0.558 |
| hipaa_notice_of_pr | HIPAA-N06 | met | met | ✅ | 4 | 0.576 |
| hipaa_notice_of_pr | HIPAA-N07 | met | met | ✅ | 4 | 0.445 |
| hipaa_notice_of_pr | HIPAA-N08 | met | met | ✅ | 3 | 0.587 |
| urdu_privacy_notic | PDPB-01 | partial | partial | ✅ | 1 | 0.343 |
| urdu_privacy_notic | PDPB-02 | met | partial | ❌ | 2 | 0.435 |
| urdu_privacy_notic | PDPB-03 | partial/missing | partial | ✅ | 1 | 0.236 |
| urdu_privacy_notic | PDPB-04 | partial | met | ❌ | 3 | 0.322 |
| urdu_privacy_notic | PDPB-05 | missing | missing | ✅ | 0 | 0.363 |
| urdu_privacy_notic | PDPB-06 | met | partial | ❌ | 3 | 0.467 |
| urdu_privacy_notic | PDPB-07 | missing | missing | ✅ | 0 | 0.345 |
| urdu_privacy_notic | PDPB-08 | missing | missing | ✅ | 0 | 0.252 |
| urdu_privacy_notic | PDPB-09 | missing/partial | partial | ✅ | 2 | 0.32 |
| urdu_privacy_notic | PDPB-10 | missing | missing | ✅ | 0 | 0.248 |
| urdu_privacy_notic | PDPB-11 | partial/missing | partial | ✅ | 1 | 0.424 |