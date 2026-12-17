import React from "react";
import { usePosts } from "./usePosts";
import { STATUS_FILTERS, STATUS_META } from "./statusConfig";
import PostDetailModal from "./PostDetailModal";
import { imageLibraryApi } from "../image-library/imageLibraryApi";

export default function PostsView() {
  const {
    posts,
    statusFilter,
    setStatusFilter,
    status,
    error,
    refresh,
    selectedPost,
    openPost,
    closePost,
    actionStatus,
    validatePost,
    deletePost,
  } = usePosts();

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div>
          <h2>Publications</h2>
          <p>Historique de tous les posts, avec leur etat. Cliquez sur un post pour l'ouvrir.</p>
        </div>
        <button onClick={refresh} style={{ padding: "6px 12px" }}>
          Actualiser
        </button>
      </div>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "16px 0" }}>
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.label}
            onClick={() => setStatusFilter(f.value)}
            style={{
              padding: "6px 14px",
              borderRadius: 16,
              border: "1px solid #d8d0c5",
              background: statusFilter === f.value ? "#7A4B2A" : "white",
              color: statusFilter === f.value ? "white" : "#4a3524",
              cursor: "pointer",
              fontSize: 13,
              fontWeight: statusFilter === f.value ? 600 : 400,
            }}
          >
            {f.label}
          </button>
        ))}
      </div>

      {status === "loading" && <p>Chargement...</p>}
      {status === "error" && <p style={{ color: "red" }}>Erreur : {error}</p>}

      {status === "ready" && posts.length === 0 && <p>Aucune publication dans cette categorie.</p>}

      {status === "ready" && posts.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {posts.map((post) => (
            <PostRow key={post.post_id} post={post} onClick={() => openPost(post.post_id)} />
          ))}
        </div>
      )}

      {selectedPost && (
        <PostDetailModal
          post={selectedPost}
          actionStatus={actionStatus}
          error={actionStatus === "error" ? error : null}
          onClose={closePost}
          onValidate={validatePost}
          onDelete={deletePost}
        />
      )}
    </div>
  );
}

function PostRow({ post, onClick }) {
  const meta = STATUS_META[post.display_status] || { label: post.display_status, color: "#999" };

  return (
    <div
      onClick={onClick}
      style={{
        display: "flex",
        gap: 12,
        border: "1px solid #e0e0e0",
        borderRadius: 8,
        padding: 12,
        alignItems: "flex-start",
        cursor: "pointer",
      }}
    >
      {post.final_visual_url ? (
        <img
          src={imageLibraryApi.toAbsoluteUrl(post.final_visual_url)}
          alt=""
          style={{ width: 64, height: 64, objectFit: "cover", borderRadius: 6, flexShrink: 0 }}
        />
      ) : (
        <div
          style={{
            width: 64,
            height: 64,
            borderRadius: 6,
            background: "#f0ece6",
            flexShrink: 0,
          }}
        />
      )}

      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
          <span style={{ fontSize: 13, color: "#8a7a68" }}>
            {new Date(post.created_at).toLocaleString("fr-FR")}
          </span>
          <span
            style={{
              fontSize: 11,
              fontWeight: 600,
              color: "white",
              background: meta.color,
              padding: "2px 9px",
              borderRadius: 10,
              whiteSpace: "nowrap",
            }}
          >
            {meta.label}
          </span>
        </div>

        {post.prompt && (
          <div style={{ fontSize: 13, color: "#4a3524", marginTop: 4 }}>
            <strong>Demande : </strong>
            {post.prompt}
          </div>
        )}

        {post.trigger_reason && (
          <div style={{ fontSize: 12, color: "#8a6d1a", marginTop: 4 }}>
            ⚡ Auto : {post.trigger_reason}
          </div>
        )}

        {post.generated_text && (
          <div
            style={{
              fontSize: 13,
              color: "#333",
              marginTop: 4,
              overflow: "hidden",
              textOverflow: "ellipsis",
              display: "-webkit-box",
              WebkitLineClamp: 2,
              WebkitBoxOrient: "vertical",
            }}
          >
            {post.generated_text}
          </div>
        )}
      </div>
    </div>
  );
}
