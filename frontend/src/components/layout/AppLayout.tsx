import type { ReactNode } from "react";
import { Sidebar } from "@/components/layout/Sidebar";

interface AppLayoutProps {
  children: ReactNode;
}

/**
 * Casca da aplicação: barra lateral (navegação + sair) e área de
 * conteúdo. Sem barra de topo - o título de cada tela já diz onde o
 * usuário está, e a barra só repetia o nome do app.
 */
export function AppLayout({ children }: AppLayoutProps) {
  return (
    <div style={{ display: "flex", minHeight: "100vh" }}>
      <Sidebar />
      <main style={{ flex: 1, padding: "28px 36px", minWidth: 0, maxWidth: 1440 }}>{children}</main>
    </div>
  );
}
