import React, { useState } from "react";
import { usePostNow } from "./usePostNow";
import { imageLibraryApi } from "../image-library/imageLibraryApi";

export default function PostNowPanel() {
  const [prompt, setPrompt] = useState("");
  const [showRejectForm, setShowRejectForm] = useState(false);
  const [feedback, setFeedback] = useState("");
  const { status, result, error, submitPrompt, submitValidation } = usePostNow();

  function handleSubmit(e) {
    e.preventDefault();
    if (prompt.trim()) submitPrompt(prompt.trim());
  }

  function handleApprove() {
    submitValidation("approved", null);
  }

  function handleRejectSubmit(e) {
    e.preventDefault();
    if (!feedback.trim()) return;
    submitValidation("rejected", feedback.trim());
    setShowRejectForm(false);
    setFeedback("");
  }

  const isBusy = ["starting", "pending", "submitting_validation", "regenerating", "publishing"].includes(status);
  const showDraft = (status === "awaiting_validation" || status === "done") && result;
  // The client only ever sees the approve/reject buttons + feedback field
  // once a draft (image + text) has actually been shown, and only while
  // it's still awaiting their decision.
  const showValidationControls = status === "awaiting_validation";

  return (
    <div style={{ maxWidth: 600 }}>
      <h2>Creer un post maintenant</h2>
      <p>Decris ce que tu veux publier, les agents s'occupent du reste.</p>

      <form onSubmit={handleSubmit}>
        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Ex: Fais un post sur les vendanges de cette semaine..."
          rows={4}
          style={{ width: "100%", padding: 8 }}
        />
        <button type="submit" disabled={isBusy} style={{ marginTop: 8 }}>
          {status === "pending" ? "Generation en cours..." : "Generer"}
        </button>
      </form>

      {status === "starting" && <p>Envoi de la demande...</p>}
      {status === "pending" && <p>Les agents travaillent sur ta demande...</p>}
      {status === "regenerating" && <p>Les agents retravaillent le post suite a ton retour...</p>}
      {status === "publishing" && <p>Post approuve — publication en cours...</p>}
      {status === "submitting_validation" && <p>Envoi de ta decision...</p>}
      {status === "error" && <p style={{ color: "red" }}>Erreur: {error}</p>}

      {showDraft && (
        <div style={{ marginTop: 16, padding: 12, border: "1px solid #e0e0e0", borderRadius: 8 }}>
          <h4>{status === "done" ? "Post publie" : "Proposition de post"}</h4>

          {result.final_visual_url && (
            <img src={imageLibraryApi.toAbsoluteUrl(result.final_visual_url)} alt="Visuel genere" style={{ maxWidth: "100%" }} />
          )}
          <p>{result.generated_text}</p>

          {showValidationControls && !showRejectForm && (
            <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
              <button
                onClick={handleApprove}
                style={{ background: "#2f9e44", color: "white", border: "none", padding: "8px 16px", borderRadius: 4, cursor: "pointer" }}
              >
                Approuver
              </button>
              <button
                onClick={() => setShowRejectForm(true)}
                style={{ background: "#e03131", color: "white", border: "none", padding: "8px 16px", borderRadius: 4, cursor: "pointer" }}
              >
                Rejeter
              </button>
            </div>
          )}

          {showValidationControls && showRejectForm && (
            <form onSubmit={handleRejectSubmit} style={{ marginTop: 12 }}>
              <label style={{ display: "block", marginBottom: 8 }}>
                Explique ce qui ne va pas (obligatoire) :
                <textarea
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  rows={3}
                  required
                  style={{ width: "100%", marginTop: 4, padding: 8 }}
                />
              </label>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="submit"
                  disabled={!feedback.trim()}
                  style={{ background: "#e03131", color: "white", border: "none", padding: "8px 16px", borderRadius: 4, cursor: "pointer" }}
                >
                  Confirmer le rejet
                </button>
                <button type="button" onClick={() => setShowRejectForm(false)}>
                  Annuler
                </button>
              </div>
            </form>
          )}
        </div>
      )}
    </div>
  );
}