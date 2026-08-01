import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { limparToken } from "@/services/auth/token";

interface AppLayoutProps {
  children: ReactNode;
}

/**
 * Layout raiz da aplicacao: cabecalho + area de conteudo.
 * Mantido simples de proposito - a interface deve priorizar
 * produtividade, nao decoracao.
 */
export function AppLayout({ children }: AppLayoutProps) {
  const navigate = useNavigate();

  function sair() {
    limparToken();
    navigate("/login");
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", minHeight: "100vh" }}>
      <header
        style={{
          padding: "16px 24px",
          borderBottom: "1px solid #e2e4e8",
          backgroundColor: "#ffffff",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <Link to="/" style={{ color: "inherit", textDecoration: "none" }}>
          <strong>Editor Inteligente de Carimbos</strong>
        </Link>
        <button type="button" onClick={sair} style={{ fontSize: 13 }}>
          Sair
        </button>
      </header>
      <main style={{ flex: 1, padding: 24 }}>{children}</main>
    </div>
  );
}
