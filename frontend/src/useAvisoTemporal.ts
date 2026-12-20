import { useEffect, useState } from "react";

export function useAvisoTemporal() {
    const [aviso, setAviso] = useState("");

    useEffect(() => {
        if (!aviso) return;
        const timer = window.setTimeout(() => setAviso(""), 6500);
        return () => window.clearTimeout(timer);
    }, [aviso]);

    return [aviso, setAviso] as const;
}
