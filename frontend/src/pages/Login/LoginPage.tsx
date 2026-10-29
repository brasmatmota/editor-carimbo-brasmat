import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icone } from "@/components/common/Icone";
import { apiPostJson, ApiError } from "@/services/api/client";
import { salvarToken } from "@/services/auth/token";

interface LoginResposta {
  access_token: string;
  token_type: string;
}

const estiloCampo: React.CSSProperties = { width: "100%", padding: "12px 14px", fontSize: 15 };

/**
 * Login unico compartilhado (sem cadastro de conta) - ver
 * backend/app/core/security.py. Redireciona pra Home apos sucesso.
 */
export function LoginPage() {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function entrar(evento: React.FormEvent) {
    evento.preventDefault();
    setEnviando(true);
    setErro(null);
    try {
      const resposta = await apiPostJson<LoginResposta>("/auth/login", { username, password });
      salvarToken(resposta.access_token);
      navigate("/");
    } catch (erro) {
      setErro(erro instanceof ApiError ? erro.message : "Falha ao entrar.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 24 }}>
      <form
        className="card"
        onSubmit={(evento) => void entrar(evento)}
        style={{ width: "100%", maxWidth: 380, padding: "40px 32px 32px", textAlign: "center" }}
      >
        <span className="sidebar-logo" style={{ width: 56, height: 56, borderRadius: 14, margin: "0 auto" }}>
          <Icone nome="carimbo" tamanho={28} />
        </span>
        <h1 style={{ fontSize: 26, margin: "20px 0 6px" }}>Editor de Carimbos</h1>
        <p className="texto-fraco" style={{ margin: "0 0 28px", fontSize: 15 }}>
          Entre para continuar
        </p>

        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <input
            aria-label="Usuário"
            placeholder="Usuário"
            autoComplete="username"
            value={username}
            onChange={(evento) => setUsername(evento.target.value)}
            style={estiloCampo}
            autoFocus
          />
          <input
            aria-label="Senha"
            placeholder="Senha"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(evento) => setPassword(evento.target.value)}
            style={estiloCampo}
          />
        </div>

        {erro && (
          <p className="texto-alerta" role="alert" style={{ fontSize: 13, margin: "14px 0 0" }}>
            {erro}
          </p>
        )}

        <button
          type="submit"
          className="botao-primario"
          disabled={enviando || !username || !password}
          style={{ width: "100%", padding: "12px 16px", fontSize: 15, marginTop: 20 }}
        >
          {enviando ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </div>
  );
}
