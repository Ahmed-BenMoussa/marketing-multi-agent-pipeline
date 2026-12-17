import React, { useState } from "react";
import Sidebar from "./Sidebar";
import CalendarView from "../features/calendar/CalendarView";
import PostNowPanel from "../features/post-now/PostNowPanel";
import ImageLibraryView from "../features/image-library/ImageLibraryView";
import PostsView from "../features/posts/PostsView";

// Maps a sidebar item id to the feature component it should render.
// Adding a feature: add its component here + a line in sidebarConfig.js.
const FEATURE_COMPONENTS = {
  calendar: CalendarView,
  "post-now": PostNowPanel,
  "image-library": ImageLibraryView,
  posts: PostsView,
};

export default function MainLayout() {
  const [activeId, setActiveId] = useState("calendar");
  const ActiveFeature = FEATURE_COMPONENTS[activeId];

  return (
    <div style={{ display: "flex", height: "100vh" }}>
      <Sidebar activeId={activeId} onSelect={setActiveId} />
      <main style={{ flex: 1, padding: 24, overflow: "auto" }}>
        <ActiveFeature />
      </main>
    </div>
  );
}