
from pydantic import BaseModel
from typing import Optional, Literal
from datetime import date


class PropostaCreate(BaseModel):
    tipo: Literal["solicitacao", "contratacao"]
    projeto_id: Optional[str] = None
    freelancer_id: Optional[str] = None
    descricao: str
    valor: Optional[float] = None
    prazo: Optional[date] = None


class PropostaStatus(BaseModel):
    status: Literal["aceita", "recusada"]
