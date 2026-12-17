import { httpClient } from "../../shared/api/httpClient";
import { API_BASE_URL } from "../../shared/config";

export const imageLibraryApi = {
  listImages: (clientId) => httpClient.get(`/images?client_id=${encodeURIComponent(clientId)}`),

  // Not JSON -- httpClient.post always sends application/json, so file
  // upload goes straight through fetch with a FormData body instead.
  uploadImage: async (clientId, file) => {
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(
      `${API_BASE_URL}/images/upload?client_id=${encodeURIComponent(clientId)}`,
      { method: "POST", body: formData }
    );

    if (!response.ok) {
      const body = await response.text();
      throw new Error(`API error ${response.status}: ${body}`);
    }
    return response.json();
  },

  // Image URLs returned by the API are relative ("/static/images/...")
  // so they work regardless of API_BASE_URL -- this is the one place
  // that turns one into something an <img src> can load.
  toAbsoluteUrl: (relativeUrl) => `${API_BASE_URL}${relativeUrl}`,
};