
import { useEffect, useState } from "react";
import Dashboard from "./components/Dashboard";
import AccessLink from "./components/AccessLink";
import type { AccessLinkData } from "./components/AccessLink";
import type { FormEvent } from "react";
import "./App.css";

// Datos que devuelve GET /api/auth/me
type Usuario = {
  id: number;
  nombre_completo: string;
  correo_electronico: string;
  puesto_nombre?: string | null;
  area_nombre?: string | null;
  roles: string[];
  debe_cambiar_password: boolean;
};

function validarUsuario(datos: unknown): Usuario {
  if (!datos || typeof datos !== "object") throw new Error("La sesión devolvió un perfil inesperado.");
  const usuario = datos as Record<string, unknown>;
  if (typeof usuario.id !== "number" || !Number.isSafeInteger(usuario.id) ||
      typeof usuario.nombre_completo !== "string" ||
      typeof usuario.correo_electronico !== "string" ||
      !Array.isArray(usuario.roles) || !usuario.roles.every((rol) => typeof rol === "string")) {
    throw new Error("La sesión devolvió un perfil inesperado.");
  }
  return usuario as Usuario;
}

// Obtener un mensaje de error desde FastAPI.
async function obtenerError(respuesta: Response): Promise<string> {
  const datos = await respuesta.json().catch(() => null);

  if (datos && typeof datos.detail === "string") {
    return datos.detail;
  }

  return `Error HTTP ${respuesta.status}`;
}

function leerEnlaceAcceso(): AccessLinkData | null {
  if (!window.location.hash.startsWith("#/acceso?")) return null;
  const params = new URLSearchParams(window.location.hash.slice("#/acceso?".length));
  const tipo = params.get("tipo");
  const token = params.get("token");
  if (!token || (tipo !== "verificacion" && tipo !== "reset")) return null;
  return { token, tipo: tipo.toUpperCase() as AccessLinkData["tipo"] };
}

function App() {
  const [accessLink, setAccessLink] = useState<AccessLinkData | null>(() => leerEnlaceAcceso());
  const [recovering, setRecovering] = useState(false);
  // Usuario que tiene una sesion activa.
  const [usuario, setUsuario] = useState<Usuario | null>(null);

  // Datos del formulario de inicio de sesion.
  const [correo, setCorreo] = useState("");
  const [contrasena, setContrasena] = useState("");

  // Datos para el cambio de contrasena.
  const [actual, setActual] = useState("");
  const [nueva, setNueva] = useState("");
  const [confirmacion, setConfirmacion] = useState("");

  // Estados de la interfaz.
  const [revisando, setRevisando] = useState(true);
  const [procesando, setProcesando] = useState(false);
  const [mostrarContrasena, setMostrarContrasena] = useState(false);
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [bloqueo, setBloqueo] = useState<{ correo: string; hasta: number } | null>(() => {
    try { return JSON.parse(sessionStorage.getItem("login-bloqueo") || "null"); } catch { return null; }
  });
  const [ahora, setAhora] = useState(Date.now());
  const correoNormalizado = correo.trim().toLowerCase();
  const segundosBloqueo = bloqueo?.correo === correoNormalizado
    ? Math.max(0, Math.ceil((bloqueo.hasta - ahora) / 1000)) : 0;

  useEffect(() => {
    if (!bloqueo) return;
    const timer = window.setInterval(() => setAhora(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [bloqueo]);

  useEffect(() => {
    if (accessLink) window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }, [accessLink]);

  useEffect(() => {
    function alCambiarEnlace() {
      const enlace = leerEnlaceAcceso();
      if (enlace) setAccessLink(enlace);
    }
    window.addEventListener("hashchange", alCambiarEnlace);
    return () => window.removeEventListener("hashchange", alCambiarEnlace);
  }, []);

  useEffect(() => {
    if (!aviso) return;
    const timer = window.setTimeout(() => setAviso(""), 4000);
    return () => window.clearTimeout(timer);
  }, [aviso]);

  // ==========================================
  // 1. RECUPERAR SESION AL ABRIR REACT
  // ==========================================

  useEffect(() => {
    const controller = new AbortController();

    async function comprobarSesion() {
      try {
        const respuesta = await fetch("/api/auth/me", {
          credentials: "same-origin",
          signal: controller.signal,
        });

        if (respuesta.status === 401) {
          setUsuario(null);
          return;
        }

        if (!respuesta.ok) {
          throw new Error(await obtenerError(respuesta));
        }

        const datos = validarUsuario(await respuesta.json());

        if (!controller.signal.aborted) {
          setUsuario(datos);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "No se pudo conectar con el servidor."
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setRevisando(false);
        }
      }
    }

    void comprobarSesion();

    return () => controller.abort();
  }, []);

  // ==========================================
  // 2. INICIAR SESION
  // ==========================================

  async function iniciarSesion(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (segundosBloqueo > 0) return;

    setProcesando(true);
    setError("");
    setAviso("");

    try {
      const respuesta = await fetch("/api/auth/login", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          correo_electronico: correo.trim().toLowerCase(),
          contrasena: contrasena,
        }),
      });

      if (!respuesta.ok) {
        if (respuesta.status === 429) {
          const segundos = Number(respuesta.headers.get("Retry-After"));
          const hasta = Date.now() + (Number.isFinite(segundos) && segundos > 0 ? segundos : 3600) * 1000;
          const nuevoBloqueo = { correo: correoNormalizado, hasta };
          setBloqueo(nuevoBloqueo);
          sessionStorage.setItem("login-bloqueo", JSON.stringify(nuevoBloqueo));
        }
        throw new Error(await obtenerError(respuesta));
      }

      // El backend guarda la sesion en una cookie HttpOnly.
      // React NO necesita leer ni almacenar el token.
      const perfil = await fetch("/api/auth/me", {
        credentials: "same-origin",
      });

      if (!perfil.ok) {
        throw new Error(await obtenerError(perfil));
      }

      const datos = validarUsuario(await perfil.json());

      setUsuario(datos);
      setBloqueo(null);
      sessionStorage.removeItem("login-bloqueo");
      setContrasena("");
      setAviso("Sesion iniciada correctamente.");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo iniciar sesion."
      );
    } finally {
      setProcesando(false);
    }
  }

  async function solicitarAcceso(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    setProcesando(true); setError(""); setAviso("");
    try {
      const respuesta = await fetch("/api/auth/request-access-link", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ correo_electronico: correo.trim().toLowerCase() }),
      });
      if (!respuesta.ok) throw new Error(await obtenerError(respuesta));
      setAviso("Si la cuenta está activa, se procesará la solicitud de enlace.");
      setRecovering(false);
    } catch (err) { setError(err instanceof Error ? err.message : "No se pudo solicitar el enlace."); }
    finally { setProcesando(false); }
  }

  // ==========================================
  // 3. CAMBIAR CONTRASENA
  // ==========================================

  async function cambiarContrasena(
    evento: FormEvent<HTMLFormElement>
  ) {
    evento.preventDefault();
    setError("");
    setAviso("");

    if (nueva.length < 12) {
      setError("La nueva contrasena debe tener al menos 12 caracteres.");
      return;
    }

    if (nueva !== confirmacion) {
      setError("Las nuevas contrasenas no coinciden.");
      return;
    }

    setProcesando(true);

    try {
      const respuesta = await fetch("/api/auth/change-password", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          actual,
          nueva,
        }),
      });

      if (!respuesta.ok) {
        throw new Error(await obtenerError(respuesta));
      }

      // Obtener nuevamente los datos actualizados.
      const perfil = await fetch("/api/auth/me", {
        credentials: "same-origin",
      });

      if (!perfil.ok) {
        throw new Error(await obtenerError(perfil));
      }

      const datos: Usuario = await perfil.json();

      setUsuario(datos);
      setActual("");
      setNueva("");
      setConfirmacion("");
      setAviso("Contrasena actualizada correctamente.");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo actualizar la contrasena."
      );
    } finally {
      setProcesando(false);
    }
  }

  // ==========================================
  // 4. CERRAR SESION
  // ==========================================

  async function cerrarSesion() {
    setProcesando(true);
    setError("");
    setAviso("");

    try {
      const respuesta = await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
      });

      if (!respuesta.ok) {
        throw new Error(await obtenerError(respuesta));
      }

      setUsuario(null);
      try { window.sessionStorage.removeItem(`mh-ticket-draft-${usuario?.id}`); } catch { /* sin almacenamiento */ }
      setCorreo("");
      setContrasena("");
      setActual("");
      setNueva("");
      setConfirmacion("");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo cerrar sesion."
      );
    } finally {
      setProcesando(false);
    }
  }

  // ==========================================
  // 5. CARGA INICIAL
  // ==========================================

  if (accessLink) {
    return <AccessLink data={accessLink} onDone={() => window.location.reload()} />;
  }

  if (revisando) {
    return (
      <main className="contenedor">
        <div className="tarjeta acceso">
          <h2>Sistema de Tickets</h2>
          <p>Verificando tu sesion...</p>
        </div>
      </main>
    );
  }

  // ==========================================
  // 6. PANTALLA DE INICIO DE SESION
  // ==========================================

  if (!usuario) {
    return (
      <main className="contenedor">
        <section className="tarjeta acceso">
          <div className="marca">
            <div className="marca-icono">MH</div>
            <span>MH.</span>
          </div>

          <h1>Bienvenido</h1>
          <p className="subtitulo">
            Ingresá a la plataforma de soporte técnico
            con tu cuenta.
          </p>

          <form onSubmit={recovering ? solicitarAcceso : iniciarSesion}>
            <label htmlFor="correo">Correo electrónico</label>
            <input
              id="correo"
              type="email"
              placeholder="correo@empresa.com"
              autoComplete="username"
              value={correo}
              onChange={(e) => setCorreo(e.target.value)}
              required
            />

            {!recovering && <><label htmlFor="contrasena">Contraseña</label>
            <div className="campo-password">
              <input
                id="contrasena"
                type={mostrarContrasena ? "text" : "password"}
                placeholder="Ingresá tu contraseña"
                autoComplete="current-password"
                value={contrasena}
                onChange={(e) => setContrasena(e.target.value)}
                required
              />
              <button
                type="button"
                className="ver-password"
                onClick={() => setMostrarContrasena(!mostrarContrasena)}
              >
                {mostrarContrasena ? "Ocultar" : "Mostrar"}
              </button>
            </div></>}

            {error && <p className="alerta error" role="alert">{error}</p>}

            <button
              className="boton-primario"
              type="submit"
              disabled={procesando || (!recovering && segundosBloqueo > 0)}
            >
              {procesando ? "Procesando..." : recovering ? "Solicitar enlace" : segundosBloqueo > 0
                ? `Bloqueado · ${Math.floor(segundosBloqueo / 60)}:${String(segundosBloqueo % 60).padStart(2, "0")}` : "Iniciar sesión"}
            </button>
          </form>

          <button className="boton-secundario" type="button" onClick={() => { setRecovering(!recovering); setError(""); }}>
            {recovering ? "Volver al inicio de sesión" : "¿Olvidaste tu contraseña o necesitás verificar tu correo?"}
          </button>
          {aviso && <p className="alerta" role="status">{aviso}</p>}

          <div className="pie-acceso">
            Sistema de gestión de solicitudes de soporte
          </div>
        </section>
      </main>
    );
  }

  // ==========================================
  // 7. CAMBIO OBLIGATORIO DE CONTRASENA
  // ==========================================

  if (usuario.debe_cambiar_password) {
    return (
      <main className="contenedor">
        <section className="tarjeta acceso">
          <div className="marca">
            <div className="marca-icono">MH</div>
            <span>MH.</span>
          </div>

          <h1>Cambiar contraseña</h1>
          <p className="subtitulo">
            Por seguridad, debés establecer una nueva
            contraseña antes de continuar.
          </p>

          <form onSubmit={cambiarContrasena}>
            <label htmlFor="actual">Contraseña actual o temporal</label>
            <input
              id="actual"
              type="password"
              autoComplete="current-password"
              value={actual}
              onChange={(e) => setActual(e.target.value)}
              required
            />

            <label htmlFor="nueva">Nueva contraseña</label>
            <input
              id="nueva"
              type="password"
              autoComplete="new-password"
              minLength={12}
              value={nueva}
              onChange={(e) => setNueva(e.target.value)}
              required
            />

            <label htmlFor="confirmacion">Confirmar contraseña</label>
            <input
              id="confirmacion"
              type="password"
              autoComplete="new-password"
              value={confirmacion}
              onChange={(e) => setConfirmacion(e.target.value)}
              required
            />

            <p className="ayuda">
              Utilizá una contraseña de al menos 12 caracteres.
            </p>

            {error && <p className="alerta error" role="alert">{error}</p>}

            <button
              type="submit"
              className="boton-primario"
              disabled={procesando}
            >
              {procesando ? "Guardando..." : "Actualizar contraseña"}
            </button>
          </form>

          <button
            className="boton-secundario"
            onClick={cerrarSesion}
            disabled={procesando}
          >
            Cerrar sesión
          </button>
        </section>
      </main>
    );
  }

  
  // ==========================================
  // 8. PANEL DEL USUARIO AUTENTICADO
  // ==========================================

  return (
    <Dashboard
      usuario={usuario}
      onCerrarSesion={cerrarSesion}
      procesando={procesando}
      error={error}
      aviso={aviso}
    />
  );
}

export default App;
