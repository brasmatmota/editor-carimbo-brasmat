import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiPostJson, ApiError } from "@/services/api/client";
import { salvarToken } from "@/services/auth/token";

interface LoginResposta {
  access_token: string;
  token_type: string;
}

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
    <div style={{ maxWidth: 320, margin: "80px auto" }}>
      <h1 style={{ marginBottom: 24, textAlign: "center" }}>Editor Inteligente de Carimbos</h1>
      <form onSubmit={(evento) => void entrar(evento)}>
        <div style={{ marginBottom: 12 }}>
          <label htmlFor="username" style={{ display: "block", marginBottom: 4 }}>
            Usuário
          </label>
          <input
            id="username"
            type="text"
            value={username}
            onChange={(evento) => setUsername(evento.target.value)}
            style={{ width: "100%", padding: 8 }}
            autoFocus
          />
        </div>
        <div style={{ marginBottom: 16 }}>
          <label htmlFor="password" style={{ display: "block", marginBottom: 4 }}>
            Senha
          </label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(evento) => setPassword(evento.target.value)}
            style={{ width: "100%", padding: 8 }}
          />
        </div>
        {erro && <p style={{ color: "#b91c1c", fontSize: 13, marginBottom: 12 }}>{erro}</p>}
        <button type="submit" disabled={enviando} style={{ width: "100%", padding: 10 }}>
          {enviando ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </div>
  );
}
