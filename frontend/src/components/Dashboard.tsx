import { useAvisoTemporal } from "../useAvisoTemporal";

import { useEffect, useState } from "react";
import {
    LayoutDashboard,
    Ticket,
    ClipboardList,
    Users,
    Tags,
    Building2,
    BriefcaseBusiness,
    ArrowLeftRight,
    UserRound,
    Menu,
    X,
    LogOut,
    ShieldCheck,
    Wrench,
    ChevronRight,
    Plus,
    CheckCircle2,
    Inbox,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import "./Dashboard.css";
import TicketsList from "./TicketsList";
import TicketDetail from "./TicketDetail";
import CreateTicket from "./CreateTicket";
import CategoriesAdmin from "./CategoriesAdmin";
import UsuariosAdmin from "./UsuariosAdmin";
import AreasAdmin from "./AreasAdmin";
import PuestosAdmin from "./PuestosAdmin";
import ReassignmentRequests from "./ReassignmentRequests";
import AssignmentDetail from "./AssignmentDetail";
import AdminReports from "./AdminReports";
import NotificationCenter from "./NotificationCenter";
import EmailPreferences from "./EmailPreferences";
// ==========================================
// TIPOS
// ==========================================

type Seccion =
    | "inicio"
    | "todos"
    | "reportes"
    | "asignaciones"
    | "solicitudes"
    | "usuarios"
    | "categorias"
    | "areas"
    | "puestos"
    | "asignados"
    | "escalamientos"
    | "mis-tickets"
    | "nuevo-ticket"
    | "perfil";

type Opcion = {
    id: Seccion;
    nombre: string;
    descripcion: string;
    icono: LucideIcon;
};

type Grupo = {
    titulo: string;
    opciones: Opcion[];
};

type Usuario = {
    id: number;
    nombre_completo: string;
    correo_electronico: string;
    puesto_nombre?: string | null;
    area_nombre?: string | null;
    roles: string[];
};

type Props = {
    usuario: Usuario;
    onCerrarSesion: () => Promise<void>;
    procesando: boolean;
    error: string;
    aviso: string;
};

// ==========================================
// DEFINICION DE MENUS
// ==========================================

const inicio: Opcion = {
    id: "inicio",
    nombre: "Inicio",
    descripcion: "Resumen y accesos rápidos",
    icono: LayoutDashboard,
};

const administracion: Opcion[] = [
    {
        id: "reportes",
        nombre: "Reportes",
        descripcion: "Indicadores y tendencias del soporte",
        icono: LayoutDashboard,
    },
    {
        id: "todos",
        nombre: "Todos los tickets",
        descripcion: "Supervisar las solicitudes del sistema",
        icono: Ticket,
    },
    {
        id: "asignaciones",
        nombre: "Asignaciones",
        descripcion: "Gestionar técnicos y prioridades",
        icono: ClipboardList,
    },
    {
        id: "solicitudes",
        nombre: "Solicitudes pendientes",
        descripcion: "Aprobar reasignaciones y escalamientos",
        icono: ArrowLeftRight,
    },
    {
        id: "usuarios",
        nombre: "Usuarios",
        descripcion: "Administrar cuentas y permisos",
        icono: Users,
    },
    {
        id: "categorias",
        nombre: "Categorías",
        descripcion: "Administrar categorías de soporte",
        icono: Tags,
    },
    {
        id: "areas",
        nombre: "Áreas",
        descripcion: "Administrar áreas de la empresa",
        icono: Building2,
    },
    {
        id: "puestos",
        nombre: "Puestos",
        descripcion: "Administrar puestos de trabajo",
        icono: BriefcaseBusiness,
    },
];

const soporteTecnico: Opcion[] = [
    {
        id: "asignados",
        nombre: "Mis tickets asignados",
        descripcion: "Atender mis tickets de soporte",
        icono: Wrench,
    },
    {
        id: "escalamientos",
        nombre: "Reasignaciones",
        descripcion: "Solicitar un cambio de responsable",
        icono: ArrowLeftRight,
    },
];

const solicitante: Opcion[] = [
    {
        id: "mis-tickets",
        nombre: "Mis tickets",
        descripcion: "Consultar mis solicitudes",
        icono: Inbox,
    },
    {
        id: "nuevo-ticket",
        nombre: "Crear ticket",
        descripcion: "Registrar una nueva solicitud",
        icono: Plus,
    },
];

const perfil: Opcion = {
    id: "perfil",
    nombre: "Mi cuenta",
    descripcion: "Información de la cuenta activa",
    icono: UserRound,
};

// ==========================================
// COMPONENTE PRINCIPAL
// ==========================================

export default function Dashboard({
    usuario,
    onCerrarSesion,
    procesando,
    error,
    aviso,
}: Props) {
    const [seccion, setSeccion] =
        useState<Seccion>("inicio");

    const [menuAbierto, setMenuAbierto] =
        useState(false);

    const [ticketSeleccionado, setTicketSeleccionado] =
        useState<number | null>(null);
    const [usuarioSeleccionado, setUsuarioSeleccionado] = useState<number | null>(null);

    const [confirmacionTicket, setConfirmacionTicket] = useAvisoTemporal();

    // Los roles provienen de FastAPI.
    const roles = new Set(usuario.roles);

    const esAdmin = roles.has("ADMIN");
    const esTecnico = roles.has("TECNICO");
    const esUsuario = roles.has("USUARIO");

    useEffect(() => {
        const sincronizarUrl = () => {
            const params = new URL(window.location.href).searchParams;
            const valor = params.get("ticket");
            if (!valor || !/^\d+$/.test(valor)) {
                setTicketSeleccionado(null);
                if (params.get("view") === "tickets") setSeccion(esAdmin ? "todos" : esTecnico ? "asignados" : "mis-tickets");
                return;
            }
            const ticketId = Number(valor);
            if (!Number.isSafeInteger(ticketId) || ticketId < 1) { setTicketSeleccionado(null); return; }
            setSeccion(esAdmin ? "todos" : esTecnico ? "asignados" : "mis-tickets");
            setTicketSeleccionado(ticketId);
        };
        sincronizarUrl();
        window.addEventListener("popstate", sincronizarUrl);
        return () => window.removeEventListener("popstate", sincronizarUrl);
    }, [esAdmin, esTecnico]);

    // Una cuenta puede tener varios roles.
    const grupos: Grupo[] = [
        {
            titulo: "General",
            opciones: [inicio],
        },

        ...(esAdmin
            ? [{ titulo: "Administración", opciones: administracion }]
            : []),

        ...(esTecnico
            ? [{ titulo: "Soporte técnico", opciones: soporteTecnico }]
            : []),

        ...(esUsuario
            ? [{ titulo: "Mis solicitudes", opciones: solicitante }]
            : []),

        {
            titulo: "Cuenta",
            opciones: [perfil],
        },
    ];

    const opcionesDisponibles = grupos.flatMap(
        (grupo) => grupo.opciones
    );

    const actual =
        opcionesDisponibles.find(
            (opcion) => opcion.id === seccion
        ) ?? inicio;

    const accesosRapidos = opcionesDisponibles
        .filter(
            (opcion) =>
                opcion.id !== "inicio" &&
                opcion.id !== "perfil"
        )
        .slice(0, 4);

    const iniciales = usuario.nombre_completo
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((palabra) => palabra.charAt(0).toUpperCase())
        .join("");

    const primerNombre =
        usuario.nombre_completo.trim().split(/\s+/)[0];

    function navegar(destino: Seccion) {
        quitarTicketDeUrl();
        setUsuarioSeleccionado(null);
        setSeccion(destino);
        setTicketSeleccionado(null);
        setConfirmacionTicket("");
        setMenuAbierto(false);
    }

    function quitarTicketDeUrl() {
        const url = new URL(window.location.href);
        url.searchParams.delete("ticket");
        url.searchParams.delete("view");
        window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    }

    function abrirTicket(ticketId: number, destino: Seccion) {
        const url = new URL(window.location.href);
        url.searchParams.delete("view");
        url.searchParams.set("ticket", String(ticketId));
        window.history.pushState(null, "", url.pathname + url.search + url.hash);
        setSeccion(destino);
        setTicketSeleccionado(ticketId);
        setMenuAbierto(false);
    }

    function volverAlListado() {
        quitarTicketDeUrl();
        setTicketSeleccionado(null);
    }

    function ticketCreado(ticketId: number, numero: string | null) {
        setConfirmacionTicket(`Ticket ${numero ?? "nuevo"} creado correctamente.`);
        abrirTicket(ticketId, "mis-tickets");
    }

    function abrirTicketNotificado(ticketId: number) {
        abrirTicket(ticketId, esAdmin ? "todos" : esTecnico ? "asignados" : "mis-tickets");
        setConfirmacionTicket("");
        setMenuAbierto(false);
    }

    const IconoActual = actual.icono;

    return (
        <div className="mh-app">
            {/* Fondo que cierra el menu en celulares */}
            {menuAbierto && (
                <button
                    className="mh-overlay"
                    aria-label="Cerrar menú"
                    onClick={() => setMenuAbierto(false)}
                />
            )}

            {/* ===================================
          BARRA LATERAL
          =================================== */}
            <aside
                id="navegacion-principal"
                className={`mh-sidebar ${menuAbierto ? "abierto" : ""}`}
            >
                <div className="mh-brand">
                    <div className="mh-brand-logo">MH</div>

                    <div>
                        <strong>MH.</strong>
                        <span>Gestión de soporte</span>
                    </div>

                    <button
                        className="mh-cerrar-menu"
                        aria-label="Cerrar menú"
                        onClick={() => setMenuAbierto(false)}
                    >
                        <X size={20} />
                    </button>
                </div>

                <nav className="mh-nav" aria-label="Navegación principal">
                    {grupos.map((grupo) => (
                        <div className="mh-nav-grupo" key={grupo.titulo}>
                            <h2>{grupo.titulo}</h2>

                            {grupo.opciones.map((opcion) => {
                                const Icono = opcion.icono;

                                return (
                                    <button
                                        key={opcion.id}
                                        className={
                                            "mh-nav-item " +
                                            (actual.id === opcion.id ? "activo" : "")
                                        }
                                        aria-current={
                                            actual.id === opcion.id
                                                ? "page"
                                                : undefined
                                        }
                                        onClick={() => navegar(opcion.id)}
                                    >
                                        <Icono size={18} strokeWidth={1.9} />
                                        <span>{opcion.nombre}</span>
                                    </button>
                                );
                            })}
                        </div>
                    ))}
                </nav>

                <div className="mh-sidebar-footer">
                    <div className="mh-sidebar-user">
                        <div className="mh-avatar">{iniciales}</div>

                        <div className="mh-user-info">
                            <strong>{usuario.nombre_completo}</strong>
                            <span>{usuario.roles.join(" · ")}</span>
                        </div>
                    </div>

                    <button
                        className="mh-logout"
                        onClick={() => void onCerrarSesion()}
                        disabled={procesando}
                    >
                        <LogOut size={17} />
                        {procesando ? "Cerrando..." : "Cerrar sesión"}
                    </button>
                </div>
            </aside>

            {/* ===================================
          CONTENIDO PRINCIPAL
          =================================== */}
            <div className="mh-main">
                <header className="mh-topbar">
                    <div className="mh-topbar-left">
                        <button
                            className="mh-menu-btn"
                            aria-label="Abrir menú"
                            aria-expanded={menuAbierto}
                            aria-controls="navegacion-principal"
                            onClick={() => setMenuAbierto(true)}
                        >
                            <Menu size={22} />
                        </button>

                        <div>
                            <span className="mh-topbar-caption">
                                Sistema de Tickets
                            </span>
                            <h1>{actual.nombre}</h1>
                        </div>
                    </div>

                    <div className="mh-topbar-user">
                        <NotificationCenter onAbrirTicket={abrirTicketNotificado} />
                        <span>{usuario.nombre_completo}</span>
                        <div className="mh-avatar">{iniciales}</div>
                    </div>
                </header>

                <main className="mh-content">
                    {error && (
                        <div className="mh-alerta mh-error" role="alert">
                            {error}
                        </div>
                    )}

                    {aviso && (
                        <div className="mh-alerta mh-exito" role="status">
                            <CheckCircle2 size={18} />
                            {aviso}
                        </div>
                    )}

                    {confirmacionTicket && (
                        <div className="mh-alerta mh-exito" role="status">
                            <CheckCircle2 size={18} />
                            {confirmacionTicket}
                        </div>
                    )}

                    {/* INICIO */}
                    {actual.id === "inicio" && (
                        <>
                            <section className="mh-bienvenida">
                                <span className="mh-etiqueta">
                                    PANEL DE TRABAJO
                                </span>

                                <h2>¡Hola, {primerNombre}!</h2>

                                <p>
                                    Bienvenido al Sistema de Tickets de
                                    MH. Elegí una opción para
                                    comenzar.
                                </p>

                                <div className="mh-roles">
                                    {esAdmin && (
                                        <span>
                                            <ShieldCheck size={15} />
                                            Administrador
                                        </span>
                                    )}

                                    {esTecnico && (
                                        <span>
                                            <Wrench size={15} />
                                            Técnico
                                        </span>
                                    )}

                                    {esUsuario && (
                                        <span>
                                            <UserRound size={15} />
                                            Solicitante
                                        </span>
                                    )}
                                </div>
                            </section>

                            <div className="mh-seccion-heading">
                                <h3>Accesos rápidos</h3>
                                <p>Funciones disponibles para tu cuenta.</p>
                            </div>

                            <div className="mh-tarjetas">
                                {accesosRapidos.map((opcion) => {
                                    const Icono = opcion.icono;

                                    return (
                                        <button
                                            className="mh-tarjeta"
                                            key={opcion.id}
                                            onClick={() => navegar(opcion.id)}
                                        >
                                            <div className="mh-tarjeta-icono">
                                                <Icono size={22} />
                                            </div>

                                            <strong>{opcion.nombre}</strong>
                                            <p>{opcion.descripcion}</p>

                                            <ChevronRight
                                                className="mh-tarjeta-flecha"
                                                size={19}
                                            />
                                        </button>
                                    );
                                })}
                            </div>

                        </>
                    )}

                    {/* PERFIL */}
                    {actual.id === "perfil" && (
                        <section className="mh-modulo">
                            <div className="mh-modulo-icono">
                                <UserRound size={26} />
                            </div>

                            <h2>Información de mi cuenta</h2>

                            <div className="mh-perfil-datos">
                                <div>
                                    <span>Nombre completo</span>
                                    <strong>{usuario.nombre_completo}</strong>
                                </div>
                                <div>
                                    <span>Correo electrónico</span>
                                    <strong>{usuario.correo_electronico}</strong>
                                </div>
                                <div>
                                    <span>Puesto</span>
                                    <strong>{usuario.puesto_nombre ?? "Sin puesto asignado"}</strong>
                                </div>
                                <div>
                                    <span>Área</span>
                                    <strong>{usuario.area_nombre ?? "Sin área asignada"}</strong>
                                </div>
                                <div>
                                    <span>Roles asignados</span>
                                    <strong>{usuario.roles.join(", ")}</strong>
                                </div>
                            </div>
                            <EmailPreferences />
                        </section>
                    )}


                    {/* ==================================
              LISTADOS REALES DE TICKETS
              ================================== */}


                    {/* ==================================
    LISTADO Y DETALLE DE TICKETS
    ================================== */}

                    {(actual.id === "todos" ||
                        actual.id === "asignados" ||
                        actual.id === "mis-tickets") && (
                            ticketSeleccionado === null ? (
                                <TicketsList
                                    key={actual.id}
                                    modo={actual.id}
                                    usuario={usuario}
                                    onAbrirTicket={(id) => abrirTicket(id, actual.id as Seccion)}
                                />
                            ) : (
                                <TicketDetail
                                    ticketId={ticketSeleccionado}
                                    usuario={usuario}
                                    onVolver={volverAlListado}
                                    onAbrirPerfil={esAdmin ? (id) => { quitarTicketDeUrl(); setUsuarioSeleccionado(id); setSeccion("usuarios"); setTicketSeleccionado(null); } : undefined}
                                />
                            )
                        )}

                    {actual.id === "asignaciones" && esAdmin && (
                        ticketSeleccionado === null ? (
                            <TicketsList
                                key={actual.id}
                                modo="asignaciones"
                                usuario={usuario}
                                onAbrirTicket={(id) => abrirTicket(id, "asignaciones")}
                            />
                        ) : (
                            <AssignmentDetail
                                ticketId={ticketSeleccionado}
                                onVolver={volverAlListado}
                            />
                        )
                    )}

                    {actual.id === "categorias" && esAdmin && <CategoriesAdmin />}
                    {actual.id === "reportes" && esAdmin && <AdminReports />}
                    {actual.id === "usuarios" && esAdmin && <UsuariosAdmin adminId={usuario.id} usuarioSeleccionado={usuarioSeleccionado} />}
                    {actual.id === "areas" && esAdmin && <AreasAdmin />}
                    {actual.id === "puestos" && esAdmin && <PuestosAdmin />}

                    {actual.id === "solicitudes" && esAdmin && (
                        ticketSeleccionado === null ? (
                            <ReassignmentRequests onAbrirTicket={(id) => abrirTicket(id, "solicitudes")} />
                        ) : (
                            <TicketDetail ticketId={ticketSeleccionado} usuario={usuario} onVolver={volverAlListado} />
                        )
                    )}

                    {actual.id === "nuevo-ticket" && esUsuario && (
                        <CreateTicket onCreado={ticketCreado} onVerTickets={() => navegar("mis-tickets")} usuarioId={usuario.id} />
                    )}



                    {/* MODULOS QUE CONECTAREMOS DESPUES */}

                    {actual.id !== "inicio" &&
                        actual.id !== "perfil" &&
                        actual.id !== "todos" &&
                        actual.id !== "reportes" &&
                        actual.id !== "asignaciones" &&
                        actual.id !== "solicitudes" &&
                        actual.id !== "categorias" &&
                        actual.id !== "usuarios" &&
                        actual.id !== "areas" &&
                        actual.id !== "puestos" &&
                        actual.id !== "asignados" &&
                        actual.id !== "mis-tickets" &&
                        actual.id !== "nuevo-ticket" && (
                            <section className="mh-modulo">
                                <div className="mh-modulo-icono">
                                    <IconoActual size={28} />
                                </div>

                                <h2>{actual.nombre}</h2>
                                <p>{actual.descripcion}</p>

                                <div className="mh-modulo-pendiente">
                                    <ClipboardList size={18} />
                                    <span>
                                        El módulo ya está incorporado al menú.
                                        En la siguiente etapa conectaremos
                                        sus operaciones con FastAPI.
                                    </span>
                                </div>
                            </section>
                        )}
                </main>
            </div>
        </div>
    );
}
