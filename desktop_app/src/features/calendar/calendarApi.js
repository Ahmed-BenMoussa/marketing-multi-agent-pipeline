import { httpClient } from "../../shared/api/httpClient";
import { CURRENT_CLIENT_ID } from "../../shared/config";

export const calendarApi = {
  listEvents: (rangeStart, rangeEnd) =>
    httpClient.get(
      `/calendar/events?client_id=${CURRENT_CLIENT_ID}&range_start=${rangeStart}&range_end=${rangeEnd}`
    ),

  createEvent: ({ title, eventDate, description, tags }) =>
    httpClient.post("/calendar/events", {
      client_id: CURRENT_CLIENT_ID,
      title,
      event_date: eventDate,
      description,
      tags: tags || [],
    }),

  createRecurringEvent: ({ title, startDate, description, tags, frequency, interval, endDate }) =>
    httpClient.post("/calendar/events/recurring", {
      client_id: CURRENT_CLIENT_ID,
      title,
      start_date: startDate,
      description,
      tags: tags || [],
      frequency,
      interval: interval || 1,
      end_date: endDate || null,
    }),

  deleteEvent: (eventId) => httpClient.delete(`/calendar/events/${eventId}`),
};
