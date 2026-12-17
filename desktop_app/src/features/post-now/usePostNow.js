import { useState, useRef, useCallback } from "react";
import { postNowApi } from "./postNowApi";

const POLL_INTERVAL_MS = 3000;

export function usePostNow() {
  // idle | starting | pending | awaiting_validation | submitting_validation
  // | regenerating | publishing | done | error
  const [status, setStatus] = useState("idle");
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const postIdRef = useRef(null);
  const pollRef = useRef(null);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const startPolling = useCallback(
    (postId) => {
      stopPolling();
      pollRef.current = setInterval(async () => {
        try {
          const data = await postNowApi.getStatus(postId);

          if (data.status === "done") {
            setResult(data);
            setStatus("done");
            stopPolling();
            return;
          }

          if (data.status === "pending_client_validation") {
            // Draft (text + visual) is ready -- show it and stop polling;
            // nothing changes server-side until the client approves/rejects.
            setResult(data);
            setStatus("awaiting_validation");
            stopPolling();
            return;
          }

          // Still working: started | pending | regenerating | publishing.
          // Surface regenerating/publishing distinctly so the UI can show
          // a more specific message; collapse started/pending into "pending".
          setStatus(
            data.status === "regenerating" || data.status === "publishing" ? data.status : "pending"
          );
        } catch (err) {
          setError(err.message);
          setStatus("error");
          stopPolling();
        }
      }, POLL_INTERVAL_MS);
    },
    [stopPolling]
  );

  const submitPrompt = useCallback(
    async (prompt) => {
      setStatus("starting");
      setError(null);
      setResult(null);
      try {
        const { post_id } = await postNowApi.generateNow(prompt);
        postIdRef.current = post_id;
        setStatus("pending");
        startPolling(post_id);
      } catch (err) {
        setError(err.message);
        setStatus("error");
      }
    },
    [startPolling]
  );

  // decision: "approved" | "rejected". feedback required by the API when
  // decision === "rejected" -- the component enforces that before calling.
  const submitValidation = useCallback(
    async (decision, feedback) => {
      const postId = postIdRef.current;
      if (!postId) return;

      setStatus("submitting_validation");
      setError(null);
      try {
        await postNowApi.validatePost(postId, decision, feedback);
        // Optimistic phase label; the next poll will confirm/correct it.
        setStatus(decision === "approved" ? "publishing" : "regenerating");
        startPolling(postId);
      } catch (err) {
        setError(err.message);
        setStatus("error");
      }
    },
    [startPolling]
  );

  return { status, result, error, submitPrompt, submitValidation };
}