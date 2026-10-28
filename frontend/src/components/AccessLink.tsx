import { useState } from "react";
import type { FormEvent } from "react";

export type AccessLinkData = { token: string; tipo: "VERIFICACION" | "RESET" };

export default function AccessLink({ data, onDone }: { data: AccessLinkData; onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== confirm) { setError("Las contraseñas no coinciden."); return; }
    setBusy(true); setError("");
    try {
      const response = await fetch("/api/auth/complete-access-link", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: data.token, tipo: data.tipo, nueva: password }),
      });
      if (!response.ok) {
        const result = await response.json().catch(() => null);
        throw new Error(typeof result?.detail === "string" ? result.detail : "El enlace no pudo usarse.");
      }
      setPassword(""); setConfirm(""); setDone(true);
    } catch (err) { setError(err instanceof Error ? err.message : "No se pudo completar la operación."); }
    finally { setBusy(false); }
  }

  return <main className="contenedor"><section className="tarjeta acceso">
    <div className="marca"><div className="marca-icono">MH</div><span>Sistema de tickets MH.</span></div>
    <h1>{data.tipo === "VERIFICACION" ? "Verificar correo" : "Nueva contraseña"}</h1>
    {done ? <><p className="alerta" role="status">Tu contraseña quedó establecida. Ya podés iniciar sesión.</p><button className="boton-primario" onClick={onDone}>Ir al inicio de sesión</button></> : <>
      <p className="subtitulo">{data.tipo === "VERIFICACION" ? "Confirmá tu correo y elegí una contraseña para activar tu acceso." : "Elegí una nueva contraseña para tu cuenta."}</p>
      <form onSubmit={(event) => void submit(event)}>
        <label htmlFor="access-password">Contraseña nueva</label>
        <input id="access-password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={password} onChange={(e) => setPassword(e.target.value)} />
        <label htmlFor="access-confirm">Confirmar contraseña</label>
        <input id="access-confirm" type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <p className="ayuda">Usá entre 12 y 128 caracteres. El enlace vence y solo puede utilizarse una vez.</p>
        {error && <p className="alerta error" role="alert">{error} Si venció, solicitá otro enlace desde el inicio de sesión.</p>}
        <button className="boton-primario" type="submit" disabled={busy}>{busy ? "Guardando..." : "Establecer contraseña"}</button>
      </form>
      <button className="boton-secundario" type="button" onClick={onDone}>Volver al inicio de sesión</button>
    </>}
  </section></main>;
}
