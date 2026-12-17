import React from "react";

// Sub-form shown inside EventFormModal when the client checks "repeat this event".
export default function RecurringEventOptions({ value, onChange }) {
  const { frequency, interval, endDate } = value;

  return (
    <div style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid #eee" }}>
      <label style={{ display: "block", marginBottom: 8 }}>
        Repeter :
        <select
          value={frequency}
          onChange={(e) => onChange({ ...value, frequency: e.target.value })}
          style={{ marginLeft: 8 }}
        >
          <option value="daily">Tous les jours</option>
          <option value="weekly">Toutes les semaines</option>
          <option value="monthly">Tous les mois</option>
          <option value="yearly">Tous les ans</option>
        </select>
      </label>

      <label style={{ display: "block", marginBottom: 8 }}>
        Tous les
        <input
          type="number"
          min={1}
          value={interval}
          onChange={(e) => onChange({ ...value, interval: Number(e.target.value) })}
          style={{ width: 50, margin: "0 8px" }}
        />
        occurrence(s)
      </label>

      <label style={{ display: "block" }}>
        Jusqu'au (optionnel) :
        <input
          type="date"
          value={endDate || ""}
          onChange={(e) => onChange({ ...value, endDate: e.target.value })}
          style={{ marginLeft: 8 }}
        />
      </label>
    </div>
  );
}
