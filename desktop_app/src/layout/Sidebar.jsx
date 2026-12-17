import React from "react";
import { SIDEBAR_ITEMS } from "./sidebarConfig";

export default function Sidebar({ activeId, onSelect }) {
  return (
    <nav style={{ width: 220, borderRight: "1px solid #e0e0e0", padding: "16px 0" }}>
      {SIDEBAR_ITEMS.map((item) => (
        <button
          key={item.id}
          onClick={() => onSelect(item.id)}
          style={{
            display: "block",
            width: "100%",
            textAlign: "left",
            padding: "10px 20px",
            background: item.id === activeId ? "#f0f0f0" : "transparent",
            border: "none",
            cursor: "pointer",
            fontWeight: item.id === activeId ? 600 : 400,
          }}
        >
          {item.label}
        </button>
      ))}
    </nav>
  );
}
