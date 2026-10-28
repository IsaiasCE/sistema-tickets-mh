export async function adminRequest<T>(url: string, options?: RequestInit): Promise<T> {
    const response = await fetch(url, { credentials: "same-origin", ...options });
    if (!response.ok) {
        const data: unknown = await response.json().catch(() => null);
        let detail = "No se pudo completar la operación.";
        if (data && typeof data === "object" && "detail" in data) {
            const value = data.detail;
            if (typeof value === "string") detail = value;
            else if (Array.isArray(value)) {
                detail = value.map((item) => item && typeof item === "object" && "msg" in item ? String(item.msg) : "").filter(Boolean).join(". ") || detail;
            }
        }
        throw new Error(`${detail} (HTTP ${response.status})`);
    }
    return response.json() as Promise<T>;
}

export function jsonOptions(method: "POST" | "PATCH", body: object): RequestInit {
    return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export function errorMessage(error: unknown): string {
    return error instanceof Error ? error.message : "No se pudo completar la operación.";
}
