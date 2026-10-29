import { useEffect } from "react";
import type { Dispatch, RefObject, SetStateAction } from "react";

// Changes to a shared hook can alter the hook signature of mounted views.
// A full dev reload preserves ?ticket=... and avoids a stale React Refresh tree.
if (import.meta.hot) {
  import.meta.hot.accept(() => window.location.reload());
}

/** Mantiene las vistas activas sincronizadas sin interrumpir la edición. */
export default function useAutoRefresh(
  setRevision: Dispatch<SetStateAction<number>>,
  intervalMs = 5000,
  busy?: RefObject<boolean>,
) {
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === "visible" && !busy?.current) {
        setRevision((value) => value + 1);
      }
    };
    const onVisibility = () => { if (document.visibilityState === "visible") refresh(); };
    const timer = window.setInterval(refresh, intervalMs);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [setRevision, intervalMs, busy]);
}
