import { useState, useCallback, useEffect } from "react";
import { postsApi } from "./postsApi";
import { CURRENT_CLIENT_ID } from "../../shared/config";

export function usePosts() {
  const [posts, setPosts] = useState([]);
  const [statusFilter, setStatusFilter] = useState(null); // null = "Toutes"
  const [status, setStatus] = useState("idle"); // idle | loading | ready | error
  const [error, setError] = useState(null);

  const [selectedPostId, setSelectedPostId] = useState(null);
  const [actionStatus, setActionStatus] = useState("idle"); // idle | submitting | deleting | error

  const refresh = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const data = await postsApi.listPosts(CURRENT_CLIENT_ID, statusFilter);
      setPosts(data.posts);
      setStatus("ready");
    } catch (err) {
      setError(err.message);
      setStatus("error");
    }
  }, [statusFilter]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const selectedPost = posts.find((p) => p.post_id === selectedPostId) || null;

  const openPost = useCallback((postId) => {
    setSelectedPostId(postId);
    setActionStatus("idle");
    setError(null);
  }, []);

  const closePost = useCallback(() => {
    setSelectedPostId(null);
    setActionStatus("idle");
  }, []);

  const validatePost = useCallback(
    async (decision, feedback) => {
      if (!selectedPostId) return;
      setActionStatus("submitting");
      setError(null);
      try {
        await postsApi.validatePost(selectedPostId, decision, feedback);
        setActionStatus("idle");
        closePost();
        await refresh();
      } catch (err) {
        setError(err.message);
        setActionStatus("error");
      }
    },
    [selectedPostId, closePost, refresh]
  );

  const deletePost = useCallback(
    async (postId) => {
      setActionStatus("deleting");
      setError(null);
      try {
        await postsApi.deletePost(postId);
        setActionStatus("idle");
        closePost();
        await refresh();
      } catch (err) {
        setError(err.message);
        setActionStatus("error");
      }
    },
    [closePost, refresh]
  );

  return {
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
  };
}
