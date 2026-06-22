db.audit_payloads.insertOne({
  application_id: "app_9901",
  scoring_results: {
    bki_history: { score_value: 720, active_debts_count: 0 },
    antifraud_flags: { device_match: true, ip_risk_level: "low" }
  },
  created_at: new Date()
});

db.audit_payloads.createIndex({
  "scoring_results.bki_history.score_value": 1
});
