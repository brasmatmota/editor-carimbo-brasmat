import { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { Icone, type NomeIcone } from "@/components/common/Icone";
import { limparToken } from "@/services/auth/token";

interface ItemNav {
  rota: string;
  rotulo: string;
  icone: NomeIcone;
}

const ITENS: ItemNav[] = [
  { rota: "/", rotulo: "Painel", icone: "inicio" },
  { rota: "/desenhos", rotulo: "Desenhos", icone: "documentos" },
  { rota: "/cadastro-manual", rotulo: "Cadastro manual", icone: "adicionar" },
  { rota: "/cadastro-buchas", rotulo: "Buchas e blanks", icone: "engrenagem" },
];

/**
 * Navegação lateral fixa com todas as telas de entrada e o "Sair" no
 * rodapé - único lugar com a lista de telas. Recolhe pra só ícones (útil
 * no Viewer, que já é apertado com o PDF) sem perder a navegação.
 */
export function Sidebar() {
  const navigate = useNavigate();
  const [recolhida, setRecolhida] = useState(false);

  function sair() {
    limparToken();
    navigate("/login");
  }

  return (
    <nav className="sidebar" style={{ width: recolhida ? 68 : 232 }} aria-label="Navegação principal">
      <div className="sidebar-brand">
        {!recolhida && (
          <>
            <span className="sidebar-logo">
              <Icone nome="carimbo" tamanho={16} />
            </span>
            <span>Carimbos</span>
          </>
        )}
        <button
          type="button"
          className="sidebar-toggle"
          onClick={() => setRecolhida((atual) => !atual)}
          aria-label={recolhida ? "Expandir menu" : "Recolher menu"}
          title={recolhida ? "Expandir menu" : "Recolher menu"}
          style={recolhida ? { margin: "0 auto" } : undefined}
        >
          <Icone nome="menu" tamanho={18} />
        </button>
      </div>

      <div className="sidebar-nav">
        {ITENS.map((item) => (
          <NavLink
            key={item.rota}
            to={item.rota}
            end={item.rota === "/"}
            className={({ isActive }) => `sidebar-link${isActive ? " ativo" : ""}`}
            title={recolhida ? item.rotulo : undefined}
            style={recolhida ? { justifyContent: "center" } : undefined}
          >
            <span className="icone">
              <Icone nome={item.icone} tamanho={18} />
            </span>
            {!recolhida && <span>{item.rotulo}</span>}
          </NavLink>
        ))}
      </div>

      <div className="sidebar-rodape">
        <button
          type="button"
          className="sidebar-link"
          onClick={sair}
          title={recolhida ? "Sair" : undefined}
          style={recolhida ? { justifyContent: "center" } : undefined}
        >
          <span className="icone">
            <Icone nome="sair" tamanho={18} />
          </span>
          {!recolhida && <span>Sair</span>}
        </button>
      </div>
    </nav>
  );
}
