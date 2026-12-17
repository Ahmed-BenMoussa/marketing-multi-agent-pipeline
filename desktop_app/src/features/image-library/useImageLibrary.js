import { useState, useCallback, useEffect } from "react";
import { imageLibraryApi } from "./imageLibraryApi";
import { CURRENT_CLIENT_ID } from "../../shared/config";

export function useImageLibrary() {
  const [images, setImages] = useState([]);
  const [status, setStatus] = useState("idle"); // idle | loading | ready | error
  const [error, setError] = useState(null);
  const [uploadStatus, setUploadStatus] = useState("idle"); // idle | uploading | error

  const refresh = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const data = await imageLibraryApi.listImages(CURRENT_CLIENT_ID);
      setImages(data.images);
      setStatus("ready");
    } catch (err) {
      setError(err.message);
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const uploadImage = useCallback(
    async (file) => {
      setUploadStatus("uploading");
      setError(null);
      try {
        await imageLibraryApi.uploadImage(CURRENT_CLIENT_ID, file);
        setUploadStatus("idle");
        // New image won't have tags yet (Agent1 hasn't run) -- refresh
        // so it shows up immediately with an "en attente" badge rather
        // than silently missing until the next manual reload.
        await refresh();
      } catch (err) {
        setError(err.message);
        setUploadStatus("error");
      }
    },
    [refresh]
  );

  return { images, status, error, uploadStatus, uploadImage, refresh };
}