import React, { useState } from "react";
import RecurringEventOptions from "./RecurringEventOptions";
import { calendarApi } from "./calendarApi";

export default function EventFormModal({ selectedDate, onClose, onCreated }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [isRecurring, setIsRecurring] = useState(false);
  const [recurrence, setRecurrence] = useState({
    frequency: "weekly",
    interval: 1,
    endDate: null,
  });
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitting(true);
    try {
      if (isRecurring) {
        await calendarApi.createRecurringEvent({
          title,
          startDate: selectedDate,
          description,
          frequency: recurrence.frequency,
          interval: recurrence.interval,
          endDate: recurrence.endDate,
        });
      } else {
        await calendarApi.createEvent({ title, eventDate: selectedDate, description });
      }
      onCreated();
      onClose();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <form
        onClick={(e) => e.stopPropagation()}
        onSubmit={handleSubmit}
        style={{ background: "white", padding: 24, borderRadius: 8, width: 360 }}
      >
        <h3>Nouvel evenement — {selectedDate}</h3>

        <label style={{ display: "block", marginBottom: 8 }}>
          Titre
          <input value={title} onChange={(e) => setTitle(e.target.value)} required style={{ width: "100%" }} />
        </label>

        <label style={{ display: "block", marginBottom: 8 }}>
          Description
          <textarea value={description} onChange={(e) => setDescription(e.target.value)} style={{ width: "100%" }} />
        </label>

        <label style={{ display: "block" }}>
          <input
            type="checkbox"
            checked={isRecurring}
            onChange={(e) => setIsRecurring(e.target.checked)}
          />
          {" "}Evenement cyclique
        </label>

        {isRecurring && (
          <RecurringEventOptions value={recurrence} onChange={setRecurrence} />
        )}

        <div style={{ marginTop: 16, display: "flex", justifyContent: "flex-end", gap: 8 }}>
          <button type="button" onClick={onClose}>Annuler</button>
          <button type="submit" disabled={submitting}>
            {submitting ? "Creation..." : "Creer"}
          </button>
        </div>
      </form>
    </div>
  );
}
