import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Moon, Sun } from "lucide-react";
import "./ThemeToggle.css";

type Theme = "light" | "dark";
const media = window.matchMedia("(prefers-color-scheme: dark)");

function savedTheme(): Theme | null {
  try {
    const value = window.localStorage.getItem("mh-theme");
    return value === "light" || value === "dark" ? value : null;
  } catch { return null; }
}

export default function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(() => savedTheme() ?? (media.matches ? "dark" : "light"));
  const [header, setHeader] = useState<Element | null>(null);
  useEffect(() => {
    const locate = () => setHeader(document.querySelector(".mh-topbar-user"));
    locate();
    const observer = new MutationObserver(locate);
    observer.observe(document.getElementById("root")!, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  }, [theme]);
  useEffect(() => {
    const followSystem = (event: MediaQueryListEvent) => {
      if (!savedTheme()) setTheme(event.matches ? "dark" : "light");
    };
    media.addEventListener("change", followSystem);
    return () => media.removeEventListener("change", followSystem);
  }, []);

  const toggle = () => {
    const next = theme === "dark" ? "light" : "dark";
    try { window.localStorage.setItem("mh-theme", next); } catch { /* El tema funciona durante esta sesión. */ }
    setTheme(next);
  };
  const button = <button className="theme-toggle" type="button" onClick={toggle} aria-label={theme === "dark" ? "Activar modo claro" : "Activar modo oscuro"} aria-pressed={theme === "dark"} title={theme === "dark" ? "Modo claro" : "Modo oscuro"}>
    {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
    <span>{theme === "dark" ? "Modo claro" : "Modo oscuro"}</span>
  </button>;
  return header ? createPortal(button, header) : button;
}
