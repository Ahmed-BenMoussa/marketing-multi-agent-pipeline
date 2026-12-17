import React, { useState, useMemo } from "react";
import { useCalendarEvents } from "./useCalendarEvents";
import EventFormModal from "./EventFormModal";

const MONTH_NAMES_FR = [
  "Janvier", "Fevrier", "Mars", "Avril", "Mai", "Juin",
  "Juillet", "Aout", "Septembre", "Octobre", "Novembre", "Decembre",
];

const WEEKDAY_LABELS_FR = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];

// Formats a Date as a local YYYY-MM-DD string WITHOUT going through UTC.
// `date.toISOString()` converts to UTC first, so at local midnight in any
// UTC+ timezone (e.g. Tunisia, UTC+1) it rolls back to the previous day --
// that was the source of the "shows day-1" bug. This builds the string
// straight from the Date's own local year/month/day, so it always matches
// what the calendar cell actually represents.
function toLocalDateString(date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function getMonthRange(year, month) {
  const start = toLocalDateString(new Date(year, month, 1));
  const end = toLocalDateString(new Date(year, month + 1, 0));
  return { start, end };
}

export default function CalendarView() {
  const today = new Date();
  // Both are now mutable so the client can navigate to any month/year --
  // not just view the current one.
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth());
  const [selectedDate, setSelectedDate] = useState(null);

  const { start, end } = useMemo(() => getMonthRange(year, month), [year, month]);
  const { events, loading, refresh } = useCalendarEvents(start, end);

  const eventsByDate = useMemo(() => {
    const map = {};
    events.forEach((e) => {
      map[e.event_date] = map[e.event_date] || [];
      map[e.event_date].push(e);
    });
    return map;
  }, [events]);

  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const days = Array.from({ length: daysInMonth }, (_, i) => i + 1);

  // Blank leading cells so day 1 lands under the correct weekday column
  // (getDay() is 0=Sunday..6=Saturday; French weeks start Monday).
  const firstWeekday = new Date(year, month, 1).getDay();
  const leadingBlanks = (firstWeekday + 6) % 7;

  function goToPreviousMonth() {
    if (month === 0) {
      setMonth(11);
      setYear((y) => y - 1);
    } else {
      setMonth((m) => m - 1);
    }
  }

  function goToNextMonth() {
    if (month === 11) {
      setMonth(0);
      setYear((y) => y + 1);
    } else {
      setMonth((m) => m + 1);
    }
  }

  function goToToday() {
    setYear(today.getFullYear());
    setMonth(today.getMonth());
  }

  const isCurrentMonth = year === today.getFullYear() && month === today.getMonth();

  return (
    <div>
      <h2>Calendrier</h2>

      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 16 }}>
        <button onClick={goToPreviousMonth} aria-label="Mois precedent" style={{ padding: "4px 10px" }}>
          ‹
        </button>

        <div style={{ fontWeight: 600, fontSize: 18, minWidth: 180, textAlign: "center" }}>
          {MONTH_NAMES_FR[month]} {year}
        </div>

        <button onClick={goToNextMonth} aria-label="Mois suivant" style={{ padding: "4px 10px" }}>
          ›
        </button>

        {!isCurrentMonth && (
          <button onClick={goToToday} style={{ marginLeft: 8 }}>
            Aujourd'hui
          </button>
        )}

        {loading && <span style={{ marginLeft: 12, color: "#888" }}>Chargement...</span>}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 4, marginBottom: 4 }}>
        {WEEKDAY_LABELS_FR.map((label) => (
          <div key={label} style={{ fontSize: 12, fontWeight: 600, color: "#888", textAlign: "center" }}>
            {label}
          </div>
        ))}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 4 }}>
        {Array.from({ length: leadingBlanks }, (_, i) => (
          <div key={`blank-${i}`} />
        ))}

        {days.map((day) => {
          const dateStr = toLocalDateString(new Date(year, month, day));
          const dayEvents = eventsByDate[dateStr] || [];
          const isToday = isCurrentMonth && day === today.getDate();
          return (
            <div
              key={day}
              onClick={() => setSelectedDate(dateStr)}
              style={{
                border: isToday ? "2px solid #1c7ed6" : "1px solid #e0e0e0",
                borderRadius: 6,
                padding: 8,
                minHeight: 70,
                cursor: "pointer",
              }}
            >
              <div style={{ fontWeight: 600 }}>{day}</div>
              {dayEvents.map((e) => (
                <div
                  key={e.id}
                  title={e.title}
                  style={{
                    fontSize: 11,
                    marginTop: 4,
                    padding: "2px 4px",
                    borderRadius: 4,
                    background: e.source === "google_calendar_tunisia" ? "#ffe8cc" : "#d0ebff",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {e.title}
                </div>
              ))}
            </div>
          );
        })}
      </div>

      {selectedDate && (
        <EventFormModal
          selectedDate={selectedDate}
          onClose={() => setSelectedDate(null)}
          onCreated={refresh}
        />
      )}
    </div>
  );
}