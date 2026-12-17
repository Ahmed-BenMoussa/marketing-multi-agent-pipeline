import { httpClient } from "../../shared/api/httpClient";
import { CURRENT_CLIENT_ID } from "../../shared/config";

export const postNowApi = {
  generateNow: (prompt) =>
    httpClient.post("/posts/generate-now", { client_id: CURRENT_CLIENT_ID, prompt }),

  getStatus: (postId) => httpClient.get(`/posts/${postId}/status`),

  // decision: "approved" | "rejected". feedback is required by the API
  // when decision === "rejected".
  validatePost: (postId, decision, feedback) =>
    httpClient.post(`/posts/${postId}/validate`, { decision, feedback: feedback || null }),
};