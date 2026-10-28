import { useEffect, useState } from "react";

export default function EmailPreferences() {
  const [activo, setActivo] = useState<boolean | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/notificaciones/preferencias", { credentials: "same-origin", signal: controller.signal })
      .then(async r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(d => setActivo(d.email_alertas_tickets))
      .catch(() => { if (!controller.signal.aborted) setError("No se pudo cargar la preferencia de correo."); });
    return () => controller.abort();
  }, []);

  async function cambiar(nuevo: boolean) {
    setGuardando(true);
    setError("");
    try {
      const respuesta = await fetch("/api/notificaciones/preferencias", {
        method: "PATCH", credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email_alertas_tickets: nuevo }),
      });
      if (!respuesta.ok) throw new Error();
      setActivo(nuevo);
    } catch { setError("No se pudo guardar. Intenta de nuevo."); }
    finally { setGuardando(false); }
  }

  return <div className="mh-preferencia-correo">
    <label><input type="checkbox" checked={activo ?? false} disabled={activo === null || guardando}
      onChange={e => void cambiar(e.target.checked)} /> Recibir alertas de tickets por correo</label>
    <p>Los avisos del centro de notificaciones siguen disponibles. Los correos de verificación y recuperación de contraseña se envían por separado.</p>
    {error && <p role="alert">{error}</p>}
  </div>;
}
