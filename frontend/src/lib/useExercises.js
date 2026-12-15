import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@clerk/react";
import { useApi } from "@/lib/api";

const keyFor = (userId) => `vpt-exercises-${userId}`;

// Exercises with an on-device copy so the app opens instantly and offline,
// refreshed from the server on open and whenever the app returns to the foreground.
export function useExercises() {
  const api = useApi();
  const { userId } = useAuth();
  const [items, setItems] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(keyFor(userId))) || null;
    } catch {
      return null;
    }
  });
  const [loadError, setLoadError] = useState(false);

  const load = useCallback(() => {
    setLoadError(false);
    return api("get", "/exercises").then((xs) => {
      setItems(xs);
      return xs;
    }).catch(() => {
      setItems((cur) => {
        if (cur === null) setLoadError(true);
        return cur;
      });
      return null;
    });
  }, [api]);

  useEffect(() => {
    if (items) localStorage.setItem(keyFor(userId), JSON.stringify(items));
  }, [items, userId]);

  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible") load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [load]);

  return { items, setItems, loadError, load };
}
