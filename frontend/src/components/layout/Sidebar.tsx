import { useState } from "react";
import { NavLink } from "react-router-dom";

interface ItemNav {
  rota: string;
  rotulo: string;
  icone: string;
}

const ITENS: ItemNav[] = [
  { rota: "/", rotulo: "Painel", icone: "🏠" },
  { rota: "/desenhos", rotulo: "Desenhos", icone: "📐" },
  { rota: "/cadastro-manual", rotulo: "Cadastro manual", icone: "📝" },
  { rota: "/cadastro-buchas", rotulo: "Buchas e blanks", icone: "🔩" },
];

/**
 * Navegação lateral fixa - substitui o cabeçalho simples (link único
 * pra Home) por uma barra com todas as telas de entrada da aplicação,
 * sempre visível. Recolhe pra só ícones (útil em telas menores/o
 * Viewer, que já é apertado com o PDF) sem perder a navegação.
 */
export function Sidebar() {
  const [recolhida, setRecolhida] = useState(false);

  return (
    <nav className="sidebar" style={{ width: recolhida ? 64 : 220 }} aria-label="Navegação principal">
      <div className="sidebar-brand">
        <button
          type="button"
          className="sidebar-toggle"
          onClick={() => setRecolhida((atual) => !atual)}
          aria-label={recolhida ? "Expandir menu" : "Recolher menu"}
          title={recolhida ? "Expandir menu" : "Recolher menu"}
        >
          ☰
        </button>
        {!recolhida && <span>Editor de Carimbos</span>}
      </div>

      <div className="sidebar-nav">
        {ITENS.map((item) => (
          <NavLink
            key={item.rota}
            to={item.rota}
            end={item.rota === "/"}
            className={({ isActive }) => `sidebar-link${isActive ? " ativo" : ""}`}
            title={recolhida ? item.rotulo : undefined}
          >
            <span className="icone">{item.icone}</span>
            {!recolhida && <span>{item.rotulo}</span>}
          </NavLink>
        ))}
      </div>
    </nav>
  );
}
