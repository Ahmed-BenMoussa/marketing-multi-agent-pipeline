import React, { useRef } from "react";
import { useImageLibrary } from "./useImageLibrary";
import { imageLibraryApi } from "./imageLibraryApi";

export default function ImageLibraryView() {
  const { images, status, error, uploadStatus, uploadImage } = useImageLibrary();
  const fileInputRef = useRef(null);

  function handleFileChange(e) {
    const file = e.target.files?.[0];
    if (file) uploadImage(file);
    // Reset so selecting the same filename twice in a row still fires onChange.
    e.target.value = "";
  }

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <h2>Galerie</h2>
          <p>Toutes les images du client, avec leurs etiquettes generees par Agent 1.</p>
        </div>

        <div>
          <input
            ref={fileInputRef}
            type="file"
            accept=".jpg,.jpeg,.png,.webp"
            style={{ display: "none" }}
            onChange={handleFileChange}
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploadStatus === "uploading"}
            style={{
              background: "#7A4B2A",
              color: "white",
              border: "none",
              padding: "8px 16px",
              borderRadius: 4,
              cursor: uploadStatus === "uploading" ? "default" : "pointer",
            }}
          >
            {uploadStatus === "uploading" ? "Ajout en cours..." : "+ Ajouter une image"}
          </button>
        </div>
      </div>

      {status === "loading" && <p>Chargement de la galerie...</p>}
      {status === "error" && <p style={{ color: "red" }}>Erreur : {error}</p>}
      {uploadStatus === "error" && <p style={{ color: "red" }}>Echec de l'ajout : {error}</p>}

      {status === "ready" && images.length === 0 && (
        <p>Aucune image pour le moment. Ajoutez-en une pour commencer.</p>
      )}

      {status === "ready" && images.length > 0 && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))",
            gap: 16,
            marginTop: 20,
          }}
        >
          {images.map((img) => (
            <ImageCard key={img.image_name} image={img} />
          ))}
        </div>
      )}
    </div>
  );
}

function ImageCard({ image }) {
  return (
    <div style={{ border: "1px solid #e0e0e0", borderRadius: 8, overflow: "hidden" }}>
      <div style={{ position: "relative", background: "#f5f5f5", aspectRatio: "1 / 1" }}>
        <img
          src={imageLibraryApi.toAbsoluteUrl(image.url)}
          alt={image.image_name}
          style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
        />
        {!image.is_labeled && (
          <span
            style={{
              position: "absolute",
              top: 8,
              left: 8,
              background: "#e8a33d",
              color: "white",
              fontSize: 11,
              fontWeight: 600,
              padding: "3px 8px",
              borderRadius: 12,
            }}
          >
            En attente d'etiquetage
          </span>
        )}
      </div>

      <div style={{ padding: 10 }}>
        <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4, wordBreak: "break-all" }}>
          {image.image_name}
        </div>

        {image.is_labeled ? (
          <>
            {image.category && (
              <div style={{ fontSize: 12, color: "#7A4B2A", marginBottom: 4 }}>{image.category}</div>
            )}
            <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
              {image.tags.map((tag) => (
                <span
                  key={tag}
                  style={{
                    fontSize: 11,
                    background: "#f0ece6",
                    color: "#5c4630",
                    padding: "2px 7px",
                    borderRadius: 10,
                  }}
                >
                  {tag}
                </span>
              ))}
            </div>
          </>
        ) : (
          <div style={{ fontSize: 12, color: "#999" }}>Sera etiquetee au prochain passage d'Agent 1</div>
        )}
      </div>
    </div>
  );
}