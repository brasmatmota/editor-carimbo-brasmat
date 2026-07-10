import { useEffect, useState } from "react";
import { apiGet } from "@/services/api/client";

interface HealthResponse {
  status: string;
  service: string;
}

/**
 * Tela inicial - placeholder.
 * A etapa seguinte ("Tela inicial" completa) substituira este conteudo
 * pelos uploads de Excel e PDFs. Por ora, apenas confirma a conexao
 * com o backend, validando que o fluxo ponta a ponta esta de pe.
 */
export function HomePage() {
  const [status, setStatus] = useState<"carregando" | "ok" | "erro">("carregando");

  useEffect(() => {
    apiGet<HealthResponse>("/health")
      .then(() => setStatus("ok"))
      .catch(() => setStatus("erro"));
  }, []);

  return (
    <div>
      <h1>Bem-vindo</h1>
      <p>
        Status da conexão com o backend:{" "}
        {status === "carregando" && "verificando..."}
        {status === "ok" && "✅ conectado"}
        {status === "erro" && "⚠️ backend indisponível (inicie o uvicorn)"}
      </p>
    </div>
  );
}
