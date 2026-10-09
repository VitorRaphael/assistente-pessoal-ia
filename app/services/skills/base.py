class SkillError(Exception):
    """Falha esperada de uma habilidade (app inexistente, URL inválida...). Vira {ok:false,error} para o LLM."""
