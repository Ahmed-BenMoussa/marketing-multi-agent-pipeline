import React, { useState } from "react";
import { STATUS_META } from "./statusConfig";
import { imageLibraryApi } from "../image-library/imageLibraryApi";

export default function PostDetailModal({ post, actionStatus, error, onClose, onValidate, onDelete }) {
  const [showRejectForm, setShowRejectForm] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  if (!post) return null;

  const meta = STATUS_META[post.display_status] || { label: post.display_status, color: "#999" };
  // Approve/reject only make sense while the post is actually waiting on
  // the client's decision -- everywhere else (still generating, already
  // published, errored) those buttons wouldn't map to anything the API
  // can act on.
  const canValidate = post.display_status === "en_attente";
  const isBusy = actionStatus === "submitting" || actionStatus === "deleting";

  function handleApprove() {
    onValidate("approved", null);
  }

  function handleRejectSubmit(e) {
    e.preventDefault();
    if (!feedback.trim()) return;
    onValidate("rejected", feedback.trim());
  }

  function handleDeleteConfirmed() {
    onDelete(post.post_id);
  }

  return (
    <div
      onClick={onClose}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(20, 14, 8, 0.55)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 1000,
        padding: 24,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          background: "white",
          borderRadius: 12,
          maxWidth: 640,
          width: "100%",
          maxHeight: "90vh",
          overflowY: "auto",
          padding: 24,
          position: "relative",
        }}
      >
        <button
          onClick={onClose}
          aria-label="Fermer"
          style={{
            position: "absolute",
            top: 16,
            right: 16,
            border: "none",
            background: "transparent",
            fontSize: 22,
            lineHeight: 1,
            cursor: "pointer",
            color: "#8a7a68",
          }}
        >
          ×
        </button>

        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
          <span
            style={{
              fontSize: 12,
              fontWeight: 600,
              color: "white",
              background: meta.color,
              padding: "3px 10px",
              borderRadius: 12,
            }}
          >
            {meta.label}
          </span>
          <span style={{ fontSize: 13, color: "#8a7a68" }}>
            {new Date(post.created_at).toLocaleString("fr-FR")}
          </span>
        </div>

        {post.final_visual_url ? (
          <img
            src={imageLibraryApi.toAbsoluteUrl(post.final_visual_url)}
            alt="Visuel du post"
            style={{ width: "100%", borderRadius: 8, maxHeight: 360, objectFit: "cover" }}
          />
        ) : (
          <div
            style={{
              width: "100%",
              height: 220,
              borderRadius: 8,
              background: "#f0ece6",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "#a9998a",
              fontSize: 13,
            }}
          >
            Aucun visuel pour le moment
          </div>
        )}

        {post.prompt && (
          <div style={{ marginTop: 16 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: "#8a7a68", textTransform: "uppercase" }}>
              Demande initiale
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 14, color: "#4a3524" }}>{post.prompt}</p>
          </div>
        )}

        {post.trigger_reason && (
          <div
            style={{
              marginTop: 16,
              background: "#fff8e6",
              border: "1px solid #e8d9a8",
              borderRadius: 6,
              padding: "8px 12px",
            }}
          >
            <div style={{ fontSize: 12, fontWeight: 600, color: "#8a6d1a" }}>Post genere automatiquement</div>
            <p style={{ margin: "2px 0 0", fontSize: 13, color: "#5c4b12" }}>{post.trigger_reason}</p>
          </div>
        )}

        {post.generated_text && (
          <div style={{ marginTop: 16 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: "#8a7a68", textTransform: "uppercase" }}>
              Texte genere
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 15, color: "#222", whiteSpace: "pre-wrap" }}>
              {post.generated_text}
            </p>
          </div>
        )}

        {error && (
          <p style={{ color: "red", marginTop: 12 }}>Erreur : {error}</p>
        )}

        {/* Approve / reject -- only while awaiting the client's decision */}
        {canValidate && !showRejectForm && (
          <div style={{ display: "flex", gap: 8, marginTop: 20 }}>
            <button
              onClick={handleApprove}
              disabled={isBusy}
              style={{ background: "#2f9e44", color: "white", border: "none", padding: "8px 16px", borderRadius: 4, cursor: isBusy ? "default" : "pointer" }}
            >
              {actionStatus === "submitting" ? "Envoi..." : "Approuver"}
            </button>
            <button
              onClick={() => setShowRejectForm(true)}
              disabled={isBusy}
              style={{ background: "#e03131", color: "white", border: "none", padding: "8px 16px", borderRadius: 4, cursor: isBusy ? "default" : "pointer" }}
            >
              Rejeter
            </button>
          </div>
        )}

        {canValidate && showRejectForm && (
          <form onSubmit={handleRejectSubmit} style={{ marginTop: 20 }}>
            <label style={{ display: "block", marginBottom: 8, fontSize: 13 }}>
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
                disabled={!feedback.trim() || isBusy}
                style={{ background: "#e03131", color: "white", border: "none", padding: "8px 16px", borderRadius: 4, cursor: "pointer" }}
              >
                {actionStatus === "submitting" ? "Envoi..." : "Confirmer le rejet"}
              </button>
              <button type="button" onClick={() => setShowRejectForm(false)} disabled={isBusy}>
                Annuler
              </button>
            </div>
          </form>
        )}

        {/* Delete -- always available, always a two-step confirm since it's destructive */}
        <div style={{ marginTop: 24, paddingTop: 16, borderTop: "1px solid #eee" }}>
          {!confirmingDelete ? (
            <button
              onClick={() => setConfirmingDelete(true)}
              disabled={isBusy}
              style={{ background: "transparent", color: "#c0392b", border: "1px solid #c0392b", padding: "6px 14px", borderRadius: 4, cursor: isBusy ? "default" : "pointer", fontSize: 13 }}
            >
              Supprimer ce post
            </button>
          ) : (
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span style={{ fontSize: 13, color: "#4a3524" }}>Confirmer la suppression definitive ?</span>
              <button
                onClick={handleDeleteConfirmed}
                disabled={isBusy}
                style={{ background: "#c0392b", color: "white", border: "none", padding: "6px 14px", borderRadius: 4, cursor: isBusy ? "default" : "pointer", fontSize: 13 }}
              >
                {actionStatus === "deleting" ? "Suppression..." : "Oui, supprimer"}
              </button>
              <button type="button" onClick={() => setConfirmingDelete(false)} disabled={isBusy} style={{ fontSize: 13 }}>
                Annuler
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
