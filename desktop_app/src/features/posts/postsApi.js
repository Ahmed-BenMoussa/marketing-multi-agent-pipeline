import { httpClient } from "../../shared/api/httpClient";

export const postsApi = {
  // status: one of the DISPLAY_STATUSES from posts_store/store.py, or
  // undefined/null for no filter (all posts).
  listPosts: (clientId, status) => {
    const params = new URLSearchParams({ client_id: clientId });
    if (status) params.set("status", status);
    return httpClient.get(`/posts?${params.toString()}`);
  },

  // decision: "approved" | "rejected". feedback is required by the API
  // when decision === "rejected". Same endpoint post-now/postNowApi.js uses.
  validatePost: (postId, decision, feedback) =>
    httpClient.post(`/posts/${postId}/validate`, { decision, feedback: feedback || null }),

  deletePost: (postId) => httpClient.delete(`/posts/${postId}`),
};
