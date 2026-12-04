
from fastapi import APIRouter, HTTPException, Depends

from app.auth import autenticar_usuario
from app.schemas.propostas import PropostaCreate, PropostaStatus


router = APIRouter(prefix="/propostas", tags=["Propostas"])


def buscar_perfil(supabase, usuario_id):
    resultado = (
        supabase.table("perfis")
        .select("*")
        .eq("id", usuario_id)
        .limit(1)
        .execute()
    )

    return resultado.data[0] if resultado.data else None


def buscar_projeto(supabase, projeto_id):
    resultado = (
        supabase.table("projetos")
        .select("*")
        .eq("id", projeto_id)
        .limit(1)
        .execute()
    )

    return resultado.data[0] if resultado.data else None


# Criar proposta ou solicitação
@router.post("/", status_code=201)
def criar_proposta(
    dados: PropostaCreate,
    usuario: dict = Depends(autenticar_usuario)
):
    try:
        supabase = usuario["supabase"]
        usuario_id = usuario["id"]

        perfil = buscar_perfil(supabase, usuario_id)

        if not perfil:
            raise HTTPException(
                status_code=404,
                detail="Perfil do usuário não encontrado."
            )

        proposta = {
            "descricao": dados.descricao,
            "valor": dados.valor,
            "prazo": dados.prazo.isoformat() if dados.prazo else None,
            "status": "pendente",
            "tipo": dados.tipo
        }

        if dados.tipo == "solicitacao":

            if perfil.get("tipo") != "freelancer":
                raise HTTPException(
                    status_code=403,
                    detail="Somente freelancers podem enviar solicitações para projetos."
                )

            if not dados.projeto_id:
                raise HTTPException(
                    status_code=400,
                    detail="Informe o projeto."
                )

            projeto = buscar_projeto(supabase, dados.projeto_id)

            if not projeto:
                raise HTTPException(
                    status_code=404,
                    detail="Projeto não encontrado."
                )

            if projeto.get("status") != "aberto":
                raise HTTPException(
                    status_code=400,
                    detail="Este projeto não está aberto."
                )

            proposta["projeto_id"] = dados.projeto_id
            proposta["freelancer_id"] = usuario_id
            proposta["cliente_id"] = projeto["cliente_id"]

        elif dados.tipo == "contratacao":

            if perfil.get("tipo") != "cliente":
                raise HTTPException(
                    status_code=403,
                    detail="Somente clientes podem enviar propostas de contratação."
                )

            if not dados.freelancer_id:
                raise HTTPException(
                    status_code=400,
                    detail="Informe o freelancer."
                )

            freelancer = buscar_perfil(supabase, dados.freelancer_id)

            if not freelancer or freelancer.get("tipo") != "freelancer":
                raise HTTPException(
                    status_code=404,
                    detail="Freelancer não encontrado."
                )

            proposta["cliente_id"] = usuario_id
            proposta["freelancer_id"] = dados.freelancer_id
            proposta["projeto_id"] = None

        resultado = (
            supabase.table("propostas")
            .insert(proposta)
            .execute()
        )

        return resultado.data

    except HTTPException:
        raise

    except Exception as erro:
        print("ERRO AO CRIAR PROPOSTA:", repr(erro))
        raise HTTPException(
            status_code=400,
            detail="Erro ao salvar a proposta no banco de dados."
        )


# Listar propostas do usuário
@router.get("/")
def listar_propostas(
    usuario: dict = Depends(autenticar_usuario)
):
    try:
        resultado = (
            usuario["supabase"]
            .table("propostas")
            .select("*")
            .execute()
        )

        usuario_id = usuario["id"]

        return [
            proposta for proposta in resultado.data
            if proposta.get("cliente_id") == usuario_id
            or proposta.get("freelancer_id") == usuario_id
        ]

    except Exception as erro:
        print("ERRO AO LISTAR PROPOSTAS:", repr(erro))
        raise HTTPException(
            status_code=500,
            detail="Erro ao listar propostas."
        )


# Caixa de entrada: propostas recebidas e enviadas
@router.get("/caixa-de-entrada")
def caixa_de_entrada(
    usuario: dict = Depends(autenticar_usuario)
):
    try:
        supabase = usuario["supabase"]
        usuario_id = usuario["id"]

        resultado = (
            supabase.table("propostas")
            .select("*")
            .execute()
        )

        recebidas = []
        enviadas = []

        for proposta in resultado.data:

            tipo = proposta.get("tipo")
            cliente_id = proposta.get("cliente_id")
            freelancer_id = proposta.get("freelancer_id")

            if tipo == "solicitacao":
                enviada_por_mim = freelancer_id == usuario_id
                recebida_por_mim = cliente_id == usuario_id

            else:
                enviada_por_mim = cliente_id == usuario_id
                recebida_por_mim = freelancer_id == usuario_id

            if not enviada_por_mim and not recebida_por_mim:
                continue

            outra_pessoa_id = (
                cliente_id if enviada_por_mim else freelancer_id
            )

            if tipo == "contratacao":
                outra_pessoa_id = (
                    freelancer_id if enviada_por_mim else cliente_id
                )

            pessoa = buscar_perfil(supabase, outra_pessoa_id)
            projeto = None

            if proposta.get("projeto_id"):
                projeto = buscar_projeto(
                    supabase,
                    proposta["projeto_id"]
                )

            item = {
                **proposta,
                "tipo": tipo,
                "titulo": (
                    projeto.get("titulo")
                    if projeto
                    else "Proposta de contratação"
                ),
                "pessoa": pessoa.get("nome", "Usuário") if pessoa else "Usuário",
                "criadaEm": proposta.get("criado_em"),
                "prazo": proposta.get("prazo"),
                "freelancer_id": freelancer_id,
                "freelancer_chave": freelancer_id
            }

            if recebida_por_mim:
                recebidas.append(item)

            if enviada_por_mim:
                enviadas.append(item)

        return {
            "recebidas": recebidas,
            "enviadas": enviadas
        }

    except Exception as erro:
        print("ERRO NA CAIXA DE ENTRADA:", repr(erro))
        raise HTTPException(
            status_code=500,
            detail="Erro ao carregar a caixa de entrada."
        )


# Aceitar ou recusar proposta
@router.patch("/{proposta_id}/status")
def atualizar_status_proposta(
    proposta_id: str,
    dados: PropostaStatus,
    usuario: dict = Depends(autenticar_usuario)
):
    try:
        supabase = usuario["supabase"]
        usuario_id = usuario["id"]

        resultado = (
            supabase.table("propostas")
            .select("*")
            .eq("id", proposta_id)
            .limit(1)
            .execute()
        )

        if not resultado.data:
            raise HTTPException(
                status_code=404,
                detail="Proposta não encontrada."
            )

        proposta = resultado.data[0]

        # Quem recebe a proposta é quem pode responder
        if proposta.get("tipo") == "solicitacao":
            destinatario_id = proposta.get("cliente_id")
        else:
            destinatario_id = proposta.get("freelancer_id")

        if destinatario_id != usuario_id:
            raise HTTPException(
                status_code=403,
                detail="Você não tem permissão para responder esta proposta."
            )

        if proposta.get("status") != "pendente":
            raise HTTPException(
                status_code=400,
                detail="Esta proposta já foi respondida."
            )

        atualizado = (
            supabase.table("propostas")
            .update({"status": dados.status})
            .eq("id", proposta_id)
            .execute()
        )

        return atualizado.data

    except HTTPException:
        raise

    except Exception as erro:
        print("ERRO AO ATUALIZAR PROPOSTA:", repr(erro))
        raise HTTPException(
            status_code=400,
            detail="Erro ao atualizar o status da proposta."
        )
