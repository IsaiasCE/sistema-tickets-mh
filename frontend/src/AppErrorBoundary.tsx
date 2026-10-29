import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";

type Props = { children: ReactNode };
type State = { failed: boolean };

/** Evita que un error de renderizado deje la aplicación en blanco. */
export default class AppErrorBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Stack frames and component names are enough to locate the crash. Do not
    // log error.message: it may contain a URL or a token from an API response.
    console.error("Error al mostrar la aplicación", {
      name: error.name,
      stack: error.stack?.split("\n").slice(1).join("\n"),
      componentStack: info.componentStack,
    });
  }

  render() {
    if (this.state.failed) {
      return (
        <main className="app-recovery">
          <section className="app-recovery-card" role="alert" aria-labelledby="recovery-title">
            <span className="app-recovery-mark" aria-hidden="true">MH</span>
            <h1 id="recovery-title">No se pudo mostrar esta pantalla</h1>
            <p>Podés intentar cargarla de nuevo o abrir la lista de tickets.</p>
            <p>Si acabás de crear uno, comprobá que esté en la lista antes de enviarlo otra vez.</p>
            <div className="app-recovery-actions">
              <button type="button" onClick={() => window.location.reload()}>
                Reintentar carga
              </button>
              <button className="secondary" type="button" onClick={() => {
                const url = new URL(window.location.href);
                url.searchParams.delete("ticket");
                url.searchParams.set("view", "tickets");
                window.location.assign(url.pathname + url.search + url.hash);
              }}>
                Ver lista de tickets
              </button>
            </div>
          </section>
        </main>
      );
    }

    return this.props.children;
  }
}
