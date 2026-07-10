"""
Endpoints de upload: planilha Excel e desenhos em PDF.

Responsabilidade: receber os arquivos via HTTP, salvar em disco e (no
caso do Excel) delegar a leitura ao service correspondente. Nao faz
matching nem persiste em banco - isso fica para a etapa de Persistencia,
quando os resultados aqui retornados passarao a virar registros no banco.
"""
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile

from app.core.config import get_settings
from app.services.excel.excel_reader import PlanilhaInvalidaError, RegistroExcel, ler_planilha

router = APIRouter()

_EXTENSOES_EXCEL = {".xlsx", ".xlsm"}
_EXTENSAO_PDF = ".pdf"


async def _salvar_arquivo(arquivo: UploadFile, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    conteudo = await arquivo.read()
    with destino.open("wb") as buffer:
        buffer.write(conteudo)


@router.post("/excel", summary="Envia a planilha Excel do ERP")
async def upload_excel(arquivo: UploadFile) -> list[RegistroExcel]:
    """Salva a planilha e retorna as linhas encontradas, ja validadas.

    A leitura acontece aqui (sincronamente) porque o usuario precisa do
    resultado imediato na tela - nao ha processamento pesado o bastante
    para justificar uma fila assincrona nesta etapa.
    """
    nome = arquivo.filename or ""
    if Path(nome).suffix.lower() not in _EXTENSOES_EXCEL:
        raise HTTPException(400, "Envie um arquivo .xlsx")

    settings = get_settings()
    caminho = settings.uploads_dir / "excel" / nome
    await _salvar_arquivo(arquivo, caminho)

    try:
        return ler_planilha(caminho)
    except PlanilhaInvalidaError as erro:
        raise HTTPException(400, str(erro)) from erro


@router.post("/drawings", summary="Envia um ou mais desenhos em PDF")
async def upload_drawings(arquivos: list[UploadFile]) -> list[str]:
    """Salva cada PDF enviado e retorna os nomes salvos com sucesso."""
    settings = get_settings()
    salvos: list[str] = []

    for arquivo in arquivos:
        nome = arquivo.filename or ""
        if Path(nome).suffix.lower() != _EXTENSAO_PDF:
            raise HTTPException(400, f"'{nome}' nao e um PDF.")

        caminho = settings.uploads_dir / "pdfs" / nome
        await _salvar_arquivo(arquivo, caminho)
        salvos.append(nome)

    return salvos
