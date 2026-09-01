import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { Sidebar } from "@/components/layout/Sidebar";
import { limparToken } from "@/services/auth/token";

interface AppLayoutProps {
  children: ReactNode;
}

/**
 * Casca da aplicação: barra lateral de navegação + topo com ação de
 * sair + área de conteúdo. A Sidebar é o único lugar com a lista de
 * telas - páginas não precisam mais de link "voltar pra Home" próprio
 * pra navegar entre seções (mantido nas páginas de qualquer forma como
 * atalho direto, ver "Voltar para a lista").
 */
export function AppLayout({ children }: AppLayoutProps) {
  const navigate = useNavigate();

  function sair() {
    limparToken();
    navigate("/login");
  }

  return (
    <div style={{ display: "flex", minHeight: "100vh" }}>
      <Sidebar />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <header className="topbar">
          <strong>Editor Inteligente de Carimbos</strong>
          <button type="button" onClick={sair} style={{ fontSize: 13 }}>
            Sair
          </button>
        </header>
        <main style={{ flex: 1, padding: 24, minWidth: 0 }}>{children}</main>
      </div>
    </div>
  );
}
