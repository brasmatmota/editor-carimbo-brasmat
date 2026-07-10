import type { ReactNode } from "react";
import { Link } from "react-router-dom";

interface AppLayoutProps {
  children: ReactNode;
}

/**
 * Layout raiz da aplicacao: cabecalho + area de conteudo.
 * Mantido simples de proposito - a interface deve priorizar
 * produtividade, nao decoracao.
 */
export function AppLayout({ children }: AppLayoutProps) {
  return (
    <div style={{ display: "flex", flexDirection: "column", minHeight: "100vh" }}>
      <header
        style={{
          padding: "16px 24px",
          borderBottom: "1px solid #e2e4e8",
          backgroundColor: "#ffffff",
        }}
      >
        <Link to="/" style={{ color: "inherit", textDecoration: "none" }}>
          <strong>Editor Inteligente de Carimbos</strong>
        </Link>
      </header>
      <main style={{ flex: 1, padding: 24 }}>{children}</main>
    </div>
  );
}
